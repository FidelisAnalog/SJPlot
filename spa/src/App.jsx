import { useState, useEffect, useMemo, useRef } from 'react';
import { Box, CircularProgress, Tab, Tabs, Typography } from '@mui/material';
import ErrorDisplay from './components/ErrorDisplay.jsx';
import StandardAdvanced from './components/StandardAdvanced.jsx';
import Explorer from './components/Explorer.jsx';
import Footer from './components/Footer.jsx';
import { initPyBridge, onStatus } from './services/pyBridge.js';
import {
  loadTabSettings, saveTabSettings, loadAuthor, saveAuthor,
} from './services/savedSettings.js';
import { fileUrlFromAddress, clearFileFromAddress, fetchWavFromUrl } from './services/remoteFile.js';

const STATUS_COLOURS = { ok: 'success.main', error: 'error.main' };
const TABS = ['standard', 'advanced', 'explorer'];
const READY = { text: 'Ready', state: 'ok' };
// Tab text halfway between MUI's usual 0.875rem and one and a half times that.
const TAB_SX = { textTransform: 'none', fontSize: '1.09375rem' };

function StatusDot({ state }) {
  return (
    <Box sx={{ width: 11, height: 11, borderRadius: '50%', bgcolor: STATUS_COLOURS[state] ?? 'text.disabled', flexShrink: 0 }} />
  );
}

export default function App() {
  const [tab, setTab] = useState('standard');
  // Each tab keeps its own settings. The author is the one setting all three share.
  const [standard, setStandard] = useState(() => loadTabSettings('standard'));
  const [advanced, setAdvanced] = useState(() => loadTabSettings('advanced'));
  const [author, setAuthor] = useState(loadAuthor);
  // A file named in the address (?file=...), fetched once and handed to Standard and to Advanced.
  const [link, setLink] = useState({ note: '', file: null, error: '' });
  const [pyReady, setPyReady] = useState(false);
  // The status line. While Python is loading or something is running it shows the live message.
  // Otherwise it shows the last outcome of the tab you are on: each tab keeps its own.
  const [liveText, setLiveText] = useState('Loading Python runtime...');
  const [outcomes, setOutcomes] = useState({ standard: READY, advanced: READY, explorer: READY });
  const [processing, setProcessing] = useState(false);
  const [loadError, setLoadError] = useState('');
  const statusRef = useRef(null);

  useEffect(() => {
    onStatus((message) => {
      // Written straight to the page as well, so it shows even while React is waiting on Python.
      if (statusRef.current) statusRef.current.textContent = message;
      setLiveText(message);
    });
    initPyBridge().then(() => {
      setPyReady(true);
    }).catch((e) => {
      setLoadError(String(e?.message || e));
    });
  }, []);

  useEffect(() => { saveTabSettings('standard', standard); }, [standard]);
  useEffect(() => { saveTabSettings('advanced', advanced); }, [advanced]);
  useEffect(() => { saveAuthor(author); }, [author]);

  // ?file=<address> loads that file as the first file. It is not analysed until Analyze is pressed.
  useEffect(() => {
    const fileUrl = fileUrlFromAddress();
    if (!fileUrl) return;
    setLink({ note: '⏳ Loading file from URL...', file: null, error: '' });
    fetchWavFromUrl(fileUrl).then((file) => {
      setLink({ note: '', file, error: '' });
      clearFileFromAddress();
    }).catch((e) => setLink({ note: '', file: null, error: e.message }));
  }, []);

  /** A tab's own settings with the shared author folded in, and the way to change them. */
  const withAuthor = (own, setOwn) => ({
    settings: { ...own, author },
    onSettings: (next) => {
      const { author: nextAuthor, ...rest } = next;
      setAuthor(nextAuthor);
      setOwn(rest);
    },
  });

  // One of these per tab. What a tab reports when it finishes is kept as that tab's outcome.
  const statuses = useMemo(() => Object.fromEntries(TABS.map((name) => {
    const finish = (text, state) => {
      setProcessing(false);
      setOutcomes((previous) => ({ ...previous, [name]: { text, state } }));
    };
    return [name, {
      pyReady,
      processing,
      begin() { setLiveText('Starting...'); setProcessing(true); },
      done(text) { finish(text, 'ok'); },
      failed(text) { finish(text, 'error'); },
      /** Finished something that is not an analysis (a download): the tab's outcome stands. */
      resume() { setProcessing(false); },
    }];
  })), [pyReady, processing]);

  let shown = outcomes[tab];
  if (loadError) shown = { text: 'Python did not load', state: 'error' };
  else if (!pyReady || processing) shown = { text: liveText, state: 'loading' };

  return (
    <Box sx={{ maxWidth: 1100, mx: 'auto', px: { xs: 1.5, sm: 0 }, pb: 6, display: 'flex', flexDirection: 'column', gap: 2 }}>
      <Box>
        <Typography variant="h5" role="heading" aria-level={1} sx={{ fontWeight: 600 }}>SJPlot</Typography>
        <Typography variant="body2" color="text.secondary">Phono Cartridge Frequency Response Analysis</Typography>
      </Box>

      {/* Status row */}
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, minHeight: 24 }}>
        {shown.state === 'loading' ? <CircularProgress size={14} /> : <StatusDot state={shown.state} />}
        <Typography ref={statusRef} variant="body2" color="text.secondary">{shown.text}</Typography>
      </Box>

      <ErrorDisplay message={loadError} />

      <Tabs value={tab} onChange={(e, value) => setTab(value)} sx={{ borderBottom: 1, borderColor: 'divider' }}>
        <Tab value="standard" label="Standard" disabled={processing} sx={TAB_SX} />
        <Tab value="advanced" label="Advanced" disabled={processing} sx={TAB_SX} />
        <Tab value="explorer" label="Explorer" disabled={processing} sx={TAB_SX} />
      </Tabs>

      {/* All three stay in the page, each with its own files, settings and result, so none loses
          anything when another is shown. */}
      <Box sx={{ display: tab === 'standard' ? 'block' : 'none' }}>
        <StandardAdvanced mode="standard" active={tab === 'standard'} status={statuses.standard} link={link} {...withAuthor(standard, setStandard)} />
      </Box>
      <Box sx={{ display: tab === 'advanced' ? 'block' : 'none' }}>
        <StandardAdvanced mode="advanced" active={tab === 'advanced'} status={statuses.advanced} link={link} {...withAuthor(advanced, setAdvanced)} />
      </Box>
      <Box sx={{ display: tab === 'explorer' ? 'block' : 'none' }}>
        <Explorer status={statuses.explorer} active={tab === 'explorer'} settings={{ author }} onSettings={(next) => setAuthor(next.author)} />
      </Box>

      <Footer />
    </Box>
  );
}
