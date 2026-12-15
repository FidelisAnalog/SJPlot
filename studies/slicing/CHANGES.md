# The slicing study: the code that was shelved

Every change the study built, as a patch against commit `a7bd1b0` (engine 19.1.0), in `patches/`.
None is in the engine. `FINDINGS.md` has what each was measured to do.

## The patches

| Patch | Changes | What it is |
|---|---|---|
| `1-rumble-search.patch` | `SJPlot.py` | The strongest line is looked for above the rumble. |
| `2-speed-correction.patch` | `SJPlot.py` | Each point put right for the tone's speed. |
| `3a-first-point-level-moved-along-the-slope.patch` | `SJPlot.py` | A sweep's first and last point: the level moved along the slope. |
| `3b-first-point-plotted-where-measured.patch` | `SJPlot.py` | A sweep's first and last point: plotted at the frequency they were measured at. |
| `3c-first-point-left-out.patch` | `SJPlot.py` | A sweep's first and last point: not given. |
| `4-explorer-csv-two-decimals.patch` | `spa/src/plot/comparison.js` | The page's Explorer CSV writes a frequency that is not whole with two decimals. Goes with 3b. |
| `alone/2-speed-correction_alone.patch` | `SJPlot.py` | Patch 2 for an engine without patch 1. |
| `alone/3b-first-point-plotted-where-measured_alone.patch` | `SJPlot.py` | Patch 3b for an engine without patches 1 and 2. |
| `alone/3c-first-point-left-out_alone.patch` | `SJPlot.py` | Patch 3c for an engine without patches 1 and 2. |

## Which ones stack

    a7bd1b0  →  1  →  2  →  one of 3a, 3b, 3c        (3b: and 4, for the page)

- 1, 2 and one of the three 3s apply in that order. That is how the study's two branches were
  built: `1 + 2 + 3a` is the first branch's engine file to the byte, and `1 + 2 + 3b` the second's.
- 3a, 3b and 3c are three answers to one question. Take one, or none.
- No change needs another's code to work. They sit close together in `analyze_sweep`, though, so
  a patch made on top of others does not always apply without them. The `alone/` patches are for
  that: each applies to `a7bd1b0` by itself. There is none for 3a; it was not made (it is the
  version the study moved away from). To have 3a without 1 and 2, apply it by hand: its code is
  the three functions `_line_through`, `tone_at` and `at_own_frequency`, their constants, and
  about a dozen lines in `analyze_sweep`.
- 4 touches only the page and applies to `a7bd1b0` by itself. Without 3b it changes nothing that
  can be seen: every frequency is a whole number.

## How to apply

In a working copy at `a7bd1b0`:

    git apply studies/slicing/patches/1-rumble-search.patch
    git apply studies/slicing/patches/2-speed-correction.patch
    git apply studies/slicing/patches/3b-first-point-plotted-where-measured.patch
    git apply studies/slicing/patches/4-explorer-csv-two-decimals.patch

`git apply --check` says whether a patch applies without changing anything.
`python3 build_engines.py` in `harness/` applies every stack to a copy of the engine taken from
the repository's history and stops if one fails; it changes nothing in the working copy.

On an engine later than `a7bd1b0` a patch may not apply. Then it is a description of the change:
each section below names the functions and constants it adds or touches.

After applying, what a change would still need before it could be published:

- `ENGINE.md` (the section on the analysis; for 3b also the sections on a measurement's curves,
  `gaps` and the CSV), `README.md` and `ClaudeAnalysis.md` were never updated for any of these.
- `tests/check_curves.py` needs a new saved set: every change moves curves.
- A Pyodide timing of the engine as it then stands (`HARNESS.md`).

---

## 1. The strongest line is looked for above the rumble

**The fault.** In a 10 ms slice rumble sits on lines 0 to 2 and smears up to line 5 or 6. Where
the tone is weak (the top of a sweep to 45 or 50 kHz) the rumble is the louder of the two. The
slice is then filed at the rumble, the outlier rules drop it, and the curve has a gap.

**The change.** `measure_windows` takes one more argument, `lowest`. A slice's strongest line is
found as before; only in slices where that line is below `lowest` is it looked for again, from
`lowest` up. `analyze_sweep` passes `lowest` as `SEARCH_BELOW_LINES = 4` lines below the band's
first line: for the top band, line 6 (600 Hz); for the three bands below, line 0 to 1, where
nothing changes. Four lines below a band's first line the tone on its way into the band is still
found on its own line, so nothing else is filed in the band for it.

