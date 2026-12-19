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
    extract_sweeps(audio, rate, the file's own rate)     -> sweeps, found by find_sweeps
    analyze_sweep(sweep, rate, file_settings)            -> one measurement

Every file takes that one path. No setting chooses another.

    analysis_steps(source, file_settings)   those four as one sequence that names each step
    analyze_file(source, file_settings)     the same sequence run straight through -> measurements

Then, for a plot:

    trim_smooth_normalize(measurements, settings)   -> curves ready to draw: trimmed to the
                                                       range, then smoothed, then normalized
    draw_standard(finished, settings)               -> figure (the standard plot, in one of three styles)
    draw_comparison(items, settings)                -> figure (several curve sets on one plot)

Or in one call each: standard_plot(measurements, settings), comparison_plot(items, settings).

Three shapes are used throughout.

A sweep is one stretch of audio that holds one sweep:

    {"signal":    the samples of the channel that carries the sweep,
     "crosstalk": the other channel over the same stretch, or None for a mono file,
     "channel":   "L", "R", or None when nothing in the file says which,
     "number":    its place among the file's sweeps, in time order, from 1,
     "start_time", "end_time":              where in the file it was found, in seconds,
     "first_frequency", "last_frequency":   the tone's frequency at its start and at its end, Hz,
     "track":     where the tone is along the sweep, as the finder read it: (times in seconds
                  from the sweep's first sample, frequencies in Hz)}

A curve is its own list of frequencies and its levels:

    {"f": [...], "db": [...]}

The four curves of one sweep never share a frequency list: the harmonics start later and
stop earlier than the response.

A measurement is one sweep's four curves, by name, with what is known about the file.
It is plain data that can be written as JSON:

    {"id": ..., "label": ..., "file_name": ..., "channel": "L" | "R" | None,
     "sample_rate": <the file's own rate>, "test_record": ...,
     "number", "start_time", "end_time", "first_frequency", "last_frequency": as its sweep's,
     "response":  a curve,
     "crosstalk": a curve; empty for a mono file,
     "h2":        a curve, the 2nd harmonic,
     "h3":        a curve, the 3rd harmonic}

Its curves are as analyzed: before smoothing and before normalizing.

Two more shapes are a measurement with a little added. A finished measurement, from
trim_smooth_normalize, has its curves trimmed, smoothed and normalized, plus "level" and
"own_level"; each of its curves also carries "gaps", where it has no measured points (see
gaps). A comparison item, which draw_comparison takes, is a finished measurement plus
"color" and "show".
"""

from scipy.signal import sosfiltfilt, iirfilter, lfilter, resample, hilbert, butter
from scipy.ndimage import uniform_filter1d, median_filter
from scipy.io.wavfile import read
from numpy.lib.stride_tricks import sliding_window_view, as_strided
from datetime import datetime
import numpy as np
import logging
import json
import io


__version__ = "19.1.5"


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
    "plot_style": "dual_axis_zoom",             # one of PLOT_STYLES
    "round_level": 1,                           # decimals in the +/- dB box
    "normalize": 1000,                          # frequency set to 0 dB
    "normalize_mode": "balance",                # "balance", "same_point" or "reference"
    "reference": 0,                             # for "reference": which measurement sets the level
    "start_f": None,                            # the frequency range of interest; None means all
    "end_f": None,                              # of it. Curves are trimmed to it BEFORE smoothing.
                                                # end_f may be "record": the record's own end frequency
    "smoothing": 1/24,                          # smoothing, as a fraction of an octave: 1/24 is 1/24 octave
                                                # smoothing; larger is heavier. None or 0: no smoothing
    "smoothing_order": 3,                       # the smoothing filter's order
    "view": None,                               # comparison image only: the region to draw, as
                                                # {"x": [low Hz, high Hz], "y": [low dB, high dB],
                                                #  "y2": [low dB, high dB]}; any of them may be left out
}


# The standard plot's styles, as "plot_style" names them:
#   "dual_axis_zoom"  the response alone in an upper plot, above a dual-axis plot
#   "single"          one plot: response, crosstalk and harmonics on one dB axis
#   "dual_axis"       one plot: response and crosstalk on the left dB axis, harmonics on the right
PLOT_STYLES = ("dual_axis_zoom", "single", "dual_axis")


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
    """
    The XG-7001's own filter, applied to the signal: the record's bass boost from 20 Hz up, with
    the turntable's rumble below 20 Hz held down. It is two filters, run one after the other.
    """
    for b, a in FILTER_COEFFICIENTS[Fs]["xg7001"]:
        signal = lfilter(b,a,signal,axis=0)
    return signal


def norm_ortofon_flokason(signal, Fs):
    """
    The Ortofon (flokason) record's own filter, applied to the signal. The record was cut with
    the compensation running at half speed, so its bass equalization sits at twice the standard
    frequencies. This is the bass RIAA filter with both turnover frequencies doubled (100 Hz and
    1 kHz), 0 dB at 1 kHz.
    """
    b, a = FILTER_COEFFICIENTS[Fs]["ortofon_flokason"]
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
    "ORTOFON-FLOKASON": {"name": "Ortofon (flokason)", "with_riaa": (3, True), "without_riaa": (0, False), "end_f": 20000, "signal_filter": norm_ortofon_flokason},
    "STR120":    {"name": "STR 120",   "with_riaa": (3, True),  "without_riaa": (0, False), "end_f": 50000},
    "STR130":    {"name": "STR 130",   "with_riaa": (0, False), "without_riaa": (3, False), "end_f": 20000},
    "STR170":    {"name": "STR 170",   "with_riaa": (2, False), "without_riaa": (1, False), "end_f": 20000},
    "CTC-300":   {"name": "CTC-300",   "with_riaa": (2, True),  "without_riaa": (1, False), "end_f": 20000},
    "QR2009":    {"name": "QR 2009",   "with_riaa": (2, True),  "without_riaa": (1, False), "end_f": 20000},
    "QR2010":    {"name": "QR 2010",   "with_riaa": (2, True),  "without_riaa": (1, False), "end_f": 50000},
    "XG7001":    {"name": "XG-7001",   "with_riaa": (3, True),  "without_riaa": (0, False), "end_f": 20000, "signal_filter": normxg7001},
    "XG7002":    {"name": "XG-7002",   "with_riaa": (2, True),  "without_riaa": (0, False), "end_f": 50000},
    "XG7005":    {"name": "XG-7005",   "with_riaa": (0, False), "without_riaa": (3, False), "end_f": 20000},
    "DIN45543":  {"name": "DIN 45543", "with_riaa": (2, True),  "without_riaa": (1, False), "end_f": 20000},
    "SFC-TR100": {"name": "SFC-TR100", "with_riaa": (2, True),  "without_riaa": (1, False), "end_f": 20000},
    "IZM33S0327": {"name": "ИЗМ33С0327", "with_riaa": (2, True), "without_riaa": (1, False), "end_f": 20000},
    "GENERIC":   {"name": "Generic",   "with_riaa": (2, True),  "without_riaa": (1, False), "end_f": 20000},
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
        raise ValueError(f"Unknown test record: {file_settings['test_record']}")
    return record[recording_type]


# ---------------------------------------------------------------------------
# Reading and equalizing the audio
# ---------------------------------------------------------------------------

# Filter coefficients, by sample rate: (b, a) for each filter, except the XG-7001's, which is
# a list of two (b, a) to be run one after the other. A rate with no entry has no filters, so a
# file at that rate can only be run without them. A file below 96 kHz is resampled to 96 kHz
# first, so 96 kHz is the lowest rate here.
#
# The RIAA bass and treble filters and the Ortofon filter each read 0 dB at 1 kHz. The
# XG-7001 filter reads +0.264 dB at 1 kHz and 0 dB at the top, at every rate.
#
# 96 kHz: the RIAA bass filter is Scott Wurcer's published design, matched to the analog curve
# from 20 Hz to 20 kHz. The treble filter is by the same method but longer than the others
# (five numbers in each list, not three), matched from 20 Hz to 47.6 kHz, where a sweep in a
# 96 kHz file ends; it is within 0.003 dB of the curve over that range. A three-number treble
# filter cannot hold that far at 96 kHz. 176.4 and 192 kHz: by the same method, with the treble
# filter matched from 20 Hz to 50 kHz, so it holds across a record that sweeps to 50 kHz.
#
# The XG-7001 filter is by the same method at every rate. From 20 Hz up it is within 0.0013 dB of
# the record's bass boost, a first-order one that turns over at 250 Hz. That boost alone goes on
# rising below 20 Hz, where the record has nothing but the turntable has rumble, and the finder
# and the analysis both follow the strongest tone. So from 4.5 to 9.5 Hz the filter is at least
# 25 dB below the boost. Its two parts are not multiplied out into one (b, a): the poles are so
# close to 1 that a single pair of lists does not hold them in double precision.
FILTER_COEFFICIENTS = {
    96000: {
        "riaa_treble": ([0.1240729521187305, 0.2627542105600484, 0.1814064007739998,
                         0.04361691509391463, 0.002194784870810572],
                        [1, 1.068692160368992, -0.5395564770449256,
                         -0.8042083326076942, -0.1694053368876787]),
        "riaa_bass":   ([0.90861261463964900, -0.52293147388301200, -0.34491369168550900],
                        [1, -0.60450091, -0.39094593]),
        "xg7001":      [([1.007366763971963, -1.9983927377932664, 0.9910259738213035],
                         [1, -1.998520710661794, 0.9985214703370738]),
                        ([1, -1.9999996744467519, 1],
                         [1, -1.9995897532035234, 0.9995904946390993])],
        "ortofon_flokason": ([0.73137993061956, -0.39063797071820, -0.27569578143734],
                             [1, -0.59106473412185, -0.39977762693709]),
    },
    176400: {
        "riaa_treble": ([0.07032932075245871, 0.027466518942170618, 0.0012309462006170808],
                        [1, -0.69674359564522, -0.2136771476311]),
        "riaa_bass":   ([0.9025701334986438, -0.7616444569768529, -0.12277004786350422],
                        [1, -0.85975184994654, -0.13822043129457]),
        "xg7001":      [([1.0040750448882627, -1.999253313233045, 0.9951782683447823],
                         [1, -1.9991948616183244, 0.9991950866894307]),
                        ([1, -1.9999999035799514, 1],
                         [1, -1.9997768995315128, 0.9997771191451345])],
        "ortofon_flokason": ([0.7217379791932038, -0.5684519922583053, -0.12352319581985205],
                             [1, -0.81909239540313, -0.17671739852529]),
    },
    192000: {
        "riaa_treble": ([0.0648684372540555, 0.02445827191073936, 0.0010458330602338172],
                        [1, -0.7143715651349059, -0.20387798734929968]),
        "riaa_bass":   ([0.9019826370591387, -0.5369549362378594, -0.34468313894757874],
                        [1, -0.60991836665895, -0.38780944269036]),
        "xg7001":      [([1.0037555384663568, -1.9993368220684478, 0.9955812836020909],
                         [1, -1.9992602717172985, 0.999260461706387]),
                        ([1, -1.9999999186116861, 1],
                         [1, -1.9997950409839318, 0.9997952263618116])],
        "ortofon_flokason": ([0.7207990347280596, -0.38849216527059066, -0.29911791882441646],
                             [1, -0.56795182743937, -0.42737560868134]),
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
    A file above 96 kHz keeps its rate and is filtered at it. If a filter is asked for and
    FILTER_COEFFICIENTS has none for that rate, this stops with a message.

    In:  audio, Fs - as read_wav returns them. file_settings - see FILE_DEFAULTS.
    Out: audio, rate.
    """
    file_settings = _settings(file_settings, FILE_DEFAULTS)
    riaa_mode, riaa_inverse = riaa_settings(file_settings)
    record = record_of(file_settings["test_record"])
    signal_filter = record.get("signal_filter") if record else None

    if Fs > 96000 and Fs not in FILTER_COEFFICIENTS and (riaa_mode != 0 or signal_filter is not None):
        higher = "".join(f"{rate / 1000:g} kHz, " for rate in sorted(FILTER_COEFFICIENTS, reverse=True) if rate > 96000)
        raise ValueError(f"RIAA and a record's own filter need a file at {higher}or 96 kHz or below. "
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
#
# A sweep is one tone whose frequency glides steadily one way. It is present for as long as
# the strongest thing in the recording is a tone that carries on from one moment to the next
# and keeps moving one way. No level is compared with an earlier level, so a dip or a rolloff
# in the cartridge's response cannot end a sweep. Nothing here knows the record, or assumes
# where in the file a sweep is, what comes before it, where it starts or ends, or how long it is.
#
# A file holds nothing above half its own sample rate. A sweep that goes past that is recorded
# folded: the tone mirrored back down, at frequencies it is not at. So a sweep is taken no
# further than where its tone comes within SCAN_TOP_LINES of half the file's own sample rate.
#
# The parts, in the order they run:
#   _track          Once per frame: the strongest tone in each channel, and how much stronger
#                   that channel is than the other at that tone.
#   _stretches      The stretches of the track that carry on from frame to frame and keep
#                   moving one way.
#   _scan_outward   From each end of a stretch, step outward in frames sized to the tone, for
#                   as long as the strongest thing in the frame is where the tone should be.
#   _place_edge     Place the start or the end inside the last frame the tone was seen in.
#   find_sweeps     Those four, for every channel; a stretch that is the other channel's
#                   sweep heard faintly in this one is dropped. An edge is put no further out
#                   than where the tone comes to half the file's own sample rate.

TRACK_FRAME_S = 0.050              # the track has one reading per frame of this length
TRACK_FRAMES_AT_ONCE = 400         # how many frames are transformed in one go
TRACK_MEDIAN_FRAMES = 5            # a running median over this many frames, so that a tick cannot break the track
TRACK_LINK_OCTAVES = 0.12          # a tone that carries on moves less than this from one frame to the next
TRACK_SLOPE_HALF_S = 0.25          # how fast the tone is moving is read across this long each side of a frame
TRACK_MOVING_OCTAVES_PER_S = 0.03  # "moving": at least this fast
TRACK_GAP_S = 0.3                  # frames that are moving, no further apart than this, are one stretch
SWEEP_MIN_S = 3.0                  # a sweep lasts at least this long
SWEEP_MIN_OCTAVES = 1.0            # and covers at least this much

LOW_TONE_HZ = 150.0                # below this a 50 ms frame cannot tell the frequency,
LOW_TONE_DECIMATE = 16             # so it is read again on a copy at 1/16 of the rate,
LOW_TONE_FRAME_S = 0.200           # in frames of this length

CROSSTALK_MARGIN_DB = -6           # a stretch this much weaker than the other channel is that channel's sweep, heard here

SCAN_INSIDE_FRAMES = 2             # the outward scan starts this many track frames inside each end of a stretch
SCAN_CYCLES = 8                    # its frames are this many cycles of the tone long,
SCAN_FRAME_MIN_S = 0.010           # and at least this long, which is the analysis's own shortest window
SCAN_STEPS_PER_FRAME = 8           # it moves on by this fraction of a frame at a time
SCAN_LINES_OFF = 1.5               # the tone is "seen" within this many spectrum lines of where it should be,
SCAN_DRIFT_ALLOWED = 0.25          # plus this share of how far it should have moved since it was last seen
SCAN_LOST_S = 0.3                  # the tone is gone for good when it has not been seen for this long,
SCAN_LOST_FRAMES = 3               # or for this many frames, whichever is longer
SCAN_TOP_LINES = 3.5               # the tone is at the top of what the file can hold when it is seen within this many spectrum lines of half the file's own sample rate

EDGE_REACH_S = 0.4                 # the level is looked at this far each side of the last frame
EDGE_APART_S = 0.1                 # "inside" and "outside" are read from this far away from that frame, over twice this
EDGE_STEP_DB = 20.0                # a real start or stop: the level in the tone's band changes by at least this much
EDGE_BAND = 1.5                    # the tone's band: from the tone's frequency divided by this, to it times this
EDGE_SMOOTH_MIN_S = 0.002          # the level is smoothed over one cycle of the tone, and at least this long
EDGE_PILOT_ABOVE = 4.0             # at a start, something else may have only just stopped (a pilot tone): looked for above this many times the tone


def _strongest_line(spectra, lowest=1):
    """
    For each spectrum (a row): its strongest line, and how far the true peak lies from that
    line, from -0.5 to 0.5 of a line, by a parabola through the logs of the line and its
    two neighbors.
    """
    line = np.argmax(spectra[:, lowest:-1], axis=1) + lowest
    row = np.arange(len(spectra))
    below, at, above = (np.log(spectra[row, line + d] + 1e-12) for d in (-1, 0, 1))
    bend = below - 2*at + above
    offset = np.clip(np.where(np.abs(bend) > 1e-12, 0.5*(below - above)/bend, 0.0), -0.5, 0.5)
    return line, offset


def _track(audio, Fs):
    """
    The strongest tone in each channel, once per frame.

    In:  audio - samples by channels. Fs - its rate.
    Out: frequency - channels by frames, Hz.
         margin - channels by frames: how much stronger this channel is than the other at
         that tone, dB. 99 when there is no other channel.
    """
    N = int(TRACK_FRAME_S*Fs)
    frames = len(audio)//N
    channels = audio.shape[1]
    window = np.hanning(N)
    frequency = np.zeros((channels, frames))
    margin = np.full((channels, frames), 99.0)

    for a in range(0, frames, TRACK_FRAMES_AT_ONCE):
        b = min(frames, a + TRACK_FRAMES_AT_ONCE)
        row = np.arange(b - a)
        spectra = [np.abs(np.fft.rfft(audio[a*N:b*N, c].reshape(b - a, N)*window, axis=1)) for c in range(channels)]
        for c in range(channels):
            line, offset = _strongest_line(spectra[c])
            frequency[c, a:b] = (line + offset)*Fs/N
            if channels == 2:
                margin[c, a:b] = 20*np.log10((spectra[c][row, line] + 1e-12)/(spectra[1 - c][row, line] + 1e-12))

    # Low tones again, in longer frames on a slower copy.
    low_rate = Fs/LOW_TONE_DECIMATE
    low_N = int(LOW_TONE_FRAME_S*low_rate)
    hop = int(TRACK_FRAME_S*low_rate)
    low_window = np.hanning(low_N)
    for c in range(channels):
        count = len(audio)//LOW_TONE_DECIMATE
        slow = audio[:count*LOW_TONE_DECIMATE, c].reshape(count, LOW_TONE_DECIMATE).mean(axis=1)
        starts = np.arange(frames)*hop + hop//2 - low_N//2
        which = np.where((starts >= 0) & (starts + low_N <= len(slow)) & (frequency[c] < 2*LOW_TONE_HZ))[0]
        if len(which) == 0:
            continue
        spectra = np.abs(np.fft.rfft(slow[starts[which][:, None] + np.arange(low_N)[None, :]]*low_window, axis=1))
        line, offset = _strongest_line(spectra, lowest=2)
        low = (line + offset)*low_rate/low_N
        use = low < LOW_TONE_HZ
        frequency[c, which[use]] = low[use]

    return frequency, margin


def _stretches(frequency):
    """
    The stretches of one channel's track that carry on from frame to frame and keep moving
    one way, for long enough and far enough to be a sweep.

    In:  frequency - one channel's track, Hz per frame.
    Out: stretches - a list of (first frame, last frame, direction), direction 1 for upward
                     and -1 for downward, in time order;
         smoothed  - the track after its running median, Hz per frame;
         slope     - how fast the tone is moving at each frame, octaves per second.
    """
    frames = len(frequency)
    octaves = median_filter(np.log2(np.maximum(frequency, 1.0)), size=TRACK_MEDIAN_FRAMES, mode="nearest")
    smoothed = 2.0**octaves

    linked = np.zeros(frames, bool)
    linked[1:] = np.abs(np.diff(octaves)) <= TRACK_LINK_OCTAVES
    w = int(round(TRACK_SLOPE_HALF_S/TRACK_FRAME_S))
    breaks = np.concatenate(([0], np.cumsum(~linked)))
    slope = np.zeros(frames)
    unbroken = np.zeros(frames, bool)
    i = np.arange(w, frames - w)
    if len(i):
        slope[i] = (octaves[i + w] - octaves[i - w])/(2*w*TRACK_FRAME_S)
        unbroken[i] = (breaks[i + w + 1] - breaks[i - w + 1]) == 0

    stretches = []
    gap = int(round(TRACK_GAP_S/TRACK_FRAME_S))
    for direction in (1, -1):
        moving = np.where(unbroken & (direction*slope >= TRACK_MOVING_OCTAVES_PER_S))[0]
        if len(moving) == 0:
            continue
        cut = np.where(np.diff(moving) > gap)[0]
        firsts = np.concatenate(([moving[0]], moving[cut + 1]))
        lasts = np.concatenate((moving[cut], [moving[-1]]))
        for first, last in zip(firsts, lasts):
            if (last - first)*TRACK_FRAME_S >= SWEEP_MIN_S and abs(octaves[last] - octaves[first]) >= SWEEP_MIN_OCTAVES:
                stretches.append((int(first), int(last), direction))

    return sorted(stretches), smoothed, slope


def _scan_outward(channel, Fs, time, frequency, direction, rate, top):
    """
    Step outward from `time`, where the tone is at `frequency` and moving at `rate` octaves
    per second, for as long as the strongest thing in each frame is where the tone should be
    by then. A tick or a thump that takes a few frames does not end it: it ends when the tone
    has not been seen for SCAN_LOST_S. Once the tone has been missed, one frame back on the
    track is not enough to say it has returned, because noise lands there by chance now and
    then: it has to stay there for a whole frame's length.

    A file holds nothing above half its own sample rate. A tone that sweeps past that is
    recorded mirrored back down, and the scan follows it there, because it is still a tone that
    carries on. So the scan also notes the first frame in which the tone is seen at the top of
    what the file can hold: within SCAN_TOP_LINES of `top`. What comes after that frame is the
    tone mirrored, or soon will be, and find_sweeps takes the sweep no further.

    In:  channel - one channel's samples. time - seconds. direction - 1 to step later, -1 earlier.
         top - half the file's own sample rate, Hz.
    Out: first, last - the last frame the tone was seen in, in samples;
         lost_at - the near edge of the first frame after it in which it was not seen,
                   in samples, or None when the scan reached the file's edge still seeing it;
         frequency - the tone's frequency in that last frame, Hz;
         at_top - (the middle of the first frame in which the tone was seen at the top, in
                   samples; the tone's frequency there, Hz), or None when it never was.
    """
    position = int(time*Fs)
    seen = None
    lost_at = None
    lost = 0
    run = 0
    at_top = None
    seen_frequency = frequency
    seen_time = time
    while True:
        N = int(max(SCAN_FRAME_MIN_S, SCAN_CYCLES/seen_frequency)*Fs)
        hop = max(1, N//SCAN_STEPS_PER_FRAME)
        a, b = (position, position + N) if direction > 0 else (position - N, position)
        if a < 0 or b > len(channel):
            if seen:
                return seen[0], seen[1], None, seen_frequency, at_top
            return max(a, 0), min(b, len(channel)), None, seen_frequency, at_top
        center = 0.5*(a + b)/Fs
        expected = seen_frequency*2.0**(rate*(center - seen_time))
        spectrum = np.abs(np.fft.rfft(channel[a:b]*np.hanning(N)))[None, :]
        line, offset = _strongest_line(spectrum)
        found = float((line[0] + offset[0])*Fs/N)
        hit = abs(found - expected) <= SCAN_LINES_OFF*Fs/N + SCAN_DRIFT_ALLOWED*abs(expected - seen_frequency)
        run = run + 1 if hit else 0
        if hit and (lost == 0 or run >= SCAN_STEPS_PER_FRAME):
            seen_frequency = found
            seen_time = center
            seen = (a, b)
            lost = 0
            lost_at = None
            if at_top is None and found >= top - SCAN_TOP_LINES*Fs/N:
                at_top = ((a + b)//2, found)
        else:
            if lost == 0:
                lost_at = a if direction > 0 else b
            lost += hop
            if seen is None:
                seen = (a, b)
            if lost >= max(int(SCAN_LOST_S*Fs), SCAN_LOST_FRAMES*N):
                return seen[0], seen[1], lost_at, seen_frequency, at_top
        position += direction*hop


def _band_level(samples, Fs, low, high, smooth_s):
    """The level over time in one band of frequencies: its envelope, smoothed over smooth_s seconds."""
    low = max(low, 8.0)
    high = min(high, 0.45*Fs)
    if high > low*1.2:
        sos = butter(2, [low, high], btype="band", fs=Fs, output="sos")
    else:
        sos = butter(2, low, btype="high", fs=Fs, output="sos")
    return uniform_filter1d(np.abs(hilbert(sosfiltfilt(sos, samples))), size=max(3, int(smooth_s*Fs)), mode="nearest")


def _median_level(level, first, last, origin, end):
    """The median of a level between two samples of the file; `level` starts at sample `origin` and stops at `end`."""
    if last - origin > 0 and first < end:
        return np.median(level[max(0, first - origin):max(1, last - origin)])
    return 0.0


def _place_edge(channel, Fs, first, last, lost_at, frequency, start):
    """
    Place a sweep's start (start=True) or its end inside the last frame the tone was seen in.

    The edge is where the level in the tone's own band crosses halfway, in dB, between the
    tone and the noise beside it. Halfway scales with the recording's own noise floor. If
    the level never changes by EDGE_STEP_DB (a sweep that fades into noise), the edge is
    where the tone stopped being the strongest thing.

    In:  first, last, lost_at, frequency - as _scan_outward gives them.
    Out: the edge, in seconds from the start of the file.
    """
    if lost_at is None:                                   # the sweep runs to the file's edge
        return 0.0 if start else len(channel)/Fs

    reach = int(EDGE_REACH_S*Fs)
    A = max(0, first - reach)
    B = min(len(channel), last + reach)
    samples = channel[A:B].astype(float)
    smooth_s = max(EDGE_SMOOTH_MIN_S, 1.0/frequency)
    level = _band_level(samples, Fs, frequency/EDGE_BAND, EDGE_BAND*frequency, smooth_s)
    q = int(EDGE_APART_S*Fs)
    if start:
        inside = _median_level(level, last + q, last + 3*q, A, B)
        outside = _median_level(level, first - 3*q, first - q, A, B)
    else:
        inside = _median_level(level, first - 3*q, first - q, A, B)
        outside = _median_level(level, last + q, last + 3*q, A, B)
    if outside <= 0 or inside < outside*10**(EDGE_STEP_DB/20):
        return lost_at/Fs                                 # no clear step: a fade

    quiet = level < np.sqrt(inside*outside)
    k = max(3, int(0.002*Fs))
    # The level is smoothed over smooth_s seconds, so a sudden step becomes a ramp that long,
    # and "halfway in dB" is crossed early on the way up and late on the way down. Take that
    # known offset out.
    ratio = outside/inside
    crossing = (np.sqrt(ratio) - ratio)/(1.0 - ratio)
    offset = (0.5 - crossing)*smooth_s

    if start:
        where = np.where(quiet[:last + q - A])[0]
        edge = (A + (where[-1] + 1 if len(where) else 0))/Fs + offset
        # And nothing else loud has only just stopped (a pilot tone). Above EDGE_PILOT_ABOVE
        # times the tone: if the level there fell by EDGE_STEP_DB or more across this frame,
        # the start is after its halfway point too.
        if EDGE_PILOT_ABOVE*frequency < 0.4*Fs:
            above = _band_level(samples, Fs, EDGE_PILOT_ABOVE*frequency, 0.45*Fs, 0.002)
            before = _median_level(above, first - 3*q, first - q, A, B)
            after = _median_level(above, last + q, last + 3*q, A, B)
            if after > 0 and before >= after*10**(EDGE_STEP_DB/20):
                loud = np.where(above[:last + q - A] >= np.sqrt(before*after))[0]
                if len(loud):
                    edge = max(edge, (A + loud[-1] + 1)/Fs)
        return edge

    begin = max(0, first - q//2 - A)
    stays_quiet = uniform_filter1d(quiet[begin:].astype(float), size=k, origin=-(k//2), mode="nearest") > 0.999
    where = np.where(stays_quiet)[0]
    return (A + begin + where[0])/Fs - offset if len(where) else lost_at/Fs


def find_sweeps(audio, Fs, sample_rate=None):
    """
    Find the sweeps in a file's audio. No record is named and nothing is assumed about the layout.

    A sweep is never taken past the moment its tone comes to half the file's own sample rate:
    what the file holds beyond that is the tone mirrored back down, at frequencies the tone is
    not at (_scan_outward). The sweep's edge is found as for any sweep, and is then put no
    further out than that moment.

    In:  audio - the whole file as resample_and_equalize leaves it: samples, or samples by
         channels. Fs - its rate. sample_rate - the file's own rate, before any resampling;
         Fs when not given.
    Out: a list, one item per sweep, channel by channel and in time order within a channel:
         {"channel": which of the file's channels carries it (0 or 1),
          "start", "end": its first sample, and the sample after its last,
          "first_frequency", "last_frequency": the tone's frequency at its start and end, Hz,
          "track": where the tone is along the sweep: (times in seconds from its first sample,
                   frequencies in Hz). Its first and last points are the sweep's two ends;
                   between them, one reading per frame of the stretch the sweep was found by.}
         A sweep heard faintly in the other channel is that channel's crosstalk and is not
         in the list.
    """
    if audio.ndim == 1:
        audio = audio[:, None]
    frequency, margin = _track(audio, Fs)
    N = int(TRACK_FRAME_S*Fs)
    top = 0.5*(sample_rate if sample_rate is not None else Fs)

    sweeps = []
    for c in range(audio.shape[1]):
        stretches, smoothed, slope = _stretches(frequency[c])
        channel = audio[:, c]
        for first, last, direction in stretches:
            if float(np.median(margin[c, first:last + 1])) < CROSSTALK_MARGIN_DB:
                continue    # the other channel's sweep, heard here

            inside = first + SCAN_INSIDE_FRAMES
            a, b, lost_at, first_frequency, at_top = _scan_outward(channel, Fs, (inside + 0.5)*TRACK_FRAME_S, smoothed[inside], -1, slope[inside], top)
            start = _place_edge(channel, Fs, a, b, lost_at, first_frequency, True)
            # A sweep that reaches the file's edge takes the file's own first or last sample.
            start_sample = 0 if lost_at is None else int(start*Fs)
            # And it starts no earlier than where its tone is at the top of what the file can hold.
            if at_top is not None and at_top[0] > start_sample:
                start_sample, first_frequency = at_top

            inside = last - SCAN_INSIDE_FRAMES
            a, b, lost_at, last_frequency, at_top = _scan_outward(channel, Fs, (inside + 0.5)*TRACK_FRAME_S, smoothed[inside], +1, slope[inside], top)
            end = _place_edge(channel, Fs, a, b, lost_at, last_frequency, False)
            end_sample = len(channel) if lost_at is None else int(end*Fs)
            # And it ends no later than where its tone comes to the top of what the file can hold.
            if at_top is not None and at_top[0] < end_sample:
                end_sample, last_frequency = at_top

            # Where the tone is along the sweep, for the analysis: the readings of the stretch's
            # own frames, each at its frame's middle, between the sweep's two ends.
            middles = (np.arange(first, last + 1) + 0.5)*N
            inside = (middles > start_sample) & (middles < end_sample)
            times = np.concatenate(([0.0], (middles[inside] - start_sample)/Fs, [(end_sample - start_sample)/Fs]))
            frequencies = np.concatenate(([first_frequency], smoothed[first:last + 1][inside], [last_frequency]))

            sweeps.append({"channel": c, "start": start_sample, "end": end_sample,
                           "first_frequency": float(first_frequency), "last_frequency": float(last_frequency),
                           "track": (times, frequencies)})
    return sweeps


def extract_sweeps(audio, Fs, sample_rate=None):
    """
    Turn a file's audio into its sweeps. Every file comes this way.

    A sweep clearly stronger in one channel has that channel as its signal and the other as
    its crosstalk. Left and right are named, by which channel carries the sweep, only when
    the file holds more than one sweep: nothing in a file with a single sweep says which it is.
    A file's left and right are a pair. Sweeps are numbered in time order.

    In:  audio, Fs - as resample_and_equalize returns them.
         sample_rate - the file's own rate, before any resampling; Fs when not given.
    Out: a list of sweeps (see the top of this file), in time order, except that a file's
         one left is put before its one right.
    """
    found = sorted(find_sweeps(audio, Fs, sample_rate), key=lambda sweep: (sweep["start"], sweep["channel"]))
    if len(found) == 0:
        raise ValueError("No sweep was found in this file.")

    if audio.ndim == 1:
        audio = audio[:, None]
    two_channels = audio.shape[1] == 2
    named = two_channels and len(found) > 1

    sweeps = []
    for number, sweep in enumerate(found, start=1):
        a, b, c = sweep["start"], sweep["end"], sweep["channel"]
        sweeps.append({
            # Copies, so that the whole file's audio can be let go of.
            "signal": audio[a:b, c].copy(),
            "crosstalk": audio[a:b, 1 - c].copy() if two_channels else None,
            "channel": ("L", "R")[c] if named else None,
            "number": number,
            "start_time": a/Fs,
            "end_time": b/Fs,
            "first_frequency": sweep["first_frequency"],
            "last_frequency": sweep["last_frequency"],
            "track": sweep["track"],
        })

    if [sweep["channel"] for sweep in sweeps] == ["R", "L"]:
        sweeps.reverse()
    return sweeps


# ---------------------------------------------------------------------------
# The analysis
# ---------------------------------------------------------------------------

CURVE_NAMES = ("response", "crosstalk", "h2", "h3")

# The analysis goes over a sweep once per band. In each band the windows are 1/step seconds
# long, so a window's spectrum has one line every `step` Hz, and only windows whose strongest
# line lies from `first` to `last` are kept. `offset` is taken off the band's levels, in dB,
# to put the bands at one level: a longer window reads higher, by the sum of its weights
# (ft_window) against the sum of the last band's window. The offsets are those sums at 96 kHz.
BANDS = (
    {"first": 20,   "last": 45,    "step": 5,   "offset": 26.0292},
    {"first": 50,   "last": 90,    "step": 10,  "offset": 20.0082},
    {"first": 100,  "last": 980,   "step": 20,  "offset": 13.9867},
    {"first": 1000, "last": 50000, "step": 100, "offset": 0},
)

# For one band, in order:
#   band_stretch          the part of the sweep in which the tone is in the band; only that is walked
#   measure_windows       every window of that part, measured; nothing left out, nothing averaged
#   drop_outlier_windows  the windows that are not the sweep are taken out
#   average_by_frequency  the windows that landed on each frequency are averaged
# The harmonics at a band's first points are read from the band below (HARMONIC_CLEAR_LINE).

# The window is tapered: its middle quarter carries 79% of its weight, counting each weight
# by its size. Placed back-to-back, windows would look hard at a quarter of the audio and
# barely at the rest, and a point's value would depend on where the cut happened to start.
# So the windows overlap: a new one starts every 1/WINDOWS_PER_LENGTH of a window length.
# At 4 the windows' weights add up alike at every part of the audio, to within 6.5%.
WINDOWS_PER_LENGTH = 4
SAMPLES_AT_ONCE = 1 << 20       # windows are transformed this many samples at a time

# A band's part of the sweep runs from where the tone is this much below the band's first
# frequency to where it is this much above its last, and this long beyond at each end.
STRETCH_WIDER = 1.25
STRETCH_MARGIN_S = 0.5

ORDER_LENGTHS = 10              # where the sweep is, at a window, is read from this many window lengths before it and after it
ORDER_STEPS = 2                 # a window may lie this many frequency steps outside what those read
LEVEL_LENGTHS = 5               # a window's level is compared with the windows within this many window lengths either side
LEVEL_FLOOR_DB = 0.5            # it is off level when it is further from their median than this,
LEVEL_TIMES = 4                 # and further than this many times their own scatter

# The window smears a tone over four lines to each side of it. A harmonic is looked for from
# two lines below its place, so with the tone on a low line the search for the 2nd harmonic
# reaches into the tone's own smear, and the search for the 3rd into the 2nd harmonic's.
# From this line up both stay five lines or more clear. A window's harmonic readings are
# used only when its tone is on this line or higher.
HARMONIC_CLEAR_LINE = 7

def ft_window(n):
    a0, a1, a2, a3, a4 = 0.21557895, 0.41663158, 0.277263158, 0.083578947, 0.006947368
    x = np.arange(n)
    w = (a0 - a1*np.cos(2*np.pi*x/(n-1)) + a2*np.cos(4*np.pi*x/(n-1)) - 
         a3*np.cos(6*np.pi*x/(n-1)) + a4*np.cos(8*np.pi*x/(n-1)))
    return w


def band_stretch(sweep, band, Fs):
    """
    The part of a sweep in which the tone is in one band, with room to spare, from where the
    finder read the tone to be (the sweep's track). Only that part is walked for the band.

    A reading that strays into the band from elsewhere can only make the part longer.

    Out: (first sample, last sample) of the sweep, or None when the tone is never in the band.
    """
    times, frequencies = sweep["track"]
    inside = (frequencies >= band["first"]/STRETCH_WIDER) & (frequencies <= band["last"]*STRETCH_WIDER)
    if not inside.any():
        return None
    return (max(0, int((times[inside].min() - STRETCH_MARGIN_S)*Fs)),
            min(len(sweep["signal"]), int((times[inside].max() + STRETCH_MARGIN_S)*Fs)))


def _windows_as_rows(samples, first, count, F, hop):
    """
    `count` windows of F samples each, the first from sample `first` and each next one `hop`
    samples later, as the rows of a table. The table is a view of the samples: nothing is copied.
    The caller sees to it that the last window ends inside the samples.
    """
    stride = samples.strides[0]
    return as_strided(samples[first:], shape=(count, F), strides=(hop*stride, stride), writeable=False)


def measure_windows(sweep, Fs, step, first=0, last=None):
    """
    Walk a sweep, or the part of it from sample `first` to sample `last`, in overlapping
    windows and measure each one.

    A window is Fs / step samples long, and a new one starts every 1/WINDOWS_PER_LENGTH of
    that. Window starts are counted from the sweep's own first sample, so the same windows
    come out whatever part is asked for. For each window: its strongest line, that line's
    level, the other channel's level at the same line, and the levels of the 2nd and 3rd
    harmonics (the strongest of four lines at twice, and at three times, the strongest line:
    from two lines below that place to one above).
    Nothing is left out and nothing is averaged here.

    The windows are transformed many at a time. Each window's numbers are the same as when
    it is transformed alone.

    In:  sweep - see the top of this file. Fs - its rate. step - the band's step, Hz.
    Out: one row per window, in time order, as columns of equal length:
         {"start": the window's first sample,
          "line": its strongest line (times step is its frequency in Hz),
          "response", "crosstalk", "h2", "h3": the four levels, as amplitudes, not dB}
         A level is nan where there is none: crosstalk for a mono sweep, and a harmonic
         that lies beyond the spectrum's top.
    """
    F = int(Fs/step)
    hop = F//WINDOWS_PER_LENGTH
    win = ft_window(F)
    signal, crosstalk = sweep["signal"], sweep["crosstalk"]
    last = signal.shape[0] if last is None else last

    starts = np.arange((first//hop)*hop, last - F, hop, dtype=np.int64)
    line = np.zeros(len(starts), dtype=np.int64)
    levels = {name: np.full(len(starts), np.nan) for name in CURVE_NAMES}
    if len(starts) == 0:
        return {"start": starts, "line": line, **levels}

    at_once = max(1, SAMPLES_AT_ONCE//F)
    for a in range(0, len(starts), at_once):
        b = min(len(starts), a + at_once)
        row = np.arange(b - a)

        y0 = abs(np.fft.rfft(_windows_as_rows(signal, starts[a], b - a, F, hop) * win, axis=1))
        f0 = np.argmax(y0, axis=1) #use largest bin
        line[a:b] = f0
        levels["response"][a:b] = y0[row, f0]

        # f0 >= 1: at line 0 there is nothing below to search.
        for name, times in (("h2", 2), ("h3", 3)):
            reachable = (times*f0 < F/2 - 2) & (f0 >= 1)
            near = np.where(reachable, times*f0 - 2, 0)[:, None] + np.arange(4)[None, :]
            levels[name][a:b] = np.where(reachable, y0[row[:, None], near].max(axis=1), np.nan)

        if crosstalk is not None: # Process second channel if stereo
            y1 = abs(np.fft.rfft(_windows_as_rows(crosstalk, starts[a], b - a, F, hop) * win, axis=1))
            levels["crosstalk"][a:b] = y1[row, f0]

    return {"start": starts, "line": line, **levels}


def _medians_before_and_after(values, count):
    """
    For each row: the median of the `count` values before it, and of the `count` after it.
    Fewer near the two ends; nan where there are none.
    """
    n = len(values)
    before, after = np.full(n, np.nan), np.full(n, np.nan)
    values = values.astype(float)
    if n > count:
        middle = np.median(sliding_window_view(values, count), axis=1)   # middle[j]: of values[j:j + count]
        before[count:] = middle[:n - count]
        after[:n - count] = middle[1:]
    for i in range(1, min(count, n)):
        before[i] = np.median(values[:i])
        after[n - 1 - i] = np.median(values[n - i:])
    return before, after


def on_the_sweep(rows):
    """
    True for each window that is where the sweep is.

    Where the sweep is, at a window, is read from the windows around it in time: the median
    strongest line of the ORDER_LENGTHS window lengths before it, and of those after it. A
    window is on the sweep when its own strongest line lies between those two, give or take
    ORDER_STEPS. Nothing is assumed about how fast the sweep moves or which way. The sweep's
    very first window has nothing before it and its last nothing after it: on that side
    there is no limit.

    A tick while the sweep is elsewhere fails this: it is filed at whatever frequency it peaks at.
    """
    before, after = _medians_before_and_after(rows["line"], ORDER_LENGTHS*WINDOWS_PER_LENGTH)
    low = np.fmin(before, after) - ORDER_STEPS
    high = np.fmax(before, after) + ORDER_STEPS
    low[np.isnan(before)] = -np.inf
    high[np.isnan(after)] = np.inf
    return (rows["line"] >= low) & (rows["line"] <= high)


def level_against_neighbors(rows, use):
    """
    For the windows marked `use`: how far each one's level is from the median level of the
    windows within LEVEL_LENGTHS window lengths either side of it, in dB, and those
    neighbors' own scatter about that median, in dB (1.4826 times their median distance
    from it, which for ordinary scatter is its standard deviation).

    Out: two columns as long as the rows; nan for the windows not marked.
    """
    off = np.full(len(rows["line"]), np.nan)
    scatter = np.full(len(rows["line"]), np.nan)
    db = 20*np.log10(rows["response"][use])
    if len(db) == 0:
        return off, scatter
    count = LEVEL_LENGTHS*WINDOWS_PER_LENGTH
    padded = np.concatenate([np.full(count, np.nan), db, np.full(count, np.nan)])
    neighbors = sliding_window_view(padded, 2*count + 1)
    with np.errstate(all="ignore"):
        middle = np.nanmedian(neighbors, axis=1)
        off[use] = db - middle
        scatter[use] = 1.4826*np.nanmedian(abs(neighbors - middle[:, None]), axis=1)
    return off, scatter


def drop_outlier_windows(rows, band, sweep):
    """
    Take out of one band's rows the windows that are not the sweep. Three rules, in order:

    1. A window filed more than one frequency step outside the sweep's own first to last
       frequency. (The finder reads those two a few cycles inside the sweep, so the true
       ends lie slightly beyond them.)
    2. A window that is not where the sweep is (on_the_sweep).
    3. A window whose level is off: further from its neighbors in time than LEVEL_FLOOR_DB,
       and further than LEVEL_TIMES their own scatter (level_against_neighbors). A dropout
       or a tick while the sweep is at that frequency fails this; a cartridge's response
       does not change like that from one window to the next. The second test keeps the
       rule quiet where a sweep sinks into noise and every window scatters.

    A window that is dropped is dropped from all four curves.

    In:  rows - from measure_windows, at the band's step. band - one of BANDS. sweep - the sweep.
    Out: rows, the same columns, with those windows gone.
    """
    step = band["step"]
    lowest, highest = sorted((sweep["first_frequency"], sweep["last_frequency"]))
    frequency = rows["line"]*step
    keep = (frequency >= lowest - step) & (frequency <= highest + step)

    keep &= on_the_sweep(rows)

    off, scatter = level_against_neighbors(rows, keep)
    with np.errstate(invalid="ignore"):
        keep &= ~((abs(off) > LEVEL_FLOOR_DB) & (abs(off) > LEVEL_TIMES*scatter))

    return {name: column[keep] for name, column in rows.items()}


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


def unclear_frequencies(band):
    """
    The band's frequencies at which its own windows cannot read a harmonic: the tone sits
    below HARMONIC_CLEAR_LINE there. They are the band's first points.
    """
    return [f for f in range(band["first"], band["last"] + 1, band["step"]) if f//band["step"] < HARMONIC_CLEAR_LINE]


def harmonics_for_band_above(rows, band, frequencies):
    """
    The harmonic levels at some of the next band's frequencies, read from this band's
    windows. They are longer, so the same tone sits on a higher line and the harmonics stand
    clear. Only windows whose strongest line is exactly the frequency are used.

    In:  rows - this band's, with the outlier windows gone. frequencies - from unclear_frequencies.
    Out: a dict, "h2" and "h3" -> {frequency: level in dB, this band's offset taken off}
    """
    levels = {"h2": {}, "h3": {}}
    for name in levels:
        for f in frequencies:
            use = (rows["line"]*band["step"] == f) & ~np.isnan(rows[name])
            if use.any():
                levels[name][f] = 20*np.log10(np.mean(rows[name][use])) - band["offset"]
    return levels


# For gaps: where each band starts, and how far apart its points are.
BAND_FIRSTS = np.array([band["first"] for band in BANDS])
BAND_STEPS = np.array([band["step"] for band in BANDS])


def band_frequencies():
    """
    Every frequency a curve can have a point at, for a page that writes a CSV of its own.

    Out: the frequencies of BANDS, in order.
    """
    return [frequency for band in BANDS for frequency in range(band["first"], band["last"] + 1, band["step"])]


def _place(frequency):
    """One frequency's place among the frequencies of BANDS, counted from the first."""
    before = 0
    for band in BANDS:
        if frequency <= band["last"]:
            return before + (frequency - band["first"])/band["step"]
        before += (band["last"] - band["first"])//band["step"] + 1
    return float("nan")


def gaps(frequencies):
    """
    Where a curve has no measured points.

    A curve can have a point at every frequency of BANDS: every 5 Hz from 20 Hz, every 10 Hz
    from 50 Hz, every 20 Hz from 100 Hz, every 100 Hz from 1 kHz. Between its first point and
    its last, a frequency that no window landed on has no point. A gap is one such frequency,
    or several in a row.

    In:  one curve's frequencies, in order, as the analysis gives them.
    Out: a list with one item per gap: [the last frequency measured before it, the first one
         measured after it]. Empty for a curve with no gaps.
    """
    # The usual case, told from the two ends alone: as many points as there are frequencies
    # of BANDS from the first to the last, so none is missing.
    if len(frequencies) < 2 or _place(frequencies[-1]) - _place(frequencies[0]) == len(frequencies) - 1:
        return []

    # Otherwise: a gap follows every point whose next point is more than its band's step away.
    f = np.asarray(frequencies, dtype=float)
    steps = BAND_STEPS[np.maximum(np.searchsorted(BAND_FIRSTS, f[:-1], side="right") - 1, 0)]
    return [[float(f[i]), float(f[i + 1])] for i in np.nonzero(np.diff(f) > steps)[0]]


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
    from_below = {"h2": {}, "h3": {}}       # harmonic levels for this band's first points, read in the band below
    for number, band in enumerate(BANDS):
        # This band also reads the harmonics for the first points of the band above, so it
        # is walked far enough to hold them.
        for_above = unclear_frequencies(BANDS[number + 1]) if number + 1 < len(BANDS) else []
        stretch = band_stretch(sweep, {**band, "last": max([band["last"]] + for_above)}, Fs)
        if stretch is None:
            from_below = {"h2": {}, "h3": {}}
            continue
        rows = measure_windows(sweep, Fs, band["step"], *stretch)
        rows = drop_outlier_windows(rows, band, sweep)
        averaged = average_by_frequency(rows, band)
        for name, (f, a) in averaged.items():
            if name in from_below:
                # Harmonics: this band's own readings from HARMONIC_CLEAR_LINE up; below it,
                # the band below's reading where the response has a point and there is one.
                clear = [(x, y) for x, y in zip(f, a) if x//band["step"] >= HARMONIC_CLEAR_LINE]
                lent = [(x, from_below[name][x]) for x in averaged["response"][0]
                        if x//band["step"] < HARMONIC_CLEAR_LINE and x in from_below[name]]
                f, a = [x for x, _ in lent + clear], [y for _, y in lent + clear]
            curves[name][0].extend(f)
            curves[name][1].extend(a)
        from_below = harmonics_for_band_above(rows, band, for_above)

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
        **{key: sweep.get(key) for key in ("number", "start_time", "end_time", "first_frequency", "last_frequency")},
        **{name: {"f": np.asarray(f).tolist(), "db": np.asarray(a, dtype=float).tolist()}
           for name, (f, a) in curves.items()},
    }

    return measurement


# ---------------------------------------------------------------------------
# The steps for one file. Their order is written here and nowhere else.
# ---------------------------------------------------------------------------

def analysis_steps(source, file_settings=None):
    """
    Read a file, find its sweeps, and analyze each: as a sequence that names each step
    just before doing it, so that a page can show how far the work has gotten.

    It is a generator. Each value it gives is a step's name, to show as it is; what it
    returns at the end is the list of measurements. It lets go of the file's bytes once
    they are read, and of the whole file's audio once the sweeps are out of it.

    In:  source - bytes, path or open file. file_settings - see FILE_DEFAULTS.
    Out: step names, then (as the generator's return value) a list of measurements, one
         for each sweep found in the file.
    """
    file_settings = _settings(file_settings, FILE_DEFAULTS)

    yield "Reading file"
    audio, sample_rate = read_wav(source)
    del source

    if sample_rate < 96000:
        yield "Resampling to 96 kHz"
    audio, Fs = resample_and_equalize(audio, sample_rate, file_settings)

    yield "Finding sweeps"
    sweeps = extract_sweeps(audio, Fs, sample_rate)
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
    Out: a list of measurements, one for each sweep found in the file.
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

def _plot_settings(settings, measurements):
    """
    Plot settings as a dict with the defaults filled in, and with an end frequency of
    "record" replaced by the end frequency of the first measurement's record.
    """
    settings = _settings(settings, SETTINGS_DEFAULTS)
    if settings["end_f"] == "record":
        record = record_of(measurements[0]["test_record"]) if len(measurements) > 0 else None
        if record is None:
            raise ValueError("The record's end frequency was asked for, and the record is not known.")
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


def trim_to_range(measurement, settings):
    """
    The four curves of one measurement, trimmed to the frequency range of interest.
    Nothing here is smoothed yet.

    The range is start_f..end_f, each curve cut at the nearest points on its own frequency list.

    Out: a dict, curve name -> (frequencies, levels)
    """
    curves = {}
    for name in CURVE_NAMES:
        f, a = measurement[name]["f"], measurement[name]["db"]
        curves[name] = slice_frequency_range(f, a, settings["start_f"], settings["end_f"])
    return curves


# A curve is smoothed on an evenly spaced log-frequency grid with this many points per octave:
# finer than the closest points a curve has (100 Hz apart at 48 kHz is 1/333 of an octave).
SMOOTHING_GRID_PER_OCTAVE = 400

# "1/N octave smoothing" usually means each point becomes the average over a band 1/N octave
# wide. Such an average lets half of a ripple through when the ripple is this many times as
# wide as the band (crest to crest). The filter here is set to do the same: it lets half
# through at the same ripple.
RIPPLE_HALVED_PER_BAND = 1.6574


def smooth(frequencies, levels, settings):
    """
    Smooth one curve along log frequency. This is the one place the filter is run.

    The curve's points are not evenly spaced: 5 Hz apart at the bottom, 100 Hz apart from
    1 kHz up. So the filter is not run along the list of points. The curve is put on an
    evenly spaced log-frequency grid, with straight lines between its points; filtered
    there, forward and back; and read back at its own frequencies.

    settings["smoothing"] is the amount of smoothing as a fraction of an octave: 1/24 is
    1/24 octave smoothing. The filter is matched to an average over a band that wide at the
    ripple both cut to half: a ripple RIPPLE_HALVED_PER_BAND times as wide as the band,
    crest to crest. Narrower ripples are cut more and wider ones less, and that holds alike
    everywhere on a plot's frequency axis. Where a curve's points are further apart than
    that ripple, the curve is changed little. None or 0 is no smoothing.

    Past each end the curve is continued as its own mirror image through its end point,
    over two such ripples. A curve's first and last points therefore come out unchanged.

    Out: the smoothed levels. A curve of fewer than two points comes back as it is, and so
         does any curve when there is no smoothing or the setting is finer than the grid.
    """
    frequencies, levels = np.asarray(frequencies, dtype=float), np.asarray(levels, dtype=float)
    if len(levels) < 2 or not settings["smoothing"]:
        return levels
    width = settings["smoothing"]*RIPPLE_HALVED_PER_BAND    # the ripple cut to half, in octaves

    octaves = np.log2(frequencies)
    grid = np.linspace(octaves[0], octaves[-1], max(2, int(np.ceil((octaves[-1] - octaves[0])*SMOOTHING_GRID_PER_OCTAVE)) + 1))
    step = (octaves[-1] - octaves[0])/(len(grid) - 1)
    cutoff = 2*step/width               # as a fraction of the highest ripple the grid can hold
    if cutoff >= 1:
        return levels

    on_grid = np.interp(grid, octaves, levels)
    sos = iirfilter(settings["smoothing_order"], cutoff, btype='lowpass', output='sos')  # Low-pass filter
    beyond = min(len(grid) - 1, int(np.ceil(2*width/step)))
    return np.interp(octaves, grid, sosfiltfilt(sos, on_grid, padtype='odd', padlen=beyond))


def smoothing_mark(settings=None):
    """
    The smoothing as its fraction of an octave, "1/6", for a plot that should say so when it
    is not the standard plot's. "" for the default, and "" for no smoothing: that shows.
    """
    from fractions import Fraction
    amount = _settings(settings, SETTINGS_DEFAULTS)["smoothing"]
    if not amount or abs(amount - SETTINGS_DEFAULTS["smoothing"]) < 1e-9:
        return ""
    return str(Fraction(amount).limit_denominator(1000))


def _trim_and_smooth(measurement, settings):
    """
    The four curves of one measurement, trimmed to the frequency range of interest and
    then smoothed. Each curve is smoothed once, here.

    The trim comes first, so that only points inside the range are smoothed and nothing
    outside it can shape what is shown.

    Out: a dict, curve name -> (frequencies, levels)
    """
    return {name: (f, smooth(f, a, settings)) for name, (f, a) in trim_to_range(measurement, settings).items()}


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
        aout = smooth(fout, levels, whole)
    i = find_nearest(fout, normalize)
    return float(aout[i])


def normalize_levels(measurements, settings=None, curves=None, own=None):
    """
    The level to subtract from each measurement, by the normalizing mode.

    "balance":    a recording's left response sets the level for both of its channels,
                  so the right keeps its level against the left.
    "same_point": each response sets its own level, so every response reads 0 dB.
    "reference":  one chosen response (settings["reference"], an index into measurements)
                  sets the level for all, so all keep their level against it.

    In:  a list of measurements; settings - see SETTINGS_DEFAULTS;
         curves - each measurement's curves already trimmed and smoothed, if the caller has them;
         own - the level each measurement sets by itself (normalize_level), if the caller has them.
    Out: a list of numbers, one per measurement.
    """
    settings = _plot_settings(settings, measurements)
    mode = settings["normalize_mode"]
    if curves is None:
        curves = [None] * len(measurements)
    if own is None:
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
         "level", the number that was subtracted, and "own_level", the number that would
         have been subtracted had this measurement set its level by itself. Each finished
         curve also carries "gaps": where it has no measured points (see gaps).
    """
    settings = _plot_settings(settings, measurements)
    curves = [_trim_and_smooth(measurement, settings) for measurement in measurements]
    own_levels = [normalize_level(measurement, settings, done) for measurement, done in zip(measurements, curves)]
    levels = normalize_levels(measurements, settings, curves, own_levels)

    finished = []
    for measurement, own, level, own_level in zip(measurements, curves, levels, own_levels):
        done = {key: value for key, value in measurement.items() if key not in CURVE_NAMES}
        done["level"] = level
        done["own_level"] = own_level
        for name in CURVE_NAMES:
            f, a = own[name]
            done[name] = {"f": f, "db": [x - level for x in a] if len(a) > 0 else [], "gaps": gaps(f)}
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

    There is a row for every frequency of BANDS from the curves' lowest point to their
    highest. Every value is on the row of the frequency it was measured at, with a blank
    where a curve has no point at that frequency. (The harmonic curves have fewer points
    than the response.) A frequency where no curve has a point is a row of blanks.

    The Explorer's CSV is written by the page, which has its curves, by the same rules:
    comparisonCsv in spa/src/plot/comparison.js.

    In:  one finished measurement.
    Out: text with the columns Frequency, Amplitude, Crosstalk, 2nd Harmonic, 3rd Harmonic.
         Frequency is a whole number; levels have two decimals. A level that rounds to
         zero is written 0.00, never -0.00.
    """
    import csv
    from io import StringIO

    curves = [finished[name] for name in CURVE_NAMES]
    freqs = np.unique(np.concatenate([np.asarray(curve["f"], dtype=float) for curve in curves]))
    if len(freqs) > 0:
        possible = np.array(band_frequencies())
        freqs = np.union1d(freqs, possible[(possible > freqs[0]) & (possible < freqs[-1])])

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
#
# How it is put together, in the order it is written below:
#
#   Figures                new_figure, right_axis
#   What every plot has    draw_normalize_marker, draw_sj_mark, draw_grid, set_frequency_axis,
#                          label_frequency_axis, draw_title, draw_footer, draw_stamp
#   Curves                 draw_curve_set: one curve set's curves onto the axes it is given
#   Where points are missing   draw_gaps: the band and the lighter line where a curve has no points
#   The standard plot      its dB ranges, each set here from the curves; single_plot,
#                          dual_axis_plot and response_plot, the three kinds of plot;
#                          draw_standard, which picks them by style
#   The comparison         draw_comparison
#   Saving                 figure_png, figure_svg; standard_plot and comparison_plot draw and save
#
# A figure is made directly, not through pyplot. Nothing keeps a list of open figures, so
# nothing has to be closed and nothing is left behind when a draw fails. Every call is on a
# named figure or a named axes.
# ---------------------------------------------------------------------------

# matplotlib settings that a figure's axes are made with: small tick marks between the
# numbered ones. They are on only while the axes are being made.
AXES_SETTINGS = {"xtick.minor.visible": True, "ytick.minor.visible": True}


def new_figure(rows, size, **more):
    """
    A figure with `rows` plots, one above the other.

    In:  rows - how many plots; size - (width, height) in inches;
         more - passed on to matplotlib's subplots.
    Out: the figure, and its axes: one axes when rows is 1, otherwise the axes from the top down.
    """
    import matplotlib
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    with matplotlib.rc_context(AXES_SETTINGS):
        fig = Figure(figsize=size)
        FigureCanvasAgg(fig)
        axes = fig.subplots(rows, 1, **more)
    return fig, axes


def right_axis(ax):
    """A second dB axis at the right of a plot, on the same frequency axis."""
    import matplotlib

    with matplotlib.rc_context(AXES_SETTINGS):
        return ax.twinx()


# --- What every plot has ---------------------------------------------------

def draw_normalize_marker(ax, settings):
    """
    Mark the normalize frequency: a magenta line down the plot, or an x at 0 dB when every
    curve reads 0 dB there ("same_point"). Nothing is drawn when the normalize frequency
    lies outside start_f..end_f.
    """
    normalize = settings["normalize"]
    if settings["start_f"] and normalize < int(settings["start_f"]):
        return
    if settings["end_f"] and normalize > int(settings["end_f"]):
        return
    if settings["normalize_mode"] == "same_point":
        ax.plot(normalize, 0, marker = 'x', color = 'm')
    else:
        ax.axline((normalize, 0), (normalize, 1), color = 'm', lw = 1)


# The SJ mark in a plot's upper right corner.
SJ_MARK = {'color':'m','fontsize':25,'alpha':.4,'style':'oblique'}
SJ_MARK_INSET = 0.03    # its distance from the corner, as a fraction of its font size


def draw_sj_mark(ax):
    from matplotlib.offsetbox import AnchoredText

    ax.add_artist(AnchoredText('SJ', frameon=False, borderpad=0, pad=SJ_MARK_INSET,
                               loc=1, prop=dict(SJ_MARK)))


def draw_grid(ax):
    """The grid: black lines at the numbered ticks, light gray ones between; and where the frequency ticks are."""
    ax.grid(True, which="major", axis="both", ls="-", color="black")
    ax.grid(True, which="minor", axis="both", ls="-", color="gainsboro")
    ax.set_xticks([0,20,50,100,500,1000,5000,10000,20000,50000,100000])


def format_freq(x, pos):
    """Format frequency values with k notation for tick labels"""
    if x == 0:
        return '0'
    elif x >= 1000:
        # Format with k suffix, remove trailing zeros and decimal point
        return f'{x/1000:.10g}k'.rstrip('0').rstrip('.')
    else:
        return f'{x:.10g}'


def set_frequency_axis(ax, lowest, highest):
    """
    The frequency range of a plot: from the lowest to the highest frequency drawn, with a
    margin each side of 5% of the width, and at least 0.02 of a decade.
    """
    if lowest > 0:  # Valid for log scale
        log_low, log_high = np.log10(lowest), np.log10(highest)
        margin = max(0.05 * (log_high - log_low), 0.02)
        ax.set_xlim(10**(log_low - margin), 10**(log_high + margin))


def label_frequency_axis(ax):
    """
    The numbers along the frequency axis: 50, 100, 1k, 20k. On a range narrow enough for
    matplotlib to number the ticks in between as well, those are written the same way.
    """
    from matplotlib.ticker import FuncFormatter

    ax.xaxis.set_major_formatter(FuncFormatter(format_freq))
    xlim = ax.get_xlim()
    if xlim[0] > 0:  # Avoid log(0)
        decades = np.log10(xlim[1] / xlim[0])
        minor_fmt = ax.xaxis.get_minor_formatter()
        if hasattr(minor_fmt, 'minor_thresholds') and decades < minor_fmt.minor_thresholds[0]:
            ax.xaxis.set_minor_formatter(FuncFormatter(format_freq))


def draw_title(ax, settings):
    ax.set_title(settings["plot_info"] + "\n", fontsize=16)


def draw_footer(fig, bottom_ax, settings, inches_below=0.6):
    """
    The line under the plot: the equipment at the left, the author at the right.

    inches_below - how far under the bottom plot it goes.
    """
    from matplotlib.transforms import blended_transform_factory

    # Placed across the figure, and down from the bottom plot, so that it keeps its place
    # when the image is trimmed to what is drawn.
    ax_height_inches = bottom_ax.get_position().height * fig.get_figheight()
    y_in_axes_coords = -inches_below / ax_height_inches
    trans = blended_transform_factory(fig.transFigure, bottom_ax.transAxes)

    fig.text(0.125, y_in_axes_coords, settings["equip_info"], alpha=.75, fontsize=10,
             ha='left', va='top', transform=trans)
    fig.text(0.9, y_in_axes_coords, settings["author"], alpha=.75, fontsize=10,
             ha='right', va='top', transform=trans)


def stamp_text(now):
    """The stamp in the plot's lower left corner."""
    return "sjplot.com" + "\n" + "ver. " + __version__  + "\n" + \
        now.strftime("%b %d, %Y %H:%M")


def draw_stamp(fig, now=None, stamp=None):
    """
    now - the date and time for the stamp; the current time if not given.
    stamp - the stamp's whole text, replacing the usual one.
    """
    if stamp is None:
        stamp = stamp_text(now if now is not None else datetime.now())
    fig.text(.17, .118, stamp, fontsize=6)


# --- Curves ----------------------------------------------------------------

CROSSTALK_DASHES = (0, (3, 1, 1, 1))


def draw_curve_set(curve_set, axes, colors, lines, order=CURVE_NAMES, labels=None):
    """
    Draw the curves of one curve set.

    In:  curve_set - a finished result: its four curves by name;
         axes   - curve name -> the axes that curve goes on. A curve it does not name is not drawn;
         colors - curve name -> color;
         lines  - curve name -> how its line is drawn (matplotlib's line arguments);
         order  - the curve names in the order they are drawn: a later line lies over an earlier one;
         labels - curve name -> the name a legend gives it, if the legend is to find the lines itself.
    Out: curve name -> the line drawn, in the order drawn.
    """
    drawn = {}
    for name in order:
        if name not in axes:
            continue
        named = {"label": labels[name]} if labels else {}
        drawn[name], = axes[name].semilogx(curve_set[name]["f"], curve_set[name]["db"],
                                           color=colors[name], **named, **lines[name])
    return drawn


# --- Where points are missing ----------------------------------------------

# Where a curve has no measured points (see gaps), a plot shows it: a band behind the plot,
# and the line across the gap drawn lighter, in the curve's own color. It does so only when
# a gap can be seen at the size the figure is drawn: the longest stretch of line drawn across
# a gap in view is at least GAPS_SHOWN_FROM times as long as the thickest line is thick. The
# stretch is measured along the line as drawn, so a gap where a curve is falling steeply
# counts for its whole length, not only for its width. Then every gap in view is shown, in
# every plot of the figure; otherwise none is, and the lines run straight across.
GAPS_SHOWN_FROM = 2
GAP_BAND_COLOR = '#e2e2e2'
GAP_BAND_MIN_POINTS = 2.25      # a band is never narrower than this: 6 pixels of the saved image
GAP_LINE_STRENGTH = 0.5         # the line across a gap keeps this much of its color; the rest is white


def gap_line_color(color):
    """The color of a line across a gap: the line's own, GAP_LINE_STRENGTH of it and the rest white."""
    from matplotlib.colors import to_hex, to_rgb

    return to_hex([1 - (1 - part)*GAP_LINE_STRENGTH for part in to_rgb(color)])


def draw_gaps(plots):
    """
    Show where the curves of a figure have no measured points, if a gap can be seen (see
    GAPS_SHOWN_FROM). Called when the frequency and dB ranges are final.

    In:  plots - one item per plot of the figure: (the plot's first axes, its curves). The
         bands go on those axes, under everything else. Its curves are a list of (the line
         drawn, the axes it is on, the curve it was drawn from, how its line is drawn:
         matplotlib's line arguments).
    Out: nothing. When the gaps are shown, each line is broken at its gaps, the stretch
         across each gap is drawn again lighter, and a measured point with a gap on each
         side, which no line reaches, is drawn as a point as thick as the line.
    """
    # Each curve that has gaps, with the place of each gap's point before it, and the longest
    # stretch drawn across a gap: from the point before it to the point after, in points on
    # the image. Of a gap that reaches past the frequency range, only the share inside counts,
    # and a gap whose stretch lies outside the frequency or the dB range is not in view at
    # all: it is not counted and gets no band.
    with_gaps, longest, thickest = [], 0, 0
    for ax, curves in plots:
        low, high = ax.get_xlim()
        to_points = 72/ax.figure.dpi
        for line, on, curve, how in curves:
            thickest = max(thickest, line.get_linewidth())
            found = gaps(curve["f"])
            if not found:
                continue
            f, db = np.asarray(curve["f"], dtype=float), np.asarray(curve["db"], dtype=float)
            starts = np.searchsorted(f, [gap[0] for gap in found])
            before = on.transData.transform(np.column_stack([f[starts], db[starts]]))
            after = on.transData.transform(np.column_stack([f[starts + 1], db[starts + 1]]))
            inside = np.clip(np.log(np.minimum(f[starts + 1], high)/np.maximum(f[starts], low))/np.log(f[starts + 1]/f[starts]), 0, 1)
            bottom, top = sorted(on.get_ylim())
            in_view = ((inside > 0) & (np.maximum(db[starts], db[starts + 1]) >= bottom)
                       & (np.minimum(db[starts], db[starts + 1]) <= top))
            if in_view.any():
                longest = max(longest, np.max((np.hypot(*(after - before).T)*to_points*inside)[in_view]))
            with_gaps.append((ax, line, on, how, found, f, db, starts, in_view))

    if not with_gaps or longest < GAPS_SHOWN_FROM*thickest:
        return

    for ax, line, on, how, found, f, db, starts, in_view in with_gaps:
        low, high = ax.get_xlim()
        half_least = GAP_BAND_MIN_POINTS/2/(ax.get_window_extent().width*72/ax.figure.dpi/np.log10(high/low))    # in decades
        for first, last in np.asarray(found)[in_view]:
            edges = np.log10([first, last])
            if edges[1] - edges[0] < 2*half_least:
                edges = edges.mean() + np.array([-half_least, half_least])
            ax.axvspan(10**edges[0], 10**edges[1], color=GAP_BAND_COLOR, lw=0)

        # The line, broken at each gap: a point with no level is put in after the point before it.
        line.set_data(np.insert(f, starts + 1, np.sqrt(f[starts]*f[starts + 1])),
                      np.insert(db, starts + 1, np.nan))

        # The stretch across each gap, lighter, under the line.
        across_f = np.column_stack([f[starts], f[starts + 1], f[starts + 1]]).ravel()
        across_db = np.column_stack([db[starts], db[starts + 1], np.full(len(starts), np.nan)]).ravel()
        on.plot(across_f, across_db, color=gap_line_color(line.get_color()), zorder=line.get_zorder() - 0.1, **how)

        alone = starts[1:][starts[1:] == starts[:-1] + 1]      # a gap's point before it is the point after the gap before
        if len(alone):
            on.plot(f[alone], db[alone], linestyle='none', marker='o', markersize=line.get_linewidth(),
                    markeredgewidth=0, color=line.get_color(), alpha=line.get_alpha(), zorder=line.get_zorder())


# --- The standard plot -----------------------------------------------------

# The first sweep is drawn in blues, the second in reds.
STANDARD_COLORS = ({"response": '#0000ff', "crosstalk": '#0000ff', "h2": '#0080ff', "h3": '#00dfff'},
                   {"response": '#ff0000', "crosstalk": '#ff0000', "h2": '#ff8000', "h3": '#ffdf00'})
STANDARD_LINES = {"response": {}, "crosstalk": {"linestyle": CROSSTALK_DASHES},
                  "h2": {"alpha": 1, "linewidth": 0.75}, "h3": {"alpha": 1, "linewidth": 0.75}}
STANDARD_LABELS = {"response": 'Freq Response', "crosstalk": 'Crosstalk',
                   "h2": '2ⁿᵈ Harmonic', "h3": '3ʳᵈ Harmonic'}
# The order the curves are drawn in: the crosstalk last, over the harmonics.
STANDARD_ORDER = ("response", "h2", "h3", "crosstalk")


def draw_standard_curves(sweeps, axes):
    """Each sweep's curves onto the axes given for them. Out: one {curve name: line} per sweep."""
    return [draw_curve_set(sweep, axes, colors, STANDARD_LINES, STANDARD_ORDER, STANDARD_LABELS)
            for sweep, colors in zip(sweeps, STANDARD_COLORS)]


def standard_lines(sweeps, drawn, axes):
    """A standard plot's lines as draw_gaps takes them: (the line, its axes, its curve, how it is drawn)."""
    return [(line, axes[name], sweep[name], STANDARD_LINES[name])
            for sweep, lines in zip(sweeps, drawn) for name, line in lines.items()]


def _two_color_handler():
    """How a legend draws an entry that stands for two sweeps: a blue line over a red one."""
    from matplotlib.lines import Line2D
    from matplotlib.legend_handler import HandlerBase

    class TwoLines(HandlerBase):
        def create_artists(self, legend, orig_handle,
                           x0, y0, width, height, fontsize, trans):

            l1 = Line2D([x0,y0+width], [0.7*height,0.7*height],
                               color=orig_handle[0], linestyle=orig_handle[1])

            l2 = Line2D([x0,y0+width], [0.3*height,0.3*height],
                               color=orig_handle[2], linestyle=orig_handle[3])
            return [l1, l2]

    return TwoLines()


def draw_standard_legend(ax, drawn, names):
    """
    The legend of a standard plot, in its lower right corner: one entry for each kind of curve
    in names. With one sweep an entry shows that curve's line; with two, the first sweep's
    line over the second's.

    drawn - one {curve name: line} per sweep, from draw_standard_curves.
    """
    labels = [STANDARD_LABELS[name] for name in names]
    if len(drawn) == 1:
        ax.legend([drawn[0][name] for name in names], labels, loc=4)
    else:
        entries = [(STANDARD_COLORS[0][name], STANDARD_LINES[name].get("linestyle", "-"),
                    STANDARD_COLORS[1][name], STANDARD_LINES[name].get("linestyle", "-")) for name in names]
        ax.legend(entries, labels, handler_map={tuple: _two_color_handler()}, loc=4)


# The dB ranges. Each is set here, from the curves, as tight as it can be. None is left to
# matplotlib's own choice of range, whose steps are coarse: a range it widens by one step
# makes every difference on the plot look smaller.
DB_ROOM = 2                 # dB left clear under the lowest point drawn and over the highest
LEFT_AXIS_FLOOR = -30       # the left axis of a dual-axis plot always reaches down at least this far
RESPONSE_PLOT_DB = 5        # a plot of the response alone runs from minus this to plus this
# The top of a dual-axis plot's left axis when no sweep has crosstalk, by how high the
# response peaks above 0 dB, the level normalizing set: under 0.5 dB, +2 dB; and so on.
# From the last step up it is the first whole dB that leaves at least 1 dB over the peak.
TOPS_WITHOUT_CROSSTALK = ((0.5, 2), (2, 3), (4, 5), (7, 7))


def _levels(sweeps, *names):
    """Every level of the named curves of every sweep, as one list."""
    return [level for sweep in sweeps for name in names for level in sweep[name]["db"]]


def single_plot_range(ax, sweeps):
    """The dB range of a single plot: from under the lowest point drawn to over the highest."""
    levels = _levels(sweeps, *CURVE_NAMES)
    ax.set_ylim(min(levels) - DB_ROOM, max(levels) + DB_ROOM)


def response_range(ax, sweeps):
    """
    The dB range of a plot of the response alone: -5 to +5 dB. When a response passes one
    end, only that end moves, to the curve and half a dB more; a whole dB more once the plot
    is over 20 dB tall and its ticks are further apart.
    """
    levels = _levels(sweeps, "response")
    low, high = min(levels), max(levels)
    for room in (0.5, 1):
        bottom = -RESPONSE_PLOT_DB if low >= -RESPONSE_PLOT_DB else low - room
        top = RESPONSE_PLOT_DB if high <= RESPONSE_PLOT_DB else high + room
        if top - bottom <= 20:
            break
    ax.set_ylim(bottom, top)


def dual_axis_range(left, right, sweeps):
    """
    The dB ranges of a dual-axis plot.

    Left axis. Top: DB_ROOM over the highest response point. Bottom: DB_ROOM under the lowest
    crosstalk point, and never above LEFT_AXIS_FLOOR. When no sweep has crosstalk the bottom
    is the floor and the top is from TOPS_WITHOUT_CROSSTALK.

    Right axis. The left one times a factor: 0 dB is then at the same height on both, and
    the left is not moved to bring that about. The factor is what puts the lowest harmonic
    point DB_ROOM clear of the bottom, unless the highest harmonic point would then come
    within DB_ROOM of the top: then it is what puts that point DB_ROOM under the top. With
    no harmonic points it is 1.
    """
    peak = max(_levels(sweeps, "response"))
    crosstalk = _levels(sweeps, "crosstalk")
    if crosstalk:
        bottom, top = min(LEFT_AXIS_FLOOR, min(crosstalk) - DB_ROOM), peak + DB_ROOM
    else:
        bottom = LEFT_AXIS_FLOOR
        top = next((top for under, top in TOPS_WITHOUT_CROSSTALK if peak < under), np.ceil(peak + 1))
    left.set_ylim(bottom, top)

    factor = 1.0
    harmonics = _levels(sweeps, "h2", "h3")
    if harmonics:
        factor = (min(harmonics) - DB_ROOM)/bottom
        if max(harmonics) + DB_ROOM > factor*top:
            factor = (max(harmonics) + DB_ROOM)/top
    right.set_ylim(factor*bottom, factor*top)


def single_plot(ax, sweeps):
    """A single plot: response, crosstalk and harmonics on one dB axis. Out: its lines (see standard_lines)."""
    axes = dict.fromkeys(CURVE_NAMES, ax)
    drawn = draw_standard_curves(sweeps, axes)
    draw_standard_legend(ax, drawn, STANDARD_ORDER if len(sweeps) == 1 else CURVE_NAMES)
    single_plot_range(ax, sweeps)
    ax.set_ylabel("Amplitude (dB)")
    return standard_lines(sweeps, drawn, axes)


def dual_axis_plot(left, sweeps):
    """
    A dual-axis plot: response and crosstalk on the left dB axis, harmonics on a second dB
    axis at the right, with 0 dB at the same height on both. Out: its lines (see standard_lines).
    """
    right = right_axis(left)
    axes = {"response": left, "crosstalk": left, "h2": right, "h3": right}
    drawn = draw_standard_curves(sweeps, axes)
    draw_standard_legend(right, drawn, CURVE_NAMES)
    dual_axis_range(left, right, sweeps)
    left.set_ylabel("Amplitude (dB)")
    right.set_ylabel("Distortion (dB)")
    return standard_lines(sweeps, drawn, axes)


def response_plot(ax, sweeps):
    """A plot of the response alone. Out: its lines (see standard_lines)."""
    axes = {"response": ax}
    drawn = draw_standard_curves(sweeps, axes)
    draw_standard_legend(ax, drawn, ("response",))
    response_range(ax, sweeps)
    ax.set_ylabel("Amplitude (dB)")
    return standard_lines(sweeps, drawn, axes)


def draw_plus_minus_boxes(ax, sweeps, settings):
    """
    The +/- dB box of each sweep, one under the other, at the left of a plot, just under
    where the first response starts.
    """
    start = sweeps[0]["response"]
    for sweep, color, down in zip(sweeps, ('b', 'r'), (-20, -34.5)):
        plus, minus = plus_minus_db(sweep, settings)
        bbox_args = dict(boxstyle="round", color='b', fc='w', ec=color, alpha=1, pad=.15)
        ax.annotate('+' + str(plus) + ', ' + u"−" + str(minus) + ' dB', color = color,
                    xy=(start["f"][0], (start["db"][0]-1)), xycoords='data',
                    xytext=(-10, down), textcoords='offset points',
                    ha="left", va="center", bbox=bbox_args)


def draw_standard(finished, settings=None, now=None, stamp=None):
    """
    Draw a standard plot, in one of the three styles (PLOT_STYLES).

    In:  finished - a list of one or two finished results (from trim_smooth_normalize).
         The first is drawn blue, the second red.
         settings - see SETTINGS_DEFAULTS.
         now - the date and time for the stamp; the current time if not given.
         stamp - the stamp's whole text, replacing the usual one.
    Out: a matplotlib figure. Save it with figure_png or figure_svg.
    """
    settings = _settings(settings, SETTINGS_DEFAULTS)
    style = settings["plot_style"]
    sweeps = finished[:2]

    if style == "single":
        fig, plot = new_figure(1, (14,6))
        lines = [single_plot(plot, sweeps)]
        plots = [plot]
    elif style == "dual_axis":
        fig, plot = new_figure(1, (14,6), sharex=True)
        lines = [dual_axis_plot(plot, sweeps)]
        plots = [plot]
    elif style == "dual_axis_zoom":
        from matplotlib.gridspec import GridSpec
        fig, (upper, lower) = new_figure(2, (14,10), sharex=True)
        lower_lines = dual_axis_plot(lower, sweeps)
        lines = [response_plot(upper, sweeps), lower_lines]
        # The upper plot takes a third of the height.
        gs = GridSpec(2, 1, height_ratios=[1, 2])
        upper.set_position(gs[0].get_position(fig))
        lower.set_position(gs[1].get_position(fig))
        plots = [upper, lower]
    else:
        raise ValueError(f"Unknown plot style: {style}")
    plots[-1].set_xlabel("Frequency (Hz)")

    for ax in plots:
        draw_normalize_marker(ax, settings)
        draw_sj_mark(ax)
        draw_grid(ax)
    draw_plus_minus_boxes(plots[0], sweeps, settings)

    # The frequency range covers every response drawn.
    frequencies = [f for sweep in sweeps for f in sweep["response"]["f"]]
    for ax in plots:
        if len(frequencies) > 0:
            set_frequency_axis(ax, np.min(frequencies), np.max(frequencies))
        label_frequency_axis(ax)
    # Where a curve has no measured points: judged once for the figure, so its plots agree.
    draw_gaps(list(zip(plots, lines)))

    draw_title(plots[0], settings)
    draw_footer(fig, plots[-1], settings)
    draw_stamp(fig, now, stamp)
    return fig


# --- The comparison --------------------------------------------------------

# matplotlib's "tab20": its ten default colors first, in its order, then the pale version of each.
COMPARISON_COLORS = ('#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd',
                     '#8c564b', '#e377c2', '#7f7f7f', '#bcbd22', '#17becf',
                     '#aec7e8', '#ffbb78', '#98df8a', '#ff9896', '#c5b0d5',
                     '#c49c94', '#f7b6d2', '#c7c7c7', '#dbdb8d', '#9edae5')

# In a comparison every curve of a set has the set's color, and the kind of curve shows in its line.
COMPARISON_LINES = {"response": {}, "crosstalk": {"linestyle": CROSSTALK_DASHES},
                    "h2": {"linewidth": 0.75}, "h3": {"linewidth": 0.75, "alpha": 0.7}}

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


def align_yaxis(ax1, ax2):
    """
    The dB ranges of two axes of one plot, widened until 0 dB is at the same height on both.
    Used by the comparison when the page gives it no ranges.
    """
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


def shown_curves(item):
    """The curves of one curve set that a comparison draws: those asked for in "show" that have points."""
    return [name for name in CURVE_NAMES
            if name in item.get("show", ("response",)) and len(item[name]["f"]) > 0]


def _across_rows(entries, columns):
    """
    Legend entries reordered so that they read in order across each row. matplotlib fills a
    legend down its columns; given this order it comes out across its rows.
    """
    return [entry for column in range(columns) for entry in entries[column::columns]]


def draw_smoothing_fraction(fig, ax, fraction):
    """
    Write the smoothing's fraction, "1/6", just left of the SJ mark, on the mark's baseline
    and in its color. It is placed from the mark's own measurements, so the mark is not moved.
    """
    from matplotlib.font_manager import FontProperties

    renderer = fig.canvas.get_renderer()
    mark_font = FontProperties(size=SJ_MARK['fontsize'], style=SJ_MARK['style'])
    width = renderer.get_text_width_height_descent('SJ', mark_font, False)[0]
    # The mark's baseline is set from the font's own height, measured as matplotlib does on
    # "lp". It comes out one more inset down than that: checked by the pixel, the digits'
    # feet then stand on the same row as the foot of the S.
    _, height, descent = renderer.get_text_width_height_descent('lp', mark_font, False)
    to_points = 72/fig.dpi
    inset = SJ_MARK_INSET*SJ_MARK['fontsize']       # the mark's own distance from the corner, in points
    ax.annotate(
        fraction, xy=(1, 1), xycoords='axes fraction', textcoords='offset points',
        xytext=(-(inset + width*to_points + 5), -(2*inset + (height - descent)*to_points)),
        ha='right', va='baseline', color=SJ_MARK['color'], alpha=SJ_MARK['alpha'], fontsize=13)


def draw_comparison_legend(fig, ax, handles, handle_labels):
    """
    The comparison's legend: under the axis label, outside the plot. It is never wider than
    the plot: it takes as many columns as fit, and its entries read in order across each row.

    Out: how far under the plot the legend ends, in inches. The footer goes there.
    """
    import matplotlib
    from matplotlib.font_manager import FontProperties

    ax_height_inches = ax.get_position().height * fig.get_figheight()
    renderer = fig.canvas.get_renderer()
    plot_width = ax.get_window_extent(renderer).width
    legend_inches = 0.56
    spacing = {"columnspacing": 1.6, "handlelength": 1.6, "handletextpad": 0.8}
    # The column count is worked out from the labels' widths, then checked on the legend
    # as laid out; one fewer is tried if it came out too wide.
    font = FontProperties(size=matplotlib.rcParams["legend.fontsize"])
    em = font.get_size_in_points() * fig.dpi / 72
    widths = [renderer.get_text_width_height_descent(label, font, False)[0]
              + (spacing["handlelength"] + spacing["handletextpad"] + spacing["columnspacing"]) * em
              for label in handle_labels]
    fitting = [columns for columns in range(1, min(len(handles), 12) + 1)
               if sum(max(widths[column::columns]) for column in range(columns))
               <= plot_width + spacing["columnspacing"] * em]
    for columns in range(max(fitting, default=1), 0, -1):
        legend = ax.legend(_across_rows(handles, columns), _across_rows(handle_labels, columns),
                           loc="upper center", ncol=columns, frameon=False,
                           bbox_to_anchor=(0.5, -legend_inches / ax_height_inches),
                           borderaxespad=0, borderpad=0, **spacing)
        legend_box = legend.get_window_extent(renderer)
        if legend_box.width <= plot_width or columns == 1:
            break
        legend.remove()
    return legend_inches + legend_box.height / fig.dpi + 0.14


def draw_comparison(items, settings=None, now=None, stamp=None):
    """
    Draw a comparison of several curve sets on one plot.

    In:  items - a list of finished results (from trim_smooth_normalize), each with two more keys:
             "color": a number; the set is drawn in the color of that number in
                       COMPARISON_COLORS (the twenty-first repeats the first),
             "show":   which of its curves to draw, from "response", "crosstalk",
                       "h2", "h3".
         settings - see SETTINGS_DEFAULTS. now, stamp - as draw_standard.
    Out: a matplotlib figure. Save it with figure_png or figure_svg.

    Harmonics go on a second axis at the right only when a response is also drawn.

    The legend lists the curve sets in the order given, under the plot.

    settings["view"], when given, is the region to draw: the axes take its ranges as they
    are, in place of the ranges worked out from the curves.

    settings["smoothing"] is not applied here (the curves come in finished). When it is
    neither the default nor none, its fraction is written beside the SJ mark: see smoothing_mark.

    Where a curve has no measured points, that is shown when a gap can be seen at the
    size it is drawn: see draw_gaps.
    """
    settings = _settings(settings, SETTINGS_DEFAULTS)
    view = settings["view"] or {}

    fig, ax = new_figure(1, (14,6))

    shown = [shown_curves(item) for item in items]
    any_response = any("response" in names for names in shown)
    any_crosstalk = any("crosstalk" in names for names in shown)
    any_harmonic = any("h2" in names or "h3" in names for names in shown)

    # Harmonics get their own axis only when drawn together with a response.
    right = right_axis(ax) if (any_harmonic and any_response) else None
    harmonic_ax = right if right is not None else ax
    top_ax = harmonic_ax        # the axes drawn last, over the other: the marks go on it
    axes = {"response": ax, "crosstalk": ax, "h2": harmonic_ax, "h3": harmonic_ax}

    handles, handle_labels = [], []
    frequencies, response_levels = [], []
    lines = []      # every line drawn, with its axes and its curve, for draw_gaps
    for item, names, label in zip(items, shown, comparison_labels(items, settings)):
        color = COMPARISON_COLORS[int(item.get("color", 0)) % len(COMPARISON_COLORS)]
        drawn = draw_curve_set(item, {name: axes[name] for name in names},
                               dict.fromkeys(CURVE_NAMES, color), COMPARISON_LINES)
        for name in drawn:
            frequencies.extend((np.min(item[name]["f"]), np.max(item[name]["f"])))
            lines.append((drawn[name], axes[name], item[name], COMPARISON_LINES[name]))
        if "response" in drawn:
            response_levels.extend((np.min(item["response"]["db"]), np.max(item["response"]["db"])))
        # One legend entry per curve set, on its first line drawn.
        if drawn:
            first = next(iter(drawn))
            handles.append(drawn[first])
            handle_labels.append(label + CURVE_KIND_NAMES[first])

    # Y axis: +/-5 dB; automatic if a response goes outside it, or if crosstalk
    # (or harmonics with no response) is on the main axis.
    ax.set_ylim(-5,5)
    outside = any_response and (min(response_levels) < -5 or max(response_levels) > 5)
    if outside or any_crosstalk or (any_harmonic and right is None):
        ax.autoscale(enable=True, axis='y')

    # A region to draw replaces the ranges worked out above.
    if view.get("y"):
        ax.set_ylim(*view["y"])

    if right is not None:
        if view.get("y2"):
            right.set_ylim(*view["y2"])
        elif not view.get("y"):
            new_lim1, new_lim2 = align_yaxis(ax, right)
            ax.set_ylim(new_lim1)
            right.set_ylim(new_lim2)
        right.set_ylabel("Distortion (dB)")

    ax.set_ylabel("Amplitude (dB)" if (any_response or any_crosstalk or not any_harmonic) else "Distortion (dB)")
    ax.set_xlabel("Frequency (Hz)")

    # The normalize marker below must not move the y range: hold it where it is now.
    ax.set_ylim(ax.get_ylim())
    draw_normalize_marker(ax, settings)

    draw_sj_mark(top_ax)
    # Smoothing other than the standard plot's is written beside the SJ mark.
    fraction = smoothing_mark(settings)
    if fraction:
        draw_smoothing_fraction(fig, top_ax, fraction)

    draw_grid(ax)

    # X range: the region asked for, or everything drawn plus the standard plot's margin.
    if view.get("x"):
        ax.set_xlim(*view["x"])
    elif frequencies:
        set_frequency_axis(ax, min(frequencies), max(frequencies))
    label_frequency_axis(ax)
    draw_gaps([(ax, lines)])

    draw_title(ax, settings)

    # The legend goes under the axis label, and the image grows downward to hold it. The
    # footer is placed as on a standard plot, or under the legend when there is one.
    if handles:
        draw_footer(fig, ax, settings, draw_comparison_legend(fig, ax, handles, handle_labels))
    else:
        draw_footer(fig, ax, settings)
    draw_stamp(fig, now, stamp)
    return fig


# --- Saving ----------------------------------------------------------------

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


def comparison_plot(items, settings=None, now=None, stamp=None):
    """
    Draw a comparison and return its image.

    In:  items, settings, now, stamp - as draw_comparison.
    Out: {"png": the image's bytes}
    """
    return {"png": figure_png(draw_comparison(items, settings, now=now, stamp=stamp))}


def standard_plot(results, settings=None, now=None, stamp=None):
    """
    Trim, smooth and normalize one or two measurements and draw them as a standard plot.
    Given more than two, it takes the first two and ignores the rest.

    In:  results - a list of measurements. settings - see
         SETTINGS_DEFAULTS. now, stamp - as draw_standard.
    Out: {"png": the image's bytes,
          "svg": the same figure as a vector drawing (text),
          "csv": one CSV text per measurement,
          "plus_minus": one [plus, minus] pair per measurement}
    """
    if len(results) > 2:
        logger.info(f"These files hold {len(results)} sweeps. The standard plot takes the first two.")
        results = results[:2]
    settings = _plot_settings(settings, results)
    finished = trim_smooth_normalize(results, settings)
    fig = draw_standard(finished, settings, now=now, stamp=stamp)
    return {
        "png": figure_png(fig),
        "svg": figure_svg(fig),
        "csv": [csv_text(f) for f in finished],
        "plus_minus": [[float(x) for x in plus_minus_db(f, settings)] for f in finished],
    }
