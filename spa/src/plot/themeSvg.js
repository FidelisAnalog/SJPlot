/**
 * Makes matplotlib's vector drawing of the plot recolorable by the page.
 *
 * Each color matplotlib wrote becomes a named role that keeps the original color as its
 * fallback: "stroke: #0000ff" becomes "stroke: var(--plot-left, #0000ff)". The page's styles give
 * each role a dark value (see PlotView.jsx). A role with no value shows matplotlib's own color.
 */

/** Color as matplotlib writes it -> the role it plays. */
export const ROLES = {
  '#ffffff': '--plot-bg',
  '#000000': '--plot-ink',
  '#dcdcdc': '--plot-grid-minor',
  '#0000ff': '--plot-left',
  '#ff0000': '--plot-right',
  '#0080ff': '--plot-left-h2',
  '#00dfff': '--plot-left-h3',
  '#ff8000': '--plot-right-h2',
  '#ffdf00': '--plot-right-h3',
  '#cccccc': '--plot-legend-edge',
  // Where a curve has no measured points: the band behind the plot, and each line's lighter
  // color across the gap (the engine's gap_line_color of the six line colors above).
  '#e2e2e2': '--plot-gap-band',
  '#8080ff': '--plot-left-gap',
  '#ff8080': '--plot-right-gap',
  '#80c0ff': '--plot-left-h2-gap',
  '#80efff': '--plot-left-h3-gap',
  '#ffc080': '--plot-right-h2-gap',
  '#ffef80': '--plot-right-h3-gap',
  // The normalize marker and the "SJ" watermark.
  '#bf00bf': '--plot-marker',
};

const GRID_MAJOR = 'var(--plot-grid-major, #000000)';

/**
 * @param {string} svg The SVG text as matplotlib saved it.
 * @returns {string} The <svg> element's markup, ready to put in the page.
 *
 * Two things need more than a color-for-role swap:
 *  - Black lettering: matplotlib writes no color at all for black text, so there is nothing to
 *    rename. The page colors it through the text groups (g[id^="text_"]).
 *  - Major grid lines: black, like the axes and tick marks. They are the black strokes that are
 *    clipped to the plot area, so they get their own role.
 */
export function themableSvg(svg) {
  let out = svg.slice(svg.indexOf('<svg'));

  // matplotlib's own style rule, "*{stroke-linejoin: round; stroke-linecap: butt}", would apply to
  // every element of the host page. It is removed here and applied to the plot only (PlotView.jsx).
  out = out.replace(/<style[^>]*>[\s\S]*?<\/style>/g, '');

  // Let the page size it: drop the fixed size in points, keep the viewBox.
  out = out.replace(/(<svg\b[^>]*?)\swidth="[^"]+"\s+height="[^"]+"/, '$1');

  out = out.replace(/<path\b[^>]*>/g, (tag) => (
    tag.includes('clip-path') && tag.includes('stroke: #000000')
      ? tag.replace('stroke: #000000', `stroke: ${GRID_MAJOR}`)
      : tag
  ));

  out = out.replace(/#[0-9a-fA-F]{6}\b/g, (color, offset, whole) => {
    const lower = color.toLowerCase();
    if (whole.slice(Math.max(0, offset - 24), offset).endsWith('var(--plot-grid-major, ')) return lower;
    const role = ROLES[lower];
    return role ? `var(${role}, ${lower})` : lower;
  });

  return out;
}
