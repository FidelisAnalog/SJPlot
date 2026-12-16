import { useMemo, useState } from 'react';
import { Box, Button, IconButton, Link, Paper, Tooltip, Typography } from '@mui/material';
import { ArrowForward, ContentCopy, Download } from '@mui/icons-material';
import { themableSvg } from '../plot/themeSvg.js';
import { copyImage, downloadUrl } from '../services/clipboard.js';
import { CONTRIBUTE_URL } from '../config/testRecords.js';

/**
 * Dark values for the plot's color roles (see plot/themeSvg.js). First try; expect to change.
 * --plot-marker (the magenta normalize marker and watermark) has no value yet, so it stays magenta.
 */
const DARK_ROLES = {
  '--plot-bg': '#23272a',
  '--plot-ink': '#d9d9de',
  '--plot-grid-major': '#6b7178',
  '--plot-grid-minor': '#3a3f45',
  '--plot-legend-edge': '#555b63',
  '--plot-left': '#5b9dff',
  '--plot-left-h2': '#38c6ff',
  '--plot-left-h3': '#8ff0ff',
  '--plot-right': '#ff5b5b',
  '--plot-right-h2': '#ffa040',
  '--plot-right-h3': '#ffe45c',
  // Where a curve has no measured points, as on the Explorer's plot: a band a little lighter
  // than the background and fainter than the grid, and each line at half its brightness.
  '--plot-gap-band': '#2e3235',
  '--plot-left-gap': '#2e4e80',
  '--plot-left-h2-gap': '#1c6380',
  '--plot-left-h3-gap': '#487880',
  '--plot-right-gap': '#802e2e',
  '--plot-right-h2-gap': '#805020',
  '--plot-right-h3-gap': '#80722e',
};

/** Base of the download names: the title with " / " as "_", or SJPlot if the title is blank. */
export function fileNameBase(plotInfo) {
  return (plotInfo || 'SJPlot').replace(/ \/ /g, '_').replace(/[<>:"/\\|?*\x00-\x1f]/g, '_');
}

const csvUrl = (text) => `data:text/csv;charset=utf-8,${encodeURIComponent(text)}`;

/**
 * The result of a standard run: the plot on the dark page (matplotlib's vector drawing,
 * recolored), copy and download of the white PNG, the CSV download, and "Send to Explorer".
 * Only one of these may be in the page at a time, because matplotlib gives every figure the
 * same element ids.
 * onUse is told when the plot was taken: 'plot_copy', 'plot_download' or 'csv_download', and the
 * error if that failed.
 * onSend: "Send to Explorer" was pressed. sent: the plot is in the Explorer now, so the button is off.
 */
export default function PlotView({ plot, plotInfo, onUse = () => {}, onSend, sent = false }) {
  const markup = useMemo(() => (plot ? { __html: themableSvg(plot.svg) } : null), [plot]);
  const [notice, setNotice] = useState('');
  if (!plot) return null;

  const pngUrl = `data:image/png;base64,${plot.png}`;
  const base = fileNameBase(plotInfo);

  const copy = () => {
    setNotice('');
    copyImage(fetch(pngUrl).then((r) => r.blob()))
      .then(() => { setNotice('Copied'); onUse('plot_copy'); })
      .catch((e) => { setNotice(e.message); onUse('plot_copy', e); });
  };

  const downloadCsv = () => {
    if (plot.csv.length > 1) {
      // Two curve sets: left and right, a moment apart so the browser accepts both.
      downloadUrl(csvUrl(plot.csv[0]), `${base}_L.csv`);
      setTimeout(() => downloadUrl(csvUrl(plot.csv[1]), `${base}_R.csv`), 100);
    } else {
      downloadUrl(csvUrl(plot.csv[0]), `${base}.csv`);
    }
    onUse('csv_download');
  };

  const buttonSx = { bgcolor: 'background.default', '&:hover': { bgcolor: 'action.selected' } };

  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
      <Paper sx={{ p: 1.5, textAlign: 'center', border: 1, borderColor: 'primary.dark' }}>
        <Typography variant="body2">
          📚 Help build the community! Consider{' '}
          <Link href={CONTRIBUTE_URL} target="_blank" rel="noopener">
            contributing your measurements to the Phono Cartridge Library at ASR
          </Link>
        </Typography>
      </Paper>

      <Paper sx={{ position: 'relative', overflow: 'hidden' }}>
        <Box sx={{ position: 'absolute', top: 8, right: 8, display: 'flex', alignItems: 'center', gap: 0.5 }}>
          {notice && <Typography variant="caption" sx={{ px: 1, bgcolor: 'background.default', borderRadius: 1 }}>{notice}</Typography>}
          <Tooltip title="Copy plot to clipboard">
            <IconButton size="small" aria-label="Copy plot to clipboard" onClick={copy} sx={buttonSx}>
              <ContentCopy fontSize="small" />
            </IconButton>
          </Tooltip>
          <Tooltip title="Download plot as PNG">
            <IconButton size="small" aria-label="Download plot as PNG" onClick={() => { downloadUrl(pngUrl, `${base}.png`); onUse('plot_download'); }} sx={buttonSx}>
              <Download fontSize="small" />
            </IconButton>
          </Tooltip>
        </Box>
        <Box
          className="sjplot-plot"
          dangerouslySetInnerHTML={markup}
          sx={{
            ...DARK_ROLES,
            lineHeight: 0,
            '& svg': { width: '100%', height: 'auto', display: 'block' },
            // matplotlib's own rule, kept to the plot.
            '& svg *': { strokeLinejoin: 'round', strokeLinecap: 'butt' },
            // Black lettering carries no color of its own in the drawing.
            '& svg g[id^="text_"]': { fill: 'var(--plot-ink, #000000)' },
          }}
        />
      </Paper>

      <Box sx={{ display: 'flex', justifyContent: 'center' }}>
        {/* Two equal columns: both buttons are as wide as the wider one. */}
        <Box sx={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 1.5 }}>
          <Button size="small" variant="outlined" startIcon={<Download />} onClick={downloadCsv} sx={{ textTransform: 'none' }}>
            Download Plot CSV
          </Button>
          <Button size="small" variant="outlined" startIcon={<ArrowForward />} disabled={sent} onClick={onSend} sx={{ textTransform: 'none' }}>
            Send to Explorer
          </Button>
        </Box>
      </Box>
    </Box>
  );
}
