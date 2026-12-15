"""
What a candidate changes on the 13 recordings, against today's engine: the response as the Standard plot draws it.
python3 rec_diff.py TAG [-all]   Per sweep: points gained/lost, gaps before -> after, last point, and by region the
largest move and how many points moved more than 0.05 dB.
"""
import json, glob, sys, os
import numpy as np
import benchlib as B
tag = sys.argv[1]
names = [B.region_name(r) for r in B.REGIONS]
print(f"{'recording':16s} ch  points  gaps   last point      | largest move (points moved over 0.05) by region: " + "  ".join(names))
tot = {n: [0, 0] for n in names}
for path in sorted(glob.glob("out/rec_*.json")):
    a = json.load(open(path)); b = json.load(open(f"out/{tag}/{os.path.basename(path)}"))
    for sa, sb in zip(a["sweeps"], b["sweeps"]):
        ra, rb = sa["standard"]["response"], sb["standard"]["response"]
        da, db = dict(zip(ra["f"], ra["db"])), dict(zip(rb["f"], rb["db"]))
        common = np.array(sorted(set(da) & set(db)))
        d = np.array([db[x] - da[x] for x in common])
        cells = []
        for r, n in zip(B.REGIONS, names):
            use = (common >= r[0]) & (common <= r[1])
            if not use.any(): cells.append("       .      "); continue
            j = np.argmax(abs(d[use])); over = int((abs(d[use]) > 0.05).sum())
            tot[n][0] += over; tot[n][1] += int(use.sum())
            cells.append(f"{d[use][j]:+.2f}@{common[use][j]:<6g}({over:2d})")
        lost = sorted(set(da) - set(db)); gained = sorted(set(db) - set(da))
        print(f"{a['file'][:-4]:16s} {sa['channel']} {len(ra['f']):4d}>{len(rb['f']):<4d} {len(ra['gaps'])}>{len(rb['gaps'])}  {ra['f'][-1]:6g}>{rb['f'][-1]:<6g} | " + " ".join(cells)
              + (f"  lost {lost[:5]}" if lost else "") + (f"  gained {len(gained)}: {gained[:3]}..{gained[-1]}" if gained else ""))
print("points moved over 0.05 dB / points: " + "  ".join(f"{n}: {tot[n][0]}/{tot[n][1]}" for n in names))
