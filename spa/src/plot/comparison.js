/**
 * Shared by the explorer's on-screen plot, its CSV and its image request: which curves are shown,
 * what they are called, and how they are drawn.
 */

/**
 * matplotlib's "tab20": its ten default colors first, in its order, then the pale version of each.
 * The same list as COMPARISON_COLORS in SJPlot.py, so the plot and the image match.
 */
export const COLORS = [
  '#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd', '#8c564b', '#e377c2', '#7f7f7f', '#bcbd22', '#17becf',
  '#aec7e8', '#ffbb78', '#98df8a', '#ff9896', '#c5b0d5', '#c49c94', '#f7b6d2', '#c7c7c7', '#dbdb8d', '#9edae5',
];
/** The color of a number. The twenty-first repeats the first, as in the engine. */
export const colorOf = (number) => COLORS[number % COLORS.length];

/**
 * The files with a color number on each curve set: its place in the list, counted down the cards.
 * The color belongs to the place, not to the curve set, so moving, adding or removing a file
 * gives the colors out again from the top. A curve set that is hidden keeps its place, so
 * showing or hiding one changes no other's color.
 */
export function colorsByPlace(files) {
  let place = 0;
  return files.map((file) => ({ ...file, sets: file.sets.map((set) => ({ ...set, color: place++ })) }));
}

/**
 * label:  the button on a file row.
 * suffix: added to the file's name in the CSV's column headers.
 * short:  added to the file's name in the plot's legend and hover, as in the image's legend.
 */
export const CURVES = [
  { name: 'response', label: 'Response', suffix: '', short: '' },
  { name: 'crosstalk', label: 'Crosstalk', suffix: ' crosstalk', short: ' xtalk' },
  { name: 'h2', label: '2h', suffix: ' 2nd harmonic', short: ' 2h' },
  { name: 'h3', label: '3h', suffix: ' 3rd harmonic', short: ' 3h' },
];

/**
 * Smoothing choices, as the engine takes them: a fraction of an octave, 0 for none. Larger is
 * heavier. 1/24 octave is the standard plot's, and the Explorer starts on it.
 * label is the fraction itself; menu, where given, is what the drop-down shows in its place.
 */
export const SMOOTHING_CHOICES = [
  { value: 0, label: 'None' },
  { value: 1 / 24, label: '1/24', menu: '1/24 (default)' },
  { value: 1 / 12, label: '1/12' },
  { value: 1 / 6, label: '1/6' },
  { value: 1 / 3, label: '1/3' },
  { value: 1 / 2, label: '1/2' },
];
export const DEFAULT_SMOOTHING = 1 / 24;

/**
 * The smoothing as its fraction, "1/6", as the engine writes it beside the image's SJ mark.
 * "" for the default and for none: neither is noted.
 */
export function smoothingMark(value) {
  if (!value || value === DEFAULT_SMOOTHING) return '';
  return SMOOTHING_CHOICES.find((entry) => entry.value === value)?.label ?? '';
}

/**
 * Finished curves with their levels set only by what is shown.
 *
 * In Relative ("balance") a file's left response sets the level for both of its sweeps. The
 * engine works that out for every sweep loaded, shown or not. Here it is put right for a file
 * whose left is not shown: its other sweeps are moved to the level each would set itself, so
 * that 0 dB on the plot is always the level of a curve that is on it. The engine gives both
 * numbers for each sweep: "level", what it subtracted, and "own_level", what the sweep alone
 * would have had subtracted. Moving the curves by their difference is all it takes, so showing
 * or hiding a curve asks nothing of the engine.
 *
 * In the other modes nothing changes: Absolute sets every curve by itself, and Reference's
 * reference is always one of the curves shown.
 *
 * @returns {object} finished, with the moved sets replaced by copies.
 */
export function levelsFromShown(files, finished, mode) {
  if (mode !== 'balance') return finished;
  const out = { ...finished };
  for (const file of files) {
    if (file.status !== 'done') continue;
    const visible = file.sets.filter((set) => set.visible && finished[set.key]);
    if (visible.some((set) => set.channel === 'L')) continue;
    for (const set of visible) {
      const done = finished[set.key];
      const move = done.level - done.own_level;
      if (!move) continue;
      const moved = Object.fromEntries(CURVES.map((curve) => [curve.name, { ...done[curve.name], db: done[curve.name].db.map((value) => value + move) }]));
      out[set.key] = { ...done, ...moved, level: done.own_level };
    }
  }
  return out;
}

/**
 * The curve sets being shown, in file order, each with its legend label.
 * "L" or "R" is added when both channels of one recording are shown; "(ref)" marks the reference.
 * @returns {{ key, file, set, label, isReference }[]}
 */
export function shownSets(files, finished, referenceKey, referenceMode) {
  const shown = [];
  for (const file of files) {
    if (file.status !== 'done') continue;
    const visible = file.sets.filter((set) => set.visible && finished[set.key]);
    for (const set of visible) {
      let label = file.label || '(unnamed)';
      if (set.channel && visible.length > 1) label += ` ${set.channel}`;
      const isReference = referenceMode && set.key === referenceKey;
      if (isReference) label += ' (ref)';
      shown.push({ key: set.key, file, set, label, isReference, curves: finished[set.key] });
    }
  }
  return shown;
}

