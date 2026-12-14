import { useCallback, useEffect, useState } from 'react';
import { Box, Button, Paper } from '@mui/material';
import { PlayArrow } from '@mui/icons-material';
import FileInput from './FileInput.jsx';
import ErrorDisplay from './ErrorDisplay.jsx';
import StandardForm from './StandardForm.jsx';
import AdvancedForm from './AdvancedForm.jsx';
import PlotView from './PlotView.jsx';
import { DEFAULT_PLOT_INFO, engineRecordingType } from '../config/testRecords.js';
import { analyzeFile, drawStandardPlot } from '../services/pyBridge.js';

const ONLY_WAV = 'Only WAV files are supported.\n\nFor measurement accuracy, this tool requires uncompressed WAV audio files.';

/** The lines every request shares. */
function drawSettings(s) {
  return {
    plot_info: s.plotInfo || DEFAULT_PLOT_INFO,
    // A blank equipment line stays blank on the image; the hint is only shown in the box.
    equip_info: s.equipInfo,
    author: s.author,
    plot_style: Number(s.plotStyle),
    smoothing: 0.5,
  };
}

/** What Standard sends: the defaults, sweeps always extracted, always normalized at 1 kHz. */
function standardRequest(s, file0) {
  return {
    files: [{
      bytes: file0.bytes,
      // The record and the recording type: the engine takes the RIAA settings from its records table.
      settings: {
        id: 0, name: file0.name, kind: 'recording', test_record: s.testRecord,
        recording_type: engineRecordingType(s.recordingType),
      },
    }],
    settings: {
      // 'record': the record's own end frequency, from the engine's records table.
      ...drawSettings(s), normalize: 1000, normalize_mode: 'balance', start_f: null, end_f: 'record',
    },
  };
}

/**
 * What Advanced sends. "Relative" is the engine's "balance" for one extracted recording, and
 * "reference" (the first file) for separate files. "Absolute" is "same_point".
 * The second file is used only with extraction off.
 */
function advancedRequest(s, file0, file1) {
  const fileSettings = (id, file) => ({
    bytes: file.bytes,
    settings: {
      id, name: file.name, kind: s.extractSweeps ? 'recording' : 'sweep', test_record: s.testRecord,
      riaa_mode: Number(s.riaaMode), riaa_inverse: s.riaaInverse,
    },
  });
  const files = [fileSettings(0, file0)];
  if (!s.extractSweeps && file1) files.push(fileSettings(1, file1));

  const whole = (text) => (String(text).trim() === '' ? null : parseInt(text, 10));
  let mode = 'same_point';
  if (s.normMode !== 'absolute') mode = s.extractSweeps ? 'balance' : 'reference';

  return {
    files,
    settings: {
      ...drawSettings(s), normalize: parseInt(s.normalize, 10), normalize_mode: mode, reference: 0,
      start_f: whole(s.startF), end_f: whole(s.endF),
    },
  };
}

/**
 * The Standard tab, or the Advanced tab: there is one of these for each. Each keeps its own
 * files, its own settings, its own plot and its own error message. Only the author is shared.
 * @param {{ mode: 'standard'|'advanced', active: boolean, settings: object, onSettings: (s: object) => void,
 *           status: { pyReady: boolean, processing: boolean, begin: () => void, done: (text: string) => void, failed: (text: string) => void },
 *           (this tab's own status: what it reports is kept as this tab's outcome)
 *           link: { note: string, file: {name: string, bytes: Uint8Array}|null, error: string } }} props
 *        active: this tab is the one showing. link: a file named in the page's address.
 *        records: the test records, as the engine lists them.
 */
export default function StandardAdvanced({ mode, active, settings, onSettings, status, link, records }) {
  const [file0, setFile0] = useState(null); // { name, bytes }
  const [file1, setFile1] = useState(null);
  const linkNote = link.note;
  const [plot, setPlot] = useState(null);
  const [error, setError] = useState(null); // { message, traceback }

  const chooseFile = useCallback((index) => (chosen) => {
    // Choosing a file clears the last result.
    setPlot(null);
    setError(null);
    if (!chosen.name.toLowerCase().endsWith('.wav')) {
      setError({ message: ONLY_WAV });
      return;
    }
    chosen.arrayBuffer().then((buffer) => {
      const file = { name: chosen.name, bytes: new Uint8Array(buffer) };
      if (index === 0) setFile0(file); else setFile1(file);
    }).catch((e) => setError({ message: `Could not read the file: ${e?.message || e}` }));
  }, []);

  // A file named in the address arrives here once it has been fetched (see App.jsx).
  useEffect(() => { if (link.file) setFile0(link.file); }, [link.file]);
  useEffect(() => { if (link.error) setError({ message: link.error }); }, [link.error]);

  const analyze = useCallback(async () => {
    if (!file0) return;
    setPlot(null);
    setError(null);
    if (mode === 'advanced' && !/^\s*\d+\s*$/.test(String(settings.normalize))) {
      setError({ message: 'Normalize (Hz) needs a whole number, for example 1000.' });
      return;
    }
    const request = mode === 'standard' ? standardRequest(settings, file0) : advancedRequest(settings, file0, file1);
    const started = performance.now();
    status.begin();
    try {
      const results = [];
      for (const file of request.files) {
        results.push(...await analyzeFile(file.bytes, file.settings));
      }
      setPlot(await drawStandardPlot(results, request.settings));
      status.done(`Analysis complete (${((performance.now() - started) / 1000).toFixed(1)} s)`);
    } catch (e) {
      status.failed('Analysis failed');
      setError({ message: String(e?.message || e), traceback: e?.traceback || '' });
    }
  }, [mode, settings, file0, file1, status]);

  const { processing, pyReady } = status;

  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
      {mode === 'standard' ? (
        <FileInput fileName={file0?.name} note={linkNote} onFileSelected={chooseFile(0)} disabled={processing} />
      ) : (
        <Box sx={{ display: 'flex', flexDirection: { xs: 'column', sm: 'row' }, gap: 2 }}>
          <FileInput title="File 0 (Required)" fileName={file0?.name} note={linkNote} onFileSelected={chooseFile(0)} disabled={processing} />
          <FileInput
            title="File 1 (Optional)" fileName={file1?.name} onFileSelected={chooseFile(1)} disabled={processing}
            onClear={() => setFile1(null)}
          />
        </Box>
      )}

      <Paper sx={{ p: 2 }}>
        {mode === 'standard'
          ? <StandardForm values={settings} onChange={onSettings} disabled={processing} records={records} />
          : <AdvancedForm values={settings} onChange={onSettings} disabled={processing} records={records} />}
      </Paper>

      <Button
        variant="contained" size="large" startIcon={<PlayArrow />}
        disabled={processing || !pyReady || !file0} onClick={analyze} sx={{ textTransform: 'none' }}
      >
        {pyReady ? 'Analyze Audio' : 'Loading Python...'}
      </Button>

      <ErrorDisplay message={error?.message} traceback={error?.traceback} fileBytes={file0?.bytes} />

      {/* Drawn only while this tab is the one showing: two of matplotlib's drawings in the page at
          once would share element ids. The plot itself is kept, and is back when the tab is. */}
      {active && <PlotView plot={plot} plotInfo={settings.plotInfo} />}
    </Box>
  );
}
