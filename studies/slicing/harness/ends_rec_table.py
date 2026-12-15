"""Tables from out/ends_rec_TAG.pkl.   python3 ends_rec_table.py TAG"""
import pickle, sys
import numpy as np
import benchlib as B
rows = pickle.load(open(f"{B.HERE}/out/ends_rec_{sys.argv[1]}.pkl", "rb"))
bad = [r for r in rows if "error" in r]
rows = [r for r in rows if "error" not in r]
print("sweeps", len(rows), "errors", len(bad), [b["error"][:80] for b in bad[:3]])
MODES = ["today", "moved", "real:T1", "real:S", "real:P", "left_out"]
def flat(r): return r["full"] or abs(r["cuts"][0]["today"]["tilt"]) <= 8
used = [r for r in rows if flat(r)]
print("used (full, or flat with 'without RIAA')", len(used), "of", len(rows))

print("\n== THE 13 RECORDINGS, FIRST POINT ==")
print("record            ch start(finder) | plotted at: today  real:T1 cut1/cut2  real:S cut1/cut2  windows | level, cut2-cut1: today moved real:T1 left_out(next point) | level vs today: moved real:T1")
order = ["STR100", "TRS1007"]
for r in sorted([r for r in rows if r["full"]], key=lambda r: (order.index(r["record"]) if r["record"] in order else 9, r["file"], r["channel"])):
    c1, c2 = r["cuts"]
    d = {m: c2[m]["first_db"][0] - c1[m]["first_db"][0] for m in MODES}
    f1, f2 = c1["facts"][0], c2["facts"][0]
    print(f"{r['file'][:-4]:17s} {r['channel']} {r['first_frequency']:7.2f} | {c1['today']['first_f'][0]:6.1f}  {c1['real:T1']['first_f'][0]:6.2f}/{c2['real:T1']['first_f'][0]:6.2f}  {c1['real:S']['first_f'][0]:6.2f}/{c2['real:S']['first_f'][0]:6.2f}  P {c1['real:P']['first_f'][0]:6.2f}/{c2['real:P']['first_f'][0]:6.2f}  {f1['count']:2d}/{f2['count']:2d} | "
          f"{d['today']:+.2f} {d['moved']:+.2f} {d['real:T1']:+.2f} {d['left_out']:+.2f} (at {c1['left_out']['first_f'][0]:.0f}) | {c1['moved']['first_db'][0]-c1['today']['first_db'][0]:+.2f} {c1['real:T1']['first_db'][0]-c1['today']['first_db'][0]:+.2f}")

print("\n== THE 13 RECORDINGS, LAST POINT (whole sweep) ==")
print("record            ch end(finder) | plotted at: today  real:T1 cut1/cut2  real:S cut1/cut2  windows | level, cut2-cut1: today moved real:T1 left_out | moved vs today")
for r in sorted([r for r in rows if r["full"]], key=lambda r: (order.index(r["record"]) if r["record"] in order else 9, r["file"], r["channel"])):
    c1, c2 = r["cuts"]
    d = {m: c2[m]["last_db"][-1] - c1[m]["last_db"][-1] for m in MODES}
    f1, f2 = c1["facts"][1], c2["facts"][1]
    print(f"{r['file'][:-4]:17s} {r['channel']} {r['last_frequency']:8.1f} | {c1['today']['last_f'][-1]:7.0f}  {c1['real:T1']['last_f'][-1]:8.1f}/{c2['real:T1']['last_f'][-1]:8.1f}  {c1['real:S']['last_f'][-1]:8.1f}/{c2['real:S']['last_f'][-1]:8.1f}  P {c1['real:P']['last_f'][-1]:8.1f}/{c2['real:P']['last_f'][-1]:8.1f}  {f1['count']:2d}/{f2['count']:2d} | "
          f"{d['today']:+.2f} {d['moved']:+.2f} {d['real:T1']:+.2f} {d['left_out']:+.2f} (at {c1['left_out']['last_f'][-1]:.0f}/{c2['left_out']['last_f'][-1]:.0f}) | {c1['moved']['last_db'][-1]-c1['today']['last_db'][-1]:+.3f}")

