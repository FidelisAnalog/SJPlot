/**
 * Settings kept in the browser between visits.
 *
 * Each tab keeps its own: Standard and Advanced no longer share a title, equipment line, test
 * record or plot style. The one thing all three tabs share is the author.
 */
const KEYS = {
  standard: 'sjplot_standard',
  advanced: 'sjplot_advanced',
  author: 'sjplot_author',
  // The single shared copy an earlier build of this page saved. Read once, to start both tabs
  // off with what was there; never written again.
  earlier: 'sjplot_settings',
};

export const TAB_DEFAULTS = {
  standard: {
    plotInfo: '',
    equipInfo: '',
    testRecord: '', // none saved yet: the first record the engine lists
    recordingType: 'withRIAA',
    plotStyle: 'dual_axis_zoom', // one of PLOT_STYLES
  },
  advanced: {
    plotInfo: '',
    equipInfo: '',
    testRecord: '', // none saved yet: the first record the engine lists
    plotStyle: 'dual_axis_zoom', // one of PLOT_STYLES
    normalize: '1000',
    startF: '',
    endF: '',
    normMode: 'relative', // 'relative' | 'absolute'
    riaaMode: 3,
    riaaInverse: false,
  },
};

/** Not kept between visits: the normalize frequency, as today. */
const NOT_SAVED = ['normalize'];

function read(key) {
  try {
    return JSON.parse(localStorage.getItem(key) || 'null');
  } catch {
    return null; // nothing saved, or storage is unavailable
  }
}

function write(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch { /* storage is unavailable */ }
}

/** @param {'standard'|'advanced'} tab */
export function loadTabSettings(tab) {
  const defaults = TAB_DEFAULTS[tab];
  const settings = { ...defaults };
  const saved = read(KEYS[tab]) ?? read(KEYS.earlier) ?? {};
  for (const key of Object.keys(defaults)) {
    if (!NOT_SAVED.includes(key) && typeof saved[key] === typeof defaults[key]) settings[key] = saved[key];
  }
  return settings;
}

/** @param {'standard'|'advanced'} tab */
export function saveTabSettings(tab, settings) {
  const kept = Object.keys(TAB_DEFAULTS[tab]).filter((key) => !NOT_SAVED.includes(key));
  write(KEYS[tab], Object.fromEntries(kept.map((key) => [key, settings[key]])));
}

export function loadAuthor() {
  const saved = read(KEYS.author);
  if (typeof saved === 'string') return saved;
  const earlier = read(KEYS.earlier);
  return typeof earlier?.author === 'string' ? earlier.author : '';
}

export function saveAuthor(author) {
  write(KEYS.author, author);
}

/**
 * The Explorer's inputs kept between visits: the test record, the recording type, the RIAA mode
 * and inverse used when the recording type is "Custom", the equipment line, whether files are
 * linked to the "All files" row, and whether that row is above the file cards. Its title is not kept, and the author is the shared one above.
 */
const EXPLORER_KEY = 'sjplot_explorer';

export const DEFAULT_EXPLORER_SETTINGS = {
  testRecord: '', // none saved yet: the first record the engine lists
  recordingType: 'withRIAA',
  riaaMode: 3,
  riaaInverse: false,
  equipInfo: '',
  linkFiles: true,
  masterAtTop: false,
};

export function loadExplorerSettings() {
  const settings = { ...DEFAULT_EXPLORER_SETTINGS };
  try {
    const saved = JSON.parse(localStorage.getItem(EXPLORER_KEY) || '{}');
    for (const key of Object.keys(DEFAULT_EXPLORER_SETTINGS)) {
      if (typeof saved[key] === typeof DEFAULT_EXPLORER_SETTINGS[key]) settings[key] = saved[key];
    }
  } catch { /* nothing saved, or storage is unavailable */ }
  return settings;
}

export function saveExplorerSettings(settings) {
  try {
    const kept = Object.fromEntries(Object.keys(DEFAULT_EXPLORER_SETTINGS).map((key) => [key, settings[key]]));
    localStorage.setItem(EXPLORER_KEY, JSON.stringify(kept));
  } catch { /* storage is unavailable */ }
}
