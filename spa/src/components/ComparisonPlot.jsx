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

/**
 * Where a curve has no measured points (its gaps, as the engine lists them): a band behind the
 * plot, and the line across the gap drawn weaker, in the curve's own color.
 */
const GAP_BAND = '#252525';      // a little lighter than the plot's background, fainter than its grid lines
const GAP_BAND_MIN_PX = 3;       // a band is never narrower than this, so it shows at any zoom
const GAP_LINE_STRENGTH = 0.5;   // the line across a gap keeps this much of its brightness

/** A color at GAP_LINE_STRENGTH of its brightness: "#ff7f0e" -> "#804007". */
const weaker = (hex) => `#${[1, 3, 5].map((at) => Math.round(parseInt(hex.slice(at, at + 2), 16) * GAP_LINE_STRENGTH).toString(16).padStart(2, '0')).join('')}`;

/**
 * One curve's points, split at its gaps.
 * @param {{ f: number[], db: number[], gaps?: number[][] }} data gaps: [the last frequency measured
 *        before a gap, the first one measured after it], as the engine gives them.
 * @returns {{ measured, across, alone, spans }} the first three each { x, y }:
 *   measured: the curve, with a break at every gap;
 *   across:   the straight line over each gap, from the point before it to the point after;
 *   alone:    the measured points that have a gap on each side, which no line reaches;
 *   spans:    where each of those straight lines is: { before, after } in Hz and { low, high } in dB.
 */
function splitAtGaps(data) {
  const gaps = data.gaps ?? [];
  if (!gaps.length) return { measured: { x: data.f, y: data.db }, across: null, alone: null, spans: [] };
  const after = new Set(gaps.map((gap) => gap[1]));
  const before = new Set(gaps.map((gap) => gap[0]));
  const measured = { x: [], y: [] };
  const across = { x: [], y: [] };
  const alone = { x: [], y: [] };
  const spans = [];
  data.f.forEach((f, i) => {
    if (i > 0 && after.has(f) && before.has(data.f[i - 1])) {
      // A point with no level breaks the line.
      measured.x.push(Math.sqrt(f * data.f[i - 1])); measured.y.push(null);
      across.x.push(data.f[i - 1], f, f); across.y.push(data.db[i - 1], data.db[i], null);
      spans.push({ before: data.f[i - 1], after: f, low: Math.min(data.db[i - 1], data.db[i]), high: Math.max(data.db[i - 1], data.db[i]) });
    }
    measured.x.push(f); measured.y.push(data.db[i]);
    if (after.has(f) && before.has(f)) { alone.x.push(f); alone.y.push(data.db[i]); }
  });
  return { measured, across, alone: alone.x.length ? alone : null, spans };
}

/** Whether the line across a gap reaches into a dB range: its band is shown only then. */
const reaches = (span, range) => span.high >= Math.min(...range) && span.low <= Math.max(...range);