print("\n== STR 100 and TRS-1007, EVERY FILE USED ==")
for record in ("STR100", "TRS1007"):
    u = [r for r in used if r["record"] == record]
    print(f"\n{record}: {len(u)} sweeps in {len({r['file'] for r in u})} files; finder's start {min(r['first_frequency'] for r in u):.2f}..{np.median([r['first_frequency'] for r in u]):.2f}..{max(r['first_frequency'] for r in u):.2f} Hz")
    pts = sorted({r["cuts"][0]["today"]["first_f"][0] for r in u})
    print("  today's first point:", {p: sum(1 for r in u if r['cuts'][0]['today']['first_f'][0] == p) for p in pts})
    for p in pts:
        v = [r for r in u if r["cuts"][0]["today"]["first_f"][0] == p and r["cuts"][1]["today"]["first_f"][0] == p]
        if len(v) < 3: continue
        print(f"  first point {p:g} Hz, {len(v)} sweeps with it in both cuts:")
        for est in ("real:T1", "real:S", "real:P"):
            f1 = np.array([r["cuts"][0][est]["first_f"][0] for r in v]); f2 = np.array([r["cuts"][1][est]["first_f"][0] for r in v])
            print(f"    {est}: plotted at {f1.min():.2f}..{np.median(f1):.2f}..{f1.max():.2f} Hz (lowest, median, highest); between two cuts it differs by median {np.median(abs(f2-f1)):.2f}, at most {abs(f2-f1).max():.2f} Hz")
        t1 = np.array([r["cuts"][0]["real:T1"]["first_f"][0] for r in v]); s1 = np.array([r["cuts"][0]["real:S"]["first_f"][0] for r in v])
        p1 = np.array([r["cuts"][0]["real:P"]["first_f"][0] for r in v])
        print(f"    track minus phase reading: median {np.median(t1-p1):+.2f}, from {np.min(t1-p1):+.2f} to {np.max(t1-p1):+.2f} Hz; lines-beside reading minus phase reading: median {np.median(s1-p1):+.2f}, from {np.min(s1-p1):+.2f} to {np.max(s1-p1):+.2f}")
        print(f"    track minus windows' own: median {np.median(t1-s1):+.2f}, from {np.min(t1-s1):+.2f} to {np.max(t1-s1):+.2f} Hz; windows in the point {min(r['cuts'][0]['facts'][0]['count'] for r in v)}..{max(r['cuts'][0]['facts'][0]['count'] for r in v)}")
        for m in MODES:
            d = np.array([r["cuts"][1][m]["first_db"][0] - r["cuts"][0][m]["first_db"][0] for r in v if r["cuts"][0][m]["first_f"][0] == r["cuts"][1][m]["first_f"][0] or m.startswith("real")])
            print(f"    level between two cuts, {m:8s}: median {np.median(abs(d)):.3f}, at most {abs(d).max():.3f} dB, over 0.05 in {int((abs(d) > 0.05).sum())} of {len(d)}")
        mv = np.array([r["cuts"][0]["moved"]["first_db"][0] - r["cuts"][0]["today"]["first_db"][0] for r in v])
        rl = np.array([r["cuts"][0]["real:T1"]["first_db"][0] - r["cuts"][0]["today"]["first_db"][0] for r in v])
        print(f"    against today: moved changes the level by median {np.median(mv):+.2f} ({mv.min():+.2f}..{mv.max():+.2f}); real:T1 by {np.median(rl):+.2f} ({rl.min():+.2f}..{rl.max():+.2f}); slope version left it alone in {(abs(mv) < 0.005).sum()}")
        lo = [r for r in v if r["cuts"][0]["left_out"]["first_f"][0] != p]
        print(f"    left out in {len(lo)} of {len(v)}; then the curve starts at {sorted({r['cuts'][0]['left_out']['first_f'][0] for r in lo})}")
    # last point
    v = [r for r in u if r["cuts"][0]["today"]["last_f"][-1] == r["cuts"][1]["today"]["last_f"][-1]]
    lastp = sorted({r["cuts"][0]["today"]["last_f"][-1] for r in u})
    print(f"  last point today: {dict((p, sum(1 for r in u if r['cuts'][0]['today']['last_f'][-1] == p)) for p in lastp)}; finder's end {min(r['last_frequency'] for r in u):.0f}..{max(r['last_frequency'] for r in u):.0f}")
    for est in ("real:T1", "real:S", "real:P"):
        f1 = np.array([r["cuts"][0][est]["last_f"][-1] for r in v]); f2 = np.array([r["cuts"][1][est]["last_f"][-1] for r in v]); p = np.array([r["cuts"][0]["today"]["last_f"][-1] for r in v])
        print(f"    {est}: plotted {np.min(f1-p):+.1f}..{np.median(f1-p):+.1f}..{np.max(f1-p):+.1f} Hz from today's; between two cuts median {np.median(abs(f2-f1)):.1f}, at most {abs(f2-f1).max():.1f} Hz")
    for m in MODES:
        d = np.array([r["cuts"][1][m]["last_db"][-1] - r["cuts"][0][m]["last_db"][-1] for r in v])
        print(f"    last level between two cuts, {m:8s}: median {np.median(abs(d)):.3f}, at most {abs(d).max():.3f} dB")
    # how far every bass point's windows sit from the point (track), first band
    off = {}
    for r in u:
        f = r["cuts"][0]["facts"][0]
        for i, (p, t, n, s_, p_) in enumerate(f["points"]):
            off.setdefault(i, []).append(((t - p)/f["step"], (s_ - p)/f["step"], (p_ - p)/f["step"]))
    print("  the first band's points in order: how far the middle of their windows' frequency is from the point, as a share of a step (median, lowest..highest):")
    for j, nm in enumerate(("track", "lines beside", "phase")):
        print(f"    {nm:12s}", "  ".join(f"#{i+1} {np.median([x[j] for x in v]):+.2f} ({min(x[j] for x in v):+.2f}..{max(x[j] for x in v):+.2f})" for i, v in sorted(off.items())))
    off = {}
    for r in u:
        f = r["cuts"][0]["facts"][1]
        for i, (p, t, n, s_, p_) in enumerate(f["points"][::-1]):
            off.setdefault(i, []).append(((t - p)/f["step"], (s_ - p)/f["step"], (p_ - p)/f["step"]))
    print("  the last points, last first, the same:")
    for j, nm in enumerate(("track", "lines beside", "phase")):
        print(f"    {nm:12s}", "  ".join(f"#{i+1} {np.median([x[j] for x in v]):+.2f} ({min(x[j] for x in v):+.2f}..{max(x[j] for x in v):+.2f})" for i, v in sorted(off.items())[:6]))
