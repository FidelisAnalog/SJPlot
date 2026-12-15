"""
Build the prototype engine, work/SJPlot_proto.py, from SJPlot.py as it is at a7bd1b0 (main): the same file with the
analysis's slicing made adjustable. What is switched on is read from the environment variable SJ_OPTS (JSON):

  "search_low": true     the strongest line is looked for from four lines below the band's first line up,
                         not from line 0: a window in which rumble is louder than the tone still reads the tone
  "speed_correct": true  each window's levels are corrected for how far the tone moved during it, from the track
  "slow_m": M            a band of 5 or 10 Hz steps gets a window twice as long when the tone then moves
                         at most M lines during a window anywhere in the band (from the track)
  "fast_m": M            the top band gets a window half as long from where the tone moves more than M lines
                         in a 10 ms window (from the track)
  "bands": [...]         another table of bands in place of BANDS (points move)
With nothing switched on it gives today's curves to the last digit.
"""
import os, re
import benchlib as B
# The engine as it stood before the study branch's own changes: main at a7bd1b0.
import subprocess
src = subprocess.run(["git", "-C", B.ROOT, "show", B.BASE + ":SJPlot.py"], capture_output=True, text=True, check=True).stdout

def swap(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:60])
    src = src.replace(old, new)

swap('''def ft_window(n):''', '''import os as _os
OPTS = json.loads(_os.environ.get("SJ_OPTS", "{}"))
if OPTS.get("bands"):
    BANDS = tuple(OPTS["bands"])

MOVE_LINES = np.linspace(0, 12, 49)
_move_gain = None


def movement_gain(lines):
    """
    How much too high a window reads a tone that moves `lines` of its lines while the window lasts, as a
    factor: the average over where the tone sits between two lines. 1 for a still tone.
    """
    global _move_gain
    if _move_gain is None:
        F = 1024
        w = ft_window(F)
        n = np.arange(F) - (F - 1)/2
        table = []
        for m in MOVE_LINES:
            readings = [abs(np.fft.fft(w*np.exp(1j*(np.pi*m*(n/F)**2 + 2*np.pi*(100 + part)*np.arange(F)/F)))).max()
                        for part in np.arange(8)/8]
            table.append(np.mean(readings)/w.sum())
        _move_gain = np.array(table)/table[0]
    return np.interp(lines, MOVE_LINES, _move_gain)


def track_speed(sweep):
    """How fast the tone moves along the sweep, Hz a second, at each of the track's times: read across 0.5 s."""
    times, frequencies = sweep["track"]
    n = len(times)
    if n < 3:
        return np.zeros(n)
    octave = np.log2(np.maximum(frequencies, 1e-9))
    reach = max(1, int(round(0.25/TRACK_FRAME_S)))
    before, after = np.maximum(np.arange(n) - reach, 0), np.minimum(np.arange(n) + reach, n - 1)
    # The track's first and last readings are of the sweep's edges; the rate there is its neighbors'.
    before, after = np.clip(before, 1, n - 2), np.clip(after, 1, n - 2)
    apart = times[after] - times[before]
    rate = np.where(apart > 0, (octave[after] - octave[before])/np.where(apart > 0, apart, 1), 0.0)
    return abs(rate)*np.log(2)*frequencies


EDGE_FIT_S = 1.0        # the track's own first and last readings are of the sweep's edges and are not relied on:
                        # the tone there is taken from the track's readings over this long beside them, carried on


def tone_at(seconds, sweep):
    """
    The tone's frequency at given times from the sweep's first sample, from the track. Before the track's
    second reading and after its last but one, the readings beside them are carried on at their own rate.
    """
    times, frequencies = sweep["track"]
    seconds = np.asarray(seconds, dtype=float)
    if len(times) < 8:
        return np.interp(seconds, times, frequencies)
    inner_t, inner_o = times[1:-1], np.log2(np.maximum(frequencies[1:-1], 1e-9))
    out = np.interp(seconds, inner_t, inner_o)
    for edge, use in ((seconds < inner_t[0], inner_t <= inner_t[0] + EDGE_FIT_S),
                      (seconds > inner_t[-1], inner_t >= inner_t[-1] - EDGE_FIT_S)):
        if edge.any() and use.sum() >= 4:
            rate, at_zero = np.polyfit(inner_t[use], inner_o[use], 1)
            out[edge] = at_zero + rate*seconds[edge]
    return 2.0**out


def plan_bands(sweep, Fs, speed=None):
    """
    The bands for one sweep, each with `k`: its window's length as a multiple of 1/step. From the track.
    """
    times, frequencies = sweep["track"]
    speed = track_speed(sweep) if speed is None else speed
    bands = []
    for number, band in enumerate(BANDS):
        band = {**band, "k": band.get("k", 1)}
        inside = (frequencies >= band["first"]) & (frequencies <= band["last"])
        if speed is None:
            bands.append(band)
            continue
        if OPTS.get("slow_m") and band["step"] <= OPTS.get("slow_steps", 10) and inside.sum() >= 2:
            moved = speed[inside].max()*(2/band["step"])**2
            if moved <= OPTS["slow_m"]:
                band["k"] = 2
        if OPTS.get("fast_m") and number == len(BANDS) - 1 and inside.sum() >= 2:
            moved = speed*(1/band["step"])**2
            fast = inside & (moved > OPTS["fast_m"])
            if fast.any():
                split = int(np.floor(frequencies[fast].min()/band["step"]))*band["step"]
                if split > band["first"]:
                    bands.append({**band, "last": split - band["step"]})
                    band = {**band, "first": split, "k": 0.5, "search_first": band["first"]}
                else:
                    band["k"] = 0.5
        bands.append(band)
    return bands


def band_offset(band, Fs):
    """The band's offset for the window it is given: BANDS's own, plus the window's sum against the usual window's."""
    k = band.get("k", 1)
    if k == 1:
        return band["offset"]
    usual = int(Fs/band["step"])
    return band["offset"] + 20*np.log10(ft_window(int(round(k*usual))).sum()/ft_window(usual).sum())


def ft_window(n):''')

