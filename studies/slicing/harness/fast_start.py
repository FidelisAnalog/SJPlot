"""Where the finder puts the start of a fast sweep when the quiet groove before it is longer, and what that does to the first points."""
import warnings, pickle; warnings.simplefilter("ignore")
import numpy as np, benchlib as B
from multiprocessing import Pool
def one(a):
    speed, lead, noise, seed = a
    warnings.simplefilter("ignore")
    sj = B.engine(B.engine_path("today"), "sj_today")
    make = B.floor_noise() if noise == "clean" else B.noise_from_psd(f"{B.HERE}/out/rec_{noise}.npz")
    made = B.make_sweep(speed, 20.0, 20000.0, "shaped", noise=make, seed=seed, lead_s=lead)
    try:
        s = sj.extract_sweeps(made["audio"], 96000, 96000)[0]
    except Exception as e:
        return a, str(e)[:40]
    m = sj.analyze_sweep(s, 96000, {"id": "b", "name": "b"}, 96000)
    zero = B.absolute_db(sj)
    f = np.array(m["response"]["f"], float); e = np.array(m["response"]["db"]) - zero - B.shaped(f)
    return a, (s["start_time"] - lead, s["first_frequency"], [(float(x), round(float(y), 2)) for x, y in zip(f[:4], e[:4])])
if __name__ == "__main__":
    jobs = [(sp, lead, n, 1) for sp in (0.2, 1.0, 2.0) for lead in (2.0, 10.0) for n in ("clean", "TRS1007")] + [(sp, 10.0, "TRS1007", s) for sp in (0.2, 1.0, 2.0) for s in (2, 3)]
    with Pool(8) as p:
        for a, r in sorted(p.map(one, jobs)):
            print(f"{a[0]} oct/s, {a[1]:4.0f} s of groove before, {a[2]:7s} run {a[3]}: " + (r if isinstance(r, str) else f"start {r[0]:+.2f} s, first frequency {r[1]:.1f} Hz; first points (Hz, error dB) {r[2]}"))
