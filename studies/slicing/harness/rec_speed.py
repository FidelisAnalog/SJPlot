"""Speed of each recording's sweeps, by frequency, from the finder's track. And the quiet-groove level."""
import json, glob, os
import numpy as np
at = [30, 70, 200, 600, 1000, 3000, 10000, 20000, 40000]
print(f"{'recording':18s} ch  rate   first   last   secs | octaves a second at " + " ".join(f"{a:>6g}" for a in at))
for path in sorted(glob.glob("out/rec_*.json")):
    info = json.load(open(path)); z = np.load(path[:-5] + ".npz")
    for i, s in enumerate(info["sweeps"]):
        t, f = z[f"s{i}_track_t"], z[f"s{i}_track_f"]
        o = np.log2(f)
        row = []
        for a in at:
            use = (f > a/1.19) & (f < a*1.19)
            row.append(f"{np.polyfit(t[use], o[use], 1)[0]:6.3f}" if use.sum() > 4 else "     .")
        print(f"{info['file'][:-4]:18s} {s['channel']} {info['rate']//1000:4d}k {s['first_frequency']:7.0f} {s['last_frequency']:6.0f} {s['end_time']-s['start_time']:6.1f} | " + "                     " + " ".join(row))
