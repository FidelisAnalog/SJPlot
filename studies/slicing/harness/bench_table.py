"""
Tables from out/bench_TAG.pkl.   python3 bench_table.py TAG [curve] [kind: std|raw]
Each cell: the worst error in dB and the frequency it is at, over the start frequencies and the two responses
(and the seeds, for a noisy set). A sweep's first two points are kept apart, in the last column.
"""
import pickle, sys
import numpy as np
import benchlib as B

tag = sys.argv[1]
curve = sys.argv[2] if len(sys.argv) > 2 else "response"
kind = sys.argv[3] if len(sys.argv) > 3 else "std"
results = pickle.load(open(f"{B.HERE}/out/bench_{tag}.pkl", "rb"))
fkey = "fstd" if kind == "std" else "f"
names = [B.region_name(r) for r in B.REGIONS]


def fmt(e, f):
    if np.isnan(e):
        return "      .       "
    ff = f"{f/1000:g}k" if f >= 1000 else f"{f:g}"
    return f"{e:+6.2f}@{ff:<6s}" if abs(e) >= 0.995 else f"{e:+6.3f}@{ff:<6s}"


def table(select, title, last=20000.0):
    print(f"\n{title}   [{curve}, {'as Standard draws it' if kind == 'std' else 'as analyzed'}]")
    print("speed  " + " ".join(f"{n:>13s}" for n in names[:(8 if last > 20000 else 7)]) + "   first 2 points   over 0.05/points   gaps")
    for speed in sorted({c[0] for c in results}):
        worst = {n: (np.nan, np.nan) for n in names}
        first2 = (np.nan, np.nan)
        over = total = gaps = 0
        for case, r in results.items():
            if case[0] != speed or case[2] != last or not select(case) or "error" in r:
                continue
            s = r["score"][curve]
            f, e = np.asarray(s[fkey]), np.asarray(s[kind])
            if len(f) == 0:
                continue
            gaps += len(s["gaps"])
            for a, b in zip(f[:2], e[:2]):
                if not np.isnan(b) and not abs(b) <= abs(first2[0]):
                    first2 = (b, a)
            f, e = f[2:], e[2:]
            ok = ~np.isnan(e)
            over += int((abs(e[ok]) > 0.05).sum()); total += int(ok.sum())
            for n, count, o, w, ff in B.by_region(f, e):
                if count and not abs(w) <= abs(worst[n][0]):
                    worst[n] = (w, ff)
        if total == 0:
            continue
        print(f"{speed:5.2f}  " + " ".join(fmt(*worst[n]) for n in names[:(8 if last > 20000 else 7)]) + "   " + fmt(*first2) + f"   {over:5d}/{total:<6d}   {gaps}")


table(lambda c: c[4] == "clean", "CLEAN, sweeps to 20 kHz")
table(lambda c: c[4] == "trs1007", "NOISE as TRS1007's quiet groove, 3 seeds")
table(lambda c: c[4] == "xg7005", "NOISE as XG7005's quiet groove (heavy rumble), 3 seeds")
table(lambda c: c[4] == "clean", "CLEAN, 20 Hz to 45 kHz", last=45000.0)
table(lambda c: c[4] == "qr2010", "NOISE as QR2010's quiet groove, 20 Hz to 45 kHz, 3 seeds", last=45000.0)
