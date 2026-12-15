"""
Builds work/SJPlot_ends.py from the slope version's engine (work/SJPlot_slope.py, patches 1 + 2 + 3a): the same analysis, with the handling of a
sweep's first and last point selectable, and every candidate run from one walk over the sweep.

    sj.END_MODE = "as_filed"   nothing done to the two end points (today's handling)
                  "moved"      the level carried along the slope to the point's frequency (the branch)
                  "real"       the point's frequency replaced by what its windows are of (sj.REAL_FROM)
                  "left_out"   the point dropped when its windows sit OFF_CENTER of a step or more to one side
    sj.REAL_FROM  "T1" track, mean of log frequency over the point's windows
                  "T2" track, mean frequency      "T3" track, weighted by each window's level
                  "S"  each window's own frequency, from its strongest line and the two lines beside it
    measurement["ends"] = [first point's facts, last point's facts]: every estimate, the windows, the slope move.
"""
import os
import benchlib as B
HERE = B.HERE
src = open(B.engine_path("slope")).read()

def swap(old, new, count=1):
    global src
    if src.count(old) != count:
        raise SystemExit(f"expected {count} of: {old[:70]!r}, found {src.count(old)}")
    src = src.replace(old, new)

# 1. each window also keeps the level on the line below and the line above its strongest
swap('''        line[a:b] = f0
        levels["response"][a:b] = y0[row, f0]
''', '''        line[a:b] = f0
        levels["response"][a:b] = y0[row, f0]
        beside["below"][a:b] = y0[row, np.maximum(f0 - 1, 0)]
        beside["above"][a:b] = y0[row, np.minimum(f0 + 1, y0.shape[1] - 1)]
        beside["phase"][a:b] = np.angle(Y0[row, f0]) + 2*np.pi*f0*((F - 1)/2)/F
''')
swap('''        y0 = abs(np.fft.rfft(_windows_as_rows(signal, starts[a], b - a, F, hop) * win, axis=1))
        f0 = np.argmax(y0, axis=1) #use largest bin''', '''        Y0 = np.fft.rfft(_windows_as_rows(signal, starts[a], b - a, F, hop) * win, axis=1)
        y0 = abs(Y0)
        f0 = np.argmax(y0, axis=1) #use largest bin''')
swap('''    levels = {name: np.full(len(starts), np.nan) for name in CURVE_NAMES}
    if len(starts) == 0:
        return {"start": starts, "line": line, **levels}
''', '''    levels = {name: np.full(len(starts), np.nan) for name in CURVE_NAMES}
    beside = {name: np.full(len(starts), np.nan) for name in ("below", "above", "phase")}
    if len(starts) == 0:
        return {"start": starts, "line": line, **levels, **beside}
''')
swap('''    return {"start": starts, "line": line, **levels}


def _medians_before_and_after''', '''    return {"start": starts, "line": line, **levels, **beside}


def _medians_before_and_after''')

