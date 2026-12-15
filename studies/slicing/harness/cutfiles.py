"""
Other recordings of the two most used records (files with one sweep or two), today's engine against the slope version (work/SJPlot_slope.py).
Read only. A file is used only when it reads flat with its record's "without RIAA" settings (tilt within 8 dB).
Per file: how far the first point moved, and how many other points moved by more than 0.05 dB (Standard plot, to 20 kHz).
"""
import os, sys, glob, warnings
from multiprocessing import Pool
import numpy as np
import benchlib as B
RECORDINGS = B.recordings()
FULL = {"STR100.wav", "TRS1007.wav"}

def one(job):
    name, record = job
    warnings.simplefilter("ignore")
    out = []
    try:
        res = {}
        for label, path in (("today", B.engine_path("today")), ("branch", B.engine_path("slope"))):
            sj = B.engine(path, label)
            settings = {"id": name, "name": name, "test_record": record, "recording_type": "without_riaa"}
            ms = sj.analyze_file(os.path.join(RECORDINGS, name), settings)
            res[label] = sj.trim_smooth_normalize(ms, {"normalize": 1000, "normalize_mode": "same_point", "start_f": None, "end_f": 20000})
        for a, b in zip(res["today"], res["branch"]):
            fa, da = np.array(a["response"]["f"]), np.array(a["response"]["db"])
            fb, db = np.array(b["response"]["f"]), np.array(b["response"]["db"])
            lo, hi = np.median(da[(fa >= 100) & (fa <= 300)]) if ((fa >= 100) & (fa <= 300)).sum() > 2 else np.nan, np.median(da[(fa >= 3000) & (fa <= 6000)])
            tilt = lo - hi
            if len(fa) != len(fb) or (fa != fb).any():
                out.append((name, record, a["channel"], float(tilt), None, None, len(fa), len(fb))); continue
            d = db - da
            out.append((name, record, a["channel"], float(tilt), float(fa[0]), float(d[0]), int((abs(d[1:-1]) > 0.05).sum()), float(d[-1])))
    except Exception as e:
        out.append((name, record, "?", np.nan, None, str(e)[:60], 0, 0))
    return out

if __name__ == "__main__":
    jobs = []
    for path in sorted(glob.glob(RECORDINGS + "/*.wav")):
        name = os.path.basename(path)
        if name in FULL or os.path.getsize(path) > 150e6: continue
        up = name.upper().replace("-", "").replace(" ", "").replace("_", "")
        if "STR100" in up: jobs.append((name, "STR100"))
        elif "TRS1007" in up or "1007" in up: jobs.append((name, "TRS1007"))
    jobs = jobs[:int(sys.argv[1]) if len(sys.argv) > 1 else 60]
    with Pool(8) as pool:
        rows = [r for rs in pool.map(one, jobs) for r in rs]
    used = [r for r in rows if r[4] is not None and abs(r[3]) <= 8]
    print(f"files tried {len(jobs)}, sweeps {len(rows)}, used (flat with 'without RIAA') {len(used)}, different point lists {sum(1 for r in rows if r[4] is None and isinstance(r[5], type(None)))}, errors {sum(1 for r in rows if isinstance(r[5], str))}")
    for record in ("STR100", "TRS1007"):
        u = [r for r in used if r[1] == record]
        if not u: continue
        first = np.array([r[5] for r in u]); others = sum(r[6] for r in u); last = np.array([r[7] for r in u])
        print(f"{record}: {len(u)} sweeps in {len({r[0] for r in u})} files. First point ({sorted({r[4] for r in u})} Hz) moved: median {np.median(first):+.2f} dB, from {first.min():+.2f} to {first.max():+.2f}; not moved in {(abs(first) < 0.005).sum()}. Last point moved by at most {abs(last).max():.3f} dB. Any other point moved by more than 0.05 dB: {others}")
