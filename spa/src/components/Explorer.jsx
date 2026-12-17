import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Box, Button, Checkbox, Dialog, DialogActions, DialogContent, DialogContentText, DialogTitle,
  FormControlLabel, IconButton, InputBase, MenuItem, Paper, TextField,
  ToggleButton, ToggleButtonGroup, Tooltip, Typography,
} from '@mui/material';
import { Close, CloudUpload, Download, DragIndicator, Link as LinkIcon, LinkOff, VerticalAlignBottom, VerticalAlignTop } from '@mui/icons-material';
import ComparisonPlot from './ComparisonPlot.jsx';
import ErrorDisplay from './ErrorDisplay.jsx';
import { CARD_WITH_STRIP, MOVING_CARD, MoveStrip, useCardMove } from './cardMove.jsx';
import { GRID } from './StandardForm.jsx';
import { fileNameBase } from './PlotView.jsx';
import {
  DEFAULT_EQUIP_INFO, RECORDING_TYPES, RIAA_MODES, engineRecordingType, knownRecord,
} from '../config/testRecords.js';
import {
  CURVES, DEFAULT_SMOOTHING, SMOOTHING_CHOICES, baseName, colorOf, comparisonCsv, freeColors, levelsFromShown, namesByWhatDiffers, shownCurves, shownSets,
  smoothingMark,
  titleByWhatIsShared,
} from '../plot/comparison.js';
import { bandFrequencies, drawComparisonPlot, finishCurves } from '../services/pyBridge.js';
import { analyzeInPool, startAnalysisPool, workersInUse } from '../services/analysisPool.js';
import {
  HEADER_BYTES, curveFields, hzWords, newRunId, normModeWords, outcomeOf, recordingTypeWords, riaaByHandWords, sampleRateWords, track,
  wavSampleRate, zoomFields,
} from '../services/analytics.js';
import { downloadUrl } from '../services/clipboard.js';
import { loadExplorerSettings, saveExplorerSettings } from '../services/savedSettings.js';

const STATUS_TEXT = { queued: 'queued…', reading: 'reading…', analyzing: 'analyzing…' };
const SHRINK = { inputLabel: { shrink: true } };
/** A frequency box's up and down arrows move it by 100 Hz. */
const HZ_STEPS = { htmlInput: { step: 100 } };
/**
 * The Explorer's recording types: the two the records table knows, and "Custom", where the
 * RIAA mode and inverse are chosen by hand, as in Advanced. The record's own filter still applies.
 */
const CUSTOM = 'custom';
const EXPLORER_RECORDING_TYPES = [...RECORDING_TYPES, { value: CUSTOM, label: 'Custom' }];

function statusLine(file) {
  if (file.status === 'error') return file.error;
  if (file.status !== 'done') return STATUS_TEXT[file.status] || '';
  const rate = `${(file.sampleRate / 1000).toFixed(1).replace(/\.0$/, '')} kHz`;
  return `${file.name} · ${rate} · ${file.sets.length === 2 ? 'left and right sweeps found' : 'one sweep'}`;
}

/** One group's selection as the Explorer starts: shown, the response only. */
const GROUP_START = { visible: true, show: { response: true, crosstalk: false, h2: false, h3: false } };
/**
 * The "All files" row's selection as the Explorer starts. It has a group for each kind of curve
 * set a file card can have: a left sweep, a right sweep, and a sweep with no left or right
 * (a mono file's, or a cut sweep's).
 */
const MASTER_START = { L: GROUP_START, R: GROUP_START, S: GROUP_START };
const GROUP_NAMES = { L: 'Left', R: 'Right', S: 'Sweep' };
/** Which of the "All files" row's groups a curve set follows. */
const groupOf = (set) => set.channel || 'S';

/** Curve sets given the "All files" row's selection: each takes its own group's. */
const followMaster = (sets, master) => sets.map((set) => ({
  ...set, visible: master[groupOf(set)].visible, show: { ...master[groupOf(set)].show },
}));

/** A file's curve sets, from its measurements, in the colors given. A curve set keeps its color. */
const curveSets = (id, results, colors) => results.map((result, index) => ({
  key: `${id}:${result.channel || 'S'}`,
  channel: result.channel,
  color: colors[index],
  visible: true,
  show: { response: true, crosstalk: false, h2: false, h3: false },
  has: Object.fromEntries(CURVES.map((curve) => [curve.name, result[curve.name].f.length > 0])),
  result,
}));

/** Files with one more done: its card with its curve sets, which take colors the others leave free. */
const withSets = (files, id, results, master) => {
  const used = files.flatMap((file) => file.sets.map((set) => set.color));
  return files.map((file) => {
    if (file.id !== id) return file;
    const sets = curveSets(id, results, freeColors(used, results.length));
    // A linked file starts with the "All files" row's selection as it is now.
    return { ...file, status: 'done', sets: file.linked ? followMaster(sets, master) : sets, sampleRate: results[0]?.sample_rate };
  });
};

