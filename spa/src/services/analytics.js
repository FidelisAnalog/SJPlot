/**
 * Usage tracking: SJPlot's own events, sent to Google Analytics.
 *
 * This file loads nothing. The site puts Google's tag on every page, and that tag's snippet
 * defines gtag(); events are handed to it. Where there is no tag (a local copy, another site),
 * nothing is sent.
 *
 * Each field is one of two things: what the user had set, in the words on the screen, or what
 * the app did. A setting a tab does not have is not sent from that tab.
 *
 * A run is one analysis with its own outcome: one press of Analyze, or one file in the Explorer.
 * Advanced's two files are one run. Every run is reported the same way, whichever tab it is from.
 * A session is one load of the page.
 *
 * The events. Each carries sjplot_version and sjplot_session, which track() adds.
 *
 *   sjplot_run_start          work on a run begins: run_id, tab, test_record, riaa_choice,
 *                             file_source, file_count, and the tab's own:
 *                               Standard   plot_style
 *                               Advanced   plot_style, norm_mode, normalize_hz, start_hz, end_hz
 *                               Explorer   workers
 *   sjplot_run_finish         the run ended: the same, plus outcome, analysis_ms, sample_rate
 *   sjplot_plot_download, sjplot_plot_copy, sjplot_csv_download
 *                             a Standard or Advanced plot was taken: run_id, tab, test_record,
 *                             riaa_choice, the tab's own settings, outcome
 *   sjplot_explorer_card      a card got its curves in the Explorer: run_id (the run the curves
 *                             came from), card, card_source (upload, or the tab a plot was sent
 *                             from: standard, advanced), control, test_record, riaa_choice
 *   sjplot_explorer_change    a control was used on a card, on the "All files" card or on the
 *                             plot: control, set_to, control_on (Card, All files, Plot), channel,
 *                             and on a card, card and run_id
 *   sjplot_explorer_download  the Explorer's image or CSV was taken: control, download_kind, outcome
 *
 * Those three are the Explorer's own. Each also carries tab, step (its place among them since
 * the page loaded: 001, 002, ...) and what is on the plot after it: smoothing, norm_mode,
 * normalize_hz, end_hz, files_shown, curves_shown, curve_response, curve_crosstalk, curve_2h,
 * curve_3h, zoom_low_hz, zoom_high_hz. The CSV's has no zoom: a CSV ignores it.
 * control is the control's name on the screen. A plot sent to the Explorer is reported there, as
 * the cards it makes, and not by the tab it was sent from.
 *
 *   sjplot_file_refused       a file the user gave never became a run: tab, error_kind
 *   sjplot_link_error         the file named in the page's address could not be loaded: error_kind
 *   sjplot_python_load_error  Python did not load: error_kind
 *
 * An event whose outcome is "error" also carries error_kind: a short kind, never the message.
 * analysis_ms is the engine's work on the run's files alone: no waiting, reading or drawing.
 *
 * Google's limits: 25 fields an event; names of 40 characters; values of 100. A field shows in
 * Google's reports only from when it is registered there, so a new one is registered before the
 * page that sends it goes live.
 */

/**
 * The words recorded for what was set: those on the screen. They are kept here, apart from the
 * labels, so that rewording a label does not split one choice into two in the reports.
 */
const RECORDING_TYPE_WORDS = { withRIAA: 'With RIAA', withoutRIAA: 'Without RIAA' };
const RIAA_MODE_WORDS = { 0: 'None', 1: 'Bass Only', 2: 'Treble Only', 3: 'Both' };
const PLOT_STYLE_WORDS = { dual_axis_zoom: 'Dual Y-Axis + Zoom', single: 'Single Y-Axis', dual_axis: 'Dual Y-Axis' };
// Advanced's two, then the Explorer's three.
const NORM_MODE_WORDS = {
  relative: 'Relative', absolute: 'Absolute',
  balance: 'Relative', same_point: 'Absolute', reference: 'Reference',
};
// A field for each kind of curve, so that each can be counted alone or with any other.
const CURVE_FIELDS = { response: 'curve_response', crosstalk: 'curve_crosstalk', h2: 'curve_2h', h3: 'curve_3h' };

/** riaa_choice where a recording type is picked, as in Standard: "With RIAA". */
export const recordingTypeWords = (recordingType) => RECORDING_TYPE_WORDS[recordingType];
/** riaa_choice where the mode and inverse are set by hand, as in Advanced: "Both, Inverse Yes". */
export const riaaByHandWords = (mode, inverse) => `${RIAA_MODE_WORDS[mode]}, Inverse ${inverse ? 'Yes' : 'No'}`;
export const plotStyleWords = (style) => PLOT_STYLE_WORDS[style];
export const normModeWords = (normMode) => NORM_MODE_WORDS[normMode];
/** A frequency box as it stands. */
export const hzWords = (text) => String(text).trim() || 'left blank';
/**
 * For each kind of curve, whether the plot has any: "on" or "off".
 * @param {string[]} names The name of every curve on the plot.
 */