/** The curves of a shown set that are switched on and have points. */
export function shownCurves(entry) {
  return CURVES.filter((curve) => entry.set.show[curve.name] && entry.curves[curve.name].f.length > 0);
}

/**
 * One CSV: a frequency column, then one column per curve shown, headed by its legend label.
 * Its rows and numbers follow the rules of the engine's own CSV (csv_text in SJPlot.py): a row
 * for every frequency a curve can have a point at, from the curves' lowest point to their
 * highest, a blank where a curve has none, and 0.00 for a level that rounds to zero, never -0.00.
 *
 * possible: every frequency a curve can have a point at, in order (bandFrequencies in pyBridge.js).
 * mark: the smoothing's fraction when it is to be noted (see smoothingMark). It is added to
 * each curve column's heading, "30k L (1/6)". Nothing else in the file changes.
 */
export function comparisonCsv(shown, possible, mark = '') {
  const columns = [];
  for (const entry of shown) {
    for (const curve of shownCurves(entry)) {
      const data = entry.curves[curve.name];
      columns.push({ head: entry.label + curve.suffix + (mark ? ` (${mark})` : ''), values: new Map(data.f.map((f, i) => [f, data.db[i]])) });
    }
  }
  const measured = [...new Set(columns.flatMap((column) => [...column.values.keys()]))].sort((a, b) => a - b);
  const between = possible.filter((f) => f > measured[0] && f < measured[measured.length - 1]);
  const freqs = [...new Set([...measured, ...between])].sort((a, b) => a - b);
  const level = (db) => { const text = db.toFixed(2); return text === '-0.00' ? '0.00' : text; };
  const cell = (text) => (/[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text);
  const lines = [['Frequency', ...columns.map((column) => column.head)].map(cell).join(',')];
  for (const f of freqs) {
    lines.push([String(Math.round(f)), ...columns.map((column) => (column.values.has(f) ? level(column.values.get(f)) : ''))].join(','));
  }
  return `${lines.join('\r\n')}\r\n`;
}

/**
 * A value written with leading zeros, such as "055pF", without them: "55pF". Only a number
 * followed by its unit is touched; a word that is all digits is left alone.
 */
const tidyValue = (word) => (/^\d+(\.\d+)?[A-Za-z]+$/.test(word) ? word.replace(/^0+(?=\d)/, '') : word);

/** A file's name without its ending: "VM740ML-STR100_30k-105pF_R.wav" -> "VM740ML-STR100_30k-105pF_R". */
export const baseName = (fileName) => fileName.replace(/\.[^.]+$/, '');

/**
 * Names for a set of files, each by what sets it apart from the others.
 *
 * Every file name is split into words at "_", "-" and spaces. Words that all the files share
 * are dropped; what is left, in order, is that file's name. So six recordings that differ only
 * in their load resistance are named "30k", "33k", ... and two that differ only in the cartridge
 * are named after the cartridges.
 *
 * A file on its own, or one with no words left, keeps its full name.
 * Leading zeros on a value are dropped: "055pF" is shown as "55pF".
 *
 * @param {string[]} fileNames
 * @returns {string[]} One name per file, in the same order.
 */
export function namesByWhatDiffers(fileNames) {
  const full = fileNames.map(baseName);
  if (full.length < 2) return full;
  const words = full.map((name) => name.split(/[_\-\s]+/).filter(Boolean));
  const shared = words[0].filter((word) => words.every((list) => list.includes(word)));
  return words.map((list, index) => list.filter((word) => !shared.includes(word)).map(tidyValue).join(' ') || full[index]);
}

/**
 * A title for a set of files, from what they all share: the words namesByWhatDiffers drops.
 * They are arranged in the usual shape, Cart / Load / Record:
 *
 *   Load:   the shared words that are a load value, a number ending in k or pF.
 *   Record: the shared word that matches the test record. If the file names do not carry
 *           the record, the test record itself.
 *   Cart:   every other shared word, in file-name order. A shared "L" or "R" is added to it
 *           as "Left" or "Right".
 *
 * A part with nothing in it is left out. If the files share nothing but the record, there is
 * no title ("").
 *
 * @param {string[]} fileNames
 * @param {string} testRecord The record's name, e.g. "STR100".
 * @returns {string}
 */
export function titleByWhatIsShared(fileNames, testRecord) {
  const words = fileNames.map((name) => baseName(name).split(/[_\-\s]+/).filter(Boolean));
  if (!words.length) return '';
  const shared = words[0].filter((word, index, list) => list.indexOf(word) === index && words.every((other) => other.includes(word)));

  const plain = (word) => word.replace(/[^A-Za-z0-9]/g, '').toUpperCase();
  const record = plain(testRecord || '');
  const isLoad = (word) => /^\d+(\.\d+)?(k|pF)$/i.test(word);
  const isRecord = (word) => record !== '' && plain(word).length > 3 && (plain(word).includes(record) || record.includes(plain(word)));
  const isChannel = (word) => word === 'L' || word === 'R';

  const cart = shared.filter((word) => !isLoad(word) && !isRecord(word) && !isChannel(word));
  const channel = shared.find(isChannel);
  if (channel) cart.push(channel === 'L' ? 'Left' : 'Right');
  const load = shared.filter(isLoad).map(tidyValue);
  if (!cart.length && !load.length) return '';

  return [cart.join(' '), load.join(' '), shared.filter(isRecord).join(' ') || testRecord || ''].filter(Boolean).join(' / ');
}
