/**
 * Usage tracking: SJPlot's own events, sent to Google Analytics.
 *
 * This file loads nothing. The site puts Google's tag on every page, and that tag's snippet
 * defines gtag(); events are handed to it. Where there is no tag (a local copy, another site),
 * nothing is sent.
 *
 * One event carries everything about a run, so a report shows one row per run, and every event
 * carries the fields it will be broken down by. The events:
 *
 *   analysis_start     Standard or Advanced: Analyze pressed
 *   analysis_finish    that run ended: the same fields, plus outcome, error_kind, duration_ms, sample_rate
 *   plot_download, plot_copy, csv_download
 *                      Standard or Advanced: the plot or its CSV was taken
 *   explorer_send      Standard or Advanced: the plot was sent to the Explorer
 *   explorer_run       Explorer: the files added together have all finished
 *   explorer_download  Explorer: the image or the CSV was downloaded
 *   python_load_error  Python did not load
 *
 * Google's limits: 25 fields an event; names of 40 characters; values of 100. An error is sent
 * as a short kind, never as its message.
 */

/** A new ID for a run: one press of Analyze, or one batch of files in the Explorer. */
export function newRunId() {
  if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID();
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
}

/** Fields as Google takes them: nothing empty, no text over 100 characters. */
function tidy(fields) {
  const out = {};
  for (const [name, value] of Object.entries(fields)) {
    if (value === null || value === undefined || value === '') continue;
    out[name] = typeof value === 'string' ? value.slice(0, 100) : value;
  }
  return out;
}

/**
 * Send one event. Never throws, and does nothing when the page has no Google tag.
 * @param {string} name Letters, digits and underscores, starting with a letter.
 * @param {object} [fields] Empty ones are left out.
 */
export function track(name, fields = {}) {
  try {
    if (typeof window.gtag === 'function') window.gtag('event', name, tidy(fields));
  } catch {
    // Tracking never gets in the way of the tool.
  }
}

/** The page's own names for the engine's normalizing modes. */
export const NORM_MODE_NAMES = { balance: 'relative', same_point: 'absolute', reference: 'reference' };

/**
 * A short kind for an error from a run. The engine's own refusals are told apart by their
 * wording; one that is reworded falls back to engine_error.
 */
export function errorKind(error) {
  const message = String(error?.message || error);
  if (/No sweep was found/.test(message)) return 'no_sweep';
  if (/96 kHz or below/.test(message)) return 'rate_too_high';
  if (/^Unknown /.test(message)) return 'bad_setting';
  if (/Only WAV files/.test(message)) return 'not_wav';
  return error?.name === 'PythonError' ? 'engine_error' : 'page_error';
}

/** A short kind for a failure to load Python. */
export function loadErrorKind(error) {
  const message = String(error?.message || error);
  if (/Python runtime/.test(message)) return 'runtime_load';
  if (/SJPlot\.py/.test(message)) return 'engine_load';
  return 'python_start';
}
