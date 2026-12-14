/**
 * What every Python that runs the engine starts from: the page's own (pyBridge.js) and each of
 * the Explorer's analysis workers (analysisWorker.js).
 */

// The version the old sjplot.com/online page ran (through PyScript 2025.8.1), with the same
// numpy, scipy and matplotlib, so that the two pages could be compared like for like.
export const PYODIDE_VERSION = '0.28.1';
export const PYODIDE_BASE = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;
/** Where the engine is written inside Python's own file system. It is a file that is imported, not text that is run. */
export const ENGINE_PATH = '/home/pyodide/SJPlot.py';

/** Imports the engine as _sj, and gives the way a failure is reported back to the page. */
export const ENGINE_GLUE = `
import sys as _sys, json as _json, traceback as _tb, gc as _gc, importlib as _il
if "/home/pyodide" not in _sys.path:
    _sys.path.insert(0, "/home/pyodide")
_il.invalidate_caches()
import SJPlot as _sj


def _sj_fail(error):
    return _json.dumps({"error": {"message": str(error) or "An unknown error occurred",
                                  "traceback": _tb.format_exc()}})
`;
