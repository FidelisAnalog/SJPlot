/** The test records the page offers, in the order shown. */
export const TEST_RECORDS = [
  { value: 'STR100', label: 'STR 100' },
  { value: 'TRS1007', label: 'TRS-1007' },
  { value: 'TRS1005', label: 'TRS-1005' },
  { value: 'STR120', label: 'STR 120' },
  { value: 'STR130', label: 'STR 130' },
  { value: 'STR170', label: 'STR 170' },
  { value: 'QR2009', label: 'QR 2009' },
  { value: 'QR2010', label: 'QR 2010' },
  { value: 'XG7001', label: 'XG-7001' },
  { value: 'XG7002', label: 'XG-7002' },
  { value: 'XG7005', label: 'XG-7005' },
  { value: 'DIN45543', label: 'DIN 45543' },
  { value: 'SFC-TR100', label: 'SFC-TR100' },
];

export const RECORDING_TYPES = [
  { value: 'withRIAA', label: 'With RIAA' },
  { value: 'withoutRIAA', label: 'Without RIAA' },
];

export const PLOT_STYLES = [
  { value: 1, label: 'Style 1 - Single Plot' },
  { value: 2, label: 'Style 2 - Dual Y-Axis' },
  { value: 3, label: 'Style 3 - Stacked Plots' },
  { value: 4, label: 'Style 4 - Dual + Zoom' },
  { value: 5, label: 'Style 5 - Minimal' },
];

/**
 * Standard's automatic settings: for each record and recording type, the RIAA mode and whether it
 * is inverted, and the record's end frequency.
 */
export const AUTOMATIC_SETTINGS = {
  'STR100':    { withRIAA: { mode: 3, inverse: true },  withoutRIAA: { mode: 0, inverse: false }, end_f: 20000 },
  'TRS1007':   { withRIAA: { mode: 2, inverse: true },  withoutRIAA: { mode: 1, inverse: false }, end_f: 20000 },
  'TRS1005':   { withRIAA: { mode: 3, inverse: true },  withoutRIAA: { mode: 0, inverse: false }, end_f: 50000 },
  'STR120':    { withRIAA: { mode: 3, inverse: true },  withoutRIAA: { mode: 0, inverse: false }, end_f: 50000 },
  'STR130':    { withRIAA: { mode: 0, inverse: false }, withoutRIAA: { mode: 3, inverse: false }, end_f: 20000 },
  'STR170':    { withRIAA: { mode: 2, inverse: false }, withoutRIAA: { mode: 1, inverse: false }, end_f: 20000 },
  'QR2009':    { withRIAA: { mode: 2, inverse: true },  withoutRIAA: { mode: 1, inverse: false }, end_f: 20000 },
  'QR2010':    { withRIAA: { mode: 2, inverse: true },  withoutRIAA: { mode: 1, inverse: false }, end_f: 50000 },
  'XG7001':    { withRIAA: { mode: 3, inverse: true },  withoutRIAA: { mode: 0, inverse: false }, end_f: 20000 },
  'XG7002':    { withRIAA: { mode: 2, inverse: true },  withoutRIAA: { mode: 0, inverse: false }, end_f: 50000 },
  'XG7005':    { withRIAA: { mode: 0, inverse: false }, withoutRIAA: { mode: 3, inverse: false }, end_f: 20000 },
  'DIN45543':  { withRIAA: { mode: 2, inverse: true },  withoutRIAA: { mode: 1, inverse: false }, end_f: 20000 },
  'SFC-TR100': { withRIAA: { mode: 2, inverse: true },  withoutRIAA: { mode: 1, inverse: false }, end_f: 20000 },
};

export const DEFAULT_PLOT_INFO = 'Cart / Load / Record';
export const DEFAULT_EQUIP_INFO = 'Arm -> Phonostage -> ADC';

export const RIAA_MODES = [
  { value: 0, label: 'None' },
  { value: 1, label: 'Bass Only' },
  { value: 2, label: 'Treble Only' },
  { value: 3, label: 'Both' },
];

export const CONTRIBUTE_URL = 'https://www.audiosciencereview.com/forum/index.php?threads/introducing-the-phono-cartridge-measurement-library.46108/post-1643772';
export const HELP_URL = 'https://www.audiosciencereview.com/forum/index.php?threads/phono-cartridge-response-measurement-script.41148/post-1453821';
export const REPO_URL = 'https://github.com/FidelisAnalog/SJPlot';
