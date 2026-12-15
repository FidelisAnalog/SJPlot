"""
Per recording: (1) above 20 kHz, the two-cut differences by 10 kHz; (2) the windows behind each point of the
bass: how many were kept, how far they scatter among themselves, and the two-cut difference at the point.
python3 rec_scatter.py [folder]
"""
import json, glob, sys
import numpy as np
import benchlib as B
sj = B.engine()
folder = sys.argv[1] if len(sys.argv) > 1 else "out"
print("above 20 kHz, response, two cuts: points over 0.05 dB / points (largest), by stretch")
for path in sorted(glob.glob(f"{folder}/rec_*.json")):
    info = json.load(open(path))
    if info["end_f"] <= 20000: continue
    for s in info["sweeps"]:
        a, b = s["standard"]["response"], s["standard_2"]["response"]
        fb = dict(zip(b["f"], b["db"]))
        f = np.array([x for x in a["f"] if x in fb]); d = np.array([fb[x] for x in f]) - np.array([y for x, y in zip(a["f"], a["db"]) if x in fb])
        cells = []
        for lo, hi in ((20100, 30000), (30100, 40000), (40100, 44000), (44100, 48000)):
            use = (f >= lo) & (f <= hi)
            cells.append(f"{lo/1000:.0f}-{hi/1000:.0f}k: {(abs(d[use]) > 0.05).sum():3d}/{use.sum():3d} ({d[use][np.argmax(abs(d[use]))] if use.any() else np.nan:+.2f})")
        print(f"  {info['file'][:-4]:10s} {s['channel']}  " + "   ".join(cells))

print("\nthe bass, point by point: windows kept (n), their scatter among themselves (standard deviation, dB; and highest minus lowest), two-cut difference as analyzed")
for path in sorted(glob.glob(f"{folder}/rec_*.json")):
    info = json.load(open(path)); z = np.load(path[:-5] + ".npz")
    for i, s in enumerate(info["sweeps"]):
        a, b = s["as_analyzed"]["response"], s["as_analyzed_2"]["response"]
        fb = dict(zip(b["f"], b["db"])); fa = dict(zip(a["f"], a["db"]))
        cells = []
        for bnum in (0, 1):
            band = sj.BANDS[bnum]; step = band["step"]
            if f"s{i}_b{bnum}_line" not in z: continue
            kept = np.isin(z[f"s{i}_b{bnum}_start"], z[f"s{i}_b{bnum}_keptstart"])
            line = z[f"s{i}_b{bnum}_line"][kept]; db = 20*np.log10(z[f"s{i}_b{bnum}_response"][kept])
            for p in range(band["first"], band["last"] + 1, step):
                x = db[line*step == p]
                if len(x) == 0 or p not in fa: continue
                diff = fb[p] - fa[p] if p in fb else np.nan
                cells.append(f"{p}: n{len(x):3d} sd{x.std():.2f} span{x.max()-x.min():.2f} d{diff:+.2f}")
        print(f"  {info['file'][:-4]:15s} {s['channel']} " + " | ".join(cells[:9]))
