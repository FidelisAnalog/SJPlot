/**
 * One of the Explorer's analysis workers: a Python of its own, off the page's thread, with numpy,
 * scipy and the engine. It analyzes the files it is sent, one at a time. It never draws, so it
 * has no matplotlib. analysisPool.js starts it and talks to it.
 *
 * To the worker:   { start: engineUrl }            once, first
 *                  { job, file, settings }         a file to analyze
 * From the worker: { ready: true }                 Python and the engine are loaded
 *                  { lost: message }               this worker cannot be used (any more)
 *                  { job, stage: 'analyzing' }     the file is read, the engine has it
 *                  { job, json, ms }               the engine's answer, as the page's own Python gives it,
 *                                                  and how long its work on the file took
 *                  { job, failed: message }        the file could not be read
 */
import { ENGINE_GLUE, ENGINE_PATH, PYODIDE_BASE } from './engineGlue.js';

const GLUE = `${ENGINE_GLUE}

def _sj_analyze_file(js_bytes, settings_json):
    try:
        return _json.dumps({"ok": _sj.analyze_file(js_bytes.to_bytes(), _json.loads(settings_json))})
    except Exception as error:
        return _sj_fail(error)
    finally:
        _gc.collect()
`;

let pyodide = null;

async function start(engineUrl) {
  self.importScripts(`${PYODIDE_BASE}pyodide.js`);
  pyodide = await self.loadPyodide({ indexURL: PYODIDE_BASE });
  await pyodide.loadPackage(['numpy', 'scipy']);
  const response = await fetch(engineUrl);
  if (!response.ok) throw new Error(`Could not load SJPlot.py: ${response.status} ${response.statusText}`);
  pyodide.FS.writeFile(ENGINE_PATH, await response.text());
  pyodide.runPython(GLUE);
}

async function analyze({ job, file, settings }) {
  let bytes;
  try {
    bytes = new Uint8Array(await file.arrayBuffer());
  } catch (error) {
    self.postMessage({ job, failed: String(error?.message || error) });
    return;
  }
  self.postMessage({ job, stage: 'analyzing' });
  const fn = pyodide.globals.get('_sj_analyze_file');
  try {
    const started = performance.now();
    const json = fn(bytes, JSON.stringify(settings));
    self.postMessage({ job, json, ms: Math.round(performance.now() - started) });
  } finally {
    fn.destroy();
  }
}

// Anything else that goes wrong outside the engine (Python did not load, or stopped) ends this
// worker: the pool then does that file another way.
self.onmessage = (event) => {
  const work = event.data.start ? start(event.data.start).then(() => self.postMessage({ ready: true })) : analyze(event.data);
  work.catch((error) => self.postMessage({ lost: String(error?.message || error) }));
};