/** The checkbox and curve buttons of one curve set, as on a file card and on the "All files" row. */
function CurveChoices({ name, visible, shown, has, onVisible, onShown }) {
  return (
    <>
      <FormControlLabel
        sx={{ m: 0, minWidth: 84 }}
        control={<Checkbox size="small" checked={visible} onChange={(e) => onVisible(e.target.checked)} sx={{ p: 0.5 }} />}
        label={<Typography variant="body2">{name}</Typography>}
      />
      <ToggleButtonGroup
        size="small" disabled={!visible}
        value={CURVES.filter((curve) => shown[curve.name] && (!has || has[curve.name])).map((curve) => curve.name)}
        onChange={(e, names) => onShown(Object.fromEntries(CURVES.map((curve) => [curve.name, names.includes(curve.name)])))}
      >
        {CURVES.map((curve) => (
          <ToggleButton key={curve.name} value={curve.name} disabled={has ? !has[curve.name] : false} sx={{ textTransform: 'none', py: 0.25 }}>
            {curve.label}
          </ToggleButton>
        ))}
      </ToggleButtonGroup>
    </>
  );
}

/** The space a file card's color square takes, so the "All files" row's choices line up with the cards'. */
const SWATCH = { width: 14, height: 14, flexShrink: 0 };

/**
 * The "All files" row, laid out as a file card: a group of choices for each kind of curve set
 * the loaded files have (Left and Right when some file has both sweeps, Sweep when some file
 * has one), made once for every linked file. Its link sets all the files at once, linked or on
 * their own, and is what new files start as. Its X removes every file, after asking.
 *
 * It is there when there are two file cards or more. It is above or below them, and its strip's
 * arrow moves it to the other end. It has the fill of the cards that act on everything: "Files to
 * add", the smoothing card and "Downloads".
 */
function MasterRow({ master, groups, counts, linkFiles, atTop, onMaster, onLinkFiles, onRemoveAll, onAtTop }) {
  const [asking, setAsking] = useState(false);
  const patchGroup = (group, patch) => onMaster({ ...master, [group]: { ...master[group], ...patch } });
  const files = `${counts.files} ${counts.files === 1 ? 'file' : 'files'}`;
  return (
    // The border, unseen, keeps its contents in line with the file cards', which have one.
    <Paper sx={{ ...CARD_WITH_STRIP, border: '1px solid transparent' }}>
      <Tooltip title={atTop ? 'Move below the files' : 'Move above the files'} placement="right">
        <MoveStrip aria-label={atTop ? 'Move below the files' : 'Move above the files'} onClick={() => onAtTop(!atTop)}>
          {atTop ? <VerticalAlignBottom fontSize="small" /> : <VerticalAlignTop fontSize="small" />}
        </MoveStrip>
      </Tooltip>
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
        <Box sx={{ flex: 1, minWidth: 0 }}>
          {/* Spaced as a file card's name box is, so the two headers are the same height. */}
          <Typography color="primary.light" sx={{ fontWeight: 600, lineHeight: '1.4375em', pt: '4px', pb: '5px' }}>All files</Typography>
          <Typography variant="caption" color="text.secondary" sx={{ display: 'block' }}>
            {`${files} · ${counts.linked} linked`}
          </Typography>
        </Box>
        <Tooltip title={linkFiles ? 'Every file follows this row. Click to set them all on their own.' : 'Every file is on its own. Click to link them all to this row.'}>
          <IconButton size="small" aria-label={linkFiles ? 'Unlink all files' : 'Link all files'} color={linkFiles ? 'primary' : 'default'} onClick={() => onLinkFiles(!linkFiles)}>
            {linkFiles ? <LinkIcon fontSize="small" /> : <LinkOff fontSize="small" />}
          </IconButton>
        </Tooltip>
        <Tooltip title="Remove all files">
          <IconButton size="small" aria-label="Remove all files" onClick={() => setAsking(true)}><Close fontSize="small" /></IconButton>
        </Tooltip>
      </Box>

      {groups.map((group) => (
        <Box key={group} sx={{ display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: 1, mt: 1 }}>
          <Box sx={SWATCH} />
          <CurveChoices
            name={GROUP_NAMES[group]} visible={master[group].visible} shown={master[group].show}
            onVisible={(visible) => patchGroup(group, { visible })} onShown={(show) => patchGroup(group, { show })}
          />
        </Box>
      ))}

      <Dialog open={asking} onClose={() => setAsking(false)}>
        <DialogTitle>Remove all files?</DialogTitle>
        <DialogContent>
          <DialogContentText>{`This removes ${counts.files === 1 ? 'the file' : `all ${files}`} from the Explorer. To see them again you would add them again.`}</DialogContentText>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setAsking(false)} sx={{ textTransform: 'none' }}>Cancel</Button>
          <Button variant="contained" onClick={() => { setAsking(false); onRemoveAll(); }} sx={{ textTransform: 'none' }}>Remove all</Button>
        </DialogActions>
      </Dialog>
    </Paper>
  );
}

