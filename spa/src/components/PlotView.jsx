import { useMemo } from 'react';
import { Box, IconButton, Paper, Tooltip } from '@mui/material';
import { Download } from '@mui/icons-material';
import { themableSvg } from '../plot/themeSvg.js';

/**
 * Dark values for the plot's colour roles (see plot/themeSvg.js). First try; expect to change.
 * --plot-marker (the magenta normalise marker and watermark) has no value yet, so it stays magenta.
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
};

/** File name for the PNG: the title with " / " as "_", or SJPlot if the title is blank. */
export function plotFileName(plotInfo, extension) {
  const base = (plotInfo || 'SJPlot').replace(/ \/ /g, '_').replace(/[<>:"/\\|?*\x00-\x1f]/g, '_');
  return `${base}.${extension}`;
}

function downloadDataUrl(href, fileName) {
  const link = document.createElement('a');
  link.href = href;
  link.download = fileName;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
}

/**
 * The standard plot on the dark page: matplotlib's vector drawing, recoloured. Only one of these
 * may be in the page at a time, because matplotlib gives every figure the same element ids.
 * The download is the white PNG.
 */
export default function PlotView({ plot, plotInfo }) {
  const markup = useMemo(() => (plot ? { __html: themableSvg(plot.svg) } : null), [plot]);
  if (!plot) return null;

  return (
    <Paper sx={{ position: 'relative', overflow: 'hidden' }}>
      <Box sx={{ position: 'absolute', top: 8, right: 8, display: 'flex', gap: 0.5 }}>
        <Tooltip title="Download plot as PNG">
          <IconButton
            size="small"
            aria-label="Download plot as PNG"
            onClick={() => downloadDataUrl(`data:image/png;base64,${plot.png}`, plotFileName(plotInfo, 'png'))}
            sx={{ bgcolor: 'background.default' }}
          >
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
          // Black lettering carries no colour of its own in the drawing.
          '& svg g[id^="text_"]': { fill: 'var(--plot-ink, #000000)' },
        }}
      />
    </Paper>
  );
}