# measure_windows: the window's length, where the strongest line is looked for, the speed correction
swap('''def measure_windows(sweep, Fs, step, first=0, last=None):''',
     '''def measure_windows(sweep, Fs, step, first=0, last=None, k=1, low_bin=0, speed=None):''')
swap('''    F = int(Fs/step)
    hop = F//WINDOWS_PER_LENGTH
    win = ft_window(F)''', '''    # k: the window is k/step seconds long. Longer than 1/step, its spectrum has k lines per step; shorter, it
    # is transformed at the usual length (zeros added), so the lines stay one per step.
    usual = int(Fs/step)
    F = int(round(k*usual))
    nfft = max(F, usual)
    per_step = nfft//usual              # the spectrum's lines per step
    per_line = nfft//F                  # the spectrum's lines per line of the window itself
    hop = F//WINDOWS_PER_LENGTH
    win = ft_window(F)''')
swap('''        y0 = abs(np.fft.rfft(_windows_as_rows(signal, starts[a], b - a, F, hop) * win, axis=1))
        f0 = np.argmax(y0, axis=1) #use largest bin
        line[a:b] = f0
        levels["response"][a:b] = y0[row, f0]''', '''        y0 = abs(np.fft.rfft(_windows_as_rows(signal, starts[a], b - a, F, hop) * win, n=nfft, axis=1))
        if OPTS.get("file_by_track"):
            # The track says where the tone is. The level is read on the line nearest to that (or the strongest
            # of the lines within `track_reach` of it), and the window is filed at the point nearest the tone.
            center = np.clip(np.rint(tone[a:b]*nfft/Fs).astype(np.int64), 1, y0.shape[1] - 2)
            reach = int(OPTS.get("track_reach", 0))
            beside = np.clip(center[:, None] + np.arange(-reach, reach + 1)[None, :], 0, y0.shape[1] - 1)
            f0 = beside[row, np.argmax(y0[row[:, None], beside], axis=1)]
            line[a:b] = np.floor(tone[a:b]/step + 0.5).astype(np.int64)
        else:
            f0 = np.argmax(y0[:, low_bin:], axis=1) + low_bin #use largest bin
        if OPTS.get("file_by_track"):
            pass
        elif per_step == 1:
            line[a:b] = f0
        else:
            # Finer lines than the points: a line halfway between two points goes to the side the tone is on.
            lower, upper = y0[row, np.maximum(f0 - 1, 0)], y0[row, np.minimum(f0 + 1, y0.shape[1] - 1)]
            line[a:b] = np.floor((f0 + np.where(upper > lower, 0.25, -0.25))/per_step + 0.5).astype(np.int64)
        levels["response"][a:b] = y0[row, f0]''')
