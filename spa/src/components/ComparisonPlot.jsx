import { useEffect, useRef } from 'react';
import Plotly from 'plotly.js-dist-min';
import { useTheme } from '@mui/material/styles';
import { colourOf, shownCurves } from '../plot/comparison.js';

const TICKS = [20, 50, 100, 500, 1000, 5000, 10000, 20000, 50000];
const TICK_TEXT = ['20', '50', '100', '500', '1k', '5k', '10k', '20k', '50k'];
const MARKER = '#bf00bf';

/** How each kind of curve is drawn, matching the image: dash-dot crosstalk, thin harmonics, the 3rd fainter. */
const LINES = {
  response: { width: 2 },
  crosstalk: { width: 2, dash: '6px,2px,2px,2px' },
  h2: { width: 1 },
  h3: { width: 1 },
};
const OPACITY = { h3: 0.7 };

/** Lowest and highest value across some traces, with a little room, or null if there are none. */
function extent(traces) {
  let low = Infinity;
  let high = -Infinity;
  for (const trace of traces) {
    for (const y of trace.y) {
      if (y < low) low = y;
      if (y > high) high = y;
    }
  }
  if (low > high) return null;
  const room = Math.max((high - low) * 0.05, 0.5);
  return [low - room, high + room];
}

/**
 * Ranges for the two y axes with 0 dB at the same height on both, worked out the way the
 * image's align_yaxis does: both ranges are made to include 0, then stretched to share the
 * same split above and below it.
 */
function alignedAtZero(first, second) {
  const limits = [first, second].map(([low, high]) => [Math.min(low, 0), Math.max(high, 0)]);
  const sizes = limits.map(([low, high]) => high - low);
  const below = Math.min(...limits.map(([low], i) => low / sizes[i]));
  const above = Math.max(...limits.map(([, high], i) => high / sizes[i]));
  return sizes.map((size) => [below * size, above * size]);
}

/** The ranges the plot is showing now. Frequency is held as its logarithm, as Plotly keeps it. */
function rangesShown(div) {
  const layout = div._fullLayout;
  return {
    x: layout.xaxis.range.slice(),
    y: layout.yaxis.range.slice(),
    y2: layout.yaxis2 ? layout.yaxis2.range.slice() : null,
  };
}

function rangeMoved(now, before) {
  if (!now || !before) return Boolean(now) !== Boolean(before);
  return Math.abs(now[0] - before[0]) > 1e-9 || Math.abs(now[1] - before[1]) > 1e-9;
}

/**
 * The explorer's on-screen plot, drawn with Plotly. It zooms; double-click resets.
 * Distortion gets a second axis only when it is drawn together with a response.
 * @param {{ shown: object[], normalize: number, normalizeMode: string, active: boolean,
 *           zoomRef: { current: (() => object|null)|null } }} props
 *        zoomRef.current is set to a function giving the zoomed region, for the image download:
 *        { x: [low Hz, high Hz], y: [low dB, high dB], y2: [low dB, high dB] } with only the
 *        ranges that were zoomed, or null when the plot is as first drawn.
 */
