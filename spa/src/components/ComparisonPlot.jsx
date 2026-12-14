import { useCallback, useEffect, useRef } from 'react';
import Plotly from 'plotly.js-dist-min';
import { useTheme } from '@mui/material/styles';
import { colorOf, shownCurves } from '../plot/comparison.js';

const TICKS = [20, 50, 100, 500, 1000, 5000, 10000, 20000, 50000];
const TICK_TEXT = ['20', '50', '100', '500', '1k', '5k', '10k', '20k', '50k'];
const MARKER = '#bf00bf';
/** The whole plot's height with a legend of one row, and the height its plot area then has. */
const HEIGHT = 520;
const PLOT_AREA_HEIGHT = 399;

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

/**
 * The ranges to draw: the user's zoom where there is one, otherwise the unzoomed range.
 * A zoom made on the amplitude axis before the distortion axis appeared is carried over to the
 * distortion axis, so 0 dB stays lined up on both.
 * Frequency ranges are held as logarithms, as Plotly keeps them.
 */
function rangesToDraw(unzoomed, zoom) {
  const x = zoom.x ?? unzoomed.x;
  const y = zoom.y ?? unzoomed.y;
  let y2 = null;
  if (unzoomed.y2) {
    if (zoom.y2) {
      y2 = zoom.y2;
    } else if (zoom.y) {
      const size = unzoomed.y[1] - unzoomed.y[0];
      const size2 = unzoomed.y2[1] - unzoomed.y2[0];
      y2 = zoom.y.map((value) => unzoomed.y2[0] + ((value - unzoomed.y[0]) / size) * size2);
    } else {
      y2 = unzoomed.y2;
    }
  }
  return { x, y, y2 };
}

/**
 * The explorer's on-screen plot, drawn with Plotly.
 * Distortion gets a second axis only when it is drawn together with a response.
 *
 * The zoom belongs to the user. Once they zoom, nothing else moves it: not a redraw, not new
 * curves, not a download. It goes back only when they reset it, by double-clicking the plot or
 * with the "Reset zoom" button on the plot.
 *
 * @param {{ shown: object[], normalize: number, normalizeMode: string, active: boolean,
 *           zoomRef: { current: (() => object|null)|null } }} props
 *        zoomRef.current is set to a function giving the region on screen, for the image download:
 *        { x: [low Hz, high Hz], y: [low dB, high dB], y2: [low dB, high dB] }. The dB ranges are
 *        always the ones on screen, zoomed or not (y2 only when there is a distortion axis).
 *        x is given only when the frequency range is zoomed; otherwise the image keeps its own
 *        margin either side of the curves.
 */
