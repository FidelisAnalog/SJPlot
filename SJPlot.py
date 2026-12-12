"""
SJPlot engine

Measures a phono cartridge's frequency response from a recording of a test record's
sweep bands. This file is the whole engine: reading the audio, finding the sweeps, the
analysis, finishing the curves (smoothing, normalising, range), drawing, and CSV.

It is a library. Importing it runs nothing, and it keeps nothing between calls: every
function is given all it needs as arguments. How to call it is in ENGINE.md.

The steps, in order:

    read_audio(source, file_settings)          -> audio, rate
    cut_pieces(audio, rate, file_settings)     -> [(channel, piece), ...]
    analyse_piece(piece, rate, file_settings)  -> one Result
    analyse_file(source, file_settings)        -> one or two Results (the three above)
    finish(result, level, settings)            -> curves ready to draw: cut to the range,
                                                  then smoothed, then normalised
    draw_standard(finished, settings)          -> figure (the five standard styles)
    draw_comparison(items, settings)           -> figure (several curve sets on one plot)

Or in one call each: standard_plot(results, settings), comparison_plot(items, settings).

A Result is plain data that can be written as JSON:

    {"id": ..., "label": ..., "file_name": ..., "channel": "L" | "R" | None,
     "sample_rate": <the file's own rate>, "test_record": ..., "extracted": True | False,
     "response":  {"f": [...], "db": [...]},
     "crosstalk": {"f": [...], "db": [...]},     # empty lists for a mono file
     "h2":        {"f": [...], "db": [...]},     # 2nd harmonic
     "h3":        {"f": [...], "db": [...]}}     # 3rd harmonic

Its curves are as analysed: before smoothing and before normalising.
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


__version__ = "18.7.0"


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
    "test_record": "",      # used for sweep finding, and switches on the STR100 / XG7001 corrections
    "riaa_mode": 0,         # 0 none, 1 bass, 2 treble, 3 both
    "riaa_inverse": False,  # use the inverse of each RIAA filter
}

# Settings for finishing and drawing.
SETTINGS_DEFAULTS = {
    "plot_info": "Cart / Load / Record",        # title
    "equip_info": "Arm -> Phonostage -> ADC",   # footer, left
    "author": "",                               # footer, right
    "plot_style": 4,                            # 1 to 5
    "round_level": 1,                           # decimals in the +/- dB box
    "normalize": 1000,                          # frequency set to 0 dB
    "normalize_mode": "balance",                # "balance", "same_point" or "reference"
    "reference": 0,                             # for "reference": which result sets the level
    "start_f": None,                            # the frequency range of interest; None means all
    "end_f": None,                              # of it. Curves are cut to it BEFORE smoothing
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


def _is_record(file_settings, record):
    return file_settings["test_record"].casefold() == record.casefold()


# ---------------------------------------------------------------------------
# Small helpers used by the analysis
# ---------------------------------------------------------------------------

def ft_window(n):
    a0, a1, a2, a3, a4 = 0.21557895, 0.41663158, 0.277263158, 0.083578947, 0.006947368
    x = np.arange(n)
    w = (a0 - a1*np.cos(2*np.pi*x/(n-1)) + a2*np.cos(4*np.pi*x/(n-1)) - 
         a3*np.cos(6*np.pi*x/(n-1)) + a4*np.cos(8*np.pi*x/(n-1)))
    return w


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


# ---------------------------------------------------------------------------
# Reading the audio
# ---------------------------------------------------------------------------

def riaaiir(sig, Fs, mode, inv):
    if Fs == 96000:
        at = [1, -0.66168391, -0.18158841]
        bt = [0.1254979638905360, 0.0458786797031512, 0.0018820452752401]
        ars = [1, -0.60450091, -0.39094593]
        brs = [0.90861261463964900, -0.52293147388301200, -0.34491369168550900]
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


def normxg7001(signal, Fs):
    if Fs == 96000:
        b = [1.0080900, -0.9917285, 0]
        a = [1, -0.9998364, 0]
        signal = lfilter(b,a,signal,axis=0)
    return signal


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


def correct_audio(audio, Fs, file_settings=None):
    """
    Resample to 96 kHz if the rate is lower, then apply RIAA and the XG-7001 filter
    as the file's settings ask. All on the whole file, before any cutting.

    In:  audio, Fs - as read_wav returns them. file_settings - see FILE_DEFAULTS.
    Out: audio, rate.
    """
    file_settings = _settings(file_settings, FILE_DEFAULTS)
    riaa_mode = file_settings["riaa_mode"]
    riaa_inverse = file_settings["riaa_inverse"]
    xg7001 = 1 if _is_record(file_settings, "xg7001") else 0

    if Fs > 96000 and (riaa_mode != 0 or xg7001 == 1):
        raise ValueError("RIAA and XG-7001 corrections need a file at 96 kHz or below. "
                         f"This file is {Fs / 1000:g} kHz.")

    if Fs <96000:
        logger.info(f"Resampling to 96000")
        audio = resample(audio, int(len(audio) * 96000 / Fs))
        Fs = 96000

   # Apply DSP corrections first (before slicing)
    if riaa_mode != 0:
        audio = riaaiir(audio, Fs, riaa_mode, riaa_inverse)

    if xg7001 == 1:
        audio = normxg7001(audio, Fs)

    return audio, Fs


def read_audio(source, file_settings=None):
    """
    Read a file and make it ready for cutting: read_wav, then correct_audio.

    In:  source - bytes, path or open file. file_settings - see FILE_DEFAULTS.
    Out: audio, rate.
    """
    audio, Fs = read_wav(source)
    return correct_audio(audio, Fs, file_settings)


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


def cut_pieces(audio, Fs, file_settings=None):
    """
    Turn a file's audio into the pieces to analyse.

    A "recording" gives two pieces, left then right, found by find_sweeps.
    A "sweep" gives one piece: the file as it is.
    The first piece is reversed if it sweeps downward.

    In:  audio, Fs - as read_audio returns them. file_settings - see FILE_DEFAULTS.
    Out: a list of (channel, piece). channel is "L", "R", or None for a "sweep" file.
    """
    file_settings = _settings(file_settings, FILE_DEFAULTS)

    if file_settings["kind"] == "recording":
        logger.info(f"Extracting sweeps from audio file...")
        audio, audio_2 = find_sweeps(audio, Fs, file_settings["test_record"])
    else:
        audio_2 = None

    audio, minf, maxf = ordersignal(audio, Fs)

    logger.info(f"Raw sweep from {minf * 100:.0f}Hz to {maxf * 100:.0f}Hz")

    if audio_2 is None:
        return [(None, audio)]
    return [("L", audio), ("R", audio_2)]


# ---------------------------------------------------------------------------
# The analysis
# ---------------------------------------------------------------------------

def analyse_piece(signal, Fs, file_settings=None, channel=None, sample_rate=None):
    """
    Analyse one piece of audio into its four curves.

    In:  signal - one piece from cut_pieces. Fs - its rate.
         file_settings - see FILE_DEFAULTS. channel - "L", "R" or None.
         sample_rate - the file's own rate, before any resampling, for the Result.
    Out: one Result (see the top of this file). Its curves carry the STR-100
         correction when the record is STR100, and nothing after that:
         no smoothing, no normalising.
    """
    file_settings = _settings(file_settings, FILE_DEFAULTS)
    str100 = 1 if _is_record(file_settings, "str100") else 0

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

 
    def rfft(signal, Fs, minf, maxf, fstep):

        freq, amp, freqx, ampx, freq2h, amp2h, freq3h, amp3h = [], [], [], [], [], [], [], []

        F = int(Fs/fstep)
        win = ft_window(F)

        if len(signal.shape) == 1: # mono signal
            signal = np.expand_dims(signal, axis=1)
            
        for x in range(0, signal.shape[0] - F,F):

            y0 = abs(np.fft.rfft(signal[x:x + F, 0] * win))
            f0 = np.argmax(y0) #use largest bin
            if f0 >=minf/fstep and f0 <=maxf/fstep:
                freq.append(f0*fstep)
                amp.append(y0[f0])
            # The band's own first and last frequencies count, as they do for the response.
            # (They were left out: "f0 > ... and f0 < ..." where the response has ">=" and "<=",
            # so no harmonic was ever measured at 20, 45, 50, 90, 100, 980 or 1,000 Hz.)
            if 2*f0<F/2-2 and f0 >= minf/fstep and f0 <= maxf/fstep:
                f2 = np.argmax(y0[(2*f0)-2:(2*f0)+2])
                freq2h.append(f0*fstep)
                amp2h.append(y0[2*f0-2+f2])
            if 3*f0<F/2-2 and f0 >= minf/fstep and f0 <= maxf/fstep:
                f3 = np.argmax(y0[(3*f0)-2:(3*f0)+2])
                freq3h.append(f0*fstep)
                amp3h.append(y0[3*f0-2+f3])

            if signal.shape[1] > 1: # Process second channel if stereo
                y1 = abs(np.fft.rfft(signal[x:x + F, 1] * win))
                f1 = np.argmax(y1) #use largest bin
                if f0 >=minf/fstep and f0 <=maxf/fstep: # use primary sweep f range
                    freqx.append(f0*fstep)
                    ampx.append(y1[f0])
            else:
                ampx = 0  # No secondary channel for mono
                freqx = 0

        return freq, amp, freqx, ampx, freq2h, amp2h, freq3h, amp3h


    def normstr100(f, a):
        fmin = 40
        fmax = 500
        slope = -6.02
        for x in range(find_nearest(f, fmin), (find_nearest(f, fmax))):
            a[x] = a[x] + 20*np.log10(1*((f[x])/fmax)**((slope/20)/np.log10(2)))
        return a


    def process_chunk(signal, Fs, fmin, fmax, step, offset):
            f, a, fx, ax, f2, a2, f3, a3 = rfft(signal, Fs, fmin, fmax, step)
            
            f, a = bin_and_average(f, a, fmin, fmax, step)
            fx, ax = bin_and_average(fx, ax, fmin, fmax, step)
            f2, a2 = bin_and_average(f2, a2, fmin, fmax, step)
            f3, a3 = bin_and_average(f3, a3, fmin, fmax, step)
            
            a = [amp - offset for amp in a]
            ax = [amp - offset for amp in ax] if ax else []
            a2 = [amp - offset for amp in a2]
            a3 = [amp - offset for amp in a3]
            return f, a, fx, ax, f2, a2, f3, a3
            


    fout, aout, foutx, aoutx, fout2, aout2, fout3, aout3 = [], [], [], [], [], [], [], []
    
    for fmin, fmax, step, offset in [(20,45,5,26.03), (50,90,10,19.995), (100,980,20,13.99), (1000,50000,100,0)]:
        f, a, fx, ax, f2, a2, f3, a3 = process_chunk(signal, Fs, fmin, fmax, step, offset)
        fout.extend(f); aout.extend(a); foutx.extend(fx); aoutx.extend(ax)
        fout2.extend(f2); aout2.extend(a2); fout3.extend(f3); aout3.extend(a3)


    if str100 == 1:
        aout = normstr100(fout, aout)
        aout2 = normstr100(fout2, aout2)
        aout3 = normstr100(fout3, aout3)
        if aoutx:
            aoutx = normstr100(foutx, aoutx)

    def curve(f, a):
        return {"f": np.asarray(f).tolist(), "db": np.asarray(a, dtype=float).tolist()}

    result = {
        "id": file_settings["id"],
        "label": file_settings["label"],
        "file_name": file_settings["name"],
        "channel": channel,
        "sample_rate": sample_rate if sample_rate is not None else Fs,
        "test_record": file_settings["test_record"],
        "extracted": file_settings["kind"] == "recording",
        "response": curve(fout, aout),
        "crosstalk": curve(foutx, aoutx),
        "h2": curve(fout2, aout2),
        "h3": curve(fout3, aout3),
    }

    # A curve too short to smooth means the file is not a sweep. Say so now.
    for name in CURVE_NAMES:
        levels = result[name]["db"]
        if (name != "crosstalk" or len(levels) > 0) and _smooth_curve(levels, SETTINGS_DEFAULTS) is None:
            raise ValueError(TOO_FEW_POINTS)

    return result


def analyse_file(source, file_settings=None):
    """
    Read a file, cut it, and analyse each piece.

    In:  source - bytes, path or open file. file_settings - see FILE_DEFAULTS.
    Out: a list of Results: two (left, then right) for a "recording", one for a "sweep".
    """
    file_settings = _settings(file_settings, FILE_DEFAULTS)
    audio, sample_rate = read_wav(source)
    audio, Fs = correct_audio(audio, sample_rate, file_settings)
    pieces = cut_pieces(audio, Fs, file_settings)
    return [analyse_piece(piece, Fs, file_settings, channel, sample_rate) for channel, piece in pieces]


# ---------------------------------------------------------------------------
# Finishing: smoothing, normalising, range cut
# ---------------------------------------------------------------------------

CURVE_NAMES = ("response", "crosstalk", "h2", "h3")

RANGE_TOO_NARROW = ("The frequency range is too narrow to smooth. Widen the start or end frequency "
                    "so that it holds at least 13 points of the response.")

TOO_FEW_POINTS = ("This file does not look like a sweep: "
                  "the analysis found too few frequency points to draw a curve.")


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


def _in_range(result, settings):
    """
    The four curves of one Result, cut to the frequency range of interest. Nothing here
    is smoothed yet.

    The range is start_f..end_f, each curve cut at the nearest points on its own frequency
    list. When below 1 kHz is hidden, everything below 1 kHz is dropped as well.

    Out: a dict, curve name -> (frequencies, levels)
    """
    curves = {}
    for name in CURVE_NAMES:
        f, a = result[name]["f"], result[name]["db"]
        if hides_below_1k(settings):
            i = int(np.searchsorted(f, 1000))
            f, a = f[i:], a[i:]
        curves[name] = slice_frequency_range(f, a, settings["start_f"], settings["end_f"])
    return curves


def _smooth_curve(levels, settings):
    """
    Run the smoothing filter along one curve's levels.

    Out: the smoothed levels, or None when the curve has too few points for the filter
         (12 or fewer, for the usual third-order filter).
    """
    sos = iirfilter(settings["smoothing_order"], settings["smoothing"], btype='lowpass', output='sos')  # Low-pass filter
    try:
        return sosfiltfilt(sos, levels)
    except ValueError:
        return None


def _smoothed(result, settings):
    """
    The four curves of one Result, cut to the frequency range of interest and then smoothed.

    The cut comes first, so that only points inside the range are smoothed and a stray
    point outside it cannot shape what is shown. (A click before the sweep, or noise after
    it, is filed by the analysis as a point at whatever frequency it peaks at. Smoothing
    the whole curve and cutting afterwards let such points pull the curve's ends about.)

    A response with too few points inside the range to smooth stops with a plain message.
    Any other curve with too few is left unsmoothed.

    Out: fout, aout, foutx, aoutx, fout2, aout2, fout3, aout3
    """
    curves = _in_range(result, settings)
    out = []
    for name in CURVE_NAMES:
        f, a = curves[name]
        if len(a) > 0:
            smooth = _smooth_curve(a, settings)
            if smooth is None and name == "response":
                raise ValueError(RANGE_TOO_NARROW)
            a = smooth if smooth is not None else np.asarray(a, dtype=float)
        elif name == "response":
            raise ValueError(RANGE_TOO_NARROW)
        out.extend([f, a])
    fout, aout, foutx, aoutx, fout2, aout2, fout3, aout3 = out
    return fout, aout, foutx, aoutx, fout2, aout2, fout3, aout3


def response_level(result, settings=None):
    """
    The level normalising subtracts when this result sets it: its smoothed response
    at the point nearest the normalise frequency.

    When the normalise frequency lies outside the range of interest, the level is read
    from the whole curve instead, so the curves keep their level against that frequency.

    In:  one Result; settings - see SETTINGS_DEFAULTS.
    Out: a number, in dB.
    """
    settings = _settings(settings, SETTINGS_DEFAULTS)
    normalize = settings["normalize"]
    fout, aout = _smoothed(result, settings)[:2]
    if not (fout[0] <= normalize <= fout[-1]) and (settings["start_f"] or settings["end_f"]):
        whole = {**settings, "start_f": None, "end_f": None}
        fout, aout = _smoothed(result, whole)[:2]
    i = find_nearest(fout, normalize)
    return float(aout[i])


def normalising_levels(results, settings=None):
    """
    The level to subtract from each result, by the normalising mode.

    "balance":    a recording's left response sets the level for both of its channels,
                  so the right keeps its level against the left.
    "same_point": each response sets its own level, so every response reads 0 dB.
    "reference":  one chosen response (settings["reference"], an index into results)
                  sets the level for all, so all keep their level against it.

    In:  a list of Results; settings - see SETTINGS_DEFAULTS.
    Out: a list of numbers, one per result.
    """
    settings = _settings(settings, SETTINGS_DEFAULTS)
    mode = settings["normalize_mode"]
    own = [response_level(result, settings) for result in results]

    if mode == "same_point":
        return own
    if mode == "reference":
        return [own[settings["reference"]]] * len(results)
    if mode == "balance":
        left = {result["id"]: level for result, level in zip(results, own) if result["channel"] == "L"}
        return [left.get(result["id"], level) if result["channel"] == "R" else level
                for result, level in zip(results, own)]
    raise ValueError(f"Unknown normalising mode: {mode}")


def finish(result, level, settings=None):
    """
    Make one Result's curves ready to draw: cut them to the range, smooth, subtract the level.

    In:  one Result; level - the number to subtract (see normalising_levels);
         settings - see SETTINGS_DEFAULTS.
    Out: the Result with its four curves finished, plus "level".
    """
    settings = _settings(settings, SETTINGS_DEFAULTS)

    # Already cut to start_f..end_f: the cut comes before the smoothing.
    fout, aout, foutx, aoutx, fout2, aout2, fout3, aout3 = _smoothed(result, settings)

    aout = [a - level for a in aout]
    aoutx = [a - level for a in aoutx] if len(aoutx) > 0 else []
    aout2 = [a - level for a in aout2]
    aout3 = [a - level for a in aout3]

    finished = {key: value for key, value in result.items() if key not in CURVE_NAMES}
    finished["level"] = level
    finished["response"] = {"f": fout, "db": aout}
    finished["crosstalk"] = {"f": foutx, "db": aoutx}
    finished["h2"] = {"f": fout2, "db": aout2}
    finished["h3"] = {"f": fout3, "db": aout3}
    return finished


def finish_all(results, settings=None):
    """
    Finish a list of Results together: work out each one's level, then finish each.

    In:  a list of Results; settings - see SETTINGS_DEFAULTS.
    Out: a list of finished results, in the same order.
    """
    settings = _settings(settings, SETTINGS_DEFAULTS)
    levels = normalising_levels(results, settings)
    return [finish(result, level, settings) for result, level in zip(results, levels)]


def plus_minus_db(finished, settings=None):
    """
    The +/- dB figures: the response's highest and lowest points inside the plotted
    range, measured from its value at the normalise frequency, rounded.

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
    One finished result as CSV text.

    Every value is on the row of the frequency it was measured at, with a blank where
    a curve has no point at that frequency. (The harmonic curves have fewer points
    than the response.)

    In:  one finished result.
    Out: text with the columns Frequency, Amplitude, Crosstalk, 2nd Harmonic, 3rd Harmonic.
         Frequency is a whole number; levels have two decimals.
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
            column[rows] = np.char.mod('%.2f', np.asarray(curve["db"], dtype=float))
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

    In:  finished - a list of one or two finished results (from finish_all).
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


MATPLOTLIB_DEFAULT_COLOURS = ('#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd',
                              '#8c564b', '#e377c2', '#7f7f7f', '#bcbd22', '#17becf')

CURVE_KIND_NAMES = {"response": "", "crosstalk": " xtalk", "h2": " 2h", "h3": " 3h"}


def comparison_labels(items, settings=None):
    """
    The legend label of each curve set in a comparison: the file's label, with "L" or
    "R" added when both channels of one recording are in the list, and "(ref)" on the
    reference when normalising is in "reference" mode.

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

    In:  items - a list of finished results (from finish_all), each with two more keys:
             "colour": a number; the set is drawn in matplotlib's default colour of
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
        colour = MATPLOTLIB_DEFAULT_COLOURS[int(item.get("colour", 0)) % 10]
        first = True
        for name in CURVE_NAMES:
            if not shown(item, name):
                continue
            style = dict(lines[name])
            target = style.pop("ax")
            line, = target.semilogx(item[name]["f"], item[name]["db"], color=colour, **style)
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
    Finish one or two Results and draw them as a standard plot.

    In:  results - a list of one or two Results (not finished). settings - see
         SETTINGS_DEFAULTS. now, stamp - as draw_standard.
    Out: {"png": the image's bytes,
          "svg": the same figure as a vector drawing (text),
          "csv": one CSV text per result,
          "plus_minus": one [plus, minus] pair per result}
    """
    settings = _settings(settings, SETTINGS_DEFAULTS)
    finished = finish_all(results, settings)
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
