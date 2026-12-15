"""Each recording's gaps in the response, and what became of the windows taken while the tone crossed each gap."""
import json, glob
import numpy as np
import benchlib as B
sj = B.engine()
for path in sorted(glob.glob("out/rec_*.json")):
    info = json.load(open(path)); z = np.load(path[:-5] + ".npz"); Fs = info["Fs"]
    for i, s in enumerate(info["sweeps"]):
        f = s["as_analyzed"]["response"]["f"]
        g = sj.gaps(f)
        gh = [len(sj.gaps(s["as_analyzed"][n]["f"])) for n in ("crosstalk", "h2", "h3")]
        fate_all = {}
        print(f"{info['file'][:-4]:16s} {s['channel']}  response gaps: {len(g)}   (crosstalk {gh[0]}, 2nd {gh[1]}, 3rd {gh[2]})   last point {f[-1]:g}, sweep's last {s['last_frequency']:.0f}")
        if not g:
            continue
        tt, tf = z[f"s{i}_track_t"], z[f"s{i}_track_f"]
        for lo, hi in g:
            b = int(np.searchsorted(sj.BAND_FIRSTS, lo, side="right") - 1)
            band = sj.BANDS[b]; step = band["step"]
            rows = {k: z[f"s{i}_b{b}_{k}"] for k in ("start", "line", "response", "crosstalk", "h2", "h3")}
            F = int(Fs/step)
            mid = (rows["start"] + F/2)/Fs
            # the time the tone is between the two measured points
            order = np.argsort(tf)
            t0, t1 = np.interp([lo + step/2, hi - step/2], tf[order], tt[order])
            during = (mid >= min(t0, t1)) & (mid <= max(t0, t1))
            kept = np.isin(rows["start"], z[f"s{i}_b{b}_keptstart"])
            line = rows["line"][during]; freq = line*step
            near = (freq >= lo - 2*step) & (freq <= hi + 2*step)
            low = line <= 6
            level = 20*np.log10(rows["response"][during])
            # the tone's own level here: from the kept windows at the two points either side
            edge = kept & ((rows["line"]*step == lo) | (rows["line"]*step == hi))
            tone = 20*np.log10(np.mean(rows["response"][edge])) if edge.any() else np.nan
            print(f"     gap {lo:g} to {hi:g} Hz: {during.sum()} windows while the tone crossed it; "
                  f"{int(low.sum())} had something below {7*step} Hz as their strongest line "
                  f"(at {np.median(level[low]) - tone if low.any() else np.nan:+.1f} dB against the tone beside the gap), "
                  f"{int((near & ~low).sum())} were filed near the gap, {int((~near & ~low).sum())} elsewhere "
                  f"({sorted(set((freq[~near & ~low]).tolist()))[:6]})")
