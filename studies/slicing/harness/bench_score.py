"""
Score an engine's slicing on the bench of made-up sweeps.

    python3 bench_score.py TAG [ENGINE.py]      -> out/bench_TAG.pkl

Cases: 5 speeds x 4 start frequencies x 2 responses x (clean, and two real noises x 3 seeds).
One more pair: 20 Hz to 45 kHz at 0.7 octave a second (as QR 2010), clean and noisy.
"""
import os, pickle, sys, warnings
from multiprocessing import Pool
import numpy as np
import benchlib as B

SPEEDS = (0.14, 0.2, 0.35, 0.7, 1.0)
FIRSTS = (20, 40, 500, 1000)
NOISES = {"clean": None, "trs1007": "out/rec_TRS1007.npz", "xg7005": "out/rec_XG7005.npz", "qr2010": "out/rec_QR2010.npz"}
ENGINE = sys.argv[2] if len(sys.argv) > 2 else None


def cases():
    out = []
    for speed in SPEEDS:
        for first in FIRSTS:
            for response in ("flat", "shaped"):
                out.append((speed, first, 20000.0, response, "clean", 1))
                for noise in ("trs1007", "xg7005"):
                    for seed in (1, 2, 3):
                        out.append((speed, first, 20000.0, response, noise, seed))
    for response in ("flat", "shaped"):
        out.append((0.7, 20, 45000.0, response, "clean", 1))
        for seed in (1, 2, 3):
            out.append((0.7, 20, 45000.0, response, "qr2010", seed))
    return out


def windows_by_point(rows):
    """Per band: for each point, how many windows were kept and their scatter in dB."""
    out = []
    for item in rows:
        if item is None:
            continue
        band, kept = item["band"], item["kept"]
        if "start" not in kept or len(kept["line"]) == 0:
            continue
        inside = (kept["line"] >= band["first"]/band["step"]) & (kept["line"] <= band["last"]/band["step"])
        line, db = kept["line"][inside], 20*np.log10(kept["response"][inside])
        for l in np.unique(line):
            x = db[line == l]
            out.append((float(l*band["step"]), len(x), float(x.std()) if len(x) > 1 else 0.0, float(x.max() - x.min())))
    return np.array(out)


def one(case):
    warnings.simplefilter("ignore")
    speed, first, last, response, noise, seed = case
    sj = B.engine(ENGINE)
    make = B.floor_noise() if NOISES[noise] is None else B.noise_from_psd(os.path.join(B.HERE, NOISES[noise]))
    made = B.make_sweep(speed, first, last, response, noise=make, seed=seed)
    try:
        result = B.run(sj, made, rows=True, end_f=None)
    except Exception as error:
        return case, {"error": str(error)}
    s = B.score(sj, made, result)
    return case, {"found": result["found"], "sweep": result["sweep"], "score": s, "windows": windows_by_point(result["rows"])}


if __name__ == "__main__":
    tag = sys.argv[1]
    with Pool(10) as pool:
        results = dict(pool.imap_unordered(one, cases()))
    with open(os.path.join(B.HERE, "out", f"bench_{tag}.pkl"), "wb") as out:
        pickle.dump(results, out)
    print("cases", len(results), "errors", sum("error" in r for r in results.values()))
