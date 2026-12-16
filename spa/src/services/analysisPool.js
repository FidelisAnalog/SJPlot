/**
 * The Explorer's analysis pool: files are analyzed side by side, each on a worker with a Python
 * of its own (analysisWorker.js), so the page stays free while they run.
 *
 * Only analyzing a file goes through the pool. Finishing curves and drawing stay on the page's
 * own Python (pyBridge.js), and so do Standard and Advanced.
 *
 * If workers cannot be used (the browser has none, they fail to start, or one stops), the files
 * they would have done are analyzed on the page's own Python, one after another, as before.
 */
import AnalysisWorker from './analysisWorker.js?worker&inline';
import { PythonError, engineUrl, timedAnalysis } from './pyBridge.js';

/** How many files are analyzed at once. */
const POOL_SIZE = 2;

let started = false;
let members = [];   // { worker, ready, job }: job is the one it is working on, or null
let waiting = [];   // jobs no worker has taken yet, in the order they were asked for
let nextJob = 1;
let onPage = Promise.resolve(); // the page's own Python does one file at a time

/** Hand waiting jobs to workers that are ready and free. With no worker left, the page does them. */
function assign() {
  if (!members.length) {
    waiting.splice(0).forEach(analyzeOnPage);
    return;
  }
  for (const member of members) {
    if (!waiting.length) return;
    if (member.ready && !member.job) {
      member.job = waiting.shift();
      member.job.onStage('reading');
      member.worker.postMessage({ job: member.job.id, file: member.job.file, settings: member.job.settings });
    }
  }
}

/** The error for a file the browser could not read. */
const unreadable = (message) => Object.assign(new Error(message), { kind: 'unreadable' });

/** Analyze a job's file on the page's own Python, after any the page is already doing. */
function analyzeOnPage(job) {
  const run = async () => {
    job.onStage('reading');
    const bytes = new Uint8Array(await job.file.arrayBuffer().catch((error) => { throw unreadable(error.message); }));
    job.onStage('analyzing');
    return timedAnalysis(bytes, job.settings);
  };
  const result = onPage.then(run);
  onPage = result.catch(() => {});
  result.then(job.resolve, job.reject);
}

/** A worker that cannot be used is let go. The file it had, if any, is done on the page. */
function drop(member, reason) {
  if (!members.includes(member)) return;
  console.warn(`[sjplot] an analysis worker stopped: ${reason}`);
  members = members.filter((other) => other !== member);
  member.worker.terminate();
  if (member.job) analyzeOnPage(member.job);
  assign();
}

function addWorker() {
  let worker;
  try {
    worker = new AnalysisWorker();
  } catch (error) {
    console.warn(`[sjplot] an analysis worker could not be made: ${error}`);
    return;
  }
  const member = { worker, ready: false, job: null };
  members.push(member);
  worker.onmessage = ({ data }) => {
    if (data.lost) { drop(member, data.lost); return; }
    if (data.ready) { member.ready = true; assign(); return; }
    const job = member.job;
    if (!job || data.job !== job.id) return;
    if (data.stage) { job.onStage(data.stage); return; }
    member.job = null;
    const answer = data.failed ? null : JSON.parse(data.json);
    if (!answer) job.reject(unreadable(data.failed));
    else if (answer.error) job.reject(Object.assign(new PythonError(answer.error.message, answer.error.traceback), { ms: data.ms }));
    else job.resolve({ results: answer.ok, ms: data.ms });
    assign();
  };
  worker.onerror = (event) => drop(member, event.message || 'error');
  worker.onmessageerror = () => drop(member, 'a message could not be read');
  worker.postMessage({ start: engineUrl() });
}

/**
 * Start the workers. Safe to call again: only the first call does anything. The Explorer calls
 * it when it is first shown, so the workers are loading before the first files are dropped.
 */
export function startAnalysisPool() {
  if (started) return;
  started = true;
  if (typeof Worker === 'undefined') return;
  for (let n = 0; n < POOL_SIZE; n += 1) addWorker();
}

/** How many workers the pool has: 0 when files are being analyzed on the page's own Python. */
export function workersInUse() {
  return members.length;
}

/**
 * Analyze one file, on a worker if there is one. Files are taken in the order they are asked for.
 * @param {File} file The WAV file.
 * @param {object} fileSettings That file's settings (see FILE_DEFAULTS in SJPlot.py).
 * @param {(stage: 'reading' | 'analyzing') => void} [onStage] Called as the file's work moves on.
 *        If its worker stops, the file is started again on the page, and this is called again.
 * @returns {Promise<{results: object[], ms: number}>} One or two measurements, and how long the engine's work
 *        took. Rejects with a PythonError if the engine refuses the file; that has ms on it too.
 */
export function analyzeInPool(file, fileSettings, onStage = () => {}) {
  startAnalysisPool();
  return new Promise((resolve, reject) => {
    waiting.push({ id: nextJob++, file, settings: fileSettings, onStage, resolve, reject });
    assign();
  });
}
