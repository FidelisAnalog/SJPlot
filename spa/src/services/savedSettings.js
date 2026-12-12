/**
 * The settings of the Standard and Advanced tabs, one copy of each, and the ones kept in the
 * browser between visits.
 */
const STORAGE_KEY = 'sjplot_settings';

export const DEFAULT_SETTINGS = {
  plotInfo: '',
  equipInfo: '',
  author: '',
  testRecord: 'STR100',
  recordingType: 'withRIAA', // Standard only
  plotStyle: 4,
  extractSweeps: false,      // Advanced only, as are the rest
  normalize: '1000',
  startF: '',
  endF: '',
  normMode: 'relative',      // 'relative' | 'absolute'
  riaaMode: 3,
  riaaInverse: false,
};

/** Kept between visits. The normalise frequency is not, as today. */
const SAVED_KEYS = [
  'plotInfo', 'equipInfo', 'author', 'testRecord', 'recordingType', 'plotStyle',
  'extractSweeps', 'startF', 'endF', 'normMode', 'riaaMode', 'riaaInverse',
];

export function loadSettings() {
  const settings = { ...DEFAULT_SETTINGS };
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}');
    for (const key of SAVED_KEYS) {
      if (key in saved && typeof saved[key] === typeof DEFAULT_SETTINGS[key]) settings[key] = saved[key];
    }
  } catch { /* nothing saved, or storage is unavailable */ }
  return settings;
}

export function saveSettings(settings) {
  try {
    const kept = Object.fromEntries(SAVED_KEYS.map((key) => [key, settings[key]]));
    localStorage.setItem(STORAGE_KEY, JSON.stringify(kept));
  } catch { /* storage is unavailable */ }
}
