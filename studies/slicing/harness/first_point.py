"""
A sweep's first point, on made-up sweeps like the two most used records, with their own quiet-groove noise:
  'str100'  level rising 6.02 dB an octave from 40 to 500 Hz (as the STR 100 is recorded without RIAA), the record's
            own correction applied after; starts at 40, 40.5, 41, 42 Hz; 0.14 octave a second
  'trs1007' a bass rise as measured on the real TRS-1007 recording (about 3 dB an octave below 30 Hz); starts at
            20, 20.4, 21, 22 Hz; 0.2 octave a second
5 noise seeds each. Error of the first plotted point, Standard plot.   python3 first_point.py TAG
"""
import os, sys, pickle, warnings
from multiprocessing import Pool
import numpy as np
import benchlib as B

def str100(f):
    f = np.asarray(f, dtype=float)
    return np.where(f < 500, 6.02*np.log2(np.maximum(f, 1)/500.0), 0.0)
def trs1007(f):
    f = np.asarray(f, dtype=float)
    return 10*np.log10(1 + (26.0/f)**2)          # +4.3 dB at 20 Hz, +3.2 at 25, +1.3 at 45; about 3.5 dB an octave at 20 to 25 Hz
B.RESPONSES["str100"], B.RESPONSES["trs1007"] = str100, trs1007
CASES = [("str100", 0.14, first, noise, seed) for first in (40.0, 40.5, 41.0, 42.0) for noise in ("clean", "STR100") for seed in range(1, 6)] + \
        [("trs1007", 0.2, first, noise, seed) for first in (20.0, 20.4, 21.0, 22.0) for noise in ("clean", "TRS1007") for seed in range(1, 6)]
CASES = [c for c in CASES if not (c[3] == "clean" and c[4] > 1)]

def one(case):
    warnings.simplefilter("ignore")
    resp, speed, first, noise, seed = case
    sj = B.engine()
    make = B.floor_noise() if noise == "clean" else B.noise_from_psd(f"{B.HERE}/out/rec_{noise}.npz")
    made = B.make_sweep(speed, first, 20000, resp, noise=make, seed=seed)
    sw = sj.extract_sweeps(made["audio"], 96000, 96000)[0]
    m = sj.analyze_sweep(sw, 96000, {"id": "b", "name": "b", "test_record": "STR100" if resp == "str100" else ""}, 96000)
    done = sj.trim_smooth_normalize([m], {"normalize": 1000, "normalize_mode": "same_point", "start_f": None, "end_f": 20000})[0]
    f, a = np.array(done["response"]["f"]), np.array(done["response"]["db"])
    truth = np.zeros_like(f) if resp == "str100" else trs1007(f) - trs1007(1000.0)
    return case, (float(f[0]), float((a - truth)[0]), float((a - truth)[1]), sw["start_time"] - 2.0)

if __name__ == "__main__":
    with Pool(10) as pool:
        out = dict(pool.map(one, CASES))
    pickle.dump(out, open(f"{B.HERE}/out/first_{sys.argv[1]}.pkl", "wb"))
