"""The short made-up table from out/ends_made_TAG.pkl: one row per case, all candidates.   python3 ends_report.py TAG"""
import pickle, sys
import numpy as np
import benchlib as B
out = pickle.load(open(f"{B.HERE}/out/ends_made_{sys.argv[1]}.pkl", "rb"))
def rng(v): return f"{min(v):+.2f} to {max(v):+.2f}"
groups = {}
for case, r in out.items():
    if r is None or r["found"]["start_time"] < 1.9: continue
    resp, speed, first, last, noise, seed, Fs = case
    groups.setdefault((Fs, resp, first, last, noise), []).append(r)
print("| rate | made like | starts | runs | today | slope (built) | real frequency | plotted at | left out: the next point | which is |")
for key in sorted(groups):
    Fs, resp, first, last, noise = key
    if resp == "shaped" or noise == "clean": continue
    rs = groups[key]
    print(f"| {Fs/1000:g}k | {resp} | {first:.1f} | {len(rs)} | {rng([r['today']['err'][0] for r in rs])} | {rng([r['moved']['err'][0] for r in rs])} | {rng([r['real:P']['err'][0] for r in rs])} | "
          f"{min(r['real:P']['f'][0] for r in rs):.2f} to {max(r['real:P']['f'][0] for r in rs):.2f} | {rng([r['left_out']['err'][0] for r in rs])} | {sorted({r['left_out']['f'][0] for r in rs})} |")
print("\nlast point, falling treble:")
for key in sorted(groups):
    Fs, resp, first, last, noise = key
    if resp != "shaped" or noise == "clean": continue
    rs = groups[key]
    print(f"| {Fs/1000:g}k | ends {last:.0f} | {len(rs)} | today {rng([r['today']['err'][3] for r in rs])} at {sorted({r['today']['f'][3] for r in rs})} | slope {rng([r['moved']['err'][3] for r in rs])} | real {rng([r['real:P']['err'][3] for r in rs])} at {min(r['real:P']['f'][3] for r in rs):.1f} to {max(r['real:P']['f'][3] for r in rs):.1f} | left out {rng([r['left_out']['err'][3] for r in rs])} at {sorted({r['left_out']['f'][3] for r in rs})} |")
print("\nthe frequency plotted against the true middle of the tone over the point's slices, first point, with noise (Hz): mean, worst")
for resp in ("str100", "trs1007"):
    for Fs in sorted({c[6] for c in out}):
        rows = [r["facts"][0] for c, r in out.items() if r and c[0] == resp and c[4] != "clean" and c[6] == Fs and r["found"]["start_time"] >= 1.9 and r["facts"][0]]
        if rows:
            print(f"  {resp} {Fs/1000:g}k n={len(rows)}: " + "; ".join(f"{nm} {np.mean([x[k]-x['true'] for x in rows]):+.3f}, {max(abs(x[k]-x['true']) for x in rows):.3f}" for nm, k in (("track", "T1"), ("two lines beside", "S"), ("one slice's phase", "D"), ("phase slice to slice", "P"))))
