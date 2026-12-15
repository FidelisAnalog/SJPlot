"""The quiet stretch of each recording: where it is, and its level against the tone at 1 kHz, dB in a 1 Hz band."""
import json, glob
import numpy as np
at = [0.5, 2, 5, 10, 15, 20, 30, 45, 60, 100, 300, 1000, 5000, 10000, 20000, 40000]
print(f"{'recording':16s} quiet at  sweeps at          ch | dB (1 Hz band) re tone at 1 kHz, at " + " ".join(f"{a:>5g}" for a in at))
for path in sorted(glob.glob("out/rec_*.json")):
    info = json.load(open(path)); z = np.load(path[:-5] + ".npz")
    if "quiet_freq" not in z: print(info["file"], "no quiet stretch"); continue
    f, p = z["quiet_freq"], z["quiet_psd"]
    where = " ".join(f"{s['start_time']:.0f}-{s['end_time']:.0f}" for s in info["sweeps"])
    for c in range(p.shape[0]):
        row = []
        for a in at:
            use = (f >= a/1.12) & (f <= a*1.12)
            row.append(f"{10*np.log10(p[c][use].mean()):5.0f}")
        print(f"{info['file'][:-4]:16s} {info['quiet_at_s']:6.1f}s  {where:18s} {c} |" + " "*37 + " ".join(row))