swap('''            reachable = (times*f0 < F/2 - 2) & (f0 >= 1)
            near = np.where(reachable, times*f0 - 2, 0)[:, None] + np.arange(4)[None, :]''',
     '''            reachable = (times*f0 < nfft/2 - 2*per_line) & (f0 >= 1) & (times*f0 >= 2*per_line)
            near = np.where(reachable, times*f0 - 2*per_line, 0)[:, None] + np.arange(3*per_line + 1)[None, :]''')
swap('''            y1 = abs(np.fft.rfft(_windows_as_rows(crosstalk, starts[a], b - a, F, hop) * win, axis=1))
            levels["crosstalk"][a:b] = y1[row, f0]

    return {"start": starts, "line": line, **levels}''', '''            y1 = abs(np.fft.rfft(_windows_as_rows(crosstalk, starts[a], b - a, F, hop) * win, n=nfft, axis=1))
            levels["crosstalk"][a:b] = y1[row, f0]

    if speed is not None:
        # The tone moves while a window lasts, and the window then reads it a little high. How far it moves
        # is known from the track; the harmonics move two and three times as far.
        times_, hz_per_s = speed
        moved = np.interp((starts + F/2)/Fs, times_, hz_per_s)*(F/Fs)**2
        levels["response"] /= movement_gain(moved)
        levels["crosstalk"] /= movement_gain(moved)
        levels["h2"] /= movement_gain(2*moved)
        levels["h3"] /= movement_gain(3*moved)

    return {"start": starts, "line": line, "tone": tone, **levels}''')

# average_by_frequency: the band's offset for its window
swap('''        curves[name] = (f, [amp - band["offset"] for amp in a])
    return curves''', '''        curves[name] = (f, [amp - band.get("offset_now", band["offset"]) for amp in a])
    return curves''')
swap('''    return [f for f in range(band["first"], band["last"] + 1, band["step"]) if f//band["step"] < HARMONIC_CLEAR_LINE]''',
     '''    return [f for f in np.arange(band["first"], band["last"] + band["step"]/2, band["step"]).tolist()
            if f*band.get("k", 1)//band["step"] < HARMONIC_CLEAR_LINE]''')
swap('''                levels[name][f] = 20*np.log10(np.mean(rows[name][use])) - band["offset"]''',
     '''                levels[name][f] = 20*np.log10(np.mean(rows[name][use])) - band.get("offset_now", band["offset"])''')

# analyze_sweep: the bands planned from the track
swap('''    for number, band in enumerate(BANDS):
        # This band also reads the harmonics for the first points of the band above, so it
        # is walked far enough to hold them.
        for_above = unclear_frequencies(BANDS[number + 1]) if number + 1 < len(BANDS) else []
        stretch = band_stretch(sweep, {**band, "last": max([band["last"]] + for_above)}, Fs)
        if stretch is None:
            from_below = {"h2": {}, "h3": {}}
            continue
        rows = measure_windows(sweep, Fs, band["step"], *stretch)''', '''    hz_per_s = track_speed(sweep) if (OPTS.get("speed_correct") or OPTS.get("slow_m") or OPTS.get("fast_m")) else None
    bands = plan_bands(sweep, Fs, hz_per_s)
    speed = (sweep["track"][0], hz_per_s) if OPTS.get("speed_correct") else None
    for number, band in enumerate(bands):
        band["offset_now"] = band_offset(band, Fs)
        # This band also reads the harmonics for the first points of the band above, so it
        # is walked far enough to hold them.
        for_above = unclear_frequencies(bands[number + 1]) if number + 1 < len(bands) else []
        stretch = band_stretch(sweep, {**band, "last": max([band["last"]] + for_above)}, Fs)
        if stretch is None:
            from_below = {"h2": {}, "h3": {}}
            continue
        k = band["k"]
        per = (1 if k >= 1 else int(round(1/k)))          # the spectrum's lines per line of the window itself
        first_bin = int(round(band.get("search_first", band["first"])*max(k, 1)/band["step"]))
        low_bin = max(0, first_bin - 4*per) if OPTS.get("search_low") else 0
        rows = measure_windows(sweep, Fs, band["step"], *stretch, k=k, low_bin=low_bin, speed=speed)''')
swap('''                clear = [(x, y) for x, y in zip(f, a) if x//band["step"] >= HARMONIC_CLEAR_LINE]
                lent = [(x, from_below[name][x]) for x in averaged["response"][0]
                        if x//band["step"] < HARMONIC_CLEAR_LINE and x in from_below[name]]''',
     '''                clear = [(x, y) for x, y in zip(f, a) if x*k//band["step"] >= HARMONIC_CLEAR_LINE]
                lent = [(x, from_below[name][x]) for x in averaged["response"][0]
                        if x*k//band["step"] < HARMONIC_CLEAR_LINE and x in from_below[name]]''')