**Touches.** The constant `SEARCH_BELOW_LINES`; `measure_windows` (signature, docstring, four
lines); two lines in `analyze_sweep`.

**What it moves.** QR 2010's gaps 4 to 1 (left) and 5 to 0 (right), and its left curve runs to
44.3 kHz, not 39.9; STR 120's one gap goes. No other point of the 13 recordings moves. On the
made-up QR 2010-like sweep with that record's noise, gaps 13 to 0.

**Against.** The curve reaches further into the part where the tone is weak, and those points
are ragged: two cuts of a sweep differ there by 0.5 to 1.4 dB, with or without it.

---

## 2. Each point put right for the tone's speed

**The fault.** A tone that moves while a slice lasts reads high (section 1 of `FINDINGS.md`):
+0.13 dB at the top of QR 2010, +0.25 dB at 2 octaves a second, and two or three times the
crossing for the harmonics.

**The change.** How high a slice reads depends only on how many of its own lines the tone
crosses while it lasts. `READS_HIGH_DB` is that, in dB, for 0, 0.5, 1 ... 12 lines crossed: the
reading on the strongest line, averaged over where the tone sits between two lines, worked out
from `ft_window` itself and the same for every slice length. `track_speed` reads the tone's speed
in Hz a second from the finder's track (across 0.25 s each side of a reading).
`reads_high_db(frequencies, band, speed, times)` looks the correction up for a band's points;
`times` is 1 for the response and crosstalk, 2 and 3 for the harmonics (`MOVES_TIMES`).
`average_by_frequency` and `harmonics_for_band_above` take it off each point.

**Touches.** `LINES_CROSSED_STEP`, `READS_HIGH_DB`, `MOVES_TIMES`; new `track_speed` and
`reads_high_db`; `average_by_frequency` and `harmonics_for_band_above` (one more argument each);
three lines in `analyze_sweep`.

**What it moves.** On the 0.14 to 0.2 octave-a-second records nothing by more than 0.02 dB.
QR 2010 above 30 kHz comes down by up to 0.1 dB. On made-up sweeps: the top of a 45 kHz sweep at
0.7 octave a second from +0.132 to +0.025 dB; at 1 to 2 octaves a second see section 5 of
`FINDINGS.md`.

**Against.** It leans on the finder's track for the speed. The track's speed was right wherever
it was checked, but it is one more thing the analysis takes from the finder. At 1.5 octaves a
second and faster it takes slightly too much off the harmonics (0.14 to 0.24 dB). The table ends
at 12 lines crossed; beyond that the last value is used.

**How `READS_HIGH_DB` was worked out.** For each number of lines crossed, a tone gliding at that
rate through a slice was made for many places between two lines, weighted by `ft_window`,
transformed, and the strongest line's level averaged, against a steady tone's. The prototype
(`harness/make_proto.py`, `movement_gain`) holds the code that does it.

---

## 3a. The first and last point: the level moved along the slope

**The fault.** The slices of a sweep's first point are all of the tone above the point, so where
the level slopes the point shows the level of another frequency (0.3 to 0.6 dB on the two
most-used records).

**The change.** `tone_at` gives the tone's frequency at a time from the finder's track (ignoring
the track's first and last readings, which are of the sweep's edges, and carrying the readings
beside them on over `EDGE_FIT_S = 1.0` s). `at_own_frequency` fits a straight line, dB against
octaves, through the slices filed at the point and at the point beside it, and returns how far to
move the point's level to bring it to the point's own frequency. `analyze_sweep` moves the
response's first and last point, and any other curve's point at that frequency by the same amount.

The point is left alone when its slices sit less than `OFF_CENTER = 0.1` of a step to one side,
or more than `OFF_MOST = 0.75` (then the track and the slices do not agree); when there are fewer
than `SLOPE_WINDOWS = 6` slices; when the slope is steeper than `SLOPE_MOST_DB = 30` dB an octave;
or when the move would be more than `MOVE_MOST_DB = 1.0` dB. Those limits were added after a
first build went wrong on real recordings.

**What it moves.** One point per sweep: STR 100's 40 Hz point −0.27 to −0.35 dB in all 16 sweeps
of the other files; TRS-1007's 20 Hz point +0.53 dB at the median (−0.01 to +0.80) over 47.

**Against.** It is an estimate: a level is changed by a slope read from a handful of slices, and
five limits decide when. If the sweep starts well above the point (42 Hz for 40) the point still
reads up to 0.17 dB high. It is no steadier between two cuts than today. It takes the tone's
frequency from the track, which is wrong at the end of real sweeps (the limits catch that).

