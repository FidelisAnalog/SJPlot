"""
A sweep's first and last point on real recordings, every candidate, two cuts of each sweep 31.25 ms apart.
Read only. The 13 full recordings, and 60 other files of STR 100 and TRS-1007 (those that read flat with
"without RIAA", tilt within 8 dB).        python3 ends_rec.py TAG [how many others]   -> out/ends_rec_TAG.pkl
"""
import os, sys, glob, pickle, warnings
from multiprocessing import Pool
import numpy as np
import benchlib as B
from survey import FULL, second_cut, RECORDINGS

MODES = ["as_filed", "moved", "real:T1", "real:S", "real:P", "real:D", "left_out"]
KEEP = 3        # points kept from each end


def drawn(sj, m, end_f):
    done = sj.trim_smooth_normalize([m], {"normalize": 1000, "normalize_mode": "same_point", "start_f": None, "end_f": end_f})[0]
    f, a = np.array(done["response"]["f"], dtype=float), np.array(done["response"]["db"], dtype=float)
    whole = sj.trim_smooth_normalize([m], {"normalize": 1000, "normalize_mode": "same_point", "start_f": None, "end_f": None})[0]
    fw, aw = np.array(whole["response"]["f"], dtype=float), np.array(whole["response"]["db"], dtype=float)
    return {"first_f": f[:KEEP].tolist(), "first_db": a[:KEEP].tolist(), "last_f": fw[-KEEP:].tolist(), "last_db": aw[-KEEP:].tolist(),
            "n": len(fw), "gaps": whole["response"]["gaps"],
            "tilt": float(np.median(a[(f >= 100) & (f <= 300)]) - np.median(a[(f >= 3000) & (f <= 6000)])) if ((f >= 100) & (f <= 300)).sum() > 2 else float("nan")}


def one(job):
    name, record, full = job
    warnings.simplefilter("ignore")
    try:
        today = B.engine(B.engine_path("today"), "sj_today")
        sj = B.engine(B.engine_path("ends"), "sj_ends")
        settings = {"id": name, "name": name, "test_record": record, "recording_type": "without_riaa"}
        audio, rate = sj.read_wav(os.path.join(RECORDINGS, name))
        audio, Fs = sj.resample_and_equalize(audio, rate, settings)
        sweeps = sj.extract_sweeps(audio, Fs, rate)
        end_f = sj.RECORDS[record]["end_f"]
        out = []
        for sweep in sweeps:
            times, freqs = sweep["track"]
            row = {"file": name, "record": record, "full": full, "channel": sweep["channel"], "rate": int(rate),
                   "first_frequency": float(sweep["first_frequency"]), "last_frequency": float(sweep["last_frequency"]),
                   "seconds": float(sweep["end_time"] - sweep["start_time"]),
                   "speed": float(np.log2(freqs[-2]/freqs[1])/(times[-2] - times[1])) if len(times) > 4 else float("nan"), "cuts": []}
            for cut in (sweep, second_cut(sweep, Fs)):
                res = {"today": drawn(today, today.analyze_sweep(cut, Fs, settings, rate), end_f)}
                for mode in MODES:
                    sj.END_MODE, sj.REAL_FROM = (mode.split(":") + ["T1"])[:2]
                    m = sj.analyze_sweep(cut, Fs, settings, rate)
                    res[mode] = drawn(sj, m, end_f)
                res["facts"] = [None if f is None else {k: v for k, v in f.items() if k not in ("starts", "amp", "T_each", "S_each", "P_each", "D_each")} for f in m["ends"]]
                row["cuts"].append(res)
            out.append(row)
        return out
    except Exception as e:
        return [{"file": name, "record": record, "full": full, "error": repr(e)[:200]}]


if __name__ == "__main__":
    jobs = [(name, record, True) for name, record in FULL]
    others = []
    fulls = {name for name, _ in FULL}
    for path in sorted(glob.glob(RECORDINGS + "/*.wav")):
        name = os.path.basename(path)
        if name in fulls or os.path.getsize(path) > 150e6: continue
        up = name.upper().replace("-", "").replace(" ", "").replace("_", "")
        if "STR100" in up: others.append((name, "STR100", False))
        elif "TRS1007" in up or "1007" in up: others.append((name, "TRS1007", False))
    jobs += others[:int(sys.argv[2]) if len(sys.argv) > 2 else 60]
    with Pool(7) as pool:
        rows = [r for rs in pool.imap_unordered(one, jobs) for r in rs]
    pickle.dump(rows, open(f"{B.HERE}/out/ends_rec_{sys.argv[1]}.pkl", "wb"))
    print("files", len(jobs), "sweeps", len(rows), "errors", sum(1 for r in rows if "error" in r))
