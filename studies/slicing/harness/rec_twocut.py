"""
The two-cut test on the 13 recordings, from out/rec_*.json (or out/TAG/rec_*.json): the same sweep cut to start
31.25 ms later, both analyzed alike, compared as the Standard plot draws them. By region: points, points further
apart than the line, the largest difference and where.     python3 rec_twocut.py [folder] [-each]
"""
import json, glob, sys
import numpy as np
import benchlib as B
folder = next((a for a in sys.argv[1:] if not a.startswith("-")), "out")
LINES = {"response": 0.05, "crosstalk": 1.0, "h2": 1.0, "h3": 1.0}
names = [B.region_name(r) for r in B.REGIONS]
total = {c: {n: [0, 0, 0.0, None, 0] for n in names} for c in LINES}     # points, over, worst, where, first-two over
per_sweep = []
for path in sorted(glob.glob(f"{folder}/rec_*.json")):
    info = json.load(open(path))
    for s in info["sweeps"]:
        for curve, line in LINES.items():
            a, b = s["standard"][curve], s["standard_2"][curve]
            fb = dict(zip(b["f"], b["db"]))
            f = np.array([x for x in a["f"] if x in fb]); 
            if len(f) == 0: continue
            d = np.array([fb[x] for x in f]) - np.array([y for x, y in zip(a["f"], a["db"]) if x in fb])
            first_two = set(a["f"][:2])
            worst_here = (0.0, None)
            for r, n in zip(B.REGIONS, names):
                use = (f >= r[0]) & (f <= r[1])
                if not use.any(): continue
                t = total[curve][n]
                t[0] += int(use.sum()); over = use & (abs(d) > line); t[1] += int(over.sum())
                t[4] += sum(1 for x in f[over] if x in first_two)
                j = np.argmax(abs(d[use]))
                if abs(d[use][j]) > abs(t[2]): t[2], t[3] = float(d[use][j]), f"{f[use][j]:g} Hz {info['file'][:-4]} {s['channel']}"
            if curve == "response":
                use = f <= 20000
                ov = [(float(x), float(y)) for x, y in zip(f[use], d[use]) if abs(y) > line]
                per_sweep.append((info["file"][:-4], s["channel"], int(use.sum()), ov))
for curve, line in LINES.items():
    print(f"\n{curve}: points further apart than {line} dB between the two cuts")
    print(f"  {'region':10s} {'points':>7s} {'over':>5s} {'of them a sweep first 2':>24s}   largest difference")
    for n in names:
        t = total[curve][n]
        if t[0]: print(f"  {n:10s} {t[0]:7d} {t[1]:5d} {t[4]:24d}   {t[2]:+.3f} dB at {t[3]}")
    upto = [total[curve][n] for n in names[:7]]
    print(f"  up to 20 kHz: {sum(t[1] for t in upto)} of {sum(t[0] for t in upto)}")
if "-each" in sys.argv:
    print("\nresponse, each sweep, up to 20 kHz: the points over the line")
    for name, ch, n, ov in per_sweep:
        print(f"  {name:16s} {ch} {len(ov):3d} of {n}: " + " ".join(f"{x:g}:{y:+.2f}" for x, y in ov[:14]))