/**
 * A row per file: a name that can be edited, a status line, its link to the "All files" row,
 * a remove button, and its curve sets under it. The strip on its left is what it is moved by.
 * move: the card's and the strip's props from useCardMove.
 * alone: it is the only file, so there is no "All files" row and no link to show.
 */
function FileRow({ file, alone, referenceMode, referenceKey, move, onRename, onRemove, onSet, onReference, onLink }) {
  const failed = file.status === 'error';
  return (
    <Paper
      variant="outlined" {...move.card(file.id)}
      sx={{ ...CARD_WITH_STRIP, ...MOVING_CARD, borderColor: failed ? 'error.main' : 'divider' }}
    >
      <MoveStrip aria-label={`Move ${file.label}`} {...move.strip(file.id)} sx={{ cursor: 'grab', '&:active': { cursor: 'grabbing' }, touchAction: 'manipulation' }}>
        <DragIndicator fontSize="small" />
      </MoveStrip>
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
        <Box sx={{ flex: 1, minWidth: 0 }}>
          <InputBase
            value={file.label} onChange={(e) => onRename(file.id, e.target.value)} spellCheck={false}
            inputProps={{ 'aria-label': 'Name', title: `${file.name} — click to rename` }}
            sx={{ width: '100%', fontWeight: 600 }}
          />
          <Typography variant="caption" color={failed ? 'error.light' : 'text.secondary'} sx={{ display: 'block', overflowWrap: 'anywhere' }}>
            {statusLine(file)}
          </Typography>
        </Box>
        {!failed && !alone && (
          <Tooltip title={file.linked ? 'Follows the All files row. Click to set this file on its own.' : 'On its own. Click to follow the All files row.'}>
            <IconButton size="small" aria-label={file.linked ? 'Unlink' : 'Link'} color={file.linked ? 'primary' : 'default'} onClick={() => onLink(file.id, !file.linked)}>
              {file.linked ? <LinkIcon fontSize="small" /> : <LinkOff fontSize="small" />}
            </IconButton>
          </Tooltip>
        )}
        <Tooltip title="Remove">
          <IconButton size="small" aria-label="Remove" onClick={() => onRemove(file.id)}><Close fontSize="small" /></IconButton>
        </Tooltip>
      </Box>

      {file.status === 'done' && file.sets.map((set) => {
        const isReference = referenceMode && set.key === referenceKey;
        return (
          <Box key={set.key} sx={{ display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: 1, mt: 1 }}>
            <Box sx={{ ...SWATCH, borderRadius: '3px', bgcolor: colorOf(set.color) }} />
            <CurveChoices
              name={GROUP_NAMES[groupOf(set)]} visible={set.visible} shown={set.show} has={set.has}
              onVisible={(visible) => onSet(set.key, { visible })} onShown={(show) => onSet(set.key, { show })}
            />
            {referenceMode && set.visible && (
              <Button
                size="small" variant={isReference ? 'contained' : 'outlined'} color="secondary"
                // One size for both states, so the button does not change when it is picked (the
                // outlined state has a border the filled one lacks, which made it 2 px taller), and
                // the height of the curve buttons beside it.
                onClick={() => onReference(set.key)} sx={{ textTransform: 'none', py: 0, width: 118, height: '28.75px', whiteSpace: 'nowrap' }}
              >
                {isReference ? '● reference' : 'set reference'}
              </Button>
            )}
          </Box>
        );
      })}
    </Paper>
  );
}

/**
 * The comparison explorer: load several recordings and compare any mix of their curves.
 * A starting point. Nothing here is kept when the page is reloaded.
 * takeRef.current is set to the function that takes a Standard or Advanced plot in: see below.
 * onSent is told which plots sent here still have a card here, by their runs.
 */