export const curveFields = (names) => Object.fromEntries(
  Object.entries(CURVE_FIELDS).map(([name, field]) => [field, names.includes(name) ? 'on' : 'off']),
);
/**
 * zoom_low_hz and zoom_high_hz. To two digits: a zoom is dragged by hand, so to the last hertz
 * hardly any two would be alike in the reports.
 * @param {number[]} [range] The frequencies zoomed to, [low, high]. None when the frequency range is not zoomed.
 */
export const zoomFields = (range) => {
  const [low, high] = range ? range.map((hz) => String(Number(hz.toPrecision(2)))) : ['not zoomed', 'not zoomed'];
  return { zoom_low_hz: low, zoom_high_hz: high };
};

/** A new random ID. */
function newId() {
  if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID();
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
}
export const newRunId = newId;
const SESSION = newId(); // made once, when the page loads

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
 * @param {string} name Its name without "sjplot_", which every event starts with.
 * @param {object} [fields] Empty ones are left out.
 */
export function track(name, fields = {}) {
  try {
    if (typeof window.gtag !== 'function') return;
    window.gtag('event', `sjplot_${name}`, tidy({ sjplot_version: __SJPLOT_VERSION__, sjplot_session: SESSION, ...fields }));
  } catch {
    // Tracking never gets in the way of the tool.
  }
}

let explorerSteps = 0;
let explorerCards = 0;
/** A new card's number: 1 for the first card to get its curves in the Explorer since the page loaded. */
export const newCardNumber = () => String(++explorerCards);

/**
 * Send one of the Explorer's own events. It is given tab and step: see the top of this file.
 * @param {string} name Its name without "sjplot_".
 * @param {object} fields
 */
export function trackExplorer(name, fields) {
  explorerSteps += 1;
  track(name, { tab: 'explorer', step: String(explorerSteps).padStart(3, '0'), ...fields });
}

/** The outcome fields: "ok", or "error" with the error's kind. */
export const outcomeOf = (error) => (error ? { outcome: 'error', error_kind: errorKind(error) } : { outcome: 'ok' });

/**
 * A short kind for an error. Where the page knows what went wrong it has put the kind on the
 * error. The engine's own refusals are told apart by their wording; one that is reworded falls
 * back to engine_error.
 */
export function errorKind(error) {
  if (error?.kind) return error.kind;
  const message = String(error?.message || error);
  if (/No sweep was found/.test(message)) return 'no_sweep';
  if (/96 kHz or below/.test(message)) return 'rate_too_high';
  if (/^Unknown /.test(message)) return 'bad_setting';
  return error?.name === 'PythonError' ? 'engine_error' : 'page_error';
}

/** A short kind for a failure to load Python. */
export function loadErrorKind(error) {
  const message = String(error?.message || error);
  if (/Python runtime/.test(message)) return 'runtime_load';
  if (/SJPlot\.py/.test(message)) return 'engine_load';
  return 'python_start';
}

/** How much of a file wavSampleRate needs: more than a WAV file's header takes. */
export const HEADER_BYTES = 65536;

/**
 * The sample rate in a WAV file's header. It is read here because the engine gives a rate only
 * with its measurements, and a run that failed has none.
 * @param {Uint8Array} bytes The file's bytes, or its first HEADER_BYTES.
 * @returns {number|undefined} Undefined when the header cannot be read.
 */
export function wavSampleRate(bytes) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const name = (at) => String.fromCharCode(...bytes.subarray(at, at + 4));
  if (bytes.length < 12 || name(8) !== 'WAVE') return undefined;
  // The header is a row of chunks: a name, a size, and that many bytes, made even.
  for (let at = 12; at + 16 <= bytes.length;) {
    if (name(at) === 'fmt ') return view.getUint32(at + 12, true);
    const size = view.getUint32(at + 4, true);
    at += 8 + size + (size % 2);
  }
  return undefined;
}

/** sample_rate for a run, from the rate of each of its files: the rate, "mixed" or "unknown". */
export function sampleRateWords(rates) {
  if (!rates.length || rates.some((rate) => !rate)) return 'unknown';
  return rates.every((rate) => rate === rates[0]) ? String(rates[0]) : 'mixed';
}
