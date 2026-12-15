"""What every user of a point's frequency does with a first and last point at the frequency they were measured at. Real recordings, read only."""
import os, sys, json, warnings
import numpy as np
import benchlib as B
warnings.simplefilter("ignore")
RECORDINGS = B.recordings()
today = B.engine(B.engine_path("today"), "sj_today")
real = B.engine(B.engine_path("measured"), "sj_real")
STD = {"end_f": "record"}
export = {}
for name, record in (("STR100.wav", "STR100"), ("TRS1007.wav", "TRS1007"), ("TRS1005.wav", "TRS1005")):
    settings = {"id": name, "name": name, "label": name[:-4], "test_record": record, "recording_type": "without_riaa"}
    print(f"\n=== {name} ===")
    res = {}
    for label, sj in (("today", today), ("real", real)):
        ms = sj.analyze_file(os.path.join(RECORDINGS, name), settings)
        done = sj.trim_smooth_normalize(ms, STD)
        res[label] = (ms, done)
        for m, d in zip(ms, done):
            print(f" {label:5s} {m['channel']} as analyzed:", {c: (np.round(m[c]['f'][:2], 2).tolist(), np.round(m[c]['f'][-2:], 2).tolist()) for c in sj.CURVE_NAMES})
            print(f"       Standard: response f {np.round(d['response']['f'][:3], 2).tolist()} db {np.round(d['response']['db'][:3], 2).tolist()} ... f {np.round(d['response']['f'][-2:], 2).tolist()} db {np.round(d['response']['db'][-2:], 2).tolist()}; level taken off {d['level']:.4f}; gaps {[len(d[c]['gaps']) for c in sj.CURVE_NAMES]}; +/- {sj.plus_minus_db(d, STD)}")
        csv = sj.csv_text(done[0]).splitlines()
        print(f"       CSV (L): {csv[0]} || {csv[1]} || {csv[2]} || ... || {csv[-2]} || {csv[-1]}   rows {len(csv) - 1}")
        fig = sj.draw_standard(done, {**sj._plot_settings(STD, ms), "plot_info": "trial"})
        print(f"       Standard plot drawn; frequency axis {np.round(fig.axes[0].get_xlim(), 2).tolist()}; png {len(sj.figure_png(fig))} bytes")
        items = [{**d, "color": c, "show": ("response", "crosstalk", "h2", "h3")} for d, c in zip(sj.trim_smooth_normalize(ms, {"end_f": 20000, "normalize_mode": "same_point"}), (0, 1))]
        fig = sj.draw_comparison(items, {"end_f": 20000, "normalize_mode": "same_point"})
        print(f"       comparison (Explorer's image) drawn, L and R with four curves each; frequency axis {np.round(fig.axes[0].get_xlim(), 2).tolist()}")
        whole = sj.trim_smooth_normalize(ms, {"end_f": None})
        print(f"       whole sweep: last points {[np.round(w['response']['f'][-2:], 2).tolist() for w in whole]}; gaps {[w['response']['gaps'] for w in whole]}")
    export[name] = [{"label": f"{name[:-4]} {d['channel']}", "response": {"f": [float(x) for x in d["response"]["f"]], "db": [float(x) for x in d["response"]["db"]]}} for d in res["real"][1]]
json.dump(export, open(B.HERE + "/out/ends_use_curves.json", "w"))

print("\n=== the missing-points check on lists with an end point off the usual frequencies ===")
grid = [20, 25, 30, 35, 40, 45, 50, 60, 70, 80, 90, 100, 120, 140]
top = list(range(19500, 20001, 100))
cases = {"first at 22.31, nothing missing": [22.31] + grid[1:], "first at 22.31, 25 missing": [22.31] + grid[2:], "first at 19.9": [19.9] + grid[1:],
         "first at 41.56": [41.56] + grid[5:], "first at 41.56, 45 missing": [41.56] + grid[6:], "first at 51.3 (a 50 Hz point)": [51.3] + grid[7:], "first at 51.3, 60 missing": [51.3] + grid[8:],
         "first at 49.9": [49.9] + grid[7:], "last at 19971.2": top[:-1] + [19971.2], "last at 19971.2, 19900 missing": top[:-2] + [19971.2], "last at 20010.5": top[:-1] + [20010.5],
         "all usual, 60 missing": grid[:7] + grid[8:], "all usual": grid}
for what, f in cases.items():
    print(f"  {what:34s} today's check: {str(today.gaps(f)):22s} new check: {real.gaps(f)}")
