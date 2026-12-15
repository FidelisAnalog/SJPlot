"""Tables from out/fast_TAG.pkl.   python3 fast_table.py TAG [finder|log|linear|down] [as_found|handed]"""
import pickle, sys
import numpy as np
import benchlib as B
R = pickle.load(open(f"{B.HERE}/out/fast_{sys.argv[1]}.pkl", "rb"))
what = sys.argv[2] if len(sys.argv) > 2 else "finder"
mode = sys.argv[3] if len(sys.argv) > 3 else "as_found"
REG = [(20, 45), (50, 90), (100, 980), (1000, 9900), (10000, 20000)]
def name(r): return B.region_name(r)
LINE = {"response": 0.05, "crosstalk": 1.0, "h2": 1.0, "h3": 1.0}
def grid(lo, hi):
    out = []
    for first, last, step in ((20, 45, 5), (50, 90, 10), (100, 980, 20), (1000, 20000, 100)):
        out += [f for f in range(first, last + 1, step) if lo <= f <= hi]
    return np.array(out)

if what == "finder":
    print("what the finder made of each sweep (clean and noisy runs): sweeps found; the one used: start and end against the truth (s), first and last frequency")
    for case in sorted(R, key=lambda c: (c[0], c[7], c[1], c[5], c[4], c[6])):
        kind, speed, first, last, resp, noise, seed, down = case
        if resp == "flat": continue
        r = R[case]["today"]; t = R[case]["true"]
        if "found_error" in r:
            print(f"  {kind:6s} {speed:7.1f} {'down' if down else 'up  '} {noise:7s} s{seed} {R[case]['seconds']:6.1f} s long: NOT FOUND ({r['found_error']})"); continue
        f = r["found_one"]
        print(f"  {kind:6s} {speed:7.1f} {'down' if down else 'up  '} {noise:7s} s{seed} {R[case]['seconds']:6.1f} s long: found {len(r['found'])}; start {f['start_time']-t['start_time']:+.3f} s, end {f['end_time']-t['end_time']:+.3f} s, {f['first_frequency']:.1f} to {f['last_frequency']:.1f} Hz")
    sys.exit()

kind = "linear" if what == "linear" else "log"
down = what == "down"
speeds = sorted({c[1] for c in R if c[0] == kind and c[7] == down})
for noise in ("clean", "TRS1007"):
    for curve in ("response", "h2", "h3", "crosstalk"):
        key = "std" if curve == "response" else "raw"
        print(f"\n{kind} {'down ' if down else ''}sweeps, {noise}, {curve} ({'as Standard draws it' if key == 'std' else 'as analyzed'}), {mode}; first two and last two points left out.")
        print(f"per region: worst error dB (points over {LINE[curve]} dB / points there / points a sweep could have)")
        print(f"  {'speed':>8s} {'engine':6s} " + " ".join(f"{name(r):>26s}" for r in REG))
        for speed in speeds:
            for eng in ("today", "fixes"):
                cs = [c for c in R if c[0] == kind and c[1] == speed and c[5] == noise and c[7] == down and (c[4] == "shaped")]
                cells = []
                for reg in REG:
                    worst, over, there, could = 0.0, 0, 0, 0
                    for c in cs:
                        r = R[c][eng]
                        could += len(grid(*reg))
                        if mode not in r: continue
                        s = r[mode][curve]
                        f, e = s["f"], s[key]
                        if len(f) < 5 or len(e) != len(f): continue
                        f, e = f[2:-2], e[2:-2]
                        use = (f >= reg[0]) & (f <= reg[1]) & ~np.isnan(e)
                        there += int(use.sum()); over += int((abs(e[use]) > LINE[curve]).sum())
                        if use.any() and abs(e[use]).max() > abs(worst): worst = float(e[use][np.argmax(abs(e[use]))])
                    cells.append(f"{worst:+7.2f} ({over:3d}/{there:3d}/{could:3d})" if there else f"{'none':>7s} (  0/  0/{could:3d})")
                print(f"  {speed:8.1f} {eng:6s} " + " ".join(f"{c:>26s}" for c in cells))
