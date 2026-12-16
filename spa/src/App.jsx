import { useState, useEffect, useMemo, useRef } from 'react';
import { Box, CircularProgress, Tab, Tabs, Typography } from '@mui/material';
import ErrorDisplay from './components/ErrorDisplay.jsx';
import StandardAdvanced from './components/StandardAdvanced.jsx';
import Explorer from './components/Explorer.jsx';
import Footer from './components/Footer.jsx';
import { initPyBridge, onStatus, recordNames } from './services/pyBridge.js';
import { knownRecord } from './config/testRecords.js';
import {
  loadTabSettings, saveTabSettings, loadAuthor, saveAuthor,
} from './services/savedSettings.js';
import { fileUrlFromAddress, clearFileFromAddress, fetchWavFromUrl } from './services/remoteFile.js';
import { errorKind, loadErrorKind, track } from './services/analytics.js';

const STATUS_COLORS = { ok: 'success.main', error: 'error.main' };
const TABS = ['standard', 'advanced', 'explorer'];
const READY = { text: 'Ready', state: 'ok' };
// Tab text halfway between MUI's usual 0.875rem and one and a half times that.
const TAB_SX = { textTransform: 'none', fontSize: '1.09375rem' };

function StatusDot({ state }) {
  return (
    <Box sx={{ width: 11, height: 11, borderRadius: '50%', bgcolor: STATUS_COLORS[state] ?? 'text.disabled', flexShrink: 0 }} />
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
  // The test records, from the engine. The tabs and forms wait for them: see the end of this file.
  const [records, setRecords] = useState([]);
  // The status line. While Python is loading or something is running it shows the live message.
  // Otherwise it shows the last outcome of the tab you are on: each tab keeps its own.
  const [liveText, setLiveText] = useState('Loading Python runtime...');
  const [outcomes, setOutcomes] = useState({ standard: READY, advanced: READY, explorer: READY });
  const [processing, setProcessing] = useState(false);
  const [loadError, setLoadError] = useState('');
  const statusRef = useRef(null);
  const explorerTake = useRef(null); // set by the Explorer: takes a plot's measurements in
  // The runs whose plots are in the Explorer now: "Send to Explorer" is off under such a plot.
  const [sentRuns, setSentRuns] = useState([]);

  /** "Send to Explorer", under a Standard or Advanced plot. True if the Explorer took the plot. */
  const sendToExplorer = (sent) => {
    if (!explorerTake.current?.(sent)) return false;
    setTab('explorer');
    return true;
  };

  useEffect(() => {
    onStatus((message) => {
      // Written straight to the page as well, so it shows even while React is waiting on Python.
      if (statusRef.current) statusRef.current.textContent = message;
      setLiveText(message);
    });
    initPyBridge().then(() => {
      setRecords(recordNames());
      setPyReady(true);
    }).catch((e) => {
      setLoadError(String(e?.message || e));
      track('python_load_error', { error_kind: loadErrorKind(e) });
    });
  }, []);

  useEffect(() => { saveTabSettings('standard', standard); }, [standard]);
  useEffect(() => { saveTabSettings('advanced', advanced); }, [advanced]);
  useEffect(() => { saveAuthor(author); }, [author]);

  // ?file=<address> loads that file as the first file. It is not analyzed until Analyze is pressed.
  useEffect(() => {
    const fileUrl = fileUrlFromAddress();
    if (!fileUrl) return;
    setLink({ note: '⏳ Loading file from URL...', file: null, error: '' });
    fetchWavFromUrl(fileUrl).then((file) => {
      setLink({ note: '', file, error: '' });
      clearFileFromAddress();
    }).catch((e) => {
      setLink({ note: '', file: null, error: e.message });
      track('link_error', { error_kind: errorKind(e) });
    });
  }, []);

  /**
   * A tab's own settings with the shared author folded in, and the way to change them.
   * A record that was saved but that the engine does not list gives way to the first it does.
   */
  const withAuthor = (own, setOwn) => ({
    settings: { ...own, author, testRecord: knownRecord(own.testRecord, records) },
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
      /** What to show while working, when it is not Python on the page that says so. */
      say(text) { setLiveText(text); },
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

      {/* Until Python is ready there is only the status line above and this: the list of test
          records comes from the engine, so the tabs and forms cannot be drawn before it. */}
      {!pyReady && !loadError && (
        <Box sx={{ display: 'flex', justifyContent: 'center', alignItems: 'center', minHeight: 240 }}>
          <CircularProgress size={32} />
        </Box>
      )}

      {pyReady && (
        <>
        <Tabs value={tab} onChange={(e, value) => setTab(value)} sx={{ borderBottom: 1, borderColor: 'divider' }}>
          <Tab value="standard" label="Standard" disabled={processing} sx={TAB_SX} />
          <Tab value="advanced" label="Advanced" disabled={processing} sx={TAB_SX} />
          <Tab value="explorer" label="Explorer" disabled={processing} sx={TAB_SX} />
        </Tabs>

        {/* All three stay in the page, each with its own files, settings and result, so none loses
            anything when another is shown. */}
        <Box sx={{ display: tab === 'standard' ? 'block' : 'none' }}>
          <StandardAdvanced mode="standard" active={tab === 'standard'} status={statuses.standard} link={link} records={records} onSend={sendToExplorer} sentRuns={sentRuns} {...withAuthor(standard, setStandard)} />
        </Box>
        <Box sx={{ display: tab === 'advanced' ? 'block' : 'none' }}>
          <StandardAdvanced mode="advanced" active={tab === 'advanced'} status={statuses.advanced} link={link} records={records} onSend={sendToExplorer} sentRuns={sentRuns} {...withAuthor(advanced, setAdvanced)} />
        </Box>
        <Box sx={{ display: tab === 'explorer' ? 'block' : 'none' }}>
          <Explorer status={statuses.explorer} active={tab === 'explorer'} takeRef={explorerTake} onSent={setSentRuns} settings={{ author }} onSettings={(next) => setAuthor(next.author)} records={records} />
        </Box>
        </>
      )}

      <Footer />
    </Box>
  );
}
