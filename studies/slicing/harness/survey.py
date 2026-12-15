"""
The 13 full recordings through the engine as it stands. Read only: nothing is written beside them.

For each recording, saved to out/rec_<name>.npz and .json in the bench folder:
  - each sweep: where, first/last frequency, the track (time, frequency)
  - the measurement as analyzed and as Standard plots it
  - a second cut of the same sweep starting 31.25 ms later, analyzed the same way (two-cut test)
  - per band: every window's row before the outlier rules, and which were kept
  - the quietest 4 s of the file outside its sweeps: spectrum per channel, against the tone at 1 kHz

    python3 survey.py [name ...]
"""
import json
import os
import sys
import warnings
from multiprocessing import Pool

import numpy as np
from scipy.signal import welch

import benchlib as B

RECORDINGS = B.recordings()
OUT = os.path.join(B.HERE, "out", os.environ.get("SJ_TAG", ""))
FULL = [("STR100.wav", "STR100"), ("TRS1007.wav", "TRS1007"), ("TRS1005.wav", "TRS1005"), ("STR120.wav", "STR120"),
        ("STR130.wav", "STR130"), ("STR170.wav", "STR170"), ("QR2009.wav", "QR2009"), ("QR2010.wav", "QR2010"),
        ("XG7001.wav", "XG7001"), ("XG7002.wav", "XG7002"), ("XG7005.wav", "XG7005"),
        ("SFC-TR100Issue1.wav", "SFC-TR100"), ("SFC-TR100Issue2.wav", "SFC-TR100")]
CUT_S = 0.03125


def second_cut(sweep, Fs, shift_s=CUT_S):
    """The same sweep, cut to start shift_s later."""
    k = int(round(shift_s*Fs))
    times, freqs = sweep["track"]
    t = times - k/Fs
    keep = t > 0
    f0 = float(np.interp(k/Fs, times, freqs))
    return {**sweep, "signal": sweep["signal"][k:], "crosstalk": None if sweep["crosstalk"] is None else sweep["crosstalk"][k:],
            "start_time": sweep["start_time"] + k/Fs, "first_frequency": f0,
            "track": (np.concatenate(([0.0], t[keep])), np.concatenate(([f0], freqs[keep])))}


def curves(source, sj):
    return {name: {"f": [float(x) for x in source[name]["f"]], "db": [float(x) for x in source[name]["db"]],
                   **({"gaps": source[name]["gaps"]} if "gaps" in source[name] else {})} for name in sj.CURVE_NAMES}


def quiet_spectrum(audio, Fs, sweeps, tone_amp, seconds=4.0):
    """The quietest stretch of the file outside the sweeps: (frequencies, power per Hz by channel), tone at 1 kHz = 1."""
    block = int(0.5*Fs)
    n = len(audio)//block
    power = (audio[:n*block].reshape(n, block, -1).astype(float)**2).mean(axis=(1, 2))
    busy = np.zeros(n, bool)
    for s in sweeps:
        busy[max(0, int(s["start_time"]*Fs)//block - 1): int(s["end_time"]*Fs)//block + 2] = True
    need = int(seconds/0.5)
    best, where = None, None
    for i in range(1, n - need - 1):
        if busy[i:i + need].any():
            continue
        level = power[i:i + need].max()
        if best is None or level < best:
            best, where = level, i
    if where is None:
        return None
    piece = audio[where*block:(where + need)*block].astype(float)
    f, p = welch(piece, Fs, nperseg=int(2*Fs), noverlap=int(1.5*Fs), axis=0, window="hann")
    return f, (p/tone_amp**2).T, where*block/Fs


def one(entry):
    name, record = entry
    warnings.simplefilter("ignore")
    sj = B.engine()
    settings = {"id": name, "name": name, "test_record": record, "recording_type": "without_riaa"}
    audio, rate = sj.read_wav(os.path.join(RECORDINGS, name))
    audio, Fs = sj.resample_and_equalize(audio, rate, settings)
    sweeps = sj.extract_sweeps(audio, Fs, rate)
    end_f = sj.RECORDS[record]["end_f"]
    info = {"file": name, "record": record, "rate": int(rate), "Fs": int(Fs), "end_f": end_f, "sweeps": []}
    arrays = {}
    zero_window = sj.ft_window(int(Fs/100)).sum()/2
    measurements, seconds = [], []
    for i, sweep in enumerate(sweeps):
        m = sj.analyze_sweep(sweep, Fs, settings, rate)
        m2 = sj.analyze_sweep(second_cut(sweep, Fs), Fs, settings, rate)
        measurements.append(m)
        seconds.append(m2)
        times, freqs = sweep["track"]
        arrays[f"s{i}_track_t"], arrays[f"s{i}_track_f"] = times, freqs
        stored = {}
        for b, rows in enumerate(B.band_rows(sj, sweep, Fs)):
            if rows is None:
                continue
            stored[b] = {key: value for key, value in rows["band"].items()}
            for key, column in rows["all"].items():
                arrays[f"s{i}_b{b}_{key}"] = column
            arrays[f"s{i}_b{b}_keptstart"] = rows["kept"]["start"]
        info["sweeps"].append({"channel": sweep["channel"], "number": sweep["number"], "start_time": sweep["start_time"],
                               "end_time": sweep["end_time"], "first_frequency": sweep["first_frequency"],
                               "last_frequency": sweep["last_frequency"], "bands": stored})
    std = {"normalize": 1000, "normalize_mode": "balance", "start_f": None, "end_f": end_f}
    done, done2 = sj.trim_smooth_normalize(measurements, std), sj.trim_smooth_normalize(seconds, std)
    for i in range(len(sweeps)):
        info["sweeps"][i].update({"as_analyzed": curves(measurements[i], sj), "standard": curves(done[i], sj),
                                  "as_analyzed_2": curves(seconds[i], sj), "standard_2": curves(done2[i], sj)})
        # The tone's amplitude at 1 kHz, from the as-analyzed response.
        f, db = np.asarray(measurements[i]["response"]["f"]), np.asarray(measurements[i]["response"]["db"])
        info["sweeps"][i]["tone_amp_1k"] = float(10**(db[np.argmin(abs(f - 1000))]/20)/zero_window)
    tone = float(np.mean([s["tone_amp_1k"] for s in info["sweeps"]]))
    quiet = quiet_spectrum(audio, Fs, info["sweeps"], tone)
    if quiet is not None:
        arrays["quiet_freq"], arrays["quiet_psd"] = quiet[0], quiet[1]
        info["quiet_at_s"] = quiet[2]
    stem = os.path.join(OUT, "rec_" + os.path.splitext(name)[0])
    np.savez_compressed(stem + ".npz", **arrays)
    with open(stem + ".json", "w") as out:
        json.dump(info, out)
    return name, len(sweeps), [(s["channel"], round(s["first_frequency"]), round(s["last_frequency"]),
                               round(s["end_time"] - s["start_time"], 1)) for s in info["sweeps"]]


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    wanted = [e for e in FULL if not sys.argv[1:] or os.path.splitext(e[0])[0] in sys.argv[1:]]
    with Pool(5) as pool:
        for line in pool.imap_unordered(one, wanted):
            print(line, flush=True)