export default function ComparisonPlot({ shown, normalize, normalizeMode, active, zoomRef }) {
  const divRef = useRef(null);
  const firstDrawn = useRef(null); // the ranges before any zooming
  const drawnCurves = useRef(''); // which curves the plot last drew, names aside
  const theme = useTheme();

  useEffect(() => {
    const div = divRef.current;
    if (!div) return undefined;

    const kinds = shown.flatMap((entry) => shownCurves(entry).map((curve) => curve.name));
    const anyResponse = kinds.includes('response');
    const anyHarmonic = kinds.includes('h2') || kinds.includes('h3');
    const secondAxis = anyResponse && anyHarmonic;

    const traces = [];
    for (const entry of shown) {
      shownCurves(entry).forEach((curve, index) => {
        const data = entry.curves[curve.name];
        const harmonic = curve.name === 'h2' || curve.name === 'h3';
        traces.push({
          type: 'scatter',
          mode: 'lines',
          x: data.f,
          y: data.db,
          name: entry.label + curve.suffix,
          legendgroup: entry.key,
          showlegend: index === 0,
          line: { color: colourOf(entry.set.colour), ...LINES[curve.name] },
          opacity: OPACITY[curve.name] ?? 1,
          yaxis: harmonic && secondAxis ? 'y2' : 'y',
          hovertemplate: '%{y:.2f} dB<extra>%{fullData.name}</extra>',
        });
      });
    }

    // With two axes, line 0 dB up on both. The amplitude axis starts from +/-5 dB, as in the image,
    // unless a response goes outside that or crosstalk is drawn.
    let ranges = null;
    if (secondAxis) {
      const amplitude = traces.filter((trace) => trace.yaxis === 'y');
      const distortion = extent(traces.filter((trace) => trace.yaxis === 'y2'));
      let main = extent(amplitude);
      const within = main[0] >= -5 && main[1] <= 5;
      if (within && !kinds.includes('crosstalk')) main = [-5, 5];
      ranges = alignedAtZero(main, distortion);
    }

    // What is drawn, leaving the names out. While this stays the same (a name was edited, say),
    // the plot keeps its zoom; when the curves themselves change, it is drawn afresh.
    const curvesNow = JSON.stringify([normalize, normalizeMode, shown.map((entry) => [
      entry.key, entry.curves.level,
      shownCurves(entry).map((curve) => {
        const data = entry.curves[curve.name];
        return [curve.name, data.f.length, data.f[0], data.db[0], data.db[data.db.length - 1]];
      }),
    ])]);
    const sameCurves = curvesNow === drawnCurves.current;
    drawnCurves.current = curvesNow;

    const grid = 'rgba(255,255,255,0.10)';
    const line = 'rgba(255,255,255,0.25)';
    const axis = { gridcolor: grid, linecolor: line, zeroline: true, zerolinecolor: line, showline: true };
    const xs = traces.flatMap((trace) => [trace.x[0], trace.x[trace.x.length - 1]]);
    const inRange = xs.length > 0 && normalize >= Math.min(...xs) && normalize <= Math.max(...xs);

    const layout = {
      paper_bgcolor: theme.palette.background.paper,
      plot_bgcolor: '#1a1a1a',
      font: { color: theme.palette.text.secondary, size: 12 },
      margin: { t: 16, r: secondAxis ? 64 : 24, b: 96, l: 64 },
      height: 520,
      showlegend: true,
      legend: { orientation: 'h', x: 0, xanchor: 'left', y: -0.16, yanchor: 'top', bgcolor: 'rgba(0,0,0,0)' },
      hovermode: 'x unified',
      // Plotly keeps the zoom across a redraw for as long as this value does not change.
      uirevision: curvesNow,
      hoverlabel: { bgcolor: '#121212', font: { color: '#e0e0e0' } },
      xaxis: {
        ...axis, type: 'log', title: { text: 'Frequency (Hz)' }, tickvals: TICKS, ticktext: TICK_TEXT, zeroline: false,
      },
      yaxis: {
        ...axis, title: { text: anyResponse || !anyHarmonic ? 'Amplitude (dB)' : 'Distortion (dB)' },
        ...(ranges ? { range: ranges[0], autorange: false } : { autorange: true }),
      },
      ...(secondAxis ? {
        yaxis2: {
          ...axis, title: { text: 'Distortion (dB)' }, overlaying: 'y', side: 'right', showgrid: false, zeroline: false,
          range: ranges[1], autorange: false,
        },
      } : {}),
      // The normalise marker: an "x" at 0 dB when every curve is set to the same point, otherwise a line.
      shapes: inRange && normalizeMode !== 'same_point' ? [{
        type: 'line', xref: 'x', yref: 'paper', x0: normalize, x1: normalize, y0: 0, y1: 1, line: { color: MARKER, width: 1 },
      }] : [],
    };
    if (inRange && normalizeMode === 'same_point') {
      traces.push({
        type: 'scatter', mode: 'markers', x: [normalize], y: [0], showlegend: false, hoverinfo: 'skip',
        marker: { symbol: 'x-thin', size: 9, line: { color: MARKER, width: 1.5 } },
      });
    }

    // New curves are drawn unzoomed, so the ranges right after that are the unzoomed ones.
    // The same curves keep their zoom, and the unzoomed ranges noted before still stand.
    if (!sameCurves) firstDrawn.current = null;
    Plotly.react(div, traces, layout, {
      responsive: true, displaylogo: false, doubleClick: 'reset',
      modeBarButtonsToRemove: ['lasso2d', 'select2d', 'toImage', 'autoScale2d'],
    }).then(() => { if (!firstDrawn.current) firstDrawn.current = rangesShown(div); });

    if (zoomRef) {
      zoomRef.current = () => {
        const before = firstDrawn.current;
        if (!before || !div._fullLayout) return null;
        const now = rangesShown(div);
        const zoom = {};
        if (rangeMoved(now.x, before.x)) zoom.x = now.x.map((value) => 10 ** value);
        if (rangeMoved(now.y, before.y) || rangeMoved(now.y2, before.y2)) {
          zoom.y = now.y;
          if (now.y2) zoom.y2 = now.y2;
        }
        return Object.keys(zoom).length ? zoom : null;
      };
    }
    return undefined;
  }, [shown, normalize, normalizeMode, theme, zoomRef]);

  // The plot is laid out while its tab may be hidden; fit it when the tab is shown.
  useEffect(() => {
    if (active && divRef.current) Plotly.Plots.resize(divRef.current);
  }, [active]);

  useEffect(() => () => { if (divRef.current) Plotly.purge(divRef.current); }, []);

  return <div ref={divRef} style={{ width: '100%', height: 520 }} />;
}