swap('''        rows = drop_outlier_windows(rows, band, sweep)
        averaged = average_by_frequency(rows, band)''', '''        all_rows = rows
        rows = drop_outlier_windows(rows, band, sweep)
        if ROWS_HOOK is not None:
            ROWS_HOOK.append({"band": dict(band), "all": all_rows, "kept": rows})
        averaged = average_by_frequency(rows, band)''')
swap('''MOVE_LINES = np.linspace(0, 12, 49)''', '''ROWS_HOOK = None        # a list, to be handed every band's windows (for study only)
MOVE_LINES = np.linspace(0, 12, 49)''')
swap('''def average_by_frequency(rows, band):''', '''OFF_CENTER = 0.1        # an end point is put right when its windows sit this share of a step, or more, to one side of it,
OFF_MOST = 0.75         # and no more than this share: further, and the track and the windows disagree
SLOPE_MOST = 30.0       # a slope steeper than this, in dB an octave, is not a response's: the point is left as it is
SLOPE_WINDOWS = 6       # and at least this many windows, on the point and the point beside it, give the slope


def at_own_frequency(point, level_db, rows, band):
    \"\"\"
    A point's level is the average of its windows, and those windows are of the tone a little to each side of
    the point's frequency. At a sweep's first and last point they are all to one side: a sweep from 40 Hz
    fills the 40 Hz point with windows of 40 to 42.5 Hz. Where the level slopes, the point then reads the
    level of the wrong frequency. The track says what frequency each window is of, so an end point is moved
    along the slope that its own windows and its neighbor's show, to its own frequency.

    In:  point - the frequency. level_db - its level. rows - the band's windows, outliers gone. band - the band.
    Out: the level, put right if the point's windows sit off its center.
    \"\"\"
    step = band["step"]
    inside = (rows["line"] >= band["first"]/step) & (rows["line"] <= band["last"]/step) & ~np.isnan(rows["response"])
    line, tone, level = rows["line"][inside], rows["tone"][inside], rows["response"][inside]
    p = int(round(point/step))
    own = line == p
    if not own.any():
        return level_db
    octave, db = np.log2(np.maximum(tone, 1e-9)), 20*np.log10(level)
    off = np.log2(point) - octave[own].mean()
    share = abs(off)/(step/point/np.log(2))
    near = (line >= p - 1) & (line <= p + 1)
    if share < OFF_CENTER or share > OFF_MOST or near.sum() < SLOPE_WINDOWS or np.ptp(octave[near]) <= 0:
        return level_db
    slope = np.polyfit(octave[near], db[near], 1)[0]
    if abs(slope) > SLOPE_MOST:
        return level_db
    return level_db + slope*off


def average_by_frequency(rows, band):''')
swap('''        from_below = harmonics_for_band_above(rows, band, for_above)

    record = record_of(file_settings["test_record"])''', '''        from_below = harmonics_for_band_above(rows, band, for_above)
        if len(averaged["response"][0]) > 0:
            ends.append((band, rows))

    if OPTS.get("at_frequency") and len(curves["response"][0]) > 1:
        f, a = curves["response"]
        for i, (band, rows) in ((0, ends[0]), (len(f) - 1, ends[-1])):
            a[i] = at_own_frequency(f[i], a[i] + band["offset_now"], rows, band) - band["offset_now"]

    record = record_of(file_settings["test_record"])''')
swap('''    bands = plan_bands(sweep, Fs, hz_per_s)''', '''    bands = plan_bands(sweep, Fs, hz_per_s)
    ends = []       # the bands that gave the response points, with their windows: for the sweep's first and last point''')
swap('''    at_once = max(1, SAMPLES_AT_ONCE//F)''', '''    tone = tone_at((starts + F/2)/Fs, sweep)      # the tone's frequency at each window's middle, by the track
    at_once = max(1, SAMPLES_AT_ONCE//F)''')
swap('''    if len(starts) == 0:
        return {"start": starts, "line": line, **levels}''', '''    if len(starts) == 0:
        return {"start": starts, "line": line, "tone": np.zeros(0), **levels}''')
os.makedirs(B.WORK, exist_ok=True)
open(os.path.join(B.WORK, "SJPlot_proto.py"), "w").write(src)
print("written")