/** Lowest and highest value across some traces, with a little room, or null if there are none. */
function extent(traces) {
  let low = Infinity;
  let high = -Infinity;
  for (const trace of traces) {
    for (const y of trace.y) {
      if (y === null) continue;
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
 * with the "Reset zoom" button on the plot, or when the last file is removed (anyFiles is
 * false): the next files start unzoomed.
 *
 * With nothing to draw the plot stays as it was, without its curves: the same size, axes and
 * ranges, and emptyNote in the middle.
 *
 * @param {{ shown: object[], anyFiles: boolean, emptyNote: string, normalize: number, normalizeMode: string, active: boolean,
 *           zoomRef: { current: (() => object|null)|null } }} props
 *        zoomRef.current is set to a function giving the region on screen, for the image download:
 *        { x: [low Hz, high Hz], y: [low dB, high dB], y2: [low dB, high dB] }. The dB ranges are
 *        always the ones on screen, zoomed or not (y2 only when there is a distortion axis).
 *        x is given only when the frequency range is zoomed; otherwise the image keeps its own
 *        margin either side of the curves. Null until a plot has been drawn.
 *        onZoom: called when the user has moved a range (false), or has reset a zoom (true).
 *        Plotly reports a move once, when it ends.
 */
export default function ComparisonPlot({ shown, anyFiles, emptyNote, normalize, normalizeMode, active, zoomRef, onZoom }) {
  const divRef = useRef(null);
  const onZoomRef = useRef(onZoom);
  onZoomRef.current = onZoom;
  const zoom = useRef({});          // the ranges the user has zoomed to; empty when not zoomed
  const unzoomed = useRef(null);    // the unzoomed ranges for what is drawn now
  const held = useRef(null);        // what an empty plot keeps from the last one with curves: { full, secondAxis, yTitle, margin }
  const empty = useRef(false);      // true while there is nothing to draw
  const moving = useRef(false);     // true while this code, not the user, is moving the ranges
  const listening = useRef(false);
  const height = useRef(HEIGHT);    // the whole plot's height now; more than HEIGHT when the legend runs to several rows
  const bands = useRef([]);         // one per gap drawn, in the order of their shapes: { low, high, axis, shown }
  const theme = useTheme();

  // The legend is under the plot and can run to many rows. Plotly makes room for it by squeezing
  // the plot. Instead the whole thing grows downward by what the legend needs, and the plot
  // area keeps the height it has with a one-row legend.
  const fitHeight = useCallback(() => {
    const div = divRef.current;
    const full = div?._fullLayout;
    // An empty plot has no legend. It keeps the height it had.
    if (!full?._size || empty.current) return;
    const needed = Math.max(HEIGHT, Math.round(full.height + PLOT_AREA_HEIGHT - full._size.h));
    if (Math.abs(needed - full.height) < 2) return;
    height.current = needed;
    div.style.height = `${needed}px`;
    Plotly.relayout(div, { height: needed });
  }, []);

  // A band runs the plot's full height, so it would stay when the dB range is moved away from
  // the line across its gap. It is shown only while that line is inside the dB range.
  const showBandsInView = useCallback(() => {
    const div = divRef.current;
    const showing = div?._fullLayout;
    if (!showing) return;
    const changes = {};
    bands.current.forEach((band, index) => {
      const range = (band.axis === 'y2' ? showing.yaxis2 : showing.yaxis)?.range;
      if (!range || reaches(band, range) === band.shown) return;
      band.shown = !band.shown;
      // Each band is two shapes: see the layout's shapes.
      changes[`shapes[${2 * index}].visible`] = band.shown;
      changes[`shapes[${2 * index + 1}].visible`] = band.shown;
    });
    if (Object.keys(changes).length) Plotly.relayout(div, changes);
  }, []);

  const resetZoom = useCallback(() => {
    const div = divRef.current;
    if (!div || !unzoomed.current) return;
    if (Object.keys(zoom.current).length) onZoomRef.current?.(true);
    zoom.current = {};
    const full = unzoomed.current;
    moving.current = true;
    Plotly.relayout(div, {
      'xaxis.range': full.x.slice(),
      'yaxis.range': full.y.slice(),
      ...(full.y2 ? { 'yaxis2.range': full.y2.slice() } : {}),
    }).finally(() => { moving.current = false; showBandsInView(); });
  }, [showBandsInView]);

  useEffect(() => {
    const div = divRef.current;
    if (!div) return undefined;
    if (!anyFiles) { zoom.current = {}; held.current = null; }

    const kinds = shown.flatMap((entry) => shownCurves(entry).map((curve) => curve.name));
    const anyResponse = kinds.includes('response');
    const anyHarmonic = kinds.includes('h2') || kinds.includes('h3');
    // Going from curves to none: the empty plot takes the room the curves' legend had, so nothing moves.
    const nothing = kinds.length === 0;
    if (nothing && !empty.current && held.current && div._fullLayout?._size) {
      const { t, r, b, l } = div._fullLayout._size;
      held.current.margin = { t, r, b, l };
    }
    empty.current = nothing;
    const kept = nothing ? held.current : null;
    const secondAxis = kept ? kept.secondAxis : anyResponse && anyHarmonic;
    const yTitle = kept ? kept.yTitle : (anyResponse || !anyHarmonic ? 'Amplitude (dB)' : 'Distortion (dB)');

    // traces: the curves themselves. underneath: the lines across their gaps, drawn first so
    // they lie under every curve. bands: one for each gap.
    const traces = [];
    const underneath = [];
    const gapSpans = [];
    for (const entry of shown) {
      shownCurves(entry).forEach((curve, index) => {
        const data = entry.curves[curve.name];
        const harmonic = curve.name === 'h2' || curve.name === 'h3';
        const { measured, across, alone, spans } = splitAtGaps(data);
        const color = colorOf(entry.set.color);
        const kind = {
          type: 'scatter',
          legendgroup: entry.key,
          opacity: OPACITY[curve.name] ?? 1,
          yaxis: harmonic && secondAxis ? 'y2' : 'y',
        };
        traces.push({
          ...kind,
          mode: 'lines',
          x: measured.x,
          y: measured.y,
          name: entry.label + curve.short,
          showlegend: index === 0,
          line: { color, ...LINES[curve.name] },
          hovertemplate: '%{y:.2f} dB<extra>%{fullData.name}</extra>',
        });
        if (across) {
          underneath.push({
            ...kind, mode: 'lines', x: across.x, y: across.y, showlegend: false, hoverinfo: 'skip',
            line: { color: weaker(color), ...LINES[curve.name] },
          });
          gapSpans.push(...spans.map((span) => ({ ...span, axis: kind.yaxis })));
        }
        if (alone) {
          // As thick as the line, so it reads as a piece of the curve and not as a mark on it.
          underneath.push({
            ...kind, mode: 'markers', x: alone.x, y: alone.y, showlegend: false, hoverinfo: 'skip',
            marker: { color, size: LINES[curve.name].width },
          });
        }
      });
    }

    // The unzoomed ranges. With two axes, 0 dB is lined up on both, and the amplitude axis
    // starts from +/-5 dB, as in the image, unless a response goes outside that or crosstalk is drawn.
    const xs = traces.flatMap((trace) => [trace.x[0], trace.x[trace.x.length - 1]]);
    const full = kept?.full ?? {
      x: xs.length ? [Math.log10(Math.min(...xs)), Math.log10(Math.max(...xs))] : [Math.log10(20), Math.log10(20000)],
      y: extent(traces) ?? [-5, 5],
      y2: null,
    };
    if (secondAxis && !kept) {
      const distortion = extent(traces.filter((trace) => trace.yaxis === 'y2'));
      let main = extent(traces.filter((trace) => trace.yaxis === 'y'));
      const within = main[0] >= -5 && main[1] <= 5;
      if (within && !kinds.includes('crosstalk')) main = [-5, 5];
      [full.y, full.y2] = alignedAtZero(main, distortion);
    }
    unzoomed.current = full;
    if (!nothing) held.current = { full, secondAxis, yTitle };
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

    bands.current = gapSpans.map((span) => ({ ...span, shown: reaches(span, span.axis === 'y2' ? drawn.y2 : drawn.y) }));

    const grid = 'rgba(255,255,255,0.10)';
    const line = 'rgba(255,255,255,0.25)';
    const axis = { gridcolor: grid, linecolor: line, zeroline: true, zerolinecolor: line, showline: true };
    const inRange = xs.length > 0 && normalize >= Math.min(...xs) && normalize <= Math.max(...xs);

    const layout = {
      paper_bgcolor: theme.palette.background.paper,
      plot_bgcolor: '#1a1a1a',
      font: { color: theme.palette.text.secondary, size: 12 },
      margin: kept?.margin ?? { t: 16, r: secondAxis ? 64 : 24, b: 96, l: 64 },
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
        ...axis, title: { text: yTitle },
        range: drawn.y, autorange: false,
      },
      ...(secondAxis ? {
        yaxis2: {
          ...axis, title: { text: 'Distortion (dB)' }, overlaying: 'y', side: 'right', showgrid: false, zeroline: false,
          range: drawn.y2, autorange: false,
        },
      } : {}),
      annotations: nothing && emptyNote ? [{
        text: emptyNote, showarrow: false, xref: 'paper', yref: 'paper', x: 0.5, y: 0.5, font: { size: 16 },
      }] : [],
      shapes: [
        // A band over each gap, under the grid: the gap's own width, and a line down its middle
        // that keeps it GAP_BAND_MIN_PX wide however far out the plot is zoomed.
        ...bands.current.flatMap(({ before, after, shown }) => {
          const band = { xref: 'x', yref: 'paper', y0: 0, y1: 1, layer: 'below', visible: shown };
          const middle = Math.sqrt(before * after);
          return [
            { ...band, type: 'rect', x0: before, x1: after, fillcolor: GAP_BAND, line: { width: 0 } },
            { ...band, type: 'line', x0: middle, x1: middle, line: { color: GAP_BAND, width: GAP_BAND_MIN_PX } },
          ];
        }),
        // The normalize marker: an "x" at 0 dB when every curve is set to the same point, otherwise a line.
        ...(inRange && normalizeMode !== 'same_point' ? [{
          type: 'line', xref: 'x', yref: 'paper', x0: normalize, x1: normalize, y0: 0, y1: 1, line: { color: MARKER, width: 1 },
        }] : []),
      ],
    };
    if (inRange && normalizeMode === 'same_point') {
      traces.push({
        type: 'scatter', mode: 'markers', x: [normalize], y: [0], showlegend: false, hoverinfo: 'skip',
        marker: { symbol: 'x-thin', size: 9, line: { color: MARKER, width: 1.5 } },
      });
    }

    // Plotly draws an axis only when some trace uses it.
    if (nothing) {
      for (const yaxis of secondAxis ? ['y', 'y2'] : ['y']) {
        traces.push({ type: 'scatter', x: [null], y: [null], yaxis, showlegend: false, hoverinfo: 'skip' });
      }
    }

    Plotly.react(div, [...underneath, ...traces], layout, {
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
        if (keys.some((key) => key.includes('axis') && key.includes('.range'))) {
          showBandsInView();
          onZoomRef.current?.(false);
        }
      });
      div.on('plotly_doubleclick', resetZoom);
    });

    if (zoomRef) {
      zoomRef.current = () => {
        if (!unzoomed.current) return null;
        const zoomed = zoom.current;
        const ranges = rangesToDraw(unzoomed.current, zoomed);
        const region = { y: ranges.y };
        if (ranges.y2) region.y2 = ranges.y2;
        if (zoomed.x) region.x = zoomed.x.map((value) => 10 ** value);
        return region;
      };
    }
    return undefined;
  }, [shown, anyFiles, emptyNote, normalize, normalizeMode, theme, zoomRef, resetZoom, fitHeight, showBandsInView]);

  // The plot is laid out while its tab may be hidden; fit it when the tab is shown.
  useEffect(() => {
    if (active && divRef.current) Plotly.Plots.resize(divRef.current);
  }, [active]);

  useEffect(() => () => { if (divRef.current) Plotly.purge(divRef.current); }, []);

  // The height is set here once; after that fitHeight keeps it, so it is not a prop React resets.
  return <div ref={divRef} style={{ width: '100%', height: HEIGHT }} />;
}
