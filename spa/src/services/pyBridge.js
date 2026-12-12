/**
 * JS <-> Python bridge. Runs Pyodide on the main thread, as Wow & Flutter does: a worker stalled
 * Safari. The page does not respond while Python runs; the status callback gives the browser a
 * moment to repaint between stages.
 *
 * Python keeps nothing between calls. The page holds every Result and passes it back in.
 */
import { assetUrl } from '../config/runtime.js';

// The version today's sjplot.com/online runs (through PyScript 2025.8.1), with the same numpy,
// scipy and matplotlib, so the two pages can be compared like for like.
const PYODIDE_VERSION = '0.28.1';
const ENGINE_PATH = '/home/pyodide/SJPlot.py';

let pyodide = null;
let ready = false;
let initPromise = null;
let statusListener = null;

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
function status(message) {
  const now = performance.now();
  const text = String(message);
  console.log(`[sjplot] ${text} (+${(now - lastWall).toFixed(0)} ms)`);
  lastWall = now;
  statusListener?.(text);
  return new Promise((resolve) => requestAnimationFrame(() => setTimeout(resolve, 0)));
}

// A few lines of Python that call the engine's steps in turn and wait on the status function
// between them. The engine's own functions stay ordinary.
const GLUE = `
import sys as _sys, json as _json, traceback as _tb, gc as _gc, base64 as _b64, importlib as _il
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot
if "/home/pyodide" not in _sys.path:
    _sys.path.insert(0, "/home/pyodide")
_il.invalidate_caches()
import SJPlot as _sj


def _sj_fail(error):
    return _json.dumps({"error": {"message": str(error) or "An unknown error occurred",
                                  "traceback": _tb.format_exc()}})


async def _sj_analyse_file(js_bytes, settings_json):
    try:
        settings = {**_sj.FILE_DEFAULTS, **_json.loads(settings_json)}
        await _sj_status("Reading file")
        data = js_bytes.to_bytes()
        audio, rate = _sj.read_wav(data)
        del data
        if rate < 96000:
            await _sj_status("Resampling to 96 kHz")
        audio, working_rate = _sj.correct_audio(audio, rate, settings)
        if settings["kind"] == "recording":
            await _sj_status("Finding sweeps")
        pieces = _sj.cut_pieces(audio, working_rate, settings)
        del audio
        results = []
        for channel, piece in pieces:
            await _sj_status({"L": "Analysing left", "R": "Analysing right"}.get(channel, "Analysing"))
            results.append(_sj.analyse_piece(piece, working_rate, settings, channel, rate))
        return _json.dumps({"ok": results})
    except Exception as error:
        return _sj_fail(error)
    finally:
        _gc.collect()


def _sj_finish(results_json, settings_json):
    try:
        finished = _sj.finish_all(_json.loads(results_json), _json.loads(settings_json))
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
    await loadScript(`https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/pyodide.js`);
  }
  pyodide = await globalThis.loadPyodide();

  await status('Loading numpy...');
  await pyodide.loadPackage(['numpy']);
  await status('Loading scipy...');
  await pyodide.loadPackage(['scipy']);
  await status('Loading matplotlib...');
  await pyodide.loadPackage(['matplotlib']);

  await status('Loading SJPlot...');
  // The tag changes whenever the engine does, so a new page never runs an old cached copy.
  const response = await fetch(`${assetUrl('python/SJPlot.py')}?v=${__ENGINE_TAG__}`);
  if (!response.ok) {
    throw new Error(`Could not load SJPlot.py: ${response.status} ${response.statusText}`);
  }
  // Written as a file and imported, not run as text.
  pyodide.FS.writeFile(ENGINE_PATH, await response.text());
  pyodide.globals.set('_sj_status', status);
  pyodide.runPython(GLUE);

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
 * Analyse one file.
 * @param {Uint8Array} bytes The WAV file's bytes.
 * @param {object} fileSettings That file's settings (see FILE_DEFAULTS in SJPlot.py).
 * @returns {Promise<object[]>} One or two Results.
 */
export function analyseFile(bytes, fileSettings) {
  return call('_sj_analyse_file', bytes, JSON.stringify(fileSettings));
}

/**
 * Draw a standard plot.
 * @param {object[]} results One or two Results.
 * @param {object} settings See SETTINGS_DEFAULTS in SJPlot.py.
 * @returns {Promise<{png: string, svg: string, csv: string[], plus_minus: number[][]}>} png is base64.
 */
export function drawStandardPlot(results, settings) {
  return call('_sj_standard_plot', JSON.stringify(results), JSON.stringify(settings));
}

/**
 * Finish curves: smooth, normalise and cut them to the range.
 * @param {object[]} results Results, all of them, shown or not.
 * @param {object} settings Smoothing and normalising settings (see SETTINGS_DEFAULTS in SJPlot.py).
 * @returns {Promise<object[]>} Finished results, in the same order.
 */
export function finishCurves(results, settings) {
  return call('_sj_finish', JSON.stringify(results), JSON.stringify(settings));
}

/**
 * Draw a comparison image.
 * @param {object[]} items Finished results, each with "colour" (a number) and "show" (curve names).
 * @param {object} settings
 * @returns {Promise<{png: string}>} png is base64.
 */
export function drawComparisonPlot(items, settings) {
  return call('_sj_comparison_plot', JSON.stringify(items), JSON.stringify(settings));
}
