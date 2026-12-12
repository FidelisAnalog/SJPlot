import { useState, useEffect, useCallback, useRef } from 'react';
import { Box, Button, CircularProgress, Paper, Typography } from '@mui/material';
import { PlayArrow } from '@mui/icons-material';
import FileInput from './components/FileInput.jsx';
import ErrorDisplay from './components/ErrorDisplay.jsx';
import StandardForm from './components/StandardForm.jsx';
import PlotView from './components/PlotView.jsx';
import { AUTOMATIC_SETTINGS, DEFAULT_PLOT_INFO, DEFAULT_EQUIP_INFO } from './config/testRecords.js';
import { initPyBridge, onStatus, analyseFile, drawStandardPlot } from './services/pyBridge.js';

const STATUS_COLOURS = { ok: 'success.main', error: 'error.main' };

function StatusDot({ state }) {
  return (
    <Box sx={{ width: 11, height: 11, borderRadius: '50%', bgcolor: STATUS_COLOURS[state] ?? 'text.disabled', flexShrink: 0 }} />
  );
}

/** What Standard sends: the defaults, sweeps always extracted, always normalised at 1 kHz. */
function standardRequest(form, fileName) {
  const automatic = AUTOMATIC_SETTINGS[form.testRecord];
  const riaa = automatic[form.recordingType];
  return {
    file: {
      id: 0,
      name: fileName,
      kind: 'recording',
      test_record: form.testRecord,
      riaa_mode: riaa.mode,
      riaa_inverse: riaa.inverse,
    },
    settings: {
      plot_info: form.plotInfo || DEFAULT_PLOT_INFO,
      equip_info: form.equipInfo || DEFAULT_EQUIP_INFO,
      author: form.author,
      plot_style: Number(form.plotStyle),
      normalize: 1000,
      normalize_mode: 'balance',
      start_f: null,
      end_f: automatic.end_f,
      smoothing: 0.5,
    },
  };
}

export default function App() {
  const [pyReady, setPyReady] = useState(false);
  const [statusText, setStatusText] = useState('Loading Python runtime...');
  const [statusState, setStatusState] = useState('loading'); // loading | ok | error
  const [processing, setProcessing] = useState(false);
  const [file, setFile] = useState(null); // { name, bytes }
  const [form, setForm] = useState({
    plotInfo: '', equipInfo: '', testRecord: 'STR100', recordingType: 'withRIAA', plotStyle: 4, author: '',
  });
  const [plot, setPlot] = useState(null);
  const [plotInfo, setPlotInfo] = useState('');
  const [error, setError] = useState(null); // { message, traceback }
  const statusRef = useRef(null);

  useEffect(() => {
    onStatus((message) => {
      // Written straight to the page as well, so it shows even while React is waiting on Python.
      if (statusRef.current) statusRef.current.textContent = message;
      setStatusText(message);
    });
    initPyBridge().then(() => {
      setPyReady(true);
      setStatusState('ok');
    }).catch((e) => {
      setStatusState('error');
      setStatusText('Python did not load');
      setError({ message: String(e?.message || e), traceback: '' });
    });
  }, []);

  const handleFile = useCallback((chosen) => {
    // Choosing a file clears the last result.
    setPlot(null);
    setError(null);
    if (!chosen.name.toLowerCase().endsWith('.wav')) {
      setError({ message: 'Only WAV files are supported.\n\nFor measurement accuracy, this tool requires uncompressed WAV audio files.' });
      return;
    }
    chosen.arrayBuffer().then((buffer) => {
      setFile({ name: chosen.name, bytes: new Uint8Array(buffer) });
    }).catch((e) => setError({ message: `Could not read the file: ${e?.message || e}` }));
  }, []);

  const analyse = useCallback(async () => {
    if (!file) return;
    const started = performance.now();
    const request = standardRequest(form, file.name);
    setPlot(null);
    setError(null);
    setProcessing(true);
    setStatusState('loading');
    try {
      const results = await analyseFile(file.bytes, request.file);
      const drawn = await drawStandardPlot(results, request.settings);
      setPlot(drawn);
      setPlotInfo(form.plotInfo);
      setStatusState('ok');
      const seconds = ((performance.now() - started) / 1000).toFixed(1);
      setStatusText(`Analysis complete (${seconds} s)`);
    } catch (e) {
      setStatusState('error');
      setStatusText('Analysis failed');
      setError({ message: String(e?.message || e), traceback: e?.traceback || '' });
    } finally {
      setProcessing(false);
    }
  }, [file, form]);

  const busy = processing || !pyReady;

  return (
    <Box sx={{ maxWidth: 1100, mx: 'auto', px: { xs: 1.5, sm: 0 }, pb: 6, display: 'flex', flexDirection: 'column', gap: 2 }}>
      <Box>
        <Typography variant="h5" role="heading" aria-level={1} sx={{ fontWeight: 600 }}>SJPlot</Typography>
        <Typography variant="body2" color="text.secondary">Phono Cartridge Frequency Response Analysis</Typography>
      </Box>

      {/* Status row */}
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, minHeight: 24 }}>
        {statusState === 'loading' ? <CircularProgress size={14} /> : <StatusDot state={statusState} />}
        <Typography ref={statusRef} variant="body2" color="text.secondary">{statusText}</Typography>
      </Box>

      <FileInput fileName={file?.name} onFileSelected={handleFile} disabled={processing} />

      <Paper sx={{ p: 2 }}>
        <StandardForm values={form} onChange={setForm} disabled={processing} />
      </Paper>

      <Button
        variant="contained"
        size="large"
        startIcon={<PlayArrow />}
        disabled={busy || !file}
        onClick={analyse}
        sx={{ textTransform: 'none' }}
      >
        {pyReady ? 'Analyze Audio' : 'Loading Python...'}
      </Button>

      <ErrorDisplay message={error?.message} traceback={error?.traceback} />

      <PlotView plot={plot} plotInfo={plotInfo} />
    </Box>
  );
}
