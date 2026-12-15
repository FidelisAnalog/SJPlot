"""Is it the rumble that pushes the first bass point's level up? The TRS-1007-like sweep with its noise at 0, -10, -20 dB."""
import warnings; warnings.simplefilter("ignore")
import numpy as np, benchlib as B, first_point as FP
from multiprocessing import Pool
B.RESPONSES["trs1007"] = FP.trs1007
def one(a):
    scale, seed = a
    warnings.simplefilter("ignore")
    sj = B.engine(B.engine_path("ends"))
    made = B.make_sweep(0.2, 20.4, 20000, "trs1007", noise=B.noise_from_psd(f"{B.HERE}/out/rec_TRS1007.npz", scale_db=scale), seed=seed)
    sw = sj.extract_sweeps(made["audio"], 96000, 96000)[0]
    sj.END_MODE = "as_filed"
    m = sj.analyze_sweep(sw, 96000, {"id": "b", "name": "b"}, 96000)
    f, a = np.array(m["response"]["f"], float), np.array(m["response"]["db"])
    i1k = np.argmin(abs(f - 1000))
    fact = m["ends"][0]
    t = (np.array(fact["starts"]) + 96000/5/2)/96000 + sw["start_time"] - 2.0
    true = 20.4*2.0**(0.2*t)
    lev = 20*np.log10(np.array(fact["amp"])) - 26.0292 - a[i1k] - (FP.trs1007(true) - FP.trs1007(1000.0))
    pt = a[0] - a[i1k] - (FP.trs1007(2**np.log2(true).mean()) - FP.trs1007(1000.0))
    return scale, seed, fact["count"], float(true.min()), float(true.max()), float(pt), float(np.mean(lev)), [round(float(x), 2) for x in lev], [round(float(x),1) for x in true]
if __name__ == "__main__":
    with Pool(8) as p:
        rows = p.map(one, [(s, seed) for s in (0.0, -10.0, -20.0) for seed in range(1, 6)])
    for s in (0.0, -10.0, -20.0):
        r = [x for x in rows if x[0] == s]
        print(f"noise {s:+.0f} dB: point error at true middle {np.mean([x[5] for x in r]):+.3f} (each {[round(x[5],2) for x in r]}); windows {[x[2] for x in r]}; tone range {min(x[3] for x in r):.1f}..{max(x[4] for x in r):.1f}")
    print("one run, noise 0 dB: per-window level error, by true tone"); print(rows[0][8]); print(rows[0][7])
    print("one run, noise -20 dB:"); print(rows[10][8]); print(rows[10][7])
