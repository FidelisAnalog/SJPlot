"""The finished real-frequency engine against the scratch one's 'real:P', on the made-up sweeps; and gaps/CSV on odd lists."""
import sys, pickle, warnings
import numpy as np
import benchlib as B, first_point as FP, ends_made as EM
from multiprocessing import Pool
ENGINE = sys.argv[1]
def one(case):
    warnings.simplefilter("ignore")
    resp, speed, first, last, noise, seed, Fs = case
    sj = B.engine(ENGINE, "sj_final")
    make = B.floor_noise() if noise == "clean" else B.noise_from_psd(f"{B.HERE}/out/rec_{noise}.npz")
    made = B.make_sweep(speed, first, last, resp, noise=make, seed=seed, Fs=Fs)
    sw = sj.extract_sweeps(made["audio"], Fs, Fs)[0]
    m = sj.analyze_sweep(sw, Fs, {"id": "b", "name": "b", "test_record": "STR100" if resp == "str100" else ""}, Fs)
    return case, EM.ends_of(sj, m, EM.truth_of(resp), {**EM.STD, "end_f": None})
if __name__ == "__main__":
    ref = pickle.load(open(f"{B.HERE}/out/ends_made_v3.pkl", "rb"))
    with Pool(8) as pool:
        out = dict(pool.map(one, list(ref)))
    df = [(out[c]["f"][0] - ref[c]["real:P"]["f"][0], out[c]["f"][3] - ref[c]["real:P"]["f"][3], out[c]["err"][0] - ref[c]["real:P"]["err"][0], out[c]["err"][3] - ref[c]["real:P"]["err"][3]) for c in ref]
    df = np.array(df)
    print("against the scratch real:P, largest difference: first f %.3f Hz, last f %.3f Hz, first level %.4f dB, last level %.4f dB" % tuple(abs(df).max(axis=0)))
    print("interior points identical:", all(out[c]["f"][1] == ref[c]["real:P"]["f"][1] and abs(out[c]["err"][1] - ref[c]["real:P"]["err"][1]) < 1e-9 for c in ref), "gaps:", sum(1 for c in ref if out[c]["gaps"]))
    pickle.dump(out, open(f"{B.HERE}/out/ends_final.pkl", "wb"))
