/**
 * The test records are not listed here. Everything about a record is in the engine's records
 * table; the page asks the engine for their names once Python is ready (recordNames in
 * services/pyBridge.js).
 */

/** engine: what the engine's file settings call the recording type. */
export const RECORDING_TYPES = [
  { value: 'withRIAA', label: 'With RIAA', engine: 'with_riaa' },
  { value: 'withoutRIAA', label: 'Without RIAA', engine: 'without_riaa' },
];

/** The engine's name for one of the page's recording types. */
export const engineRecordingType = (value) => RECORDING_TYPES.find((type) => type.value === value)?.engine;

/** A record the engine lists: the one given if it is among them, otherwise the first. */
export const knownRecord = (value, records) => (records.some((record) => record.value === value) ? value : records[0]?.value ?? '');

/** The standard plot's styles, most used first. value: the engine's name for the style. */
export const PLOT_STYLES = [
  { value: 'dual_axis_zoom', label: 'Dual Y-Axis + Zoom' },
  { value: 'single', label: 'Single Y-Axis' },
  { value: 'dual_axis', label: 'Dual Y-Axis' },
];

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
/** "from" tells the manual that SJPlot is still open in another tab, so it leaves out its link back here. */
export const MANUAL_URL = 'https://myhi.fi/tools/sjplot-manual?from=sjplot';
