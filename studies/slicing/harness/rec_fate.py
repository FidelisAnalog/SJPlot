"""What became of each window of one band over a stretch of one sweep.  python3 rec_fate.py NAME sweep band lowHz highHz"""
import json, sys
import numpy as np
import benchlib as B
sj = B.engine()
name, i, b, lo, hi = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5])
info = json.load(open(f"out/rec_{name}.json")); z = np.load(f"out/rec_{name}.npz"); Fs = info["Fs"]
band = sj.BANDS[b]; step = band["step"]
rows = {k: z[f"s{i}_b{b}_{k}"] for k in ("start", "line", "response", "crosstalk", "h2", "h3")}
sweep = info["sweeps"][i]
lowest, highest = sorted((sweep["first_frequency"], sweep["last_frequency"]))
freq = rows["line"]*step
in_range = (freq >= lowest - step) & (freq <= highest + step)
on = sj.on_the_sweep(rows)
off, scatter = sj.level_against_neighbors(rows, in_range & on)
level_out = (abs(off) > sj.LEVEL_FLOOR_DB) & (abs(off) > sj.LEVEL_TIMES*scatter)
kept = np.isin(rows["start"], z[f"s{i}_b{b}_keptstart"])
db = 20*np.log10(rows["response"])
# the stretch: from the first window filed in lo..hi to the last
inside = np.nonzero((freq >= lo) & (freq <= hi) & on)[0]
a, e = inside.min(), inside.max()
fate = np.where(kept, "kept", np.where(~in_range, "out of range", np.where(~on, "not where the sweep is", "level off")))
print(f"{name} sweep {i} band {b}: windows {a}..{e}; kept {kept[a:e+1].sum()}, not where the sweep is {(~on[a:e+1]).sum()}, level off {(on & in_range & level_out)[a:e+1].sum()}")
if "-v" in sys.argv:
    for j in range(a, e + 1):
        print(f"  t={rows['start'][j]/Fs:8.4f}  filed {freq[j]:7.0f}  level {db[j]:7.2f}  off {off[j]:+6.2f} scatter {scatter[j]:5.2f}  {fate[j]}")
# a summary by 500 Hz
edges = np.arange(lo, hi + 1, (hi - lo)/8)
t = rows["start"]/Fs
for x, y in zip(edges[:-1], edges[1:]):
    w = np.nonzero((freq >= x) & (freq < y) & on)[0]
    if len(w) == 0: continue
    span = slice(w.min(), w.max() + 1)
    n = w.max() + 1 - w.min()
    low = (rows["line"][span] <= 6).sum()
    print(f"  {x:6.0f}-{y:6.0f} Hz: {n:3d} windows, kept {kept[span].sum():3d}, strongest line at or below {6*step} Hz {low:3d}, level rule {(on & in_range & level_out)[span].sum():3d}, "
          f"tone level {np.median(db[span][kept[span]]) if kept[span].any() else np.nan:6.1f}, windows' scatter {np.median(scatter[span][kept[span]]) if kept[span].any() else np.nan:.2f} dB, points with none kept: {sum(1 for p in np.arange(np.ceil(x/step)*step, y, step) if not (kept & (freq == p)).any())}")
