/**
 * JS <-> Python bridge. Runs Pyodide on the main thread, as Wow & Flutter does: a worker stalled
 * Safari. The page does not respond while Python runs; the status callback gives the browser a
 * moment to repaint between stages.
 *
 * The Explorer analyzes its files elsewhere, on workers with a Python each (analysisPool.js), and
 * comes back here for everything else, and for analyzing too if the workers cannot be used.
 *
 * Python keeps nothing between calls. The page holds every measurement and passes it back in.
 */
import { assetUrl } from '../config/runtime.js';
import { ENGINE_GLUE, ENGINE_PATH, PYODIDE_BASE } from './engineGlue.js';

let pyodide = null;
let ready = false;
let initPromise = null;
let statusListener = null;
let records = [];
let frequencies = [];

/** @param {(message: string) => void} listener Called with each status message. */
export function onStatus(listener) {
  statusListener = listener;
}

export function isReady() {
  return ready;
}

/** An error raised in Python, with its traceback. */
export class PythonError extends Error {
  constructor(message, traceback) {
    super(message);
    this.name = 'PythonError';
    this.traceback = traceback || '';
  }
}

/** Is Pyodide's memory still there? Mobile Safari can discard it while the page is in the background. */
function alive() {
  if (!pyodide) return false;
  try {
    pyodide.runPython('1');
    return true;
  } catch {
    return false;
  }
}

/** Tell the page, then let the browser repaint before Python carries on. */
let lastWall = 0;
let repainting = 0; // all the time spent letting the browser repaint, in ms: see timedAnalysis
function status(message) {
  const now = performance.now();
  const text = String(message);
  console.log(`[sjplot] ${text} (+${(now - lastWall).toFixed(0)} ms)`);
  lastWall = now;
  statusListener?.(text);
  return new Promise((resolve) => requestAnimationFrame(() => setTimeout(resolve, 0)))
    .then(() => { repainting += performance.now() - now; });
}

// A few lines of Python between the page and the engine. The order of the steps for a file is
// the engine's own (analysis_steps): this only shows each step's name as the engine gives it, and
// waits on the status function before letting it carry on.
const GLUE = `
import base64 as _b64
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot
${ENGINE_GLUE}

def _sj_records():
    return _json.dumps({"ok": _sj.record_names()})


def _sj_band_frequencies():
    return _json.dumps({"ok": _sj.band_frequencies()})


async def _sj_analyze_file(js_bytes, settings_json):
    try:
        steps = _sj.analysis_steps(js_bytes.to_bytes(), _json.loads(settings_json))
        while True:
            try:
                step = next(steps)
            except StopIteration as done:
                return _json.dumps({"ok": done.value})
            await _sj_status(step)
    except Exception as error:
        return _sj_fail(error)
    finally:
        _gc.collect()


def _sj_finish(results_json, settings_json):
    try:
        finished = _sj.trim_smooth_normalize(_json.loads(results_json), _json.loads(settings_json))
        return _json.dumps({"ok": finished}, default=float)
    except Exception as error:
        return _sj_fail(error)


async def _sj_comparison_plot(items_json, settings_json):
    try:
        await _sj_status("Drawing")
        out = _sj.comparison_plot(_json.loads(items_json), _json.loads(settings_json))
        return _json.dumps({"ok": {"png": _b64.b64encode(out["png"]).decode()}})
    except Exception as error:
        return _sj_fail(error)
    finally:
        _gc.collect()


async def _sj_standard_plot(results_json, settings_json):
    try:
        await _sj_status("Drawing")
        out = _sj.standard_plot(_json.loads(results_json), _json.loads(settings_json))
        out["png"] = _b64.b64encode(out["png"]).decode()
        return _json.dumps({"ok": out})
    except Exception as error:
        return _sj_fail(error)
    finally:
        _gc.collect()
`;

/**
 * The engine's full address. Its tag changes whenever the engine does, so a new page never runs
 * an old cached copy. Full, because an analysis worker has no page address to work one out from.
 */
export function engineUrl() {
  return new URL(`${assetUrl('python/SJPlot.py')}?v=${__ENGINE_TAG__}`, document.baseURI).href;
}

function loadScript(src) {
  return new Promise((resolve, reject) => {
    const script = document.createElement('script');
    script.src = src;
    script.onload = resolve;
    script.onerror = () => reject(new Error('Could not load the Python runtime. Check your connection and reload the page.'));
    document.head.appendChild(script);
  });
}

