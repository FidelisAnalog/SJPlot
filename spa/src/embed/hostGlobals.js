/**
 * Keeps the host page's own globals as they were.
 *
 * Plotly's build exports itself and also sets window.Plotly. The app only uses the export, so the
 * global is put back to whatever the page had (its own copy of Plotly, or nothing).
 *
 * embed.jsx imports this file before anything else, so the value is read before Plotly runs.
 */
const had = Object.prototype.hasOwnProperty.call(window, 'Plotly');
const before = window.Plotly;

export function restoreHostGlobals() {
  if (had) {
    window.Plotly = before;
  } else {
    try { delete window.Plotly; } catch { window.Plotly = undefined; }
  }
}