export default function ComparisonPlot({ shown, normalize, normalizeMode, active, zoomRef }) {
  const divRef = useRef(null);
  const zoom = useRef({});          // the ranges the user has zoomed to; empty when not zoomed
  const unzoomed = useRef(null);    // the unzoomed ranges for what is drawn now
  const moving = useRef(false);     // true while this code, not the user, is moving the ranges
  const listening = useRef(false);
  const height = useRef(HEIGHT);    // the whole plot's height now; more than HEIGHT when the legend runs to several rows
  const theme = useTheme();

  // The legend is under the plot and can run to many rows. Plotly makes room for it by squeezing
  // the plot. Instead the whole thing grows downward by what the legend needs, and the plot
  // area keeps the height it has with a one-row legend.
  const fitHeight = useCallback(() => {
    const div = divRef.current;
    const full = div?._fullLayout;
    if (!full?._size) return;
    const needed = Math.max(HEIGHT, Math.round(full.height + PLOT_AREA_HEIGHT - full._size.h));
    if (Math.abs(needed - full.height) < 2) return;
    height.current = needed;
    div.style.height = `${needed}px`;
    Plotly.relayout(div, { height: needed });
  }, []);

  const resetZoom = useCallback(() => {
    const div = divRef.current;
    if (!div || !unzoomed.current) return;
    zoom.current = {};
    const full = unzoomed.current;
    moving.current = true;
    Plotly.relayout(div, {
      'xaxis.range': full.x.slice(),
      'yaxis.range': full.y.slice(),
      ...(full.y2 ? { 'yaxis2.range': full.y2.slice() } : {}),
    }).finally(() => { moving.current = false; });
  }, []);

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
          name: entry.label + curve.short,
          legendgroup: entry.key,
          showlegend: index === 0,
          line: { color: colorOf(entry.set.color), ...LINES[curve.name] },
          opacity: OPACITY[curve.name] ?? 1,
          yaxis: harmonic && secondAxis ? 'y2' : 'y',
          hovertemplate: '%{y:.2f} dB<extra>%{fullData.name}</extra>',
        });
      });
    }

    // The unzoomed ranges. With two axes, 0 dB is lined up on both, and the amplitude axis
    // starts from +/-5 dB, as in the image, unless a response goes outside that or crosstalk is drawn.
    const xs = traces.flatMap((trace) => [trace.x[0], trace.x[trace.x.length - 1]]);
    const full = {
      x: xs.length ? [Math.log10(Math.min(...xs)), Math.log10(Math.max(...xs))] : [Math.log10(20), Math.log10(20000)],
      y: extent(traces) ?? [-5, 5],
      y2: null,
    };
    if (secondAxis) {
      const distortion = extent(traces.filter((trace) => trace.yaxis === 'y2'));
      let main = extent(traces.filter((trace) => trace.yaxis === 'y'));
      const within = main[0] >= -5 && main[1] <= 5;
      if (within && !kinds.includes('crosstalk')) main = [-5, 5];
      [full.y, full.y2] = alignedAtZero(main, distortion);
    }
    unzoomed.current = full;
    // The distortion axis appearing while the amplitude axis is zoomed: its range is worked out
    // once, to keep 0 dB lined up, and then held like the rest of the zoom.
    if (full.y2 && zoom.current.y && !zoom.current.y2) {
      zoom.current = { ...zoom.current, y2: rangesToDraw(full, zoom.current).y2 };
    }
    // Copies, because Plotly writes the new range into the very array it was given when the
    // user zooms. Handing it the unzoomed arrays themselves let a zoom overwrite them, and a
    // reset then had only the zoomed values to go back to.
    const ranges = rangesToDraw(full, zoom.current);
    const drawn = { x: [...ranges.x], y: [...ranges.y], y2: ranges.y2 ? [...ranges.y2] : null };

    const grid = 'rgba(255,255,255,0.10)';
    const line = 'rgba(255,255,255,0.25)';
    const axis = { gridcolor: grid, linecolor: line, zeroline: true, zerolinecolor: line, showline: true };
    const inRange = xs.length > 0 && normalize >= Math.min(...xs) && normalize <= Math.max(...xs);

    const layout = {
      paper_bgcolor: theme.palette.background.paper,
      plot_bgcolor: '#1a1a1a',
      font: { color: theme.palette.text.secondary, size: 12 },
      margin: { t: 16, r: secondAxis ? 64 : 24, b: 96, l: 64 },
      height: height.current,
      showlegend: true,
      legend: { orientation: 'h', x: 0, xanchor: 'left', y: -0.16, yanchor: 'top', bgcolor: 'rgba(0,0,0,0)' },
      hovermode: 'x unified',
      hoverlabel: { bgcolor: '#121212', font: { color: '#e0e0e0' } },
      xaxis: {
        ...axis, type: 'log', title: { text: 'Frequency (Hz)' }, tickvals: TICKS, ticktext: TICK_TEXT, zeroline: false,
        range: drawn.x, autorange: false,
      },
      yaxis: {
        ...axis, title: { text: anyResponse || !anyHarmonic ? 'Amplitude (dB)' : 'Distortion (dB)' },
        range: drawn.y, autorange: false,
      },
      ...(secondAxis ? {
        yaxis2: {
          ...axis, title: { text: 'Distortion (dB)' }, overlaying: 'y', side: 'right', showgrid: false, zeroline: false,
          range: drawn.y2, autorange: false,
        },
      } : {}),
      // The normalize marker: an "x" at 0 dB when every curve is set to the same point, otherwise a line.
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

    Plotly.react(div, traces, layout, {
      responsive: true,
      displaylogo: false,
      // Double-click is handled below, so it goes back to the unzoomed ranges worked out here.
      doubleClick: false,
      modeBarButtonsToRemove: ['lasso2d', 'select2d', 'toImage', 'autoScale2d', 'resetScale2d'],
      modeBarButtonsToAdd: [{ name: 'Reset zoom', title: 'Reset zoom', icon: Plotly.Icons.home, click: resetZoom }],
    }).then(() => {
      if (listening.current) return;
      listening.current = true;
      // After every draw, a resize included: the legend may have gained or lost rows.
      div.on('plotly_afterplot', fitHeight);
      fitHeight();
      // The user moved a range: box zoom, pan, an axis drag, or the plot's zoom buttons.
      div.on('plotly_relayout', (changes) => {
        if (moving.current || !changes) return;
        const keys = Object.keys(changes);
        if (keys.some((key) => key.endsWith('.autorange'))) { resetZoom(); return; }
        const showing = div._fullLayout;
        const next = { ...zoom.current };
        if (keys.some((key) => key.startsWith('xaxis.range'))) next.x = showing.xaxis.range.slice();
        if (keys.some((key) => key.startsWith('yaxis.range'))) next.y = showing.yaxis.range.slice();
        if (keys.some((key) => key.startsWith('yaxis2.range')) && showing.yaxis2) next.y2 = showing.yaxis2.range.slice();
        zoom.current = next;
      });
      div.on('plotly_doubleclick', resetZoom);
    });

    if (zoomRef) {
      zoomRef.current = () => {
        const held = zoom.current;
        const ranges = rangesToDraw(unzoomed.current, held);
        const region = { y: ranges.y };
        if (ranges.y2) region.y2 = ranges.y2;
        if (held.x) region.x = held.x.map((value) => 10 ** value);
        return region;
      };
    }
    return undefined;
  }, [shown, normalize, normalizeMode, theme, zoomRef, resetZoom, fitHeight]);

  // The plot is laid out while its tab may be hidden; fit it when the tab is shown.
  useEffect(() => {
    if (active && divRef.current) Plotly.Plots.resize(divRef.current);
  }, [active]);

  useEffect(() => () => { if (divRef.current) Plotly.purge(divRef.current); }, []);

  // The height is set here once; after that fitHeight keeps it, so it is not a prop React resets.
  return <div ref={divRef} style={{ width: '100%', height: HEIGHT }} />;
}
