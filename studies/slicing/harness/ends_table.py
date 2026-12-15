"""Tables from out/ends_made_TAG.pkl.   python3 ends_table.py TAG"""
import pickle, sys
import numpy as np
import benchlib as B
out = pickle.load(open(f"{B.HERE}/out/ends_made_{sys.argv[1]}.pkl", "rb"))
MODES = ["today", "as_filed", "moved", "real:T1", "real:S", "real:P", "real:D", "left_out"]
def rng(v): return f"{min(v):+.2f}..{max(v):+.2f}"
groups = {}
for case, r in out.items():
    if r is None: continue
    resp, speed, first, last, noise, seed, Fs = case
    groups.setdefault((Fs, resp, speed, first, last, noise), []).append((seed, r))
print("FIRST POINT: error at the frequency plotted, lowest..highest of the runs; then the frequency plotted (real:T1), and the start the finder found")
for key in sorted(groups):
    Fs, resp, speed, first, last, noise = key
    if resp == "shaped": continue
    rs = [r for _, r in sorted(groups[key])]
    early = [r["found"]["start_time"] < 1.9 for r in rs]
    use = [r for r, e in zip(rs, early) if not e]
    line = f"{Fs//1000:3d}k {resp:8s} {first:5.1f} {noise:8s} n={len(use)}"
    for mode in MODES:
        line += f" | {mode} {rng([r[mode]['err'][0] for r in use])}"
    line += f" | f real:T1 {min(r['real:T1']['f'][0] for r in use):.2f}..{max(r['real:T1']['f'][0] for r in use):.2f} S {min(r['real:S']['f'][0] for r in use):.2f}..{max(r['real:S']['f'][0] for r in use):.2f}"
    line += f" | left_out first f {sorted({r['left_out']['f'][0] for r in use})} | early {sum(early)}"
    print(line)
print("\nFIRST POINT: each estimate of the frequency against the true middle of the tone over its windows (Hz): mean error, sd over runs; windows")
for resp in ("str100", "trs1007"):
    for noise in ("clean", "STR100", "TRS1007"):
        rows = [r["facts"][0] for (c, r) in out.items() if r and c[0] == resp and c[4] == noise and c[6] == 96000 and r["found"]["start_time"] >= 1.9 and r["facts"][0]]
        if not rows: continue
        line = f"{resp:8s} {noise:8s} n={len(rows)} windows {min(x['count'] for x in rows)}..{max(x['count'] for x in rows)}"
        for k in ("T1", "T2", "T3", "S", "P", "D"):
            d = np.array([x[k] - x["true"] for x in rows])
            line += f" | {k} mean {d.mean():+.3f} sd {d.std():.3f} worst {abs(d).max():.3f}"
        line += f" | per-window sd T {np.mean([x['T_sd'] for x in rows]):.3f} S {np.mean([x['S_sd'] for x in rows]):.3f} P {np.mean([x['P_sd'] for x in rows]):.3f} D {np.mean([x['D_sd'] for x in rows]):.3f}"
        print(line)
print("\nLAST POINT (shaped: treble falling): error at the frequency plotted; the frequency plotted")
for key in sorted(groups):
    Fs, resp, speed, first, last, noise = key
    if resp != "shaped": continue
    rs = [r for _, r in sorted(groups[key])]
    use = [r for r in rs if r["found"]["start_time"] >= 1.9]
    line = f"{Fs//1000:3d}k {speed} {first:.0f}->{last:.0f} {noise:8s} n={len(use)} found end {min(r['found']['last_frequency'] for r in use):.0f}..{max(r['found']['last_frequency'] for r in use):.0f}"
    for mode in MODES:
        line += f" | {mode} {rng([r[mode]['err'][3] for r in use])}"
    line += f" | f today {sorted({r['today']['f'][3] for r in use})} real:T1 {min(r['real:T1']['f'][3] for r in use):.1f}..{max(r['real:T1']['f'][3] for r in use):.1f} S {min(r['real:S']['f'][3] for r in use):.1f}..{max(r['real:S']['f'][3] for r in use):.1f}"
    fl = [r["facts"][1] for r in use if r["facts"][1]]
    line += f" | true {min(x['true'] for x in fl):.1f}..{max(x['true'] for x in fl):.1f} windows {min(x['count'] for x in fl)}..{max(x['count'] for x in fl)}"
    print(line)
print("\nsecond point's error, per mode (all first-point cases, 96k, with noise): worst")
for mode in MODES:
    v = [r[mode]["err"][1] for (c, r) in out.items() if r and c[0] != "shaped" and c[4] != "clean" and c[6] == 96000 and r["found"]["start_time"] >= 1.9]
    print(f"  {mode:9s} worst {max(abs(np.array(v))):.3f}  rms {np.sqrt(np.mean(np.array(v)**2)):.3f}")
print("\ngaps reported at the ends, per mode:", {mode: sum(1 for r in out.values() if r and r[mode]["gaps"]) for mode in MODES})
print("other curves' first frequency (one case, real:T1):", next(r["real:T1"]["others_first"] for c, r in out.items() if r and c[0] == "str100"), next(r["real:T1"]["others_first"] for c, r in out.items() if r and c[0] == "trs1007"))