# 2. the end handling, selectable
swap('''def band_stretch(sweep, band, Fs):''', '''END_MODE = "as_filed"
REAL_FROM = "T1"
_WALK = [None, None]


def _own_frequency_table():
    """How far a tone sits from a window's strongest line, against the levels on the two lines beside it."""
    n = 4096
    w = ft_window(n)
    x = np.arange(n)
    delta = np.linspace(-1.5, 1.5, 121)
    ratio = []
    for d in delta:
        y = abs(np.fft.rfft(np.cos(2*np.pi*(400 + d)*x/n + 0.3)*w))
        ratio.append((y[401] - y[399])/(y[401] + y[399]))
    return np.array(ratio), delta


_RATIO, _DELTA = _own_frequency_table()


def phase_frequencies(rows, band, Fs):
    """
    Each window's own frequency from how far the tone's phase moves on to the next window and from the one
    before: the two averaged where both are there. nan where a window has no neighbor a quarter length away.
    """
    step = band["step"]
    hop = int(Fs/step)//WINDOWS_PER_LENGTH
    start, line, phase = rows["start"], rows["line"], rows["phase"]
    out = np.full(len(start), np.nan)
    if len(start) < 2:
        return out
    together = np.diff(start) == hop
    nominal = (line[1:] + line[:-1])/2*step
    moved = np.diff(phase)
    turns = np.round((2*np.pi*nominal*hop/Fs - moved)/(2*np.pi))
    pair = np.where(together, (moved + 2*np.pi*turns)*Fs/(2*np.pi*hop), np.nan)
    both = np.vstack([np.concatenate(([np.nan], pair)), np.concatenate((pair, [np.nan]))])
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return np.nanmean(both, axis=0)


def ft_window_slope(n):
    """How fast ft_window's weights change, per sample."""
    a1, a2, a3, a4 = 0.41663158, 0.277263158, 0.083578947, 0.006947368
    x = 2*np.pi*np.arange(n)/(n - 1)
    return 2*np.pi/(n - 1)*(a1*np.sin(x) - 2*a2*np.sin(2*x) + 3*a3*np.sin(3*x) - 4*a4*np.sin(4*x))


def tone_in_windows(sweep, Fs, step, starts, line):
    """
    The tone's own frequency in each of some windows, Hz, read from each window by itself: its strongest
    line, put right by how fast the tone's phase turns against that line while the window lasts.
    """
    F = int(Fs/step)
    turn = np.exp(-2j*np.pi*line*np.arange(F)/F)
    windows = np.stack([sweep["signal"][s:s + F] for s in starts])
    return line*step - ((windows @ (ft_window_slope(F)*turn))/(windows @ (ft_window(F)*turn))).imag*Fs/(2*np.pi)


def end_facts(point, rows, band, sweep, Fs):
    step = band["step"]
    p = int(round(point/step))
    own = (rows["line"] == p) & ~np.isnan(rows["response"])
    if not own.any():
        return {"point": float(point), "count": 0}
    tone = tone_at((rows["start"][own] + int(Fs/step)/2)/Fs, sweep)
    amp = rows["response"][own]
    ratio = (rows["above"][own] - rows["below"][own])/(rows["above"][own] + rows["below"][own])
    each = (p + np.interp(ratio, _RATIO, _DELTA))*step
    by_phase = phase_frequencies(rows, band, Fs)[own]
    P = float(2.0**np.log2(by_phase[np.isfinite(by_phase) & (by_phase > 0)]).mean()) if (np.isfinite(by_phase) & (by_phase > 0)).any() else float("nan")
    return {"point": float(point), "count": int(own.sum()), "step": step,
            "starts": rows["start"][own].tolist(), "amp": amp.tolist(), "T_each": tone.tolist(), "S_each": each.tolist(), "P_each": by_phase.tolist(), "P": P,
            "D": float(2.0**np.log2(np.maximum(tone_in_windows(sweep, Fs, step, rows["start"][own], p), 1e-9)).mean()),
            "D_each": tone_in_windows(sweep, Fs, step, rows["start"][own], p).tolist(),
            "T1": float(2.0**np.log2(tone).mean()), "T2": float(tone.mean()), "T3": float((tone*amp).sum()/amp.sum()),
            "S": float(2.0**np.log2(np.maximum(each, 1e-9)).mean()),
            "moved": float(at_own_frequency(point, rows, band, sweep, Fs))}


def band_stretch(sweep, band, Fs):''')

