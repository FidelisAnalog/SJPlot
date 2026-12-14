"""
SJPlot engine

Measures a phono cartridge's frequency response from a recording of a test record's
sweep bands. This file is the whole engine: the records, reading the audio, finding the
sweeps, the analysis, trimming, smoothing and normalizing the curves, CSV, and drawing.

It is a library. Importing it runs nothing, and it keeps nothing between calls: every
function is given all it needs as arguments. How to call it is in ENGINE.md.

The steps for one file, in order:

    read_wav(source)                                     -> audio, rate
    resample_and_equalize(audio, rate, file_settings)    -> audio, rate
    extract_sweeps(audio, rate, file_settings)           -> sweeps
    analyze_sweep(sweep, rate, file_settings)            -> one measurement

    analysis_steps(source, file_settings)   those four as one sequence that names each step
    analyze_file(source, file_settings)     the same sequence run straight through -> measurements

Then, for a plot:

    trim_smooth_normalize(measurements, settings)   -> curves ready to draw: trimmed to the
                                                       range, then smoothed, then normalized
    draw_standard(finished, settings)               -> figure (the five standard styles)
    draw_comparison(items, settings)                -> figure (several curve sets on one plot)

Or in one call each: standard_plot(measurements, settings), comparison_plot(items, settings).

Three shapes are used throughout.

A sweep is one stretch of audio that holds one sweep:

    {"signal":    the samples of the channel that carries the sweep,
     "crosstalk": the other channel over the same stretch, or None for a mono file,
     "channel":   "L", "R", or None when nothing in the file says which}

A curve is its own list of frequencies and its levels:

    {"f": [...], "db": [...]}

The four curves of one sweep never share a frequency list: the harmonics stop earlier
than the response.

A measurement is one sweep's four curves, by name, with what is known about the file.
It is plain data that can be written as JSON:

    {"id": ..., "label": ..., "file_name": ..., "channel": "L" | "R" | None,
     "sample_rate": <the file's own rate>, "test_record": ..., "extracted": True | False,
     "response":  a curve,
     "crosstalk": a curve; empty for a mono file,
     "h2":        a curve, the 2nd harmonic,
     "h3":        a curve, the 3rd harmonic}

Its curves are as analyzed: before smoothing and before normalizing.
"""

from scipy.signal import sosfiltfilt, iirfilter, lfilter, resample, hilbert, butter
from scipy.ndimage import uniform_filter1d
from scipy.io.wavfile import read
from itertools import chain
from datetime import datetime
import numpy as np
import logging
import json
import io


__version__ = "19.0.0"


logger = logging.getLogger(__name__)
logger.setLevel(level=logging.INFO)
logger.addHandler(logging.NullHandler())


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

# Settings for one file.
FILE_DEFAULTS = {
    "id": None,             # the caller's own id for the file; ties a recording's L and R together
    "label": "",            # shown in a comparison's legend
    "name": "",             # the file's name
    "kind": "recording",    # "recording": find and cut the sweeps. "sweep": the file is already cut
    "test_record": "",      # the record, as the records table names it
    "recording_type": None, # "with_riaa" or "without_riaa": take the RIAA settings from the record's
                            # row in the records table. None: use riaa_mode and riaa_inverse as given
    "riaa_mode": 0,         # 0 none, 1 bass, 2 treble, 3 both
    "riaa_inverse": False,  # use the inverse of each RIAA filter
}

# Settings for trimming, smoothing, normalizing and drawing.
SETTINGS_DEFAULTS = {
    "plot_info": "Cart / Load / Record",        # title
    "equip_info": "Arm -> Phonostage -> ADC",   # footer, left
    "author": "",                               # footer, right
    "plot_style": 4,                            # 1 to 5
    "round_level": 1,                           # decimals in the +/- dB box
    "normalize": 1000,                          # frequency set to 0 dB
    "normalize_mode": "balance",                # "balance", "same_point" or "reference"
    "reference": 0,                             # for "reference": which measurement sets the level
    "start_f": None,                            # the frequency range of interest; None means all
    "end_f": None,                              # of it. Curves are trimmed to it BEFORE smoothing.
                                                # end_f may be "record": the record's own end frequency
    "smoothing": 0.5,                           # the smoothing filter's cutoff; smaller is heavier
    "smoothing_order": 3,                       # the smoothing filter's order
    "override_y_limit_value": None,             # two numbers for the y axis
    "view": None,                               # comparison image only: the region to draw, as
                                                # {"x": [low Hz, high Hz], "y": [low dB, high dB],
                                                #  "y2": [low dB, high dB]}; any of them may be left out
}


def _settings(given, defaults):
    """Settings as a dict, from a dict or JSON text, with the defaults filled in."""
    if isinstance(given, str):
        given = json.loads(given)
    return {**defaults, **(given or {})}


# ---------------------------------------------------------------------------
# Records. Everything that is particular to a test record is here and nowhere else.
# ---------------------------------------------------------------------------

def find_nearest(array, value):
    """Fast version for sorted arrays using binary search."""
    idx = np.searchsorted(array, value)
    
    # Handle edge cases
    if idx == 0:
        return 0
    if idx == len(array):
        return len(array) - 1
    
    # Check which is actually closer: idx or idx-1
    if abs(array[idx] - value) < abs(array[idx-1] - value):
        return idx
    else:
        return idx - 1


def normxg7001(signal, Fs):
    """The XG-7001's own filter, applied to the signal."""
    b, a = FILTER_COEFFICIENTS[Fs]["xg7001"]
    return lfilter(b,a,signal,axis=0)


def normstr100(f, a):
    """The STR-100's own correction, applied to a curve's levels: 6.02 dB per octave from 40 to 500 Hz."""
    fmin = 40
    fmax = 500
    slope = -6.02
    for x in range(find_nearest(f, fmin), (find_nearest(f, fmax))):
        a[x] = a[x] + 20*np.log10(1*((f[x])/fmax)**((slope/20)/np.log10(2)))
    return a


# One row per record, in the order a page lists them.
#   name:             the record's name as shown
#   with_riaa:        the RIAA settings, (mode, inverse), for a recording made through a RIAA stage
#   without_riaa:     the same for a recording made without one
#   end_f:            the record's end frequency, Hz
#   signal_filter:    the record's own processing of the signal, before the sweeps are found
#   curve_correction: the record's own processing of each curve, after the analysis
RECORDS = {
    "STR100":    {"name": "STR 100",   "with_riaa": (3, True),  "without_riaa": (0, False), "end_f": 20000, "curve_correction": normstr100},
    "TRS1007":   {"name": "TRS-1007",  "with_riaa": (2, True),  "without_riaa": (1, False), "end_f": 20000},
    "TRS1005":   {"name": "TRS-1005",  "with_riaa": (3, True),  "without_riaa": (0, False), "end_f": 50000},
    "STR120":    {"name": "STR 120",   "with_riaa": (3, True),  "without_riaa": (0, False), "end_f": 50000},
    "STR130":    {"name": "STR 130",   "with_riaa": (0, False), "without_riaa": (3, False), "end_f": 20000},
    "STR170":    {"name": "STR 170",   "with_riaa": (2, False), "without_riaa": (1, False), "end_f": 20000},
    "QR2009":    {"name": "QR 2009",   "with_riaa": (2, True),  "without_riaa": (1, False), "end_f": 20000},
    "QR2010":    {"name": "QR 2010",   "with_riaa": (2, True),  "without_riaa": (1, False), "end_f": 50000},
    "XG7001":    {"name": "XG-7001",   "with_riaa": (3, True),  "without_riaa": (0, False), "end_f": 20000, "signal_filter": normxg7001},
    "XG7002":    {"name": "XG-7002",   "with_riaa": (2, True),  "without_riaa": (0, False), "end_f": 50000},
    "XG7005":    {"name": "XG-7005",   "with_riaa": (0, False), "without_riaa": (3, False), "end_f": 20000},
    "DIN45543":  {"name": "DIN 45543", "with_riaa": (2, True),  "without_riaa": (1, False), "end_f": 20000},
    "SFC-TR100": {"name": "SFC-TR100", "with_riaa": (2, True),  "without_riaa": (1, False), "end_f": 20000},
}

RECORDING_TYPES = ("with_riaa", "without_riaa")


def record_names():
    """
    The records, for a page to list.

    Out: [{"value": the record as file settings name it, "label": its name as shown}, ...]
    """
    return [{"value": key, "label": row["name"]} for key, row in RECORDS.items()]


def record_of(test_record):
    """A record's row in the table, or None if the table does not hold it."""
    return RECORDS.get(str(test_record).upper())


def riaa_settings(file_settings):
    """
    The RIAA settings for one file: (mode, inverse).

    With a recording type, they come from the record's row. Without one, they are the
    file's own riaa_mode and riaa_inverse.
    """
    recording_type = file_settings["recording_type"]
    if recording_type is None:
        return file_settings["riaa_mode"], file_settings["riaa_inverse"]
    if recording_type not in RECORDING_TYPES:
        raise ValueError(f"Unknown recording type: {recording_type}")
    record = record_of(file_settings["test_record"])
    if record is None:
        raise ValueError("Invalid test record.")
    return record[recording_type]


# ---------------------------------------------------------------------------
# Reading and equalizing the audio
# ---------------------------------------------------------------------------

# Filter coefficients, by sample rate: (b, a) for each filter. A rate with no entry has
# no filters, so a file at that rate can only be run without them.
FILTER_COEFFICIENTS = {
    96000: {
        "riaa_treble": ([0.1254979638905360, 0.0458786797031512, 0.0018820452752401],
                        [1, -0.66168391, -0.18158841]),
        "riaa_bass":   ([0.90861261463964900, -0.52293147388301200, -0.34491369168550900],
                        [1, -0.60450091, -0.39094593]),
        "xg7001":      ([1.0080900, -0.9917285, 0],
                        [1, -0.9998364, 0]),
    },
}


