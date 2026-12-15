"""
A quick run that needs no recording: one made-up sweep, without noise, through every engine
build_engines.py makes. It shows the harness works and what each change does to one sweep.

    python3 build_engines.py
    python3 quick_check.py [octaves a second, default 0.2]

The sweep runs from 20.4 Hz to 20 kHz with a bass rise and a treble peak (benchlib.shaped). For
each engine: the first and the last point's frequency and error, and the worst error of all the
points between, as the Standard plot draws the response. Error is the level plotted against the
true level at the frequency plotted.
"""
import sys
import warnings

import numpy as np

import benchlib as B

ENGINES = ("today", "rumble", "fixes", "slope", "measured", "left_out", "speed_alone", "measured_alone", "left_out_alone")

if __name__ == "__main__":
    warnings.simplefilter("ignore")
    speed = float(sys.argv[1]) if len(sys.argv) > 1 else 0.2
    made = B.make_sweep(speed, 20.4, 20000.0, "shaped", noise=B.floor_noise(), seed=1)
    print(f"a made-up sweep, 20.4 Hz to 20 kHz at {speed:g} octaves a second, no noise")
    print(f"{'engine':16s} {'points':>6s}  {'first point':>24s}  {'last point':>26s}  worst of the points between")
    for name in ENGINES:
        sj = B.engine(B.engine_path(name), "sj_" + name)
        sweep = sj.extract_sweeps(made["audio"], B.FS, B.FS)[0]
        m = sj.analyze_sweep(sweep, B.FS, {"id": "quick", "name": "quick"}, B.FS)
        done = sj.trim_smooth_normalize([m], {**B.STANDARD, "normalize_mode": "same_point", "end_f": None})[0]
        f, a = np.asarray(done["response"]["f"], dtype=float), np.asarray(done["response"]["db"], dtype=float)
        error = a - (B.shaped(f) - B.shaped(1000.0))
        between = np.argmax(abs(error[1:-1])) + 1
        print(f"{name:16s} {len(f):6d}  {f[0]:9.2f} Hz {error[0]:+7.3f} dB  {f[-1]:11.2f} Hz {error[-1]:+7.3f} dB  "
              f"{error[between]:+.3f} dB at {f[between]:g} Hz")
