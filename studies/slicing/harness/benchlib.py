"""
Bench for the slicing study: made-up sweeps where the truth is known, and scoring.

    engine(path)              load an engine file as a module (work/SJPlot_today.py by default)
    engine_path(name)         one of the engines build_engines.py makes: work/SJPlot_<name>.py
    recordings()              the folder the recordings are in, from the environment variable SJPLOT_RECORDINGS
    make_sweep(...)           a stereo made-up sweep, with what is true about it
    run(sj, case)             the sweep through the engine: measurement, finished (Standard), rows per band
    score(sj, case, result)   errors against the truth, point by point, per curve
"""
import importlib.util
import os
import sys

import numpy as np

sys.dont_write_bytecode = True     # nothing is left beside the engine

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))        # the repository
WORK = os.path.join(HERE, "work")       # the engines build_engines.py makes; not tracked
OUT = os.path.join(HERE, "out")         # every result; not tracked
BASE = "a7bd1b0"                        # the commit the study was run against: engine 19.1.0
os.makedirs(OUT, exist_ok=True)
FS = 96000
TONE = 0.25                 # the tone's amplitude where the response is 0 dB

REGIONS = [(20, 45), (50, 90), (100, 280), (300, 980), (1000, 1900), (2000, 9900), (10000, 20000), (20100, 50000)]


def region_name(r):
    def k(x):
        return f"{x/1000:g}k" if x >= 1000 else f"{x:g}"
    return f"{k(r[0])}-{k(r[1])}"


def engine_path(name):
    """work/SJPlot_<name>.py, one of the engines build_engines.py makes."""
    path = os.path.join(WORK, f"SJPlot_{name}.py")
    if not os.path.exists(path):
        raise SystemExit(f"{path} is not there. Run  python3 build_engines.py  first"
                         + ("  and then  python3 make_ends.py" if name == "ends" else "")
                         + ("  and then  python3 make_proto.py" if name == "proto" else "") + ".")
    return path


def recordings():
    """The folder the recordings are in. It is only read."""
    folder = os.environ.get("SJPLOT_RECORDINGS")
    if not folder or not os.path.isdir(folder):
        raise SystemExit("Set the environment variable SJPLOT_RECORDINGS to the folder the recordings are in. It is only read.")
    return folder


def engine(path=None, name="sj_engine"):
    path = path or os.environ.get("SJ_ENGINE") or engine_path("today")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- what is true -----------------------------------------------------------

def flat(f):
    return np.zeros_like(np.asarray(f, dtype=float))


def shaped(f):
    """A bass rise (+3 dB at 20 Hz, gone by 100 Hz) and a treble peak (+8 dB at 14 kHz, falling above)."""
    f = np.asarray(f, dtype=float)
    bass = 10*np.log10(1 + (20.0/f)**2)
    x = f/14000.0
    peak = -10*np.log10((1 - x*x)**2 + (x/2.5)**2)
    return bass + peak


def crosstalk_curve(f):
    """Crosstalk against the response, dB: -30 at 1 kHz, rising smoothly to about -20 at 20 Hz and 20 kHz."""
    f = np.asarray(f, dtype=float)
    return -30 + 10*(np.log10(f/1000.0)/np.log10(20.0))**2


RESPONSES = {"flat": flat, "shaped": shaped}
H2_DB, H3_DB = -30.0, -45.0


