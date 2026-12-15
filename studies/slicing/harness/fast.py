"""
Round three: faster log sweeps and linear sweeps, today's engine against the fixes (rumble search + speed
correction; the first-point change is not in). Each sweep twice: as the finder finds it, and handed to the
analysis with its true start, end and track ("handed"), so the finder and the slicing can be told apart.

    python3 fast.py TAG     -> out/fast_TAG.pkl
"""
import os, sys, pickle, warnings
from multiprocessing import Pool
import numpy as np
import benchlib as B

ENGINES = {"today": B.engine_path("today"), "fixes": B.engine_path("fixes")}
FS = 96000


def cases():
    out = []
    for speed in (0.2, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 6.0):
        out += [("log", speed, 20.0, 20000.0, r, "clean", 1, False) for r in ("flat", "shaped")]
        out += [("log", speed, 20.0, 20000.0, "shaped", "TRS1007", seed, False) for seed in (1, 2, 3)]
    for seconds in (20, 50, 100, 200):
        rate = (20000.0 - 20.0)/seconds
        out += [("linear", rate, 20.0, 20000.0, r, "clean", 1, False) for r in ("flat", "shaped")]
        out += [("linear", rate, 20.0, 20000.0, "shaped", "TRS1007", seed, False) for seed in (1, 2, 3)]
    # going down: the same sweep played backward
    for speed in (0.2, 1.0, 2.0):
        out += [("log", speed, 20.0, 20000.0, "shaped", "clean", 1, True), ("log", speed, 20.0, 20000.0, "shaped", "TRS1007", 1, True)]
    return out


def handed(made, down):
    """The sweep as extract_sweeps would give it, from what is true about it."""
    a, n, Fs = made["start"], made["length"], made["Fs"]
    t = np.arange(0.025, n/Fs, 0.05)
    def tone(x):
        x = n/Fs - x if down else x
        return made["first"] + made["linear"]*x if made["linear"] else made["first"]*2.0**(made["speed"]*x)
    ends = (tone(0.0), tone(n/Fs))
    return {"signal": made["audio"][a:a + n, 0].copy(), "crosstalk": made["audio"][a:a + n, 1].copy(), "channel": None, "number": 1,
            "start_time": a/Fs, "end_time": (a + n)/Fs, "first_frequency": float(ends[0]), "last_frequency": float(ends[1]),
            "track": (np.concatenate(([0.0], t, [n/Fs])), np.concatenate(([ends[0]], tone(t), [ends[1]])))}


def scored(sj, made, sweep):
    m = sj.analyze_sweep(sweep, FS, {"id": "bench", "name": "bench"}, FS)
    result = {"measurement": m, "finished": sj.trim_smooth_normalize([m], {**B.STANDARD, "end_f": None})[0]}
    s = B.score(sj, made, result)
    return {name: {"f": np.asarray(s[name]["f"], dtype=float), "raw": np.asarray(s[name]["raw"], dtype=float),
                   "std": np.asarray(s[name].get("std", []), dtype=float), "gaps": s[name]["gaps"]} for name in sj.CURVE_NAMES}


def one(case):
    warnings.simplefilter("ignore")
    kind, speed, first, last, response, noise, seed, down = case
    make = B.floor_noise() if noise == "clean" else B.noise_from_psd(f"{B.HERE}/out/rec_{noise}.npz")
    made = B.make_sweep(speed if kind == "log" else 1.0, first, last, response, noise=make, seed=seed, linear=speed if kind == "linear" else None)
    if down:
        made["audio"] = made["audio"][::-1].copy()
        made["start"] = len(made["audio"]) - made["start"] - made["length"]
    out = {"seconds": made["length"]/FS}
    for label, path in ENGINES.items():
        sj = B.engine(path, "sj_" + label)
        res = {}
        try:
            sweeps = sj.extract_sweeps(made["audio"], FS, FS)
            res["found"] = [{k: float(s[k]) for k in ("start_time", "end_time", "first_frequency", "last_frequency")} for s in sweeps]
            # the one that covers most of where the sweep was put
            a, b = made["start"]/FS, (made["start"] + made["length"])/FS
            best = max(sweeps, key=lambda s: min(b, s["end_time"]) - max(a, s["start_time"]))
            res["as_found"] = scored(sj, made, best)
            res["found_one"] = {k: float(best[k]) for k in ("start_time", "end_time", "first_frequency", "last_frequency")}
        except Exception as error:
            res["found_error"] = str(error)[:120]
        try:
            res["handed"] = scored(sj, made, handed(made, down))
        except Exception as error:
            res["handed_error"] = str(error)[:120]
        out[label] = res
    out["true"] = {"start_time": made["start"]/FS, "end_time": (made["start"] + made["length"])/FS}
    return case, out


if __name__ == "__main__":
    todo = cases()
    with Pool(8) as pool:
        results = dict(pool.imap_unordered(one, todo))
    pickle.dump(results, open(f"{B.HERE}/out/fast_{sys.argv[1]}.pkl", "wb"))
    print("cases", len(results))
