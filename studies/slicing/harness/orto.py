"""Ortofon (flokason) recordings: recording type check (tilt), sweep speed, two-cut test, gaps. Read only.

    python3 orto.py FILE.wav [FILE.wav ...]      the files are looked for in SJPLOT_RECORDINGS
"""
import os, sys, warnings
import numpy as np
import benchlib as B
from survey import second_cut, RECORDINGS
warnings.simplefilter("ignore")
sj = B.engine()
files = sys.argv[1:]
if not files:
    raise SystemExit("Give the file names of Ortofon (flokason) recordings in the recordings folder:  python3 orto.py FILE.wav ...")
for name in files:
    for rtype in ("without_riaa", "with_riaa"):
        settings = {"id": name, "name": name, "test_record": "ORTOFON-FLOKASON", "recording_type": rtype}
        try:
            audio, rate = sj.read_wav(os.path.join(RECORDINGS, name))
            audio, Fs = sj.resample_and_equalize(audio, rate, settings)
            sweeps = sj.extract_sweeps(audio, Fs, rate)
        except Exception as e:
            print(name, rtype, "ERROR", e); continue
        for s in sweeps[:4]:
            m = sj.analyze_sweep(s, Fs, settings, rate); m2 = sj.analyze_sweep(second_cut(s, Fs), Fs, settings, rate)
            std = {"normalize": 1000, "normalize_mode": "same_point", "start_f": None, "end_f": 20000}
            d1, d2 = sj.trim_smooth_normalize([m], std)[0], sj.trim_smooth_normalize([m2], std)[0]
            f, a = np.array(d1["response"]["f"]), np.array(d1["response"]["db"])
            fb = dict(zip(d2["response"]["f"], d2["response"]["db"]))
            d = np.array([fb.get(x, np.nan) - y for x, y in zip(f, a)])
            t, tf = s["track"]; o = np.log2(tf)
            sp = [np.polyfit(t[(tf > x/1.2) & (tf < x*1.2)], o[(tf > x/1.2) & (tf < x*1.2)], 1)[0] if ((tf > x/1.2) & (tf < x*1.2)).sum() > 4 else np.nan for x in (1000, 3000, 10000, 18000)]
            tilt = np.median(a[(f >= 1000) & (f <= 2000)]) - np.median(a[(f >= 8000) & (f <= 12000)])
            over = [(x, round(y, 2)) for x, y in zip(f, d) if abs(y) > 0.05]
            print(f"{name[:34]:34s} {rtype:12s} rate {rate} ch {s['channel']} {s['first_frequency']:.0f}-{s['last_frequency']:.0f} Hz {s['end_time']-s['start_time']:.1f}s speed {' '.join(f'{x:.3f}' for x in sp)} tilt {tilt:+.1f} dB | two cuts over 0.05: {len(over)} of {len(f)} {over[:6]} | gaps {len(d1['response']['gaps'])}")