def make_sweep(speed, first, last=20000.0, response="flat", noise=None, Fs=FS, lead_s=2.0, tail_s=2.0,
               harmonics=True, seed=1, linear=None):
    """
    A stereo made-up sweep: the tone in channel 0, its crosstalk in channel 1.

    speed - octaves a second (log sweep). linear - Hz a second, for a linear sweep instead.
    noise - None, or a function (count, Fs, generator) -> samples by 2 channels, added over the whole file.
    Out: {"audio", "Fs", "speed", "first", "last", "response", "start": the sweep's first sample, "length"}
    """
    if linear:
        T = (last - first)/linear
        t = np.arange(int(T*Fs))/Fs
        f = first + linear*t
        phase = 2*np.pi*(first*t + 0.5*linear*t*t)
    else:
        T = np.log2(last/first)/speed
        t = np.arange(int(T*Fs))/Fs
        f = first*2.0**(speed*t)
        phase = 2*np.pi*first*(2.0**(speed*t) - 1)/(speed*np.log(2))
    A = TONE*10**(RESPONSES[response](f)/20)
    signal = A*np.sin(phase)
    if harmonics:
        top = 0.47*Fs
        signal += np.where(2*f < top, A*10**(H2_DB/20)*np.sin(2*phase + 0.7), 0.0)
        signal += np.where(3*f < top, A*10**(H3_DB/20)*np.sin(3*phase + 1.9), 0.0)
    other = A*10**(crosstalk_curve(f)/20)*np.sin(phase + 2.1)

    lead, tail = int(lead_s*Fs), int(tail_s*Fs)
    audio = np.zeros((lead + len(t) + tail, 2))
    audio[lead:lead + len(t), 0] = signal
    audio[lead:lead + len(t), 1] = other
    if noise is not None:
        audio += noise(len(audio), Fs, np.random.default_rng(seed))
    return {"audio": audio, "Fs": Fs, "speed": speed, "first": first, "last": last, "response": response,
            "start": lead, "length": len(t), "linear": linear, "noisy": noise is not None}


def floor_noise(db=-90.0):
    """White noise this far below the tone, over the whole band: a 'clean' file is not digital silence."""
    def make(count, Fs, rng):
        return TONE*10**(db/20)*rng.standard_normal((count, 2))
    return make


def noise_from_psd(path, scale_db=0.0):
    """
    Noise with the spectrum saved from a real recording's quiet groove (survey.py writes it):
    random phases, each channel its own. The saved levels are against the tone at 1 kHz, so the
    noise stands against the made-up tone as it did against the real one.
    """
    saved = np.load(path)
    freq, psd = saved["quiet_freq"], saved["quiet_psd"]         # psd: (2, n), power per Hz, tone at 1 kHz = amplitude 1

    def make(count, Fs, rng):
        n = count + (count % 2)
        f = np.fft.rfftfreq(n, 1/Fs)
        out = np.zeros((n, 2))
        for c in range(2):
            density = np.interp(f, freq, psd[c], left=psd[c][0], right=psd[c][-1])
            # A real signal of n samples whose spectrum has this power per Hz.
            size = np.sqrt(density*Fs*n/2.0)
            spectrum = size*(rng.standard_normal(len(f)) + 1j*rng.standard_normal(len(f)))/np.sqrt(2)
            spectrum[0] = 0
            out[:, c] = np.fft.irfft(spectrum, n)
        return TONE*10**(scale_db/20)*out[:count]
    return make


# --- through the engine -----------------------------------------------------

def band_rows(sj, sweep, Fs):
    """Per band: the rows of every window before the outlier rules, and which of them were kept."""
    if hasattr(sj, "ROWS_HOOK"):
        sj.ROWS_HOOK = []
        sj.analyze_sweep(sweep, Fs, {"id": "rows", "name": "rows"}, Fs)
        out, sj.ROWS_HOOK = sj.ROWS_HOOK, None
        return out
    out = []
    for number, band in enumerate(sj.BANDS):
        for_above = sj.unclear_frequencies(sj.BANDS[number + 1]) if number + 1 < len(sj.BANDS) else []
        stretch = sj.band_stretch(sweep, {**band, "last": max([band["last"]] + for_above)}, Fs)
        if stretch is None:
            out.append(None)
            continue
        rows = sj.measure_windows(sweep, Fs, band["step"], *stretch)
        kept = sj.drop_outlier_windows(rows, band, sweep)
        out.append({"band": band, "all": rows, "kept": kept})
    return out