async function init() {
  lastWall = performance.now();
  await status('Loading Python runtime...');
  if (!globalThis.loadPyodide) {
    await loadScript(`${PYODIDE_BASE}pyodide.js`);
  }
  pyodide = await globalThis.loadPyodide();

  await status('Loading numpy...');
  await pyodide.loadPackage(['numpy']);
  await status('Loading scipy...');
  await pyodide.loadPackage(['scipy']);
  await status('Loading matplotlib...');
  await pyodide.loadPackage(['matplotlib']);

  await status('Loading SJPlot...');
  const response = await fetch(engineUrl());
  if (!response.ok) {
    throw new Error(`Could not load SJPlot.py: ${response.status} ${response.statusText}`);
  }
  // Written as a file and imported, not run as text.
  pyodide.FS.writeFile(ENGINE_PATH, await response.text());
  pyodide.globals.set('_sj_status', status);
  pyodide.runPython(GLUE);
  records = JSON.parse(pyodide.runPython('_sj_records()')).ok;
  frequencies = JSON.parse(pyodide.runPython('_sj_band_frequencies()')).ok;

  ready = true;
  await status('Ready');
}

/**
 * Load Python and the engine. Safe to call again: it does nothing while Python is alive, and
 * starts over if its memory was discarded.
 * @returns {Promise<void>} Rejects if Python could not be loaded.
 */
export function initPyBridge() {
  if (initPromise && (!ready || alive())) return initPromise;
  pyodide = null;
  ready = false;
  initPromise = init();
  // A failed load may be tried again.
  initPromise.catch(() => { initPromise = null; });
  return initPromise;
}

async function ensureReady() {
  if (ready && alive()) return;
  if (ready) await status('Reloading Python runtime...');
  await initPyBridge();
}

/**
 * The test records, from the engine's own table. Empty until Python is ready.
 * @returns {{value: string, label: string}[]} value is what a file's settings name the record by.
 */
export function recordNames() {
  return records;
}

/**
 * Every frequency a curve can have a point at, from the engine's own table. Empty until Python is ready.
 * @returns {number[]}
 */
export function bandFrequencies() {
  return frequencies;
}

/** Call one of the glue functions and unwrap its JSON answer. No second try on failure. */
async function call(name, ...args) {
  await ensureReady();
  const fn = pyodide.globals.get(name);
  let json;
  try {
    json = await fn(...args);
  } finally {
    fn.destroy();
  }
  const answer = JSON.parse(json);
  if (answer.error) throw new PythonError(answer.error.message, answer.error.traceback);
  return answer.ok;
}

/**
 * Analyze one file.
 * @param {Uint8Array} bytes The WAV file's bytes.
 * @param {object} fileSettings That file's settings (see FILE_DEFAULTS in SJPlot.py).
 * @returns {Promise<object[]>} One or two measurements.
 */
export function analyzeFile(bytes, fileSettings) {
  return call('_sj_analyze_file', bytes, JSON.stringify(fileSettings));
}

/**
 * Analyze one file, and time the engine's work on it: not the repainting between its steps, and
 * not Python's loading, should it have to be loaded again. So it compares with a time from one
 * of the Explorer's workers, which does neither.
 * @returns {Promise<{results: object[], ms: number}>} An error it rejects with has ms on it too.
 */
export async function timedAnalysis(bytes, fileSettings) {
  let started = performance.now() - repainting;
  const ms = () => Math.round(performance.now() - repainting - started);
  try {
    await ensureReady();
    started = performance.now() - repainting;
    const results = await analyzeFile(bytes, fileSettings);
    return { results, ms: ms() };
  } catch (error) {
    throw Object.assign(error, { ms: ms() });
  }
}

/**
 * Draw a standard plot.
 * @param {object[]} results One or two measurements.
 * @param {object} settings See SETTINGS_DEFAULTS in SJPlot.py.
 * @returns {Promise<{png: string, svg: string, csv: string[], plus_minus: number[][]}>} png is base64.
 */
export function drawStandardPlot(results, settings) {
  return call('_sj_standard_plot', JSON.stringify(results), JSON.stringify(settings));
}

/**
 * Finish curves: smooth, normalize and cut them to the range.
 * @param {object[]} results Measurements, all of them, shown or not.
 * @param {object} settings Smoothing and normalizing settings (see SETTINGS_DEFAULTS in SJPlot.py).
 * @returns {Promise<object[]>} Finished measurements, in the same order.
 */
export function finishCurves(results, settings) {
  return call('_sj_finish', JSON.stringify(results), JSON.stringify(settings));
}

/**
 * Draw a comparison image.
 * @param {object[]} items Finished measurements, each with "color" (a number) and "show" (curve names).
 * @param {object} settings
 * @returns {Promise<{png: string}>} png is base64.
 */
export function drawComparisonPlot(items, settings) {
  return call('_sj_comparison_plot', JSON.stringify(items), JSON.stringify(settings));
}
