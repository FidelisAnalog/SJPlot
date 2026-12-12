import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Box, Button, Checkbox, FormControlLabel, IconButton, InputBase, MenuItem, Paper, TextField,
  ToggleButton, ToggleButtonGroup, Tooltip, Typography,
} from '@mui/material';
import { Close, CloudUpload, Download } from '@mui/icons-material';
import ComparisonPlot from './ComparisonPlot.jsx';
import ErrorDisplay from './ErrorDisplay.jsx';
import { GRID } from './StandardForm.jsx';
import { fileNameBase } from './PlotView.jsx';
import {
  AUTOMATIC_SETTINGS, DEFAULT_EQUIP_INFO, RECORDING_TYPES, TEST_RECORDS,
} from '../config/testRecords.js';
import {
  CURVES, SMOOTHING_CHOICES, baseName, colourOf, comparisonCsv, namesByWhatDiffers, shownCurves, shownSets,
  titleByWhatIsShared,
} from '../plot/comparison.js';
import { analyseFile, drawComparisonPlot, finishCurves } from '../services/pyBridge.js';
import { downloadUrl } from '../services/clipboard.js';
import { loadExplorerSettings, saveExplorerSettings } from '../services/savedSettings.js';

const CHANNEL_NAMES = { L: 'Left', R: 'Right' };
const STATUS_TEXT = { queued: 'queued…', reading: 'reading…', analysing: 'analysing…' };
const SHRINK = { inputLabel: { shrink: true } };

function statusLine(file) {
  if (file.status === 'error') return file.error;
  if (file.status !== 'done') return STATUS_TEXT[file.status] || '';
  const rate = `${(file.sampleRate / 1000).toFixed(1).replace(/\.0$/, '')} kHz`;
  return `${file.name} · ${rate} · ${file.sets.length === 2 ? 'left and right sweeps found' : 'one sweep'}`;
}