STANDARD = {"normalize": 1000, "normalize_mode": "balance", "start_f": None}


def run(sj, case, rows=False, end_f=None):
    audio, Fs = case["audio"], case["Fs"]
    sweeps = sj.extract_sweeps(audio, Fs, Fs)
    result = {"found": len(sweeps)}
    # The made-up sweep is the one in channel 0 that overlaps where it was put.
    sweep = sweeps[0]
    result["sweep"] = {k: sweep[k] for k in ("start_time", "end_time", "first_frequency", "last_frequency")}
    m = sj.analyze_sweep(sweep, Fs, {"id": "bench", "name": "bench"}, Fs)
    result["measurement"] = m
    result["finished"] = sj.trim_smooth_normalize([m], {**STANDARD, "end_f": end_f})[0]
    if rows:
        result["rows"] = band_rows(sj, sweep, Fs)
        result["track"] = sweep["track"]
    return result


def absolute_db(sj, Fs=FS):
    """What the engine reads, as analyzed, for a tone at the bench's 0 dB: the last band's window sum."""
    F = int(Fs/sj.BANDS[-1]["step"])
    return 20*np.log10(TONE*sj.ft_window(F).sum()/2)


def truth(case, name, f):
    f = np.asarray(f, dtype=float)
    base = RESPONSES[case["response"]](f)
    if name == "response":
        return base
    if name == "crosstalk":
        return base + crosstalk_curve(f)
    # A harmonic is made only below 0.47 of the rate; nothing is true about it above that.
    times = 2 if name == "h2" else 3
    return np.where(times*f < 0.46*case["Fs"], base + (H2_DB if name == "h2" else H3_DB), np.nan)


def score(sj, case, result, smoothing=1/24):
    """
    Point by point, each curve against the truth.

    Out: {curve: {"f", "raw": as analyzed, against the absolute truth,
                  "std": as the Standard plot draws it (smoothed, 0 dB at 1 kHz), against the truth
                         put through the same smoothing and set to 0 dB at 1 kHz}}
    """
    out = {}
    zero = absolute_db(sj, case["Fs"])
    m, done = result["measurement"], result["finished"]
    settings = sj._settings(None, sj.SETTINGS_DEFAULTS)
    # The level the Standard plot takes off: the truth's own at the response point nearest 1 kHz.
    rf = np.asarray(done["response"]["f"], dtype=float)
    at = sj.find_nearest(rf, 1000)
    true_response = sj.smooth(rf, truth(case, "response", rf), settings)
    true_level = true_response[at]
    for name in sj.CURVE_NAMES:
        f = np.asarray(m[name]["f"], dtype=float)
        if len(f) == 0:
            out[name] = {"f": f, "raw": f, "std": f, "gaps": []}
            continue
        raw = np.asarray(m[name]["db"]) - zero - truth(case, name, f)
        fs_ = np.asarray(done[name]["f"], dtype=float)
        std = np.asarray(done[name]["db"]) - (sj.smooth(fs_, truth(case, name, fs_), settings) - true_level)
        out[name] = {"f": f, "raw": raw, "fstd": fs_, "std": std, "gaps": done[name]["gaps"]}
    return out


def by_region(f, err, line=0.05, top=None):
    """[(region name, points, points over the line, worst error (signed), its frequency)]"""
    out = []
    f, err = np.asarray(f), np.asarray(err)
    for r in REGIONS:
        use = (f >= r[0]) & (f <= r[1])
        if top is not None:
            use &= f <= top
        if not use.any():
            out.append((region_name(r), 0, 0, np.nan, np.nan))
            continue
        use &= ~np.isnan(err)
        if not use.any():
            out.append((region_name(r), 0, 0, np.nan, np.nan))
            continue
        e, ff = err[use], f[use]
        i = int(np.nanargmax(abs(e)))
        out.append((region_name(r), int(use.sum()), int((abs(e) > line).sum()), float(e[i]), float(ff[i])))
    return out