swap('''    file_settings = _settings(file_settings, FILE_DEFAULTS)

    curves = {name: ([], []) for name in CURVE_NAMES}
    from_below = {"h2": {}, "h3": {}}       # harmonic levels for this band's first points, read in the band below
    speed = track_speed(sweep)
''', '''    file_settings = _settings(file_settings, FILE_DEFAULTS)
    if _WALK[0] is sweep:
        curves, facts = _WALK[1]
        curves = {name: (list(f), list(a)) for name, (f, a) in curves.items()}
    else:
        curves, facts = _walk(sweep, Fs)
        _WALK[0], _WALK[1] = sweep, ({name: (list(f), list(a)) for name, (f, a) in curves.items()}, facts)
    for end, fact in zip((0, -1), facts):
        if fact is None or fact["count"] == 0:
            continue
        point = fact["point"]
        if END_MODE == "moved":
            for f, a in curves.values():
                if len(f) > 0 and f[end] == point:
                    a[end] += fact["moved"]
        elif END_MODE == "real":
            real = fact[REAL_FROM]
            if np.isfinite(real) and real > 0:
                for f, a in curves.values():
                    if len(f) > 0 and f[end] == point:
                        f[end] = real
        elif END_MODE == "left_out":
            if abs(fact["T1"] - point)/fact["step"] >= OFF_CENTER:
                for f, a in curves.values():
                    if len(f) > 0 and f[end] == point:
                        del f[end], a[end]

    record = record_of(file_settings["test_record"])
    if record and record.get("curve_correction"):
        for f, a in curves.values():
            if len(f) > 0:
                record["curve_correction"](f, a)

    return {
        "id": file_settings["id"],
        "label": file_settings["label"],
        "file_name": file_settings["name"],
        "channel": sweep["channel"],
        "sample_rate": sample_rate if sample_rate is not None else Fs,
        "test_record": file_settings["test_record"],
        "ends": facts,
        **{key: sweep.get(key) for key in ("number", "start_time", "end_time", "first_frequency", "last_frequency")},
        **{name: {"f": np.asarray(f).tolist(), "db": np.asarray(a, dtype=float).tolist()}
           for name, (f, a) in curves.items()},
    }


def _walk(sweep, Fs):
    curves = {name: ([], []) for name in CURVE_NAMES}
    from_below = {"h2": {}, "h3": {}}       # harmonic levels for this band's first points, read in the band below
    speed = track_speed(sweep)
''')
swap('''    if len(curves["response"][0]) > 1:
        for end, (band, rows) in ((0, with_points[0]), (-1, with_points[-1])):
            point = curves["response"][0][end]
            move = at_own_frequency(point, rows, band, sweep, Fs)
            for f, a in curves.values():
                if len(f) > 0 and f[end] == point:
                    a[end] += move

    record = record_of(file_settings["test_record"])''', '''    facts = [None, None]
    if len(curves["response"][0]) > 1:
        for i, (end, (band, rows)) in enumerate(((0, with_points[0]), (-1, with_points[-1]))):
            facts[i] = end_facts(curves["response"][0][end], rows, band, sweep, Fs)
        # every point of the first and the last band that gave points: the middle of the track's frequency over its windows
        for i, (band, rows) in enumerate((with_points[0], with_points[-1])):
            step = band["step"]
            tone = np.log2(tone_at((rows["start"] + int(Fs/step)/2)/Fs, sweep))
            inside = (rows["line"] >= band["first"]//step) & (rows["line"] <= band["last"]//step)
            ratio = (rows["above"] - rows["below"])/(rows["above"] + rows["below"])
            own_s = np.log2(np.maximum((rows["line"] + np.interp(ratio, _RATIO, _DELTA))*step, 1e-9))
            own_p = np.log2(np.maximum(phase_frequencies(rows, band, Fs), 1e-9))
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                facts[i]["points"] = [(int(p*step), float(2.0**tone[inside & (rows["line"] == p)].mean()), int((inside & (rows["line"] == p)).sum()),
                                       float(2.0**own_s[inside & (rows["line"] == p)].mean()), float(2.0**np.nanmean(own_p[inside & (rows["line"] == p)])))
                                      for p in np.unique(rows["line"][inside])][:8 if i == 0 else None][-8:]
    return curves, facts

    record = record_of(file_settings["test_record"])''')

open(os.path.join(B.WORK, "SJPlot_ends.py"), "w").write(src)
print("built work/SJPlot_ends.py")
