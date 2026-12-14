/**
 * Entry point: the app as one script for a page on myhi.fi.
 *
 *   <div id="sjplot"></div>
 *   <script src="sjplot.js"></script>
 *   <script>SJPlot.mount(document.getElementById('sjplot'));</script>
 *
 * Everything the app creates (its markup, its <style> tags, its menus) goes inside the element given
 * to mount(). Nothing is set on the page's <html> or <body>. The app is dark only and renders no
 * h1-h6 tags: see theme/ThemeProvider.jsx.
 *
 * The script fetches the engine from python/SJPlot.py next to itself.
 */
import { restoreHostGlobals } from './embed/hostGlobals.js'; // must stay first
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { configureRuntime } from './config/runtime.js';
import { startAnalytics, track } from './services/analytics.js';
import ThemeProvider from './theme/ThemeProvider.jsx';
import App from './App.jsx';

// Only available while the script is first running, so it is read here and not inside mount().
const SCRIPT_URL = document.currentScript?.src || '';

restoreHostGlobals();

let active = null;

function freeId(base) {
  let id = base;
  for (let n = 2; document.getElementById(id); n += 1) id = `${base}-${n}`;
  return id;
}

/**
 * Build the app inside `element`.
 * @param {Element} element
 * @param {{ assetBase?: string }} [options] assetBase: folder the app's static files are served from,
 *        if they are not next to the script.
 * @returns {{ unmount: () => void }}
 */
export function mount(element, options = {}) {
  if (!(element instanceof Element)) throw new TypeError('SJPlot.mount needs an element to build in.');
  if (active) throw new Error('SJPlot is already mounted on this page. Call unmount() on it first.');

  const scope = document.createElement('div');
  scope.id = freeId('sjplot-embed');
  // Start from a clean slate: nothing inherited from the page (alignment, spacing, case, ...).
  scope.style.cssText = 'all: initial; display: block;';
  const styles = document.createElement('div');
  const app = document.createElement('div');
  const portals = document.createElement('div');
  scope.append(styles, app, portals);
  element.appendChild(scope);

  configureRuntime({
    assetBase: options.assetBase || (SCRIPT_URL ? new URL('.', SCRIPT_URL).href : './'),
    scopeSelector: `#${scope.id}`,
    styleContainer: styles,
    portalContainer: portals,
  });

  // Usage tracking, on myhi.fi only. For now a proof: the tag and one test event (see analytics.js).
  startAnalytics();
  track('tag_test', { tool: 'sjplot', engine_tag: __ENGINE_TAG__ });

  const root = createRoot(app);
  root.render(
    <StrictMode>
      <ThemeProvider>
        <App />
      </ThemeProvider>
    </StrictMode>,
  );

  active = {
    unmount() {
      root.unmount();
      scope.remove();
      active = null;
    },
  };
  return active;
}
