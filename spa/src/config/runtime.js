/**
 * Values fixed for the life of a mount. embed.jsx calls configureRuntime() once, before the first render.
 */
const runtime = {
  /** Where the app's own static files are fetched from. Always ends with "/". */
  assetBase: './',
  /** Selector that every style rule is prefixed with. */
  scopeSelector: null,
  /** Element the generated <style> tags are put in. */
  styleContainer: null,
  /** Element that menus, tooltips and other pop-ups are rendered into. */
  portalContainer: null,
};

export function configureRuntime(values) {
  Object.assign(runtime, values);
  if (!runtime.assetBase.endsWith('/')) runtime.assetBase += '/';
}

/** URL of one of the app's own static files, e.g. assetUrl('python/SJPlot.py'). */
export function assetUrl(path) {
  return runtime.assetBase + path;
}

export default runtime;