def riaaiir(sig, Fs, mode, inv):
    bt, at = FILTER_COEFFICIENTS[Fs]["riaa_treble"]
    brs, ars = FILTER_COEFFICIENTS[Fs]["riaa_bass"]
    if inv == 1:
        at,bt = bt,at
        ars,brs = brs,ars
    if mode == 1:
        sig = lfilter(brs,ars,sig,axis=0)
    if mode == 2:
        sig = lfilter(bt,at,sig,axis=0)
    if mode == 3:
        sig = lfilter(bt,at,sig,axis=0)
        sig = lfilter(brs,ars,sig,axis=0)
    return sig


def read_wav(source):
    """
    Read a WAV file.

    In:  source - the file's bytes, or a path, or an open file.
    Out: audio (samples by channels, as scipy reads it), rate (the file's sample rate).
    """
    import warnings
    from scipy.io.wavfile import WavFileWarning

    # Suppress WAV file warnings about non-data chunks (metadata)
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=WavFileWarning)
        if isinstance(source, (bytes, bytearray, memoryview)):
            logger.info(f"Reading input ({len(source)} bytes)")
            with io.BytesIO(source) as wav_io:
                Fs, audio = read(wav_io)
        else:
            logger.info(f"Reading input from file: {source}")
            Fs, audio = read(source)

    logger.info(f"Sample Rate: {Fs}")

    return audio, Fs


def resample_and_equalize(audio, Fs, file_settings=None):
    """
    Resample to 96 kHz if the rate is lower, then apply the RIAA filters and the record's
    own filter, as the file's settings ask. All on the whole file, before the sweeps are found.

    In:  audio, Fs - as read_wav returns them. file_settings - see FILE_DEFAULTS.
    Out: audio, rate.
    """
    file_settings = _settings(file_settings, FILE_DEFAULTS)
    riaa_mode, riaa_inverse = riaa_settings(file_settings)
    record = record_of(file_settings["test_record"])
    signal_filter = record.get("signal_filter") if record else None

    if Fs > 96000 and (riaa_mode != 0 or signal_filter is not None):
        raise ValueError("RIAA and XG-7001 corrections need a file at 96 kHz or below. "
                         f"This file is {Fs / 1000:g} kHz.")

    if Fs <96000:
        logger.info(f"Resampling to 96000")
        audio = resample(audio, int(len(audio) * 96000 / Fs))
        Fs = 96000

   # Apply DSP corrections first (before slicing)
    if riaa_mode != 0:
        audio = riaaiir(audio, Fs, riaa_mode, riaa_inverse)

    if signal_filter is not None:
        audio = signal_filter(audio, Fs)

    return audio, Fs


# ---------------------------------------------------------------------------
# Finding the sweeps
# ---------------------------------------------------------------------------