export default function Explorer({ status, active, settings, onSettings, records, takeRef, onSent }) {
  const [files, setFiles] = useState([]);
  // The test record, the recording type, Custom's two RIAA settings and the equipment line
  // come back as they were left on the last visit. The title does not. The author is not the Explorer's own:
  // it is the one copy shared with Standard and Advanced, and is saved with their settings.
  const [source, setSource] = useState(() => {
    const saved = loadExplorerSettings();
    return {
      testRecord: knownRecord(saved.testRecord, records),
      recordingType: EXPLORER_RECORDING_TYPES.some((type) => type.value === saved.recordingType) ? saved.recordingType : 'withRIAA',
      riaaMode: RIAA_MODES.some((mode) => mode.value === saved.riaaMode) ? saved.riaaMode : 3,
      riaaInverse: saved.riaaInverse,
    };
  });
  const [view, setView] = useState(() => {
    const saved = loadExplorerSettings();
    return {
      smoothing: DEFAULT_SMOOTHING, normMode: 'same_point', normalize: '1000', endF: '20000',
      plotInfo: '', equipInfo: saved.equipInfo,
    };
  });
  // The "All files" row's selection, and whether files are linked to it. Linked is how new
  // files start, and it is kept between visits. The refs let a file whose analysis finishes
  // later take the selection as it is then.
  const [master, setMaster] = useState(MASTER_START);
  const [linkFiles, setLinkFiles] = useState(() => loadExplorerSettings().linkFiles);
  // Whether the "All files" card is above the file cards or below them. Kept between visits.
  const [masterAtTop, setMasterAtTop] = useState(() => loadExplorerSettings().masterAtTop);
  const masterRef = useRef(master);
  masterRef.current = master;
  useEffect(() => {
    saveExplorerSettings({ ...source, equipInfo: view.equipInfo, linkFiles, masterAtTop });
  }, [source, view.equipInfo, linkFiles, masterAtTop]);
  const [titleEdited, setTitleEdited] = useState(false);
  const [pickedReference, setPickedReference] = useState(null);
  const [finished, setFinished] = useState({}); // curve set key -> finished curves
  const [error, setError] = useState(null);
  const [dragOver, setDragOver] = useState(false);
  const nextId = useRef(1);
  const queue = useRef(Promise.resolve());
  const inputRef = useRef(null);
  const zoomRef = useRef(null); // set by the plot: gives the region on screen

  const patchFile = (id, patch) => setFiles((prev) => prev.map((f) => (f.id === id ? { ...f, ...patch } : f)));

  // The workers that analyze files start loading when the Explorer is first shown.
  useEffect(() => { if (active) startAnalysisPool(); }, [active]);

  // Files are analyzed side by side (see analysisPool.js), and their cards are filled in file
  // order: a file that is done waits for those before it, so the colors are given out in file
  // order too. One that fails shows its message in its row; the rest carry on.
  const addFiles = useCallback((list) => {
    const chosen = [...list];
    if (!chosen.length) return;
    const items = chosen.map((file) => ({
      // label is only what the user has typed; until they type one (renamed), the file is named
      // by what sets it apart from the others loaded. See namedFiles below.
      id: nextId.current++, file, name: file.name, label: baseName(file.name), renamed: false, status: 'queued', sets: [],
      linked: linkFiles,
      // The record and recording type are the ones chosen when the file was added.
      // The engine takes the RIAA settings from its records table, or, for Custom, as given here.
      settings: source.recordingType === CUSTOM
        ? { test_record: source.testRecord, riaa_mode: source.riaaMode, riaa_inverse: source.riaaInverse }
        : { test_record: source.testRecord, recording_type: engineRecordingType(source.recordingType) },
    }));
    setFiles((prev) => [...prev, ...items.map(({ file, ...rest }) => rest)]);

    // For usage tracking each file is a run of its own, started when its turn comes and finished
    // when its analysis ends. These are the same for all that are added together.
    const addedAs = {
      tab: 'explorer', test_record: source.testRecord, file_source: 'upload', file_count: 1,
      riaa_choice: source.recordingType === CUSTOM
        ? `Custom: ${riaaByHandWords(source.riaaMode, source.riaaInverse)}`
        : recordingTypeWords(source.recordingType),
    };
    const analyzeAsRun = (item) => {
      let run = null;
      const onStage = (stage) => {
        patchFile(item.id, { status: stage });
        if (run) return;
        run = { run_id: newRunId(), ...addedAs, workers: String(workersInUse()) };
        track('run_start', run);
      };
      const finished = async ({ ms }, failure) => {
        const header = await item.file.slice(0, HEADER_BYTES).arrayBuffer().catch(() => new ArrayBuffer(0));
        track('run_finish', {
          ...run, ...outcomeOf(failure), analysis_ms: ms ?? 0, sample_rate: sampleRateWords([wavSampleRate(new Uint8Array(header))]),
        });
      };
      const analysis = analyzeInPool(item.file, { ...item.settings, id: item.id, name: item.name, label: item.label }, onStage);
      analysis.then(finished, (e) => finished(e, e));
      return analysis;
    };

    // The status line reports the whole of what was added together, from the first file's start
    // to the last one's end.
    queue.current = queue.current.then(async () => {
      const started = performance.now();
      const howMany = `${items.length} ${items.length === 1 ? 'file' : 'files'}`;
      let analyzed = 0;
      let failed = 0;
      const progress = () => status.say(items.length === 1 ? 'Analyzing...' : `Analyzing: ${analyzed} of ${howMany} done`);
      status.begin();
      progress();

      const analyses = items.map((item) => {
        let analysis;
        if (item.name.toLowerCase().endsWith('.wav')) {
          analysis = analyzeAsRun(item);
        } else {
          analysis = Promise.reject(new Error('Only WAV files are supported.'));
          track('file_refused', { tab: 'explorer', error_kind: 'not_wav' });
        }
        // Counted as each finishes, in whatever order that is.
        const count = () => { analyzed += 1; progress(); };
        analysis.then(count, count);
        return analysis;
      });

      for (const [index, item] of items.entries()) {
        try {
          const { results } = await analyses[index];
          setFiles((prev) => withSets(prev, item.id, results, masterRef.current));
        } catch (e) {
          failed += 1;
          patchFile(item.id, { status: 'error', error: String(e?.message || e) });
        }
      }

      const complete = `Analysis complete (${((performance.now() - started) / 1000).toFixed(1)} s)`;
      if (failed === 0) status.done(complete);
      else status.failed(`${complete}, ${failed} of ${howMany} failed`);
    });
  }, [source, status, linkFiles]);

  // "Send to Explorer", under a Standard or Advanced plot: that plot's measurements come in as
  // they are, a card for each of its files, as if the files had been added here. Nothing is
  // analyzed again. A plot whose cards are still here is not taken a second time.
  // Returns whether the plot was taken.
  takeRef.current = ({ runId, files: sent }) => {
    if (files.some((file) => file.sentRun === runId)) return false;
    // Linked if any link is on: the "All files" row's own, or any card's.
    const linked = linkFiles || files.some((file) => file.linked && file.status !== 'error');
    const cards = sent.map(({ name, results }) => ({
      id: nextId.current++, name, label: baseName(name), renamed: false, status: 'done', linked, sentRun: runId,
      settings: { test_record: results[0]?.test_record }, sets: [],
    }));
    // A measurement carries the id it was analyzed under. Here it takes its card's.
    setFiles((prev) => cards.reduce(
      (all, { id }, index) => withSets(all, id, sent[index].results.map((result) => ({ ...result, id })), master),
      [...prev, ...cards],
    ));
    return true;
  };

  // The page is told which sent plots are still here, whenever that changes: "Send to Explorer"
  // is off under such a plot.
  const sentHere = [...new Set(files.map((file) => file.sentRun).filter(Boolean))].join(' ');
  useEffect(() => { onSent(sentHere ? sentHere.split(' ') : []); }, [sentHere, onSent]);

  const removeFile = (id) => setFiles((prev) => prev.filter((f) => f.id !== id));
  // A name the user types is theirs: it is never worked out again.
  const renameFile = (id, label) => patchFile(id, { label, renamed: true });

  // Each file named by what sets it apart from the others loaded, worked out again whenever
  // files come or go. Files that failed take no part, and keep their full names.
  const namedFiles = useMemo(() => {
    const taking = files.filter((file) => file.status !== 'error');
    const names = namesByWhatDiffers(taking.map((file) => file.name));
    const byId = new Map(taking.map((file, index) => [file.id, names[index]]));
    return files.map((file) => (file.renamed || !byId.has(file.id) ? file : { ...file, label: byId.get(file.id) }));
  }, [files]);
  // Linking a file gives it the "All files" row's selection; unlinking leaves it as it is.
  const linkFile = (id, linked) => setFiles((prev) => prev.map((f) => (f.id === id
    ? { ...f, linked, sets: linked ? followMaster(f.sets, master) : f.sets }
    : f)));
  // A change on the "All files" row goes to every linked file.
  const changeMaster = (next) => {
    setMaster(next);
    setFiles((prev) => prev.map((f) => (f.linked ? { ...f, sets: followMaster(f.sets, next) } : f)));
  };
  // A change made on a file's own row. It takes that file off the "All files" row: from then
  // on the file is its own, until it is linked again.
  // The only file has no "All files" row to come off. It stays linked and its change is made to that
  // row's selection, so the next file starts the same way. A curve it does not have is left as it was.
  const patchSet = (key, patch) => {
    const set = files.length === 1 && files[0].linked && files[0].sets.find((own) => own.key === key);
    if (set) {
      const group = groupOf(set);
      const was = master[group];
      const show = patch.show
        ? Object.fromEntries(CURVES.map(({ name }) => [name, set.has[name] ? patch.show[name] : was.show[name]]))
        : was.show;
      changeMaster({ ...master, [group]: { ...was, ...patch, show } });
      return;
    }
    setFiles((prev) => prev.map((f) => (f.sets.some((own) => own.key === key)
      ? { ...f, linked: false, sets: f.sets.map((own) => (own.key === key ? { ...own, ...patch } : own)) }
      : f)));
  };
  // The row's own link: every file linked, or every file on its own; new files start the same way.
  const linkAllFiles = (linked) => {
    setLinkFiles(linked);
    setFiles((prev) => prev.map((f) => ({ ...f, linked, sets: linked ? followMaster(f.sets, master) : f.sets })));
  };

  const referenceMode = view.normMode === 'reference';
  const allSets = useMemo(() => files.filter((f) => f.status === 'done').flatMap((f) => f.sets), [files]);
  // The reference is the one picked, from those being shown. Until one is picked, or if it is hidden
  // or its file removed, the first one shown takes over.
  const visibleKeys = allSets.filter((set) => set.visible).map((set) => set.key);
  const referenceKey = visibleKeys.includes(pickedReference) ? pickedReference : (visibleKeys[0] ?? null);

  // The cards' order is the order of the legend, of the curves on the plot and of the CSV's columns.
  // Moving a card changes nothing else: a curve set keeps its color, and a reference nobody picked
  // (the first one shown) is held, so a move never shifts the curves' levels.
  const move = useCardMove((ids) => {
    if (referenceMode) setPickedReference(referenceKey);
    const place = (file) => { const index = ids.indexOf(file.id); return index < 0 ? ids.length : index; };
    setFiles((prev) => [...prev].sort((a, b) => place(a) - place(b)));
  });

  const normalize = /^\s*\d+\s*$/.test(view.normalize) ? parseInt(view.normalize, 10) : null;
  const endF = String(view.endF).trim() === '' ? null : parseInt(view.endF, 10);

  // Changing smoothing or normalizing finishes the curves again. Showing and hiding does not.
  const resultsKey = allSets.map((set) => set.key).join(',');
  const referenceIndex = referenceMode ? Math.max(0, allSets.findIndex((set) => set.key === referenceKey)) : 0;
  useEffect(() => {
    if (!allSets.length) { setFinished({}); return; }
    if (normalize === null) { setError({ message: 'Normalize (Hz) needs a whole number, for example 1000.' }); return; }
    let stale = false;
    finishCurves(allSets.map((set) => set.result), {
      smoothing: view.smoothing, normalize, normalize_mode: view.normMode, reference: referenceIndex, start_f: null, end_f: endF,
    }).then((curves) => {
      if (stale) return;
      setFinished(Object.fromEntries(allSets.map((set, i) => [set.key, curves[i]])));
      setError(null);
    }).catch((e) => {
      if (!stale) setError({ message: String(e?.message || e), traceback: e?.traceback || '' });
    });
    return () => { stale = true; };
    // allSets is stood in for by resultsKey: the Results themselves never change once analyzed.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [resultsKey, view.smoothing, view.normMode, normalize, endF, referenceIndex]);

  // In Relative only the curves that are shown set levels: see levelsFromShown.
  const shown = useMemo(
    () => shownSets(namedFiles, levelsFromShown(namedFiles, finished, view.normMode), referenceKey, referenceMode),
    [namedFiles, finished, view.normMode, referenceKey, referenceMode],
  );
  // Kept the same from one render to the next unless the curves change. A new list each time
  // made the plot draw itself again on every render, which threw away the zoom.
  const drawable = useMemo(() => shown.filter((entry) => shownCurves(entry).length > 0), [shown]);
  // The plot and the downloads are there as long as a file is, whether or not any curve is on.
  const loaded = allSets.some((set) => finished[set.key]);
  const anyOn = allSets.some((set) => set.visible && CURVES.some((curve) => set.show[curve.name] && set.has[curve.name]));
  // The title is filled in from what the loaded files share, and worked out again whenever
  // files come or go. Once the user edits it, it is theirs until the last file is removed.
  const autoTitle = useMemo(() => {
    const taking = files.filter((file) => file.status !== 'error');
    return titleByWhatIsShared(taking.map((file) => file.name), taking[0]?.settings.test_record);
  }, [files]);
  useEffect(() => { if (!files.length) setTitleEdited(false); }, [files.length]);
  const title = titleEdited ? view.plotInfo : autoTitle;
  const base = fileNameBase(title || 'SJPlot comparison');

  // The image or the CSV was downloaded, or could not be. What is on the plot can come from many
  // runs, so this belongs to the session and names no run.
  // own: what only that kind of download has.
  const downloaded = (kind, own, failure) => track('explorer_download', {
    tab: 'explorer', download_kind: kind,
    smoothing: SMOOTHING_CHOICES.find((choice) => choice.value === view.smoothing)?.label,
    norm_mode: normModeWords(view.normMode), normalize_hz: hzWords(view.normalize), end_hz: hzWords(view.endF),
    files_shown: new Set(drawable.map((entry) => entry.file.id)).size,
    curves_shown: drawable.reduce((count, entry) => count + shownCurves(entry).length, 0),
    ...curveFields(drawable.flatMap((entry) => shownCurves(entry).map((curve) => curve.name))),
    ...own, ...outcomeOf(failure),
  });

  const downloadImage = async () => {
    setError(null);
    status.begin();
    // The region on screen now: the image's, whatever is zoomed while it is being drawn.
    const region = zoomRef.current?.() ?? null;
    try {
      const items = drawable.map((entry) => ({
        ...entry.curves, label: entry.file.label, color: entry.set.color, show: shownCurves(entry).map((curve) => curve.name),
      }));
      const drawn = await drawComparisonPlot(items, {
        // A blank equipment line stays blank on the image.
        plot_info: title || 'Comparison', equip_info: view.equipInfo, author: settings.author,
        normalize, normalize_mode: view.normMode, reference: Math.max(0, drawable.findIndex((entry) => entry.isReference)),
        start_f: null, end_f: endF, smoothing: view.smoothing,
        // The image covers what is on screen: its dB ranges always, its frequency range when zoomed.
        view: region,
      });
      downloadUrl(`data:image/png;base64,${drawn.png}`, `${base}.png`);
      downloaded('png', zoomFields(region?.x));
      // Back to the last analysis message, not "Ready".
      status.resume();
    } catch (e) {
      downloaded('png', zoomFields(region?.x), Object.assign(e, { kind: 'draw_error' }));
      status.failed('The image could not be drawn');
      setError({ message: String(e?.message || e), traceback: e?.traceback || '' });
    }
  };

  // A smoothing other than the default (or none) is noted in the CSV's curve headings: "30k L (1/6)".
  const downloadCsv = () => {
    downloadUrl(`data:text/csv;charset=utf-8,${encodeURIComponent(comparisonCsv(drawable, bandFrequencies(), smoothingMark(view.smoothing)))}`, `${base}.csv`);
    downloaded('csv');
  };

  const setSourceField = (key) => (e) => setSource({ ...source, [key]: e.target.value });
  const setViewField = (key) => (e) => setView({ ...view, [key]: e.target.value });
  const field = { size: 'small', fullWidth: true };
  const masterCard = files.length > 1 && (
    <MasterRow
      key="all" master={master} groups={['L', 'R', 'S'].filter((group) => allSets.some((set) => groupOf(set) === group))}
      counts={{ files: files.length, linked: files.filter((file) => file.linked && file.status !== 'error').length }}
      linkFiles={linkFiles} atTop={masterAtTop}
      onMaster={changeMaster} onLinkFiles={linkAllFiles} onRemoveAll={() => setFiles([])} onAtTop={setMasterAtTop}
    />
  );
  const busy = status.processing || !status.pyReady;

  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
      <Paper sx={{ p: 2 }}>
        <Typography variant="subtitle2" color="primary.light" sx={{ mb: 1.5 }}>Files to add</Typography>
        <Box sx={GRID}>
          <TextField {...field} select label="Test Record" value={source.testRecord} onChange={setSourceField('testRecord')}>
            {records.map((r) => <MenuItem key={r.value} value={r.value}>{r.label}</MenuItem>)}
          </TextField>
          <TextField {...field} select label="Recording Type" value={source.recordingType} onChange={setSourceField('recordingType')}>
            {EXPLORER_RECORDING_TYPES.map((r) => <MenuItem key={r.value} value={r.value}>{r.label}</MenuItem>)}
          </TextField>
          {source.recordingType === CUSTOM && (
            <>
              <TextField {...field} select label="RIAA Mode" value={source.riaaMode} onChange={(e) => setSource({ ...source, riaaMode: Number(e.target.value) })}>
                {RIAA_MODES.map((m) => <MenuItem key={m.value} value={m.value}>{m.label}</MenuItem>)}
              </TextField>
              <TextField
                {...field} select label="RIAA Inverse" value={source.riaaInverse ? 'true' : 'false'}
                onChange={(e) => setSource({ ...source, riaaInverse: e.target.value === 'true' })}
              >
                <MenuItem value="true">Yes</MenuItem>
                <MenuItem value="false">No</MenuItem>
              </TextField>
            </>
          )}
        </Box>
        <Box
          onClick={() => !busy && inputRef.current?.click()}
          onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
          onDragLeave={(e) => { e.preventDefault(); setDragOver(false); }}
          onDrop={(e) => { e.preventDefault(); setDragOver(false); if (!busy) addFiles(e.dataTransfer.files); }}
          sx={{
            mt: 2, p: 2, textAlign: 'center', border: '2px dashed', borderRadius: 1, cursor: busy ? 'default' : 'pointer',
            borderColor: dragOver ? 'primary.main' : 'divider', bgcolor: dragOver ? 'action.hover' : 'transparent',
          }}
        >
          <CloudUpload sx={{ fontSize: 32, color: 'text.secondary' }} />
          <Typography color="text.secondary">
            {status.pyReady ? 'Drop WAV files here, or click to browse. Several at once is fine.' : 'Loading Python...'}
          </Typography>
          <input
            ref={inputRef} type="file" accept=".wav" multiple style={{ display: 'none' }}
            onChange={(e) => { addFiles(e.target.files); e.target.value = ''; }}
          />
        </Box>
      </Paper>

      {files.length > 0 && (
        <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1 }}>
          {masterAtTop && masterCard}
          {namedFiles.map((file) => (
            <FileRow
              key={file.id} file={file} alone={files.length === 1} referenceMode={referenceMode} referenceKey={referenceKey} move={move}
              onRename={renameFile} onRemove={removeFile} onSet={patchSet} onReference={setPickedReference} onLink={linkFile}
            />
          ))}
          {!masterAtTop && masterCard}
        </Box>
      )}

      <Paper sx={{ p: 2, display: 'flex', flexDirection: 'column', gap: 2 }}>
        <Box sx={GRID}>
          <TextField {...field} select label="Octave Smoothing" value={view.smoothing} onChange={(e) => setView({ ...view, smoothing: Number(e.target.value) })}>
            {SMOOTHING_CHOICES.map((choice) => <MenuItem key={choice.value} value={choice.value}>{choice.menu ?? choice.label}</MenuItem>)}
          </TextField>
          <TextField {...field} select label="Normalization Mode" value={view.normMode} onChange={setViewField('normMode')}>
            {/* The tool's own terms, in Advanced's order. The Explorer starts on Absolute. */}
            <MenuItem value="balance">Relative (L at 0 dB, R relative to L)</MenuItem>
            <MenuItem value="same_point">Absolute</MenuItem>
            <MenuItem value="reference">Reference</MenuItem>
          </TextField>
          <TextField {...field} type="number" label="Normalize (Hz)" value={view.normalize} onChange={setViewField('normalize')} slotProps={HZ_STEPS} />
          <TextField {...field} type="number" label="End Frequency (Hz)" value={view.endF} onChange={setViewField('endF')} slotProps={{ ...SHRINK, ...HZ_STEPS }} />
        </Box>
      </Paper>

      <ErrorDisplay message={error?.message} traceback={error?.traceback} />

      <Paper sx={{ overflow: 'hidden', display: loaded ? 'block' : 'none' }}>
        <ComparisonPlot
          shown={drawable} anyFiles={files.length > 0} emptyNote={anyOn ? '' : 'No curves are on'}
          normalize={normalize ?? 1000} normalizeMode={view.normMode} active={active && loaded} zoomRef={zoomRef}
        />
      </Paper>

      {loaded && (
        <Paper sx={{ p: 2, display: 'flex', flexDirection: 'column', gap: 2 }}>
          <Typography variant="subtitle2" color="primary.light">Downloads</Typography>
          <Box sx={{ ...GRID, gridTemplateColumns: { xs: '1fr', sm: '1fr 1fr 1fr' } }}>
            <TextField
              {...field} label="Plot Info (Title)" placeholder="Comparison" value={title} autoComplete="off" slotProps={SHRINK}
              onChange={(e) => { setTitleEdited(true); setView({ ...view, plotInfo: e.target.value }); }}
            />
            <TextField {...field} label="Equipment Info" placeholder={DEFAULT_EQUIP_INFO} value={view.equipInfo} onChange={setViewField('equipInfo')} slotProps={SHRINK} />
            <TextField {...field} label="Author" placeholder="Author Name" value={settings.author} onChange={(e) => onSettings({ ...settings, author: e.target.value })} autoComplete="off" slotProps={SHRINK} />
          </Box>
          <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1.5 }}>
            <Button variant="contained" startIcon={<Download />} disabled={busy || !drawable.length} onClick={downloadImage} sx={{ textTransform: 'none' }}>
              Download image (PNG)
            </Button>
            <Button variant="outlined" startIcon={<Download />} disabled={!drawable.length} onClick={downloadCsv} sx={{ textTransform: 'none' }}>
              Download CSV
            </Button>
          </Box>
        </Paper>
      )}
    </Box>
  );
}
