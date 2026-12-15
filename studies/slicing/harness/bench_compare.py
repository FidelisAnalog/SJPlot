"""
Candidates side by side on the bench.   python3 bench_compare.py [-c curve] [-k std|raw] [-rms] TAG TAG ...
One block per noise set and speed; one row per candidate; each cell the worst error over the start frequencies,
the two responses and the seeds (or with -rms the root-mean-square error). A sweep's first two points apart.
"""
import pickle, sys
import numpy as np
import benchlib as B
args = sys.argv[1:]
curve, kind, rms = "response", "std", False
tags = []
while args:
    a = args.pop(0)
    if a == "-c": curve = args.pop(0)
    elif a == "-k": kind = args.pop(0)
    elif a == "-rms": rms = True
    else: tags.append(a)
fkey = "fstd" if kind == "std" else "f"
R = {t: pickle.load(open(f"{B.HERE}/out/bench_{t}.pkl", "rb")) for t in tags}
names = [B.region_name(r) for r in B.REGIONS]

def cell(e, f):
    if e is None or np.isnan(e): return "      .      "
    ff = f"{f/1000:g}k" if f >= 1000 else f"{f:g}"
    return (f"{e:+6.2f}" if abs(e) >= 0.995 else f"{e:+6.3f}") + f"@{ff:<6s}"

sets = [("clean", 20000.0), ("trs1007", 20000.0), ("xg7005", 20000.0), ("clean", 45000.0), ("qr2010", 45000.0)]
for noise, last in sets:
    cols = names if last > 20000 else names[:7]
    for speed in sorted({c[0] for c in R[tags[0]] if c[4] == noise and c[2] == last}):
        print(f"\n{noise}, to {last/1000:g} kHz, {speed} octave a second   [{curve}, {'Standard' if kind == 'std' else 'as analyzed'}{', rms' if rms else ', worst'}]")
        print(f"  {'':6s} " + " ".join(f"{n:>13s}" for n in cols) + "  first 2 points  over.05/points gaps")
        for t in tags:
            worst = {n: (np.nan, np.nan) for n in names}; sq = {n: [] for n in names}
            first2 = (np.nan, np.nan); over = total = gaps = 0
            for case, r in R[t].items():
                if case[0] != speed or case[2] != last or case[4] != noise or "error" in r: continue
                s = r["score"][curve]; f, e = np.asarray(s[fkey]), np.asarray(s[kind])
                if len(f) == 0: continue
                gaps += len(s["gaps"])
                for a, b in zip(f[:2], e[:2]):
                    if not np.isnan(b) and not abs(b) <= abs(first2[0]): first2 = (b, a)
                f, e = f[2:], e[2:]; ok = ~np.isnan(e)
                over += int((abs(e[ok]) > 0.05).sum()); total += int(ok.sum())
                for (n, count, o, w, ff), reg in zip(B.by_region(f, e), B.REGIONS):
                    if count and not abs(w) <= abs(worst[n][0]): worst[n] = (w, ff)
                    use = (f >= reg[0]) & (f <= reg[1]) & ok
                    sq[n].extend((e[use]**2).tolist())
            if rms:
                cells = " ".join(f"{np.sqrt(np.mean(sq[n])):13.3f}" if sq[n] else "            ." for n in cols)
            else:
                cells = " ".join(cell(*worst[n]) for n in cols)
            print(f"  {t:6s} {cells}  {cell(*first2)} {over:5d}/{total:<6d} {gaps}")