/** A row per file: a name that can be edited, a status line, a remove button, and its curve sets under it. */
function FileRow({ file, referenceMode, referenceKey, onRename, onRemove, onSet, onReference }) {
  const failed = file.status === 'error';
  return (
    <Paper variant="outlined" sx={{ p: 1.5, borderColor: failed ? 'error.main' : 'divider' }}>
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
        <Tooltip title="Remove">
          <IconButton size="small" aria-label="Remove" onClick={() => onRemove(file.id)}><Close fontSize="small" /></IconButton>
        </Tooltip>
      </Box>

      {file.status === 'done' && file.sets.map((set) => {
        const isReference = referenceMode && set.key === referenceKey;
        return (
          <Box key={set.key} sx={{ display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: 1, mt: 1 }}>
            <Box sx={{ width: 14, height: 14, borderRadius: '3px', bgcolor: colourOf(set.colour), flexShrink: 0 }} />
            <FormControlLabel
              sx={{ m: 0, minWidth: 84 }}
              control={<Checkbox size="small" checked={set.visible} onChange={(e) => onSet(set.key, { visible: e.target.checked })} sx={{ p: 0.5 }} />}
              label={<Typography variant="body2">{CHANNEL_NAMES[set.channel] || 'Sweep'}</Typography>}
            />
            <ToggleButtonGroup
              size="small" disabled={!set.visible}
              value={CURVES.filter((curve) => set.show[curve.name]).map((curve) => curve.name)}
              onChange={(e, names) => onSet(set.key, { show: Object.fromEntries(CURVES.map((curve) => [curve.name, names.includes(curve.name)])) })}
            >
              {CURVES.map((curve) => (
                <ToggleButton key={curve.name} value={curve.name} disabled={!set.has[curve.name]} sx={{ textTransform: 'none', py: 0.25 }}>
                  {curve.label}
                </ToggleButton>
              ))}
            </ToggleButtonGroup>
            {referenceMode && set.visible && (
              <Button
                size="small" variant={isReference ? 'contained' : 'outlined'} color="secondary"
                onClick={() => onReference(set.key)} sx={{ textTransform: 'none', py: 0.25 }}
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
 */
export default function Explorer({ status, active, settings, onSettings }) {
  const [files, setFiles] = useState([]);
  // What each file is, the test record, the recording type and the equipment line come back as
  // they were left on the last visit. The title does not. The author is not the Explorer's own:
  // it is the one copy shared with Standard and Advanced, and is saved with their settings.
  const [source, setSource] = useState(() => {
    const saved = loadExplorerSettings();
    return {
      kind: saved.kind === 'sweep' ? 'sweep' : 'recording',
      testRecord: AUTOMATIC_SETTINGS[saved.testRecord] ? saved.testRecord : 'STR100',
      recordingType: RECORDING_TYPES.some((type) => type.value === saved.recordingType) ? saved.recordingType : 'withRIAA',
    };
  });
  const [view, setView] = useState(() => {
    const saved = loadExplorerSettings();
    return {
      smoothing: 0.5, normMode: 'same_point', normalize: '1000', endF: '20000',
      plotInfo: '', equipInfo: saved.equipInfo,
    };
  });
  useEffect(() => {
    saveExplorerSettings({ ...source, equipInfo: view.equipInfo });
  }, [source, view.equipInfo]);
  const [titleEdited, setTitleEdited] = useState(false);
  const [pickedReference, setPickedReference] = useState(null);
  const [finished, setFinished] = useState({}); // curve set key -> finished curves
  const [error, setError] = useState(null);
  const [dragOver, setDragOver] = useState(false);
  const nextId = useRef(1);
  const nextColour = useRef(0);
  const queue = useRef(Promise.resolve());
  const inputRef = useRef(null);
  const zoomRef = useRef(null); // set by the plot: gives the zoomed region, or null

  const patchFile = (id, patch) => setFiles((prev) => prev.map((f) => (f.id === id ? { ...f, ...patch } : f)));

  // Files are analysed one after another. One that fails shows its message in its row; the rest carry on.
  const addFiles = useCallback((list) => {
    const chosen = [...list];
    if (!chosen.length) return;
    const automatic = AUTOMATIC_SETTINGS[source.testRecord];
    const riaa = automatic[source.recordingType];
    const items = chosen.map((file) => ({
      // label is only what the user has typed; until they type one (renamed), the file is named
      // by what sets it apart from the others loaded. See namedFiles below.
      id: nextId.current++, file, name: file.name, label: baseName(file.name), renamed: false, status: 'queued', sets: [],
      // The record and recording type are the ones chosen when the file was added.
      settings: { kind: source.kind, test_record: source.testRecord, riaa_mode: riaa.mode, riaa_inverse: riaa.inverse },
    }));
    setFiles((prev) => [...prev, ...items.map(({ file, ...rest }) => rest)]);

    // The files added together are one run: its time runs from the first file's start to the
    // last one's end, and the status line reports the whole of it.
    const run = { started: 0, failed: 0 };
    items.forEach((item, index) => {
      queue.current = queue.current.then(async () => {
        if (index === 0) {
          run.started = performance.now();
          status.begin();
        }
        try {
          if (!item.name.toLowerCase().endsWith('.wav')) throw new Error('Only WAV files are supported.');
          patchFile(item.id, { status: 'reading' });
          const bytes = new Uint8Array(await item.file.arrayBuffer());
          patchFile(item.id, { status: 'analysing' });
          const results = await analyseFile(bytes, { ...item.settings, id: item.id, name: item.name, label: item.label });
          // Each curve set takes the next colour, and keeps it.
          const sets = results.map((result) => ({
            key: `${item.id}:${result.channel || 'S'}`,
            channel: result.channel,
            colour: nextColour.current++,
            visible: true,
            show: { response: true, crosstalk: false, h2: false, h3: false },
            has: Object.fromEntries(CURVES.map((curve) => [curve.name, result[curve.name].f.length > 0])),
            result,
          }));
          patchFile(item.id, { status: 'done', sets, sampleRate: results[0].sample_rate });
        } catch (e) {
          run.failed += 1;
          patchFile(item.id, { status: 'error', error: String(e?.message || e) });
        }
        if (index === items.length - 1) {
          const complete = `Analysis complete (${((performance.now() - run.started) / 1000).toFixed(1)} s)`;
          if (run.failed === 0) status.done(complete);
          else status.failed(`${complete}, ${run.failed} of ${items.length} ${items.length === 1 ? 'file' : 'files'} failed`);
        }
      });
    });
  }, [source, status]);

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
  const patchSet = (key, patch) => setFiles((prev) => prev.map((f) => ({
    ...f, sets: f.sets.map((set) => (set.key === key ? { ...set, ...patch } : set)),
  })));

  const referenceMode = view.normMode === 'reference';
  const allSets = useMemo(() => files.filter((f) => f.status === 'done').flatMap((f) => f.sets), [files]);
  // The reference is the one picked, from those being shown. Until one is picked, or if it is hidden
  // or its file removed, the first one shown takes over.
  const visibleKeys = allSets.filter((set) => set.visible).map((set) => set.key);
  const referenceKey = visibleKeys.includes(pickedReference) ? pickedReference : (visibleKeys[0] ?? null);

  const normalize = /^\s*\d+\s*$/.test(view.normalize) ? parseInt(view.normalize, 10) : null;
  const endF = String(view.endF).trim() === '' ? null : parseInt(view.endF, 10);

  // Changing smoothing or normalising finishes the curves again. Showing and hiding does not.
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
    // allSets is stood in for by resultsKey: the Results themselves never change once analysed.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [resultsKey, view.smoothing, view.normMode, normalize, endF, referenceIndex]);

  const shown = useMemo(
    () => shownSets(namedFiles, finished, referenceKey, referenceMode),
    [namedFiles, finished, referenceKey, referenceMode],
  );
  // Kept the same from one render to the next unless the curves change. A new list each time
  // made the plot draw itself again on every render, which threw away the zoom.
  const drawable = useMemo(() => shown.filter((entry) => shownCurves(entry).length > 0), [shown]);
  // The title is filled in from what the loaded files share, and worked out again whenever
  // files come or go. Once the user edits it, it is theirs for the rest of the session.
  const autoTitle = useMemo(() => {
    const taking = files.filter((file) => file.status !== 'error');
    return titleByWhatIsShared(taking.map((file) => file.name), taking[0]?.settings.test_record);
  }, [files]);
  const title = titleEdited ? view.plotInfo : autoTitle;
  const base = fileNameBase(title || 'SJPlot comparison');

  const downloadImage = async () => {
    setError(null);
    status.begin();
    try {
      const items = drawable.map((entry) => ({
        ...entry.curves, label: entry.file.label, colour: entry.set.colour, show: shownCurves(entry).map((curve) => curve.name),
      }));
      const drawn = await drawComparisonPlot(items, {
        // A blank equipment line stays blank on the image.
        plot_info: title || 'Comparison', equip_info: view.equipInfo, author: settings.author,
        normalize, normalize_mode: view.normMode, reference: Math.max(0, drawable.findIndex((entry) => entry.isReference)),
        start_f: null, end_f: endF, smoothing: view.smoothing,
        // The image covers the region zoomed to on screen. Not zoomed: it is drawn as usual.
        view: zoomRef.current?.() ?? null,
      });
      downloadUrl(`data:image/png;base64,${drawn.png}`, `${base}.png`);
      // Back to the last analysis message, not "Ready".
      status.resume();
    } catch (e) {
      status.failed('The image could not be drawn');
      setError({ message: String(e?.message || e), traceback: e?.traceback || '' });
    }
  };

  const downloadCsv = () => downloadUrl(`data:text/csv;charset=utf-8,${encodeURIComponent(comparisonCsv(drawable))}`, `${base}.csv`);

  const setSourceField = (key) => (e) => setSource({ ...source, [key]: e.target.value });
  const setViewField = (key) => (e) => setView({ ...view, [key]: e.target.value });
  const field = { size: 'small', fullWidth: true };
  const busy = status.processing || !status.pyReady;

  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
      <Paper sx={{ p: 2 }}>
        <Typography variant="subtitle2" color="primary.light" sx={{ mb: 1.5 }}>Files to add</Typography>
        <Box sx={{ ...GRID, gridTemplateColumns: { xs: '1fr', sm: '1fr 1fr 1fr' } }}>
          <TextField {...field} select label="Each file is" value={source.kind} onChange={setSourceField('kind')}>
            <MenuItem value="recording">A full recording (find the sweeps)</MenuItem>
            <MenuItem value="sweep">One sweep, already cut</MenuItem>
          </TextField>
          <TextField {...field} select label="Test Record" value={source.testRecord} onChange={setSourceField('testRecord')}>
            {TEST_RECORDS.map((r) => <MenuItem key={r.value} value={r.value}>{r.label}</MenuItem>)}
          </TextField>
          <TextField {...field} select label="Recording Type" value={source.recordingType} onChange={setSourceField('recordingType')}>
            {RECORDING_TYPES.map((r) => <MenuItem key={r.value} value={r.value}>{r.label}</MenuItem>)}
          </TextField>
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
          {namedFiles.map((file) => (
            <FileRow
              key={file.id} file={file} referenceMode={referenceMode} referenceKey={referenceKey}
              onRename={renameFile} onRemove={removeFile} onSet={patchSet} onReference={setPickedReference}
            />
          ))}
        </Box>
      )}

      <Paper sx={{ p: 2, display: 'flex', flexDirection: 'column', gap: 2 }}>
        <Box sx={{ display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: 1.5 }}>
          <Typography variant="body2">Smoothing</Typography>
          <ToggleButtonGroup
            size="small" exclusive value={view.smoothing}
            onChange={(e, value) => value !== null && setView({ ...view, smoothing: value })}
          >
            {SMOOTHING_CHOICES.map((choice) => (
              <ToggleButton key={choice.value} value={choice.value} sx={{ textTransform: 'none', px: 1.5, py: 0.25 }}>{choice.label}</ToggleButton>
            ))}
          </ToggleButtonGroup>
          {view.smoothing < 0.5 && (
            <Typography variant="caption" color="text.secondary">Below 1 kHz is hidden while smoothing is above Standard.</Typography>
          )}
        </Box>
        <Box sx={{ ...GRID, gridTemplateColumns: { xs: '1fr', sm: '1fr 1fr 1fr' } }}>
          <TextField {...field} select label="Normalization Mode" value={view.normMode} onChange={setViewField('normMode')}>
            <MenuItem value="same_point">Every curve at the same point</MenuItem>
            <MenuItem value="reference">Against one reference curve</MenuItem>
            <MenuItem value="balance">Channel balance (right against its left)</MenuItem>
          </TextField>
          <TextField {...field} type="number" label="Normalize (Hz)" value={view.normalize} onChange={setViewField('normalize')} />
          <TextField {...field} type="number" label="End Frequency (Hz)" value={view.endF} onChange={setViewField('endF')} slotProps={SHRINK} />
        </Box>
      </Paper>

      <ErrorDisplay message={error?.message} traceback={error?.traceback} />

      <Paper sx={{ overflow: 'hidden', display: drawable.length ? 'block' : 'none' }}>
        <ComparisonPlot shown={drawable} normalize={normalize ?? 1000} normalizeMode={view.normMode} active={active && drawable.length > 0} zoomRef={zoomRef} />
      </Paper>

      {drawable.length > 0 && (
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
            <Button variant="contained" startIcon={<Download />} disabled={busy} onClick={downloadImage} sx={{ textTransform: 'none' }}>
              Download image (PNG)
            </Button>
            <Button variant="outlined" startIcon={<Download />} onClick={downloadCsv} sx={{ textTransform: 'none' }}>
              Download CSV
            </Button>
          </Box>
        </Paper>
      )}
    </Box>
  );
}
