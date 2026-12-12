import { useState, useEffect, useMemo, useRef } from 'react';
import { Box, CircularProgress, Tab, Tabs, Typography } from '@mui/material';
import ErrorDisplay from './components/ErrorDisplay.jsx';
import StandardAdvanced from './components/StandardAdvanced.jsx';
import Explorer from './components/Explorer.jsx';
import Footer from './components/Footer.jsx';
import { initPyBridge, onStatus } from './services/pyBridge.js';
import { loadSettings, saveSettings } from './services/savedSettings.js';
import { SITE } from './theme/ThemeProvider.jsx';

const STATUS_COLOURS = { ok: 'success.main', error: 'error.main' };
// Tab text at one and a half times MUI's usual 0.875rem.
const TAB_SX = { textTransform: 'none', fontSize: '1.3125rem' };

function StatusDot({ state }) {
  return (
    <Box sx={{ width: 11, height: 11, borderRadius: '50%', bgcolor: STATUS_COLOURS[state] ?? 'text.disabled', flexShrink: 0 }} />
  );
}

export default function App() {
  const [tab, setTab] = useState('standard');
  const [settings, setSettings] = useState(loadSettings);
  const [pyReady, setPyReady] = useState(false);
  const [statusText, setStatusText] = useState('Loading Python runtime...');
  const [statusState, setStatusState] = useState('loading'); // loading | ok | error
  const [processing, setProcessing] = useState(false);
  const [loadError, setLoadError] = useState('');
  const statusRef = useRef(null);
  const lastStandardTab = useRef('standard');
  if (tab !== 'explorer') lastStandardTab.current = tab;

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
      setLoadError(String(e?.message || e));
    });
  }, []);

  useEffect(() => { saveSettings(settings); }, [settings]);

  const status = useMemo(() => ({
    pyReady,
    processing,
    begin() { setProcessing(true); setStatusState('loading'); },
    done(text) { setProcessing(false); setStatusState('ok'); setStatusText(text); },
    failed(text) { setProcessing(false); setStatusState('error'); setStatusText(text); },
  }), [pyReady, processing]);

  return (
    <Box sx={{ maxWidth: 1100, mx: 'auto', px: { xs: 1.5, sm: 0 }, pb: 6, display: 'flex', flexDirection: 'column', gap: 2 }}>
      <Box>
        <Typography variant="h5" role="heading" aria-level={1} sx={{ fontWeight: 600, color: SITE.heading }}>SJPlot</Typography>
        <Typography variant="body2" color="text.secondary">Phono Cartridge Frequency Response Analysis</Typography>
      </Box>

      {/* Status row */}
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, minHeight: 24 }}>
        {statusState === 'loading' ? <CircularProgress size={14} /> : <StatusDot state={statusState} />}
        <Typography ref={statusRef} variant="body2" color="text.secondary">{statusText}</Typography>
      </Box>

      <ErrorDisplay message={loadError} />

      <Tabs value={tab} onChange={(e, value) => setTab(value)} sx={{ borderBottom: 1, borderColor: 'divider' }}>
        <Tab value="standard" label="Standard" disabled={processing} sx={TAB_SX} />
        <Tab value="advanced" label="Advanced" disabled={processing} sx={TAB_SX} />
        <Tab value="explorer" label="Explorer" disabled={processing} sx={TAB_SX} />
      </Tabs>

      {/* Both stay in the page, so neither loses its files or its result when the other is shown. */}
      <Box sx={{ display: tab === 'explorer' ? 'none' : 'block' }}>
        <StandardAdvanced mode={tab === 'explorer' ? lastStandardTab.current : tab} settings={settings} onSettings={setSettings} status={status} />
      </Box>
      <Box sx={{ display: tab === 'explorer' ? 'block' : 'none' }}>
        <Explorer status={status} active={tab === 'explorer'} />
      </Box>

      <Footer />
    </Box>
  );
}