---

## 3b. The first and last point: plotted where they were measured

**The change.** The level is left as read. The point is put at the frequency its slices were of.

- `measure_windows` gives each slice one more column, `"tone"`: the spectrum's own value on the
  slice's strongest line, a complex number whose angle is the tone's phase there.
- `measured_frequency(point, rows, band, Fs)` reads the tone's frequency from the slices
  themselves. Two slices a quarter of a length apart hear nearly the same stretch of the tone,
  and from one to the next the tone's phase turns by its frequency times the time between them.
  Where the two slices filed the tone says its frequency to within two steps; the phase says the
  rest. Each of the point's slices is read with the slice before it and the slice after it, where
  the outlier rules kept that slice, and the plain average over the point's slices is returned.
- `analyze_sweep` puts the response's first and last point at that frequency, to
  `END_FREQUENCY_DECIMALS = 2` decimals, and any other curve's point there too. A point stays
  where it is when the frequency is a step or more from it, or would not lie between its
  neighbors: then the slices did not give a frequency to go by.
- `gaps` allows for an end point off the usual frequencies: two points are a gap apart when they
  are more than one and a half steps apart (the step below the second point for the first two,
  the step above the first point for every other two). Its quick path is taken only when the
  first point is one of the usual frequencies.
- `csv_text` writes a frequency that is not a whole number with two decimals.
- Patch 4 does the same in the page's Explorer CSV.

**What it moves.** No level, except where a record's own correction depends on the frequency:
STR 100's first point comes 0.33 to 0.41 dB down because the correction is applied at 41.6 to
41.9 Hz. The first point is plotted at 41.3 to 41.9 Hz on STR 100 and 21.6 to 22.7 Hz on
TRS-1007. No other point to 20 kHz moves by more than 0.05 dB (the point beside each end by up to
0.016 dB, through smoothing).

**Against.** A curve's first row is at an odd frequency, and it differs from recording to
recording and between left and right, so two curves no longer share a first row. STR 100's "+"
figure changes. Explorer's normalize mark on the two records that start at 1 kHz would not be
drawn by the page's plot (section 4.6 of `FINDINGS.md`). On a TRS-1007-like sweep the point is
still 0.06 to 0.21 dB off, from rumble. It is no steadier between two cuts than today.

---

## 3c. The first and last point: left out

**The change.** At the end of `analyze_sweep` the response's first and last point are deleted,
and any other curve's point at those frequencies, when the response has more than two points.

The study scored a rule that dropped a point only when its slices sat a tenth of a step or more
to one side (read from the track). That rule dropped the point in every sweep it met, made-up and
real, so the patch has no rule. The patch was written for this write-up from that scored version;
it was run on three made-up sweeps and gives the same four curves as the scored version did, point
for point. It was not run on the recordings.

**What it moves.** The curve starts one point later and ends one point earlier: at 45 Hz on
STR 100 and 25 Hz on TRS-1007. Where the Standard plot stops at 20 kHz and the sweep runs past
it, the end is unchanged. The point that is then first is within 0.09 dB of the truth on made-up
sweeps and is the steadiest of all the ways between two cuts.

**Against.** The plot loses its 40 Hz or 20 Hz point. Those points were really read at about
41.6 and 22 Hz, so what is lost is less than it looks; but the curve visibly starts later.

---

## The prototype

Round one's other candidates were never made into patches. They live in the adjustable prototype
that `harness/make_proto.py` builds from the engine at `a7bd1b0`, switched by the environment
variable `SJ_OPTS` (JSON):

| Switch | What it does |
|---|---|
| `"search_low": true` | The rumble search (became patch 1). |
| `"speed_correct": true` | The speed correction, worked out per slice (became patch 2, per point). |
| `"at_frequency": true` | The level moved along the slope (became patch 3a). |
| `"slow_m": 1.5` | A band of 5 or 10 Hz steps gets a slice twice as long when the tone then crosses at most that many lines anywhere in the band. |
| `"fast_m": M` | The top band gets a slice half as long from where the tone crosses more than M lines in a 10 ms slice. |
| `"file_by_track": true`, `"track_reach": N` | A slice is filed by the finder's track, not by its own strongest line. |
| `"bands": [...]` | Another table of bands in place of `BANDS`. |

With nothing switched on it gives today's curves to the last digit. `harness/make_ends.py`
builds a second adjustable engine, for round two: the slope version with the handling of the two
end points selectable and every way of reading the frequency computed (`HARNESS.md`).
