"""
A sweep's first and last point on made-up sweeps, every candidate from the same sweep:
  today      the engine at a7bd1b0
  as_filed   the branch without any end handling (rumble search and speed correction only)
  moved      the level carried along the slope (the branch)
  real:X     plotted at the frequency its windows are of; X = T1, T2, T3 (track) or S (the windows themselves)
  left_out   the point dropped
Error = the level plotted (Standard: smoothed, 0 dB at 1 kHz) against the true level at the frequency plotted.
Also: each estimate of the frequency against the true middle of the tone over the point's windows.

    python3 ends_made.py TAG [rates]      -> out/ends_made_TAG.pkl
"""
import os, sys, pickle, warnings
from multiprocessing import Pool
import numpy as np
import benchlib as B
import first_point as FP

B.RESPONSES["str100"], B.RESPONSES["trs1007"] = FP.str100, FP.trs1007
MODES = ["as_filed", "moved", "real:T1", "real:T2", "real:T3", "real:S", "real:P", "real:D", "left_out"]
STD = {"normalize": 1000, "normalize_mode": "same_point", "start_f": None, "end_f": 20000}
_ENG = {}


def eng(which):
    if which not in _ENG:
        _ENG[which] = B.engine(B.engine_path("today" if which == "today" else "ends"), "sj_" + which)
    return _ENG[which]


def truth_of(resp):
    if resp == "str100":
        return lambda f: np.zeros_like(np.asarray(f, dtype=float))
    fn = FP.trs1007 if resp == "trs1007" else B.shaped
    return lambda f: fn(np.asarray(f, dtype=float)) - fn(1000.0)


def cases(rates=(96000,)):
    out = []
    for Fs in rates:
        seeds = range(1, 6) if Fs == 96000 else range(1, 4)
        out += [("str100", 0.14, first, 20000.0, "STR100", seed, Fs) for first in (40.0, 40.5, 41.0, 42.0) for seed in seeds]
        out += [("trs1007", 0.2, first, 20000.0, "TRS1007", seed, Fs) for first in (20.0, 20.4, 21.0, 22.0) for seed in seeds]
        # the last point: a treble that falls steeply, the sweep ending at, just under and just over a point
        out += [("shaped", 0.2, 20.0, last, "TRS1007", seed, Fs) for last in (19980.0, 20000.0, 20030.0) for seed in seeds]
        out += [("shaped", 0.14, 40.0, last, "STR100", seed, Fs) for last in (20000.0,) for seed in seeds]
        if Fs == 96000:
            out += [("str100", 0.14, first, 20000.0, "clean", 1, Fs) for first in (40.0, 41.0, 42.0)]
            out += [("trs1007", 0.2, first, 20000.0, "clean", 1, Fs) for first in (20.0, 20.4, 22.0)]
            out += [("shaped", 0.2, 20.0, 20000.0, "clean", 1, Fs)]
    return out


def ends_of(sj, m, truth, std):
    done = sj.trim_smooth_normalize([m], std)[0]
    f, a = np.array(done["response"]["f"], dtype=float), np.array(done["response"]["db"])
    e = a - truth(f)
    return {"f": [float(f[0]), float(f[1]), float(f[-2]), float(f[-1])], "err": [float(e[0]), float(e[1]), float(e[-2]), float(e[-1])],
            "gaps": done["response"]["gaps"], "n": len(f),
            "others_first": {name: (float(done[name]["f"][0]) if len(done[name]["f"]) else None) for name in sj.CURVE_NAMES}}


def one(case):
    warnings.simplefilter("ignore")
    resp, speed, first, last, noise, seed, Fs = case
    make = B.floor_noise() if noise == "clean" else B.noise_from_psd(f"{B.HERE}/out/rec_{noise}.npz")
    made = B.make_sweep(speed, first, last, resp, noise=make, seed=seed, Fs=Fs)
    truth = truth_of(resp)
    settings = {"id": "b", "name": "b", "test_record": "STR100" if resp == "str100" else ""}
    std = {**STD, "end_f": None}
    out = {}
    for which in ("today", "ends"):
        sj = eng(which)
        sweeps = sj.extract_sweeps(made["audio"], Fs, Fs)
        if not sweeps:
            return case, None
        sw = sweeps[0]
        if which == "today":
            out["today"] = ends_of(sj, sj.analyze_sweep(sw, Fs, settings, Fs), truth, std)
            continue
        out["found"] = {k: float(sw[k]) for k in ("start_time", "end_time", "first_frequency", "last_frequency")}
        for mode in MODES:
            sj.END_MODE, sj.REAL_FROM = (mode.split(":") + ["T1"])[:2]
            m = sj.analyze_sweep(sw, Fs, settings, Fs)
            out[mode] = ends_of(sj, m, truth, std)
        facts = []
        for fact in m["ends"]:
            if fact is None or fact["count"] == 0:
                facts.append(None); continue
            t = (np.array(fact["starts"]) + int(Fs/fact["step"])/2)/Fs + sw["start_time"] - 2.0
            true = first*2.0**(speed*t)
            facts.append({"point": fact["point"], "count": fact["count"], "step": fact["step"], "moved": fact["moved"],
                          "true": float(2.0**np.log2(true).mean()), "true_low": float(true.min()), "true_high": float(true.max()),
                          **{k: fact[k] for k in ("T1", "T2", "T3", "S", "P", "D")},
                          "T_sd": float(np.std(np.array(fact["T_each"]) - true)), "S_sd": float(np.std(np.array(fact["S_each"]) - true)), "P_sd": float(np.nanstd(np.array(fact["P_each"]) - true)), "D_sd": float(np.std(np.array(fact["D_each"]) - true))})
        out["facts"] = facts
    return case, out


if __name__ == "__main__":
    rates = tuple(int(x) for x in sys.argv[2].split(",")) if len(sys.argv) > 2 else (96000,)
    todo = cases(rates)
    with Pool(8 if max(rates) == 96000 else 4) as pool:
        out = dict(pool.map(one, todo))
    pickle.dump(out, open(f"{B.HERE}/out/ends_made_{sys.argv[1]}.pkl", "wb"))
    print("cases", len(todo), "not found", sum(1 for v in out.values() if v is None))