def find_sweeps(signal, Fs, test_record):
    """
    Cut the left and right sweeps out of a full recording of a test record.

    In:  signal - the whole stereo recording. Fs - its rate. test_record - which record.
    Out: left piece, right piece. Each is two columns: the sweep's own channel first,
         the other channel (its crosstalk) second.
    """

    def find_burst_bounds(signal, Fs, tone_freq=1000, min_duration=1.0, threshold=0.3, search_duration=30.0):
        """
        Find pilot tone burst using Hilbert envelope method.
        More robust and sample-rate independent than peak-spacing method.
        
        Parameters:
        - signal: input audio signal
        - Fs: sample rate
        - tone_freq: expected pilot tone frequency (default 1000 Hz)
        - min_duration: minimum duration in seconds for valid burst (default 1.0s)
        - threshold: normalized envelope threshold (default 0.3 = 30% of peak)
        - search_duration: duration to search in seconds (default 30s)
        
        Returns:
        - start_sample: sample index where burst starts
        - end_sample: sample index where burst ends
        """
        # Only process first search_duration seconds to keep processing fast
        search_samples = int(search_duration * Fs)
        if len(signal) > search_samples:
            logger.debug(f"Limiting search to first {search_duration}s ({search_samples} samples)")
            signal_search = signal[:search_samples]
        else:
            signal_search = signal
        
        # Bandpass filter around tone frequency (±50 Hz tolerance)
        sos = butter(4, [tone_freq - 50, tone_freq + 50], btype='band', fs=Fs, output='sos')
        filtered = sosfiltfilt(sos, signal_search)
        
        # Hilbert transform to get analytic signal and envelope
        analytic_signal = hilbert(filtered)
        envelope = np.abs(analytic_signal)
        
        # Fast envelope smoothing using uniform_filter1d
        window_size = int(0.1 * Fs)
        envelope_smooth = uniform_filter1d(envelope, size=window_size, mode='nearest')
        
        # Normalize envelope
        envelope_norm = envelope_smooth / np.max(envelope_smooth)
        
        # Threshold detection
        above_threshold = envelope_norm > threshold
        
        # Find transitions (rising and falling edges)
        transitions = np.diff(above_threshold.astype(int))
        starts = np.where(transitions == 1)[0]
        ends = np.where(transitions == -1)[0]
        
        # Handle edge cases: signal starts or ends above threshold
        if above_threshold[0]:
            # Signal starts above threshold - prepend 0 to starts
            starts = np.concatenate(([0], starts))
        
        #if above_threshold[-1]:
        #    # Signal ends above threshold - append length to ends
        #    ends = np.concatenate((ends, [len(above_threshold)]))
        
        # Find first sustained region above threshold
        min_samples = int(min_duration * Fs)
        
        for start, end in zip(starts, ends):
            duration = end - start
            if duration >= min_samples:
                logger.debug(f"Found burst: start={start}, end={end}, duration={duration/Fs:.2f}s")
                
                return start, end
        
        raise ValueError(f"No sustained pilot tone found in first {search_duration}s (min duration: {min_duration}s, threshold: {threshold})")


    def find_sweep_start(signal, Fs, search_duration=10.0, threshold=0.2):
        """
        Find the start of a frequency sweep (rising energy), not a sustained tone.
        Used for test records where sweep starts several seconds after pilot tone ends.
        
        Parameters:
        - signal: raw audio signal
        - Fs: sample rate  
        - search_duration: how long to search (seconds)
        - threshold: energy rise threshold (default 0.2 = 20% of max)
        
        Returns:
        - start_sample: where sweep energy begins to rise
        """
        search_samples = int(search_duration * Fs)
        if len(signal) > search_samples:
            signal_search = signal[:search_samples]
        else:
            signal_search = signal
        
        # Bandpass around 1kHz (sweep typically starts at 1kHz)
        sos = butter(4, [900, 1100], btype='band', fs=Fs, output='sos')
        filtered = sosfiltfilt(sos, signal_search)
        
        # Get envelope
        envelope = np.abs(hilbert(filtered))
        
        # Smooth with larger window to see overall energy trend
        window_size = int(0.2 * Fs)  # 200ms window
        envelope_smooth = uniform_filter1d(envelope, size=window_size, mode='nearest')
        
        # Normalize
        envelope_norm = envelope_smooth / np.max(envelope_smooth)
        
        # Find where energy rises above threshold
        above_threshold = envelope_norm > threshold
        
        # Find first rising edge
        transitions = np.diff(above_threshold.astype(int))
        rises = np.where(transitions == 1)[0]
        
        if len(rises) > 0:
            start_sample = rises[0]
            logger.debug(f"Found sweep start at sample {start_sample} ({start_sample/Fs:.2f}s)")
            
            return start_sample
        else:
            raise ValueError(f"No sweep start found in first {search_duration}s")



    def find_end_of_sweep(sweep_start_sample, sweep_end_min, sweep_end_max, signal, Fs, threshold=0.05):
        """
        Find end of frequency sweep using Hilbert envelope - optimized and automatic.
        Works for sweeps ending anywhere from 10kHz to 75kHz without configuration.
        
        Parameters:
        - sweep_start_sample: sample where sweep starts
        - sweep_end_min: minimum expected sweep duration (seconds)
        - sweep_end_max: maximum expected sweep duration (seconds)
        - signal: raw audio signal (not pre-filtered)
        - Fs: sample rate
        - threshold: relative amplitude threshold for end detection (default 0.05 = 5%)
        
        Returns:
        - end_sample: sample index where sweep ends
        """
        # Define search window
        sample_offset_start = sweep_start_sample + int(Fs * sweep_end_min)
        sample_offset_end = sweep_start_sample + int(Fs * sweep_end_max)
        signal_window = signal[sample_offset_start:sample_offset_end]
        
        logger.debug(f"End search window: {len(signal_window)} samples ({len(signal_window)/Fs:.2f}s)")
        
        # Use a moderate highpass (5kHz) to catch energy from sweeps ending anywhere 10kHz-75kHz
        # This is well below even the lowest sweep end, so it will catch the drop
        highpass_freq = min(5000, Fs * 0.4)  # 5kHz or 40% of Nyquist, whichever is lower
        sos = butter(4, highpass_freq, btype='high', fs=Fs, output='sos')
        filtered = sosfiltfilt(sos, signal_window)
        
        # Hilbert envelope - much cleaner than rectification
        envelope = np.abs(hilbert(filtered))
        
        # Fast smoothing with smaller window for better time resolution
        window_size = int(0.01 * Fs)  # 10ms window
        envelope_smooth = uniform_filter1d(envelope, size=window_size, mode='nearest', origin=-window_size//2)
        
        # Normalize
        envelope_norm = envelope_smooth / np.max(envelope_smooth)
        
        # Find where envelope drops below threshold
        below_threshold = envelope_norm < threshold
        
        # Find first sustained drop (to avoid false triggers on transients)
        min_samples = int(0.05 * Fs)  # Must stay below for 50ms
        
        # Fast vectorized method using diff to find transitions
        if len(below_threshold) >= min_samples:
            # Find transitions in/out of low region
            padded = np.concatenate(([False], below_threshold, [False]))
            diff = np.diff(padded.astype(int))
            starts = np.where(diff == 1)[0]  # Start of low regions
            ends = np.where(diff == -1)[0]   # End of low regions
            
            # Find first region that's >= min_samples long
            if len(starts) > 0 and len(ends) > 0:
                durations = ends - starts
                long_enough = np.where(durations >= min_samples)[0]
                
                if len(long_enough) > 0:
                    end_sample = sample_offset_start + starts[long_enough[0]]
                else:
                    # No sustained region, use first drop
                    end_sample = sample_offset_start + starts[0]
            else:
                # No low regions at all
                end_sample = sample_offset_end
        else:
            # Window too small, use midpoint
            end_sample = (sample_offset_start + sample_offset_end) // 2
        
        logger.debug(f"End Sample (Global Index): {end_sample}")
        
        return end_sample

    # Test record parameters
    record_params = {
        'TRS1007': {'sweep_offset': 78, 'sweep_end_min': 48, 'sweep_end_max': 52, 'sweep_start_detect': 0},
        'TRS1005': {'sweep_offset': 32, 'sweep_end_min': 26, 'sweep_end_max': 34, 'sweep_start_detect': 1},
        'STR100': {'sweep_offset': 74, 'sweep_end_min': 64, 'sweep_end_max': 66, 'sweep_start_detect': 0},
        'STR120': {'sweep_offset': 56, 'sweep_end_min': 45, 'sweep_end_max': 50, 'sweep_start_detect': 0},
        'STR130': {'sweep_offset': 80, 'sweep_end_min': 63, 'sweep_end_max': 67, 'sweep_start_detect': 0},
        'STR170': {'sweep_offset': 72, 'sweep_end_min': 63, 'sweep_end_max': 67, 'sweep_start_detect': 0},
        'QR2009': {'sweep_offset': 78, 'sweep_end_min': 48, 'sweep_end_max': 52, 'sweep_start_detect': 0},
        'QR2010': {'sweep_offset': 22, 'sweep_end_min': 15, 'sweep_end_max': 18, 'sweep_start_detect': 0},
        'XG7001': {'sweep_offset': 78, 'sweep_end_min': 48, 'sweep_end_max': 52, 'sweep_start_detect': 0},
        'XG7002': {'sweep_offset': 63, 'sweep_end_min': 26, 'sweep_end_max': 30, 'sweep_start_detect': 1},
        'XG7005': {'sweep_offset': 76, 'sweep_end_min': 48, 'sweep_end_max': 52, 'sweep_start_detect': 0},
	    'DIN45543': {'sweep_offset': 78, 'sweep_end_min': 48, 'sweep_end_max': 52, 'sweep_start_detect': 0},
	    'ИЗМ33С0327': {'sweep_offset': 58, 'sweep_end_min': 48, 'sweep_end_max': 52, 'sweep_start_detect': 0},
        'SFC-TR100': {'sweep_offset': 80, 'sweep_end_min': 43, 'sweep_end_max': 47, 'sweep_start_detect': 0},
    }

    if test_record.upper() not in record_params:
        raise ValueError("Invalid test record.")

    params = record_params[test_record.upper()]

    left = signal[:, 0]
    right = signal[:, 1]

    logger.info(f"Test Record: {test_record}")

    # Find end of left pilot tone / start of sweep using Hilbert method
    # Note: find_burst_bounds_hilbert does its own filtering
    _, start_left_sweep = find_burst_bounds(left, Fs, tone_freq=1000, threshold=0.3)

    if params['sweep_start_detect'] == 1:
        # For test records where sweep starts several seconds after pilot ends
        # Look for energy rise at 1kHz (sweep start), not another sustained tone
        sample_offset = start_left_sweep + Fs  # Start searching 1s after pilot ends
        start_left_sweep = sample_offset + find_sweep_start(left[sample_offset:], Fs, search_duration=10.0, threshold=0.2)
    else:
        # Short gap records - skip 35ms of silence
        start_left_sweep = start_left_sweep + int(0.035 * Fs)

    logger.info(f"Start of Left Sweep: {start_left_sweep}")

    # Find end of right pilot tone / start of sweep
    sample_offset = start_left_sweep + int(Fs * params['sweep_offset'])
    _, start_right_sweep = sample_offset + find_burst_bounds(right[sample_offset:], Fs, tone_freq=1000, threshold=0.3)

    if params['sweep_start_detect'] == 1:
        # Same for right channel
        sample_offset = start_right_sweep + Fs
        start_right_sweep = sample_offset + find_sweep_start(right[sample_offset:], Fs, search_duration=10.0, threshold=0.2)
    else:
        # Short gap records - skip 35ms of silence
        start_right_sweep = start_right_sweep + int(0.035 * Fs)

    logger.info(f"Start of Right Sweep: {start_right_sweep}")

    # Find end of left sweep using Hilbert method
    # Automatically detects end for sweeps ending 10kHz-75kHz
    end_left_sweep = find_end_of_sweep(
        start_left_sweep, 
        params['sweep_end_min'], 
        params['sweep_end_max'], 
        left,
        Fs
    )
    logger.info(f"End of Left Sweep: {end_left_sweep}")

    # Find end of right sweep
    end_right_sweep = find_end_of_sweep(
        start_right_sweep, 
        params['sweep_end_min'], 
        params['sweep_end_max'], 
        right,
        Fs
    )
    logger.info(f"End of Right Sweep: {end_right_sweep}")

    logger.info(f"Left Sweep Duration: {(end_left_sweep-start_left_sweep)/Fs:.4f}")
    logger.info(f"Right Sweep Duration: {(end_right_sweep-start_right_sweep)/Fs:.4f}")

    left_slice = np.column_stack((left[start_left_sweep:end_left_sweep], right[start_left_sweep:end_left_sweep]))
    right_slice = np.column_stack((right[start_right_sweep:end_right_sweep], left[start_right_sweep:end_right_sweep]))

    logger.info(f"Sweep extraction completed.")

    return left_slice, right_slice


def ordersignal(signal, Fs):
    F = int(Fs/100)
    win = ft_window(F)

    if len(signal.shape) == 1: # if mono signal
        signal = np.expand_dims(signal, axis=1)

    y = abs(np.fft.rfft(signal[0:F,0]*win))
    minf = np.argmax(y)
    y = abs(np.fft.rfft(signal[-F:,0]*win))
    maxf = np.argmax(y)
                      
    if maxf < minf:
        maxf,minf = minf,maxf
        signal = np.flipud(signal)
 
    return signal, minf, maxf


def _sweep(block, channel):
    """
    A sweep, from a block of samples by channels: the first column carries the sweep and
    the second, if there is one, is the other channel.
    """
    if block.ndim == 1:
        block = np.expand_dims(block, axis=1)
    return {"signal": block[:, 0],
            "crosstalk": block[:, 1] if block.shape[1] > 1 else None,
            "channel": channel}


def extract_sweeps(audio, Fs, file_settings=None):
    """
    Turn a file's audio into its sweeps.

    A "recording" gives two sweeps, left then right, found by find_sweeps.
    A "sweep" file gives one: the file as it is.
    The first sweep is turned round if it runs downward.

    In:  audio, Fs - as resample_and_equalize returns them. file_settings - see FILE_DEFAULTS.
    Out: a list of sweeps (see the top of this file). channel is None for a "sweep" file.
    """
    file_settings = _settings(file_settings, FILE_DEFAULTS)

    if file_settings["kind"] == "recording":
        logger.info(f"Extracting sweeps from audio file...")
        first, second = find_sweeps(audio, Fs, file_settings["test_record"])
    else:
        first, second = audio, None

    first, minf, maxf = ordersignal(first, Fs)

    logger.info(f"Raw sweep from {minf * 100:.0f}Hz to {maxf * 100:.0f}Hz")

    if second is None:
        return [_sweep(first, None)]
    return [_sweep(first, "L"), _sweep(second, "R")]


# ---------------------------------------------------------------------------
# The analysis
# ---------------------------------------------------------------------------

CURVE_NAMES = ("response", "crosstalk", "h2", "h3")

# The analysis goes over a sweep once per band. In each band the windows are 1/step seconds
# long, so a window's spectrum has one line every `step` Hz, and only windows whose strongest
# line lies from `first` to `last` are kept. `offset` is taken off the band's levels, in dB,
# to put the bands at one level: a longer window reads higher.
BANDS = (
    {"first": 20,   "last": 45,    "step": 5,   "offset": 26.03},
    {"first": 50,   "last": 90,    "step": 10,  "offset": 19.995},
    {"first": 100,  "last": 980,   "step": 20,  "offset": 13.99},
    {"first": 1000, "last": 50000, "step": 100, "offset": 0},
)

TOO_FEW_POINTS = ("This file does not look like a sweep: "
                  "the analysis found too few frequency points to draw a curve.")


def ft_window(n):
    a0, a1, a2, a3, a4 = 0.21557895, 0.41663158, 0.277263158, 0.083578947, 0.006947368
    x = np.arange(n)
    w = (a0 - a1*np.cos(2*np.pi*x/(n-1)) + a2*np.cos(4*np.pi*x/(n-1)) - 
         a3*np.cos(6*np.pi*x/(n-1)) + a4*np.cos(8*np.pi*x/(n-1)))
    return w


def measure_windows(sweep, Fs, step):
    """
    Walk a sweep in back-to-back windows and measure each one.

    A window is Fs / step samples long. For each: its strongest line, that line's level,
    the other channel's level at the same line, and the levels of the 2nd and 3rd harmonics
    (the strongest line within two of twice, and of three times, the strongest line).
    Nothing is left out and nothing is averaged here.

    In:  sweep - see the top of this file. Fs - its rate. step - the band's step, Hz.
    Out: one row per window, in time order, as columns of equal length:
         {"start": the window's first sample,
          "line": its strongest line (times step is its frequency in Hz),
          "response", "crosstalk", "h2", "h3": the four levels, as amplitudes, not dB}
         A level is nan where there is none: crosstalk for a mono sweep, and a harmonic
         that lies beyond the spectrum's top.
    """
    F = int(Fs/step)
    win = ft_window(F)
    signal, crosstalk = sweep["signal"], sweep["crosstalk"]

    rows = {"start": [], "line": [], "response": [], "crosstalk": [], "h2": [], "h3": []}

    for x in range(0, signal.shape[0] - F,F):

        y0 = abs(np.fft.rfft(signal[x:x + F] * win))
        f0 = np.argmax(y0) #use largest bin

        # f0 >= 1: at line 0 there is nothing below to search.
        amp2h = amp3h = ampx = np.nan
        if 2*f0<F/2-2 and f0 >= 1:
            f2 = np.argmax(y0[(2*f0)-2:(2*f0)+2])
            amp2h = y0[2*f0-2+f2]
        if 3*f0<F/2-2 and f0 >= 1:
            f3 = np.argmax(y0[(3*f0)-2:(3*f0)+2])
            amp3h = y0[3*f0-2+f3]

        if crosstalk is not None: # Process second channel if stereo
            y1 = abs(np.fft.rfft(crosstalk[x:x + F] * win))
            ampx = y1[f0]

        rows["start"].append(x)
        rows["line"].append(f0)
        rows["response"].append(y0[f0])
        rows["crosstalk"].append(ampx)
        rows["h2"].append(amp2h)
        rows["h3"].append(amp3h)

    return {"start": np.array(rows["start"], dtype=np.int64),
            "line": np.array(rows["line"], dtype=np.int64),
            **{name: np.array(rows[name], dtype=float) for name in CURVE_NAMES}}


def bin_and_average(f, a, minf, maxf, fstep):
    # Ensure inputs are NumPy arrays
    f, a = np.array(f), np.array(a)

    bins = np.arange(minf, maxf + fstep, fstep)  # Define bin edges
    indices = np.digitize(f, bins) - 1  # Find the bin index for each frequency
    f_out, a_out = [], []

    for i, bin_center in enumerate(bins):
        mask = (indices == i)
        if np.any(mask):
            f_out.append(bin_center)
            a_out.append(20 * np.log10(np.mean(a[mask])))

    return f_out, a_out


def average_by_frequency(rows, band):
    """
    Turn one band's rows into its four curves.

    Only windows whose strongest line lies inside the band are used. The windows that
    landed on each frequency are averaged, in time order, and the band's offset taken off.
    The band's own first and last frequencies count, for the harmonics as for the response.

    In:  rows - from measure_windows, at the band's step. band - one of BANDS.
    Out: a dict, curve name -> (frequencies, levels in dB)
    """
    first, last, step = band["first"], band["last"], band["step"]
    inside = (rows["line"] >= first/step) & (rows["line"] <= last/step)

    curves = {}
    for name in CURVE_NAMES:
        use = inside & ~np.isnan(rows[name])
        f, a = bin_and_average(rows["line"][use] * step, rows[name][use], first, last, step)
        curves[name] = (f, [amp - band["offset"] for amp in a])
    return curves


def analyze_sweep(sweep, Fs, file_settings=None, sample_rate=None):
    """
    Analyze one sweep into its four curves.

    In:  sweep - one of extract_sweeps's. Fs - its rate.
         file_settings - see FILE_DEFAULTS.
         sample_rate - the file's own rate, before any resampling, for the measurement.
    Out: one measurement (see the top of this file). Its curves carry the record's own
         correction when it has one (the STR-100's), and nothing after that:
         no smoothing, no normalizing.
    """
    file_settings = _settings(file_settings, FILE_DEFAULTS)

    curves = {name: ([], []) for name in CURVE_NAMES}
    for band in BANDS:
        rows = measure_windows(sweep, Fs, band["step"])
        for name, (f, a) in average_by_frequency(rows, band).items():
            curves[name][0].extend(f)
            curves[name][1].extend(a)

    record = record_of(file_settings["test_record"])
    if record and record.get("curve_correction"):
        for f, a in curves.values():
            record["curve_correction"](f, a)

    measurement = {
        "id": file_settings["id"],
        "label": file_settings["label"],
        "file_name": file_settings["name"],
        "channel": sweep["channel"],
        "sample_rate": sample_rate if sample_rate is not None else Fs,
        "test_record": file_settings["test_record"],
        "extracted": file_settings["kind"] == "recording",
        **{name: {"f": np.asarray(f).tolist(), "db": np.asarray(a, dtype=float).tolist()}
           for name, (f, a) in curves.items()},
    }

    # A curve too short to smooth means the file is not a sweep. Say so now.
    fewest = fewest_points_to_smooth(SETTINGS_DEFAULTS)
    for name in CURVE_NAMES:
        count = len(measurement[name]["db"])
        if (name != "crosstalk" or count > 0) and count < fewest:
            raise ValueError(TOO_FEW_POINTS)

    return measurement


# ---------------------------------------------------------------------------
# The steps for one file. Their order is written here and nowhere else.
# ---------------------------------------------------------------------------

def analysis_steps(source, file_settings=None):
    """
    Read a file, find its sweeps, and analyze each: as a sequence that names each step
    just before doing it, so that a page can show where the work has got to.

    It is a generator. Each value it gives is a step's name, to show as it is; what it
    returns at the end is the list of measurements. It lets go of the file's bytes once
    they are read, and of the whole file's audio once the sweeps are out of it.

    In:  source - bytes, path or open file. file_settings - see FILE_DEFAULTS.
    Out: step names, then (as the generator's return value) a list of measurements:
         two (left, then right) for a "recording", one for a "sweep".
    """
    file_settings = _settings(file_settings, FILE_DEFAULTS)

    yield "Reading file"
    audio, sample_rate = read_wav(source)
    del source

    if sample_rate < 96000:
        yield "Resampling to 96 kHz"
    audio, Fs = resample_and_equalize(audio, sample_rate, file_settings)

    if file_settings["kind"] == "recording":
        yield "Finding sweeps"
    sweeps = extract_sweeps(audio, Fs, file_settings)
    del audio

    measurements = []
    for sweep in sweeps:
        yield {"L": "Analyzing left", "R": "Analyzing right"}.get(sweep["channel"], "Analyzing")
        measurements.append(analyze_sweep(sweep, Fs, file_settings, sample_rate))
    return measurements


def analyze_file(source, file_settings=None):
    """
    Read a file, find its sweeps, and analyze each: analysis_steps, run straight through.

    In:  source - bytes, path or open file. file_settings - see FILE_DEFAULTS.
    Out: a list of measurements: two (left, then right) for a "recording", one for a "sweep".
    """
    steps = analysis_steps(source, file_settings)
    while True:
        try:
            next(steps)
        except StopIteration as done:
            return done.value


# ---------------------------------------------------------------------------
# Trimming to the range, smoothing, normalizing
# ---------------------------------------------------------------------------

RANGE_TOO_NARROW = ("The frequency range is too narrow to smooth. Widen the start or end frequency "
                    "so that it holds at least 13 points of the response.")


def _plot_settings(settings, measurements):
    """
    Plot settings as a dict with the defaults filled in, and with an end frequency of
    "record" replaced by the end frequency of the first measurement's record.
    """
    settings = _settings(settings, SETTINGS_DEFAULTS)
    if settings["end_f"] == "record":
        record = record_of(measurements[0]["test_record"]) if len(measurements) > 0 else None
        if record is None:
            raise ValueError("Invalid test record.")
        settings = {**settings, "end_f": record["end_f"]}
    return settings


def slice_frequency_range(freq_array, amp_array, start_f=None, end_f=None):
    """Cut one curve to start_f..end_f, taking the nearest points on its own frequency list."""
    # Handle start
    if not start_f:  # Catches None, "", 0, etc.
        idx_min = 0
    else:
        idx_min = find_nearest(freq_array, float(start_f))

    # Handle end
    if not end_f:
        idx_max = len(freq_array) - 1
    else:
        idx_max = find_nearest(freq_array, float(end_f))

    # Ensure proper order
    if idx_min > idx_max:
        idx_min, idx_max = idx_max, idx_min

    return freq_array[idx_min:idx_max+1], amp_array[idx_min:idx_max+1]


def hides_below_1k(settings):
    """Whenever smoothing is heavier than today's 0.5, everything below 1 kHz is hidden."""
    return _settings(settings, SETTINGS_DEFAULTS)["smoothing"] < 0.5


def trim_to_range(measurement, settings):
    """
    The four curves of one measurement, trimmed to the frequency range of interest.
    Nothing here is smoothed yet.

    The range is start_f..end_f, each curve cut at the nearest points on its own frequency
    list. When below 1 kHz is hidden, everything below 1 kHz is dropped as well.

    Out: a dict, curve name -> (frequencies, levels)
    """
    curves = {}
    for name in CURVE_NAMES:
        f, a = measurement[name]["f"], measurement[name]["db"]
        if hides_below_1k(settings):
            i = int(np.searchsorted(f, 1000))
            f, a = f[i:], a[i:]
        curves[name] = slice_frequency_range(f, a, settings["start_f"], settings["end_f"])
    return curves


def _smoothing_filter(settings):
    return iirfilter(settings["smoothing_order"], settings["smoothing"], btype='lowpass', output='sos')  # Low-pass filter


def fewest_points_to_smooth(settings):
    """
    The fewest points a curve needs before the smoothing filter can run along it.

    The filter is run forward and back, and pads each end of the curve with a mirror image
    of the curve itself; the curve has to be longer than that padding. For the usual
    third-order filter the padding is 12 points, so a curve needs 13.
    """
    sos = _smoothing_filter(settings)
    padding = 3 * (2 * len(sos) + 1 - min((sos[:, 2] == 0).sum(), (sos[:, 5] == 0).sum()))
    return int(padding) + 1


def smooth(levels, settings):
    """
    Run the smoothing filter along one curve's levels. This is the one place it is run.

    Out: the smoothed levels, or None when the curve has too few points for the filter
         (see fewest_points_to_smooth).
    """
    if len(levels) < fewest_points_to_smooth(settings):
        return None
    return sosfiltfilt(_smoothing_filter(settings), levels)


def _trim_and_smooth(measurement, settings):
    """
    The four curves of one measurement, trimmed to the frequency range of interest and
    then smoothed. Each curve is smoothed once, here.

    The trim comes first, so that only points inside the range are smoothed and a stray
    point outside it cannot shape what is shown. (A click before the sweep, or noise after
    it, is filed by the analysis as a point at whatever frequency it peaks at. Smoothing
    the whole curve and trimming afterwards let such points pull the curve's ends about.)

    A response with too few points inside the range to smooth stops with a plain message.
    Any other curve with too few is left unsmoothed.

    Out: a dict, curve name -> (frequencies, levels)
    """
    curves = {}
    for name, (f, a) in trim_to_range(measurement, settings).items():
        if len(a) > 0:
            smoothed = smooth(a, settings)
            if smoothed is None and name == "response":
                raise ValueError(RANGE_TOO_NARROW)
            a = smoothed if smoothed is not None else np.asarray(a, dtype=float)
        elif name == "response":
            raise ValueError(RANGE_TOO_NARROW)
        curves[name] = (f, a)
    return curves


def normalize_level(measurement, settings=None, curves=None):
    """
    The level normalizing subtracts when this measurement sets it: its smoothed response
    at the point nearest the normalize frequency.

    When the normalize frequency lies outside the range of interest, the level is read
    from the whole response instead, so the curves keep their level against that frequency.

    In:  one measurement; settings - see SETTINGS_DEFAULTS;
         curves - the measurement's curves already trimmed and smoothed, if the caller has them.
    Out: a number, in dB.
    """
    settings = _plot_settings(settings, [measurement])
    normalize = settings["normalize"]
    if curves is None:
        curves = _trim_and_smooth(measurement, settings)
    fout, aout = curves["response"]
    if not (fout[0] <= normalize <= fout[-1]) and (settings["start_f"] or settings["end_f"]):
        whole = {**settings, "start_f": None, "end_f": None}
        fout, levels = trim_to_range(measurement, whole)["response"]
        aout = smooth(levels, whole)
        if aout is None:
            raise ValueError(RANGE_TOO_NARROW)
    i = find_nearest(fout, normalize)
    return float(aout[i])


def normalize_levels(measurements, settings=None, curves=None):
    """
    The level to subtract from each measurement, by the normalizing mode.

    "balance":    a recording's left response sets the level for both of its channels,
                  so the right keeps its level against the left.
    "same_point": each response sets its own level, so every response reads 0 dB.
    "reference":  one chosen response (settings["reference"], an index into measurements)
                  sets the level for all, so all keep their level against it.

    In:  a list of measurements; settings - see SETTINGS_DEFAULTS;
         curves - each measurement's curves already trimmed and smoothed, if the caller has them.
    Out: a list of numbers, one per measurement.
    """
    settings = _plot_settings(settings, measurements)
    mode = settings["normalize_mode"]
    if curves is None:
        curves = [None] * len(measurements)
    own = [normalize_level(measurement, settings, done) for measurement, done in zip(measurements, curves)]

    if mode == "same_point":
        return own
    if mode == "reference":
        return [own[settings["reference"]]] * len(measurements)
    if mode == "balance":
        left = {measurement["id"]: level for measurement, level in zip(measurements, own) if measurement["channel"] == "L"}
        return [left.get(measurement["id"], level) if measurement["channel"] == "R" else level
                for measurement, level in zip(measurements, own)]
    raise ValueError(f"Unknown normalizing mode: {mode}")


def trim_smooth_normalize(measurements, settings=None):
    """
    Make measurements' curves ready to draw: trim them to the range, smooth, subtract the level.

    Each curve is trimmed and smoothed once, and that one set is used both to work out the
    levels and to give the result.

    In:  a list of measurements; settings - see SETTINGS_DEFAULTS.
    Out: a list in the same order: each measurement with its four curves finished, plus
         "level", the number that was subtracted.
    """
    settings = _plot_settings(settings, measurements)
    curves = [_trim_and_smooth(measurement, settings) for measurement in measurements]
    levels = normalize_levels(measurements, settings, curves)

    finished = []
    for measurement, own, level in zip(measurements, curves, levels):
        done = {key: value for key, value in measurement.items() if key not in CURVE_NAMES}
        done["level"] = level
        for name in CURVE_NAMES:
            f, a = own[name]
            done[name] = {"f": f, "db": [x - level for x in a] if len(a) > 0 else []}
        finished.append(done)
    return finished


def plus_minus_db(finished, settings=None):
    """
    The +/- dB figures: the response's highest and lowest points inside the plotted
    range, measured from its value at the normalize frequency, rounded.

    In:  one finished result; settings - see SETTINGS_DEFAULTS.
    Out: (plus, minus), both positive numbers.
    """
    settings = _settings(settings, SETTINGS_DEFAULTS)
    fo, ao = finished["response"]["f"], np.asarray(finished["response"]["db"])
    NORMALIZE, ROUND_LEVEL = settings["normalize"], settings["round_level"]

    deltaadj = ao[find_nearest(fo, NORMALIZE)]
    deltah = round((max(ao - deltaadj)), ROUND_LEVEL)
    deltal = abs(round((min(ao - deltaadj)), ROUND_LEVEL))
    return deltah, deltal


# ---------------------------------------------------------------------------
# CSV
# ---------------------------------------------------------------------------

def csv_text(finished):
    """
    One finished measurement as CSV text.

    Every value is on the row of the frequency it was measured at, with a blank where
    a curve has no point at that frequency. (The harmonic curves have fewer points
    than the response.)

    In:  one finished measurement.
    Out: text with the columns Frequency, Amplitude, Crosstalk, 2nd Harmonic, 3rd Harmonic.
         Frequency is a whole number; levels have two decimals. A level that rounds to
         zero is written 0.00, never -0.00.
    """
    import csv
    from io import StringIO

    curves = [finished[name] for name in CURVE_NAMES]
    freqs = np.unique(np.concatenate([np.asarray(curve["f"], dtype=float) for curve in curves]))

    columns = [np.char.mod('%d', freqs.astype(np.int64))]
    for curve in curves:
        column = np.full(len(freqs), '', dtype=object)
        if len(curve["f"]) > 0:
            rows = np.searchsorted(freqs, np.asarray(curve["f"], dtype=float))
            levels = np.char.mod('%.2f', np.asarray(curve["db"], dtype=float))
            column[rows] = np.where(levels == '-0.00', '0.00', levels)
        columns.append(column)

    csv_buffer = StringIO()
    writer = csv.writer(csv_buffer)
    writer.writerow(['Frequency', 'Amplitude', 'Crosstalk', '2nd Harmonic', '3rd Harmonic'])
    writer.writerows(zip(*columns))

    csv_data = csv_buffer.getvalue()
    csv_buffer.close()

    return csv_data


# ---------------------------------------------------------------------------
# Drawing. matplotlib is imported only inside these functions.
# ---------------------------------------------------------------------------

def align_yaxis(ax1, ax2):
    y_lims = np.array([ax.get_ylim() for ax in [ax1, ax2]])

    # force 0 to appear on both axes, comment if don't need
    y_lims[:, 0] = y_lims[:, 0].clip(None, 0)
    y_lims[:, 1] = y_lims[:, 1].clip(0, None)

    # normalize both axes
    y_mags = (y_lims[:,1] - y_lims[:,0]).reshape(len(y_lims),1)
    y_lims_normalized = y_lims / y_mags

    # find combined range
    y_new_lims_normalized = np.array([np.min(y_lims_normalized), np.max(y_lims_normalized)])

    # denormalize combined range to get new axes
    new_lim1, new_lim2 = y_new_lims_normalized * y_mags
    return new_lim1, new_lim2


def format_freq(x, pos):
    """Format frequency values with k notation for tick labels"""
    if x == 0:
        return '0'
    elif x >= 1000:
        # Format with k suffix, remove trailing zeros and decimal point
        return f'{x/1000:.10g}k'.rstrip('0').rstrip('.')
    else:
        return f'{x:.10g}'


def _legend_handler():
    """The legend entry that shows a blue line over a red one."""
    import matplotlib.pyplot as plt
    from matplotlib.legend_handler import HandlerBase

    class AnyObjectHandler(HandlerBase):
        def create_artists(self, legend, orig_handle,
                           x0, y0, width, height, fontsize, trans):

            l1 = plt.Line2D([x0,y0+width], [0.7*height,0.7*height],
                               color=orig_handle[0], linestyle=orig_handle[1])

            l2 = plt.Line2D([x0,y0+width], [0.3*height,0.3*height],
                               color=orig_handle[2], linestyle=orig_handle[3])
            return [l1, l2]

    return AnyObjectHandler


def stamp_text(now):
    """The stamp in the plot's lower left corner."""
    return "sjplot.com" + "\n" + "ver. " + __version__  + "\n" + \
        now.strftime("%b %d, %Y %H:%M")


def draw_standard(finished, settings=None, now=None, stamp=None):
    """
    Draw a standard plot, in one of the five styles.

    In:  finished - a list of one or two finished results (from trim_smooth_normalize).
         The first is drawn blue, the second red.
         settings - see SETTINGS_DEFAULTS.
         now - the date and time for the stamp; the current time if not given.
         stamp - the stamp's whole text, replacing the usual one.
    Out: a matplotlib figure. Save it with figure_png, then close it with close_figure.
    """
    import matplotlib.pyplot as plt
    from matplotlib.offsetbox import AnchoredText
    from matplotlib.gridspec import GridSpec
    from matplotlib.ticker import FuncFormatter

    AnyObjectHandler = _legend_handler()

    settings = _settings(settings, SETTINGS_DEFAULTS)

    PLOT_INFO = settings["plot_info"]
    EQUIP_INFO = settings["equip_info"]
    AUTHOR = settings["author"]
    PLOT_STYLE = settings["plot_style"]
    NORMALIZE = settings["normalize"]
    FILE0NORM = 1 if settings["normalize_mode"] == "same_point" else 0
    START_F = settings["start_f"]
    END_F = settings["end_f"]
    OVERRIDE_Y_LIMIT = 1 if settings["override_y_limit_value"] else False
    OVERRIDE_Y_LIMIT_VALUE = settings["override_y_limit_value"]
    # The name of a second file given on the command line. There is no command line
    # now, so it is never set, as it never was on the page.
    INPUT_FILE_1 = ""

    # The first two finished results, under the names the style blocks use.
    fo0, ao0 = finished[0]["response"]["f"], finished[0]["response"]["db"]
    fox0, aox0 = finished[0]["crosstalk"]["f"], finished[0]["crosstalk"]["db"]
    fo2h0, ao2h0 = finished[0]["h2"]["f"], finished[0]["h2"]["db"]
    fo3h0, ao3h0 = finished[0]["h3"]["f"], finished[0]["h3"]["db"]
    deltah0, deltal0 = plus_minus_db(finished[0], settings)

    file1_data = len(finished) > 1
    if file1_data:
        fo1, ao1 = finished[1]["response"]["f"], finished[1]["response"]["db"]
        fox1, aox1 = finished[1]["crosstalk"]["f"], finished[1]["crosstalk"]["db"]
        fo2h1, ao2h1 = finished[1]["h2"]["f"], finished[1]["h2"]["db"]
        fo3h1, ao3h1 = finished[1]["h3"]["f"], finished[1]["h3"]["db"]
        deltah1, deltal1 = plus_minus_db(finished[1], settings)

    plt.rcParams["xtick.minor.visible"] =  True
    plt.rcParams["ytick.minor.visible"] =  True

    if PLOT_STYLE == 1:
        fig, axs = plt.subplots(1, 1, figsize=(14,6))
        axs = np.ravel([axs])

        axs[0].semilogx(fo0,ao0, color = '#0000ff', label = 'Freq Response')

        axs[0].semilogx(fo2h0,ao2h0,color = '#0080ff', label = '2ⁿᵈ Harmonic', alpha = 1, linewidth = 0.75)
        axs[0].semilogx(fo3h0,ao3h0,color = '#00dfff', label = '3ʳᵈ Harmonic', alpha = 1, linewidth = 0.75)

        axs[0].semilogx(fox0,aox0,color = '#0000ff', linestyle = (0, (3, 1, 1, 1)), label = 'Crosstalk')
 

        if file1_data:
            axs[0].semilogx(fo1,ao1, color = '#ff0000', label = 'Freq Response')

            axs[0].semilogx(fo2h1,ao2h1,color = '#ff8000', label = '2ⁿᵈ Harmonic', alpha = 1, linewidth = 0.75)
            axs[0].semilogx(fo3h1,ao3h1,color = '#ffdf00', label = '3ʳᵈ Harmonic', alpha = 1, linewidth = 0.75)

            axs[0].semilogx(fox1,aox1,color = '#ff0000', linestyle = (0, (3, 1, 1, 1)), label = 'Crosstalk')

            plt.legend([("#0000ff", "-", "#ff0000", "-"), ("#0000ff", (0, (3, 1, 1, 1)), "#ff0000", (0, (3, 1, 1, 1))),
                        ("#0080ff", "-", "#ff8000", "-"), ("#00dfff", "-", "#ffdf00", "-")],
                       ['Freq Response', 'Crosstalk', '2ⁿᵈ Harmonic', '3ʳᵈ Harmonic'],
                       handler_map={tuple: AnyObjectHandler()},loc=4)

            axs[0].set_ylim((min(chain(aox0, aox1)) -2), (max(chain(ao0, ao1)) +2))

        else:   
            plt.legend(loc=4)

        axs[0].set_ylabel("Amplitude (dB)")
        axs[0].set_xlabel("Frequency (Hz)")

        plt.autoscale(enable=True, axis='y')

        if OVERRIDE_Y_LIMIT == 1:
            axs[0].set_ylim(*OVERRIDE_Y_LIMIT_VALUE)
 

    if PLOT_STYLE == 2:
        fig, axs = plt.subplots(1, sharex=True, figsize=(14,6))
        axs = np.ravel([axs])
        axtwin = axs[0].twinx()

        axs[0].set_ylim(-5,5)


        if max(ao0) <7:
            axs[0].set_ylim(-25, 7)

        if max(ao0) < 4:
            axs[0].set_ylim(-25,5)
     
        if max(ao0) < 2:
            axs[0].set_ylim(-29,3)

        if max(ao0) < 0.5:
            axs[0].set_ylim(-30,2)


        if len(aox0) > 0:
            if INPUT_FILE_1:
                axs[0].set_ylim((min(chain(aox0, aox1)) -2), (max(chain(ao0, ao1)) +2))
            else:
                axs[0].set_ylim((min(aox0) -2), (max(ao0) +2))
 
        if OVERRIDE_Y_LIMIT == 1:
            axs[0].set_ylim(*OVERRIDE_Y_LIMIT)

 
        axs[0].semilogx(fo0,ao0, color = '#0000ff', label = 'Freq Response')

        axtwin.semilogx(fo2h0,ao2h0,color = '#0080ff', label = '2ⁿᵈ Harmonic', alpha = 1, linewidth = 0.75)
        axtwin.semilogx(fo3h0,ao3h0,color = '#00dfff', label = '3ʳᵈ Harmonic', alpha = 1, linewidth = 0.75)

        axs[0].semilogx(fox0,aox0,color = '#0000ff', linestyle = (0, (3, 1, 1, 1)), label = 'Crosstalk')
 
 
        if file1_data:
            axs[0].semilogx(fo1,ao1, color = '#ff0000', label = 'Freq Response')

            axtwin.semilogx(fo2h1,ao2h1,color = '#ff8000', label = '2ⁿᵈ Harmonic', alpha = 1, linewidth = 0.75)
            axtwin.semilogx(fo3h1,ao3h1,color = '#ffdf00', label = '3ʳᵈ Harmonic', alpha = 1, linewidth = 0.75)

            axs[0].semilogx(fox1,aox1,color = '#ff0000', linestyle = (0, (3, 1, 1, 1)), label = 'Crosstalk')

            plt.legend([("#0000ff", "-", "#ff0000", "-"), ("#0000ff", (0, (3, 1, 1, 1)), "#ff0000", (0, (3, 1, 1, 1))),
                        ("#0080ff", "-", "#ff8000", "-"), ("#00dfff", "-", "#ffdf00", "-")],
                       ['Freq Response', 'Crosstalk', '2ⁿᵈ Harmonic', '3ʳᵈ Harmonic'],
                       handler_map={tuple: AnyObjectHandler()},loc=4)

            if len(aox0) > 0  and len(aox1) > 0:
                axs[0].set_ylim((min(chain(aox0, aox1)) -2), (max(chain(ao0, ao1)) +2))

        else:
            lines1, labels1 = axs[0].get_legend_handles_labels()
            lines2, labels2 = axtwin.get_legend_handles_labels()
            plt.legend(lines1 + lines2, labels1 + labels2, loc=4)
     
        new_lim1, new_lim2 = align_yaxis(axs[0], axtwin)
        axs[0].set_ylim(new_lim1)
        axtwin.set_ylim(new_lim2)

        axs[0].set_ylabel("Amplitude (dB)")
        axtwin.set_ylabel("Distortion (dB)")
        axs[0].set_xlabel("Frequency (Hz)")


    if PLOT_STYLE == 3:
        fig, axs = plt.subplots(2, 1, sharex=True, figsize=(14,6))

        axs[0].set_ylim(-5,5)

        if INPUT_FILE_1:
            if (min(chain(ao0, ao1)) <-5) or (max(chain(ao0, ao1)) >5):
                axs[0].autoscale(enable=True, axis='y')
        elif (min(ao0) <-5) or (max(ao0) >5):
                axs[0].autoscale(enable=True, axis='y')

        if OVERRIDE_Y_LIMIT == 1:
            axs[0].set_ylim(*OVERRIDE_Y_LIMIT_VALUE)

        axs[0].semilogx(fo0,ao0,color = '#0000ff', label = 'Freq Response')
        axs[1].semilogx(fo2h0,ao2h0,color = '#0080ff', label = '2nd Harmonic')
        axs[1].semilogx(fo3h0,ao3h0,color = '#00dfff', label = '3rd Harmonic')


        if file1_data:
            axs[0].semilogx(fo1,ao1, color = '#ff0000', label = 'Freq Response')

            axs[1].semilogx(fo2h1,ao2h1,color = '#ff8000', label = '2ⁿᵈ Harmonic')
            axs[1].semilogx(fo3h1,ao3h1,color = '#ffdf00', label = '3ʳᵈ Harmonic')

            axs[0].legend([("#0000ff", "-", "#ff0000", "-"),],
                       ['Freq Response'],
                       handler_map={tuple: AnyObjectHandler()},loc=4)
     
            axs[1].legend([("#0080ff", "-", "#ff8000", "-"), ("#00dfff", "-", "#ffdf00", "-")],
                       ['2ⁿᵈ Harmonic', '3ʳᵈ Harmonic'],
                       handler_map={tuple: AnyObjectHandler()},loc=4)

        else:
            axs[0].legend(loc=4)
            axs[1].legend(loc=4)

        axs[0].set_ylabel("Amplitude (dB)")
        axs[1].set_ylabel("Distortion (dB)")
        axs[1].set_xlabel("Frequency (Hz)")


    if PLOT_STYLE == 4:
        fig, axs = plt.subplots(2, 1, sharex=True, figsize=(14,10))
        axtwin = axs[1].twinx()

        axs[0].set_ylim(-5,5)

        if max(ao0) <7:
            axs[1].set_ylim(-25, 7)

        if max(ao0) < 4:
            axs[1].set_ylim(-25,5)
     
        if max(ao0) < 2:
            axs[1].set_ylim(-29,3)

        if max(ao0) < 0.5:
            axs[1].set_ylim(-30,2)

        if len(aox0) > 0:
            if INPUT_FILE_1:
                axs[1].set_ylim((min(chain(aox0, aox1)) -2), (max(chain(ao0, ao1)) +2))
            else:
                axs[1].set_ylim((min(aox0) -2), (max(ao0) +2))
 
        if OVERRIDE_Y_LIMIT == 1:
            axs[1].set_ylim(*OVERRIDE_Y_LIMIT_VALUE)

 
        axs[1].semilogx(fo0,ao0, color = '#0000ff', label = 'Freq Response')

        axtwin.semilogx(fo2h0,ao2h0,color = '#0080ff', label = '2ⁿᵈ Harmonic', alpha = 1, linewidth = 0.75)
        axtwin.semilogx(fo3h0,ao3h0,color = '#00dfff', label = '3ʳᵈ Harmonic', alpha = 1, linewidth = 0.75)

        axs[1].semilogx(fox0,aox0,color = '#0000ff', linestyle = (0, (3, 1, 1, 1)), label = 'Crosstalk')
 
 
        if file1_data:
            axs[1].semilogx(fo1,ao1, color = '#ff0000', label = 'Freq Response')

            axtwin.semilogx(fo2h1,ao2h1,color = '#ff8000', label = '2ⁿᵈ Harmonic', alpha = 1, linewidth = 0.75)
            axtwin.semilogx(fo3h1,ao3h1,color = '#ffdf00', label = '3ʳᵈ Harmonic', alpha = 1, linewidth = 0.75)

            axs[1].semilogx(fox1,aox1,color = '#ff0000', linestyle = (0, (3, 1, 1, 1)), label = 'Crosstalk')

            plt.legend([("#0000ff", "-", "#ff0000", "-"), ("#0000ff", (0, (3, 1, 1, 1)), "#ff0000", (0, (3, 1, 1, 1))),
                        ("#0080ff", "-", "#ff8000", "-"), ("#00dfff", "-", "#ffdf00", "-")],
                       ['Freq Response', 'Crosstalk', '2ⁿᵈ Harmonic', '3ʳᵈ Harmonic'],
                       handler_map={tuple: AnyObjectHandler()},loc=4)

            if len(aox0) > 0  and len(aox1) > 0:
                axs[1].set_ylim((min(chain(aox0, aox1)) -2), (max(chain(ao0, ao1)) +2))

        else:
            lines1, labels1 = axs[1].get_legend_handles_labels()
            lines2, labels2 = axtwin.get_legend_handles_labels()
            plt.legend(lines1 + lines2, labels1 + labels2, loc=4)
     
        new_lim1, new_lim2 = align_yaxis(axs[1], axtwin)
        axs[1].set_ylim(new_lim1)
        axtwin.set_ylim(new_lim2)

        if file1_data:
            if (min(chain(ao0, ao1)) <-5) or (max(chain(ao0, ao1)) >5):
                axs[0].autoscale(enable=True, axis='y')
        elif (min(ao0) <-5) or (max(ao0) >5):
                axs[0].autoscale(enable=True, axis='y')

        if OVERRIDE_Y_LIMIT == 1:
            axs[0].set_ylim(*OVERRIDE_Y_LIMIT_VALUE)

        axs[0].semilogx(fo0,ao0,color = '#0000ff', label = 'Freq Response')
     
        if file1_data:
            axs[0].semilogx(fo1,ao1, color = '#ff0000', label = 'Freq Response')
            axs[0].legend([("#0000ff", "-", "#ff0000", "-"),],
                       ['Freq Response'],
                       handler_map={tuple: AnyObjectHandler()},loc=4)

        else:
            axs[0].legend(loc=4)     

        axs[0].set_ylabel("Amplitude (dB)")
        axs[1].set_ylabel("Amplitude (dB)")
        axtwin.set_ylabel("Distortion (dB)")
        axs[1].set_xlabel("Frequency (Hz)")

        gs = GridSpec(2, 1, height_ratios=[1, 2])
        axs[0].set_position(gs[0].get_position(fig))
        axs[1].set_position(gs[1].get_position(fig))

    if PLOT_STYLE == 5:
        fig, axs = plt.subplots(1, 1, figsize=(14,3))
        axs = np.ravel([axs])

        axs[0].set_ylim(-5,5)

        if file1_data:
            if (min(chain(ao0, ao1)) <-5) or (max(chain(ao0, ao1)) >5):
                axs[0].autoscale(enable=True, axis='y')
        elif (min(ao0) <-5) or (max(ao0) >5):
                axs[0].autoscale(enable=True, axis='y')

        if OVERRIDE_Y_LIMIT == 1:
            axs[0].set_ylim(*OVERRIDE_Y_LIMIT_VALUE)

        axs[0].semilogx(fo0,ao0,color = '#0000ff', label = 'Freq Response')
        
        if file1_data:
            axs[0].semilogx(fo1,ao1, color = '#ff0000', label = 'Freq Response')
            axs[0].legend([("#0000ff", "-", "#ff0000", "-"),],
                       ['Freq Response'],
                       handler_map={tuple: AnyObjectHandler()},loc=4)

        else:
            axs[0].legend(loc=4)
    
        axs[0].set_ylabel("Amplitude (dB)")
        axs[0].set_xlabel("Frequency (Hz)")


    for i, ax in enumerate(axs.flat):

        # Check if NORMALIZE is within the plot range
        in_range = True
        if START_F and START_F != "":
            if NORMALIZE < int(START_F):
                in_range = False
        if END_F and END_F != "":
            if NORMALIZE > int(END_F):
                in_range = False

        if in_range:
            if FILE0NORM == 0:
                if  not (PLOT_STYLE == 3 and i != 0):
                    ax.axline((NORMALIZE, 0), (NORMALIZE, 1), color = 'm', lw = 1)
            elif FILE0NORM == 1:
                if not (PLOT_STYLE == 3 and i != 0):
                    ax.plot(NORMALIZE, 0, marker = 'x', color = 'm')
        
        anchored_text = AnchoredText('SJ', 
                            frameon=False, borderpad=0, pad=0.03, 
                            loc=1, bbox_transform=plt.gca().transAxes,
                            prop={'color':'m','fontsize':25,'alpha':.4,
                            'style':'oblique'})
        ax.add_artist(anchored_text)
        
        ax.grid(True, which="major", axis="both", ls="-", color="black")
        ax.grid(True, which="minor", axis="both", ls="-", color="gainsboro")

        ax.set_xticks([0,20,50,100,500,1000,5000,10000,20000,50000,100000])
        #ax.set_xticklabels(['0','20','50','100','500','1k','5k','10k','20k','50k','100k'])


    bbox_args = dict(boxstyle="round", color='b', fc='w', ec='b', alpha=1, pad=.15)
    axs[0].annotate('+' + str(deltah0) + ', ' + u"\u2212" + str(deltal0) + ' dB',color = 'b',\
             xy=(fo0[0],(ao0[0]-1)), xycoords='data', \
             xytext=(-10, -20), textcoords='offset points', \
             ha="left", va="center", bbox=bbox_args)

    if file1_data:
        bbox_args = dict(boxstyle="round", color='b', fc='w', ec='r', alpha=1, pad=.15)
        axs[0].annotate('+' + str(deltah1) + ', ' + u"\u2212" + str(deltal1) + ' dB',color = 'r',\
                 xy=(fo0[0],(ao0[0]-1)), xycoords='data', \
                 xytext=(-10, -34.5), textcoords='offset points', \
                 ha="left", va="center", bbox=bbox_args)

    #plt.autoscale(enable=True, axis='x')

    for ax in axs.flat:
        # Get x-range from first line only (main frequency response)
        lines = ax.get_lines()
        if lines:
            x_data = lines[0].get_xdata()
            if len(x_data) > 0:
                xmin = np.min(x_data)
                xmax = np.max(x_data)
                if xmin > 0:  # Valid for log scale
                    log_xmin = np.log10(xmin)
                    log_xmax = np.log10(xmax)
                    log_range = log_xmax - log_xmin
                    margin_frac = 0.05  # 5% of range, as before
                    min_margin_decades = 0.02  # e.g., 0.1 decade (~26% margin for 1000-2000 Hz)
                    margin = max(margin_frac * log_range, min_margin_decades)
                    new_log_xmin = log_xmin - margin
                    new_log_xmax = log_xmax + margin
                    ax.set_xlim(10**new_log_xmin, 10**new_log_xmax)
                    actual_xlim = ax.get_xlim()
                    logger.debug(f"Actual xlim: ({actual_xlim[0]:.0f}, {actual_xlim[1]:.0f})")

        ax.xaxis.set_major_formatter(FuncFormatter(format_freq))
        
        # Check the axis range in decades (log scale)
        xlim = ax.get_xlim()
        if xlim[0] > 0:  # Avoid log(0)
            decades = np.log10(xlim[1] / xlim[0])
            
            # Get LogFormatter's minor_thresholds setting
            minor_fmt = ax.xaxis.get_minor_formatter()
            if hasattr(minor_fmt, 'minor_thresholds'):
                threshold = minor_fmt.minor_thresholds[0]  # Default is 2
                
                # If range is less than threshold decades, LogFormatter labels minors
                if decades < threshold:
                    ax.xaxis.set_minor_formatter(FuncFormatter(format_freq))


    axs[0].set_title(PLOT_INFO + "\n", fontsize=16)

    if now is None:
        now = datetime.now()

    # Position text below bottom axes using blended transform
    # This maintains horizontal position while placing vertically relative to axes
    bottom_ax = axs[-1] if isinstance(axs, np.ndarray) else axs
    
    # Calculate vertical position from axes bottom
    ax_height_inches = bottom_ax.get_position().height * fig.get_figheight()
    y_in_axes_coords = -0.6 / ax_height_inches
    
    # Use blended transform: figure x-coords (for layout) + axes y-coords (for bbox_inches='tight')
    from matplotlib.transforms import blended_transform_factory
    trans = blended_transform_factory(fig.transFigure, bottom_ax.transAxes)
    
    fig.text(0.125, y_in_axes_coords, EQUIP_INFO, alpha=.75, fontsize=10,
             ha='left', va='top', transform=trans)
    fig.text(0.9, y_in_axes_coords, AUTHOR, alpha=.75, fontsize=10,
             ha='right', va='top', transform=trans)

    if stamp is None:
        stamp = stamp_text(now)

    plt.figtext(.17, .118, stamp, fontsize=6)

    return fig


MATPLOTLIB_DEFAULT_COLORS = ('#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd',
                              '#8c564b', '#e377c2', '#7f7f7f', '#bcbd22', '#17becf')

CURVE_KIND_NAMES = {"response": "", "crosstalk": " xtalk", "h2": " 2h", "h3": " 3h"}


def comparison_labels(items, settings=None):
    """
    The legend label of each curve set in a comparison: the file's label, with "L" or
    "R" added when both channels of one recording are in the list, and "(ref)" on the
    reference when normalizing is in "reference" mode.

    In:  items - as draw_comparison takes. settings - see SETTINGS_DEFAULTS.
    Out: a list of labels, one per item.
    """
    settings = _settings(settings, SETTINGS_DEFAULTS)
    channels = {}
    for item in items:
        channels.setdefault(item.get("id"), set()).add(item.get("channel"))

    labels = []
    for index, item in enumerate(items):
        label = item.get("label") or item.get("file_name") or f"Curve {index + 1}"
        if item.get("channel") and {"L", "R"} <= channels[item.get("id")]:
            label += " " + item["channel"]
        if settings["normalize_mode"] == "reference" and index == settings["reference"]:
            label += " (ref)"
        labels.append(label)
    return labels


def draw_comparison(items, settings=None, now=None, stamp=None):
    """
    Draw a comparison of several curve sets on one plot.

    In:  items - a list of finished results (from trim_smooth_normalize), each with two more keys:
             "color": a number; the set is drawn in matplotlib's default color of
                       that number (the eleventh repeats the first),
             "show":   which of its curves to draw, from "response", "crosstalk",
                       "h2", "h3".
         settings - see SETTINGS_DEFAULTS. now, stamp - as draw_standard.
    Out: a matplotlib figure. Save it with figure_png, then close it with close_figure.

    Harmonics go on a second axis at the right only when a response is also drawn.

    settings["view"], when given, is the region to draw: the axes take its ranges as they
    are, in place of the ranges worked out from the curves.
    """
    import matplotlib.pyplot as plt
    from matplotlib.offsetbox import AnchoredText
    from matplotlib.ticker import FuncFormatter
    from matplotlib.transforms import blended_transform_factory

    settings = _settings(settings, SETTINGS_DEFAULTS)
    NORMALIZE = settings["normalize"]
    START_F = settings["start_f"]
    END_F = settings["end_f"]

    plt.rcParams["xtick.minor.visible"] =  True
    plt.rcParams["ytick.minor.visible"] =  True

    fig, ax = plt.subplots(1, 1, figsize=(14,6))

    def shown(item, name):
        return name in item.get("show", ("response",)) and len(item[name]["f"]) > 0

    any_response = any(shown(item, "response") for item in items)
    any_crosstalk = any(shown(item, "crosstalk") for item in items)
    any_harmonic = any(shown(item, "h2") or shown(item, "h3") for item in items)

    # Harmonics get their own axis only when drawn together with a response.
    axtwin = ax.twinx() if (any_harmonic and any_response) else None
    harmonic_ax = axtwin if axtwin is not None else ax

    labels = comparison_labels(items, settings)
    lines = {"response": {"ax": ax},
             "crosstalk": {"ax": ax, "linestyle": (0, (3, 1, 1, 1))},
             "h2": {"ax": harmonic_ax, "linewidth": 0.75},
             "h3": {"ax": harmonic_ax, "linewidth": 0.75, "alpha": 0.7}}

    handles, handle_labels = [], []
    x_low, x_high = [], []
    response_low, response_high = [], []
    for item, label in zip(items, labels):
        color = MATPLOTLIB_DEFAULT_COLORS[int(item.get("color", 0)) % 10]
        first = True
        for name in CURVE_NAMES:
            if not shown(item, name):
                continue
            style = dict(lines[name])
            target = style.pop("ax")
            line, = target.semilogx(item[name]["f"], item[name]["db"], color=color, **style)
            x_low.append(np.min(item[name]["f"]))
            x_high.append(np.max(item[name]["f"]))
            if name == "response":
                response_low.append(np.min(item[name]["db"]))
                response_high.append(np.max(item[name]["db"]))
            # One legend entry per curve set, on its first line drawn.
            if first:
                handles.append(line)
                handle_labels.append(label + CURVE_KIND_NAMES[name])
                first = False

    # Y axis: +/-5 dB; automatic if a response goes outside it, or if crosstalk
    # (or harmonics with no response) is on the main axis.
    ax.set_ylim(-5,5)
    outside = any_response and (min(response_low) < -5 or max(response_high) > 5)
    if outside or any_crosstalk or (any_harmonic and axtwin is None):
        ax.autoscale(enable=True, axis='y')

    # A region to draw replaces the ranges worked out above.
    view = settings["view"] or {}
    if view.get("y"):
        ax.set_ylim(*view["y"])

    if axtwin is not None:
        if view.get("y2"):
            axtwin.set_ylim(*view["y2"])
        elif not view.get("y"):
            new_lim1, new_lim2 = align_yaxis(ax, axtwin)
            ax.set_ylim(new_lim1)
            axtwin.set_ylim(new_lim2)
        axtwin.set_ylabel("Distortion (dB)")

    ax.set_ylabel("Amplitude (dB)" if (any_response or any_crosstalk or not any_harmonic) else "Distortion (dB)")
    ax.set_xlabel("Frequency (Hz)")

    if handles:
        (axtwin if axtwin is not None else ax).legend(handles, handle_labels, loc=8, ncol=10)

    # Check if NORMALIZE is within the plot range
    in_range = True
    if START_F and START_F != "":
        if NORMALIZE < int(START_F):
            in_range = False
    if END_F and END_F != "":
        if NORMALIZE > int(END_F):
            in_range = False
    if hides_below_1k(settings) and NORMALIZE < 1000:
        in_range = False

    if in_range:
        if settings["normalize_mode"] == "same_point":
            ax.plot(NORMALIZE, 0, marker = 'x', color = 'm')
        else:
            ax.axline((NORMALIZE, 0), (NORMALIZE, 1), color = 'm', lw = 1)

    anchored_text = AnchoredText('SJ',
                        frameon=False, borderpad=0, pad=0.03,
                        loc=1, bbox_transform=ax.transAxes,
                        prop={'color':'m','fontsize':25,'alpha':.4,
                        'style':'oblique'})
    (axtwin if axtwin is not None else ax).add_artist(anchored_text)

    ax.grid(True, which="major", axis="both", ls="-", color="black")
    ax.grid(True, which="minor", axis="both", ls="-", color="gainsboro")

    ax.set_xticks([0,20,50,100,500,1000,5000,10000,20000,50000,100000])

    # X range: the region asked for, or everything drawn plus the standard plot's margin.
    if view.get("x"):
        ax.set_xlim(*view["x"])
    elif x_low:
        xmin, xmax = min(x_low), max(x_high)
        if xmin > 0:  # Valid for log scale
            log_xmin = np.log10(xmin)
            log_xmax = np.log10(xmax)
            log_range = log_xmax - log_xmin
            margin = max(0.05 * log_range, 0.02)
            ax.set_xlim(10**(log_xmin - margin), 10**(log_xmax + margin))

    ax.xaxis.set_major_formatter(FuncFormatter(format_freq))

    xlim = ax.get_xlim()
    if xlim[0] > 0:  # Avoid log(0)
        decades = np.log10(xlim[1] / xlim[0])
        minor_fmt = ax.xaxis.get_minor_formatter()
        if hasattr(minor_fmt, 'minor_thresholds'):
            if decades < minor_fmt.minor_thresholds[0]:
                ax.xaxis.set_minor_formatter(FuncFormatter(format_freq))

    ax.set_title(settings["plot_info"] + "\n", fontsize=16)

    if now is None:
        now = datetime.now()

    # Footer, placed as on a standard plot.
    ax_height_inches = ax.get_position().height * fig.get_figheight()
    y_in_axes_coords = -0.6 / ax_height_inches
    trans = blended_transform_factory(fig.transFigure, ax.transAxes)

    fig.text(0.125, y_in_axes_coords, settings["equip_info"], alpha=.75, fontsize=10,
             ha='left', va='top', transform=trans)
    fig.text(0.9, y_in_axes_coords, settings["author"], alpha=.75, fontsize=10,
             ha='right', va='top', transform=trans)

    if stamp is None:
        stamp = stamp_text(now)

    fig.text(.17, .118, stamp, fontsize=6)

    return fig


def comparison_plot(items, settings=None, now=None, stamp=None):
    """
    Draw a comparison and return its image.

    In:  items, settings, now, stamp - as draw_comparison.
    Out: {"png": the image's bytes}
    """
    fig = draw_comparison(items, settings, now=now, stamp=stamp)
    try:
        png = figure_png(fig)
    finally:
        close_figure(fig)
    return {"png": png}


def figure_png(fig):
    """
    In:  a figure from a draw function.
    Out: the PNG's bytes.
    """
    buf = io.BytesIO()
    fig.savefig(buf, format='png', dpi=192, bbox_inches='tight', pad_inches=.5)
    return buf.getvalue()


def figure_svg(fig):
    """
    The same figure as a vector drawing, for showing on a dark page.

    In:  a figure from a draw function.
    Out: the SVG's text.
    """
    buf = io.StringIO()
    fig.savefig(buf, format='svg', bbox_inches='tight', pad_inches=.5)
    return buf.getvalue()


def close_figure(fig):
    """Close a figure to free its memory."""
    import matplotlib.pyplot as plt
    plt.close(fig)


def standard_plot(results, settings=None, now=None, stamp=None):
    """
    Trim, smooth and normalize one or two measurements and draw them as a standard plot.

    In:  results - a list of one or two measurements. settings - see
         SETTINGS_DEFAULTS. now, stamp - as draw_standard.
    Out: {"png": the image's bytes,
          "svg": the same figure as a vector drawing (text),
          "csv": one CSV text per measurement,
          "plus_minus": one [plus, minus] pair per measurement}
    """
    settings = _plot_settings(settings, results)
    finished = trim_smooth_normalize(results, settings)
    fig = draw_standard(finished, settings, now=now, stamp=stamp)
    try:
        png = figure_png(fig)
        svg = figure_svg(fig)
    finally:
        close_figure(fig)
    return {
        "png": png,
        "svg": svg,
        "csv": [csv_text(f) for f in finished],
        "plus_minus": [[float(x) for x in plus_minus_db(f, settings)] for f in finished],
    }
