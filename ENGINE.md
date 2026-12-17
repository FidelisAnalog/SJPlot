# Calling the SJPlot engine

`SJPlot.py` is one file. Import it and call it; importing runs nothing, and it keeps
nothing between calls. It needs numpy and scipy. Drawing also needs matplotlib, which is
imported only inside the drawing functions.

Settings are dicts, or the same thing as JSON text. Anything left out takes the default
in `FILE_DEFAULTS` (per file) or `SETTINGS_DEFAULTS` (trimming, smoothing, normalizing and
drawing), both near the top of `SJPlot.py`.

## Analyze a recording and draw it

```python
import SJPlot

measurements = SJPlot.analyze_file("recording.wav", {
    "test_record": "STR100",            # the record, as the records table names it
    "recording_type": "without_riaa",   # or "with_riaa": the RIAA settings come from the record's row
})
# -> one measurement for each sweep found in the file. A recording of a record's left and
#    right sweeps gives two, left then right.

out = SJPlot.standard_plot(measurements, {
    "plot_info": "Cart / Load / Record",
    "plot_style": "dual_axis_zoom",   # or "single", or "dual_axis"
    "end_f": "record",                # the record's own end frequency; or a number, or None
    "normalize_mode": "balance",
})
open("plot.png", "wb").write(out["png"])
out["csv"]          # one CSV text per measurement
out["plus_minus"]   # one [plus, minus] dB pair per measurement, both given as positive numbers:
                    # the response's highest and lowest points inside start_f..end_f,
                    # measured from its value at the normalize frequency (default 1000 Hz)
out["svg"]          # the same figure as a vector drawing
```

`source` can be a path, the file's bytes, or an open file.

The standard plot takes one or two measurements. Given more, it draws the first two.

### A file's settings

| Setting | Default | What it is |
|---|---|---|
| `test_record` | `""` | The record, as the records table names it. It gives the record's own correction and its end frequency, and, with a recording type, the RIAA settings. |
| `recording_type` | `None` | `"with_riaa"` or `"without_riaa"`: take the RIAA settings from the record's row. `None`: use `riaa_mode` and `riaa_inverse` as given. |
| `riaa_mode` | `0` | Which RIAA filter to apply: 0 none, 1 bass, 2 treble, 3 both. |
| `riaa_inverse` | `False` | Apply the inverse of that filter. |
| `id` | `None` | The caller's own id for the file. It ties a recording's left and right together. |
| `label` | `""` | Shown in a comparison's legend. |
| `name` | `""` | The file's name. |

### The steps for one file

Every file takes one path, and no setting chooses another:

1. `read_wav(source)` reads the WAV file.
2. `resample_and_equalize(audio, rate, file_settings)` resamples a file below 96 kHz to
   96 kHz, then applies the RIAA filters and the record's own filter, on the whole file.
   A file above 96 kHz keeps its own rate. The filters exist for 96, 176.4 and 192 kHz
   (`FILTER_COEFFICIENTS`), so a file at 176.4 or 192 kHz is filtered at its rate. A file at
   any other rate above 96 kHz can be run only with no RIAA filter and no record filter;
   asking for one stops with an error.
3. `extract_sweeps(audio, rate, sample_rate)` finds the sweeps and cuts them out.
   `sample_rate` is the file's own rate, before any resampling. See "How the sweeps are
   found".
4. `analyze_sweep(sweep, rate, file_settings, sample_rate)` turns each sweep into one
   measurement. See "How a sweep is analyzed".

`analyze_file` runs those straight through. `analysis_steps(source, file_settings)` is the
same sequence as a generator: each value it gives is a step's name, just before the step is
done ("Reading file", "Resampling to 96 kHz", "Finding sweeps", "Analyzing left",
"Analyzing right", or "Analyzing" for a sweep with no left or right), and what it returns at
the end is the list of measurements. A page uses it to show how far the work has gotten.

### Test records

Everything particular to a record is one row of `RECORDS`: its name as shown, its RIAA
settings for a recording made with and without a RIAA stage, its end frequency, and its own
correction if it has one, applied either to the whole file before the sweeps are found
(`signal_filter`) or to each curve after the analysis (`curve_correction`).
`record_names()` gives the list for a page to show.

The records: `STR100`, `TRS1007`, `TRS1005`, `ORTOFON-FLOKASON`, `STR120`, `STR130`,
`STR170`, `CTC-300`, `QR2009`, `QR2010`, `XG7001`, `XG7002`, `XG7005`, `DIN45543`,
`SFC-TR100`, `IZM33S0327`, `GENERIC`.

A record is not needed to find the sweeps, and a file can be analyzed with none: it then
gets no correction, and `end_f` cannot be `"record"`. A record's name is matched whatever
its capitals.

Three records have processing of their own. `STR100`: each curve is corrected by 6.02 dB
per octave from 40 to 500 Hz, for the record's constant velocity characteristic. `XG7001`:
the record's own bass filter, on the whole file; it boosts the bass from 20 Hz up and holds
down the turntable's rumble below that. `ORTOFON-FLOKASON`: below.

`ORTOFON-FLOKASON`, shown as "Ortofon (flokason)", is an Ortofon test record whose sweep runs
from 800 Hz to 20 kHz. It was cut with the compensation running at half speed, so its bass
equalization sits at twice the standard frequencies. The engine puts that right with the
record's own filter, applied to the whole file before the sweeps are found: the bass RIAA
filter with both turnover frequencies doubled (100 Hz and 1 kHz), 0 dB at 1 kHz. A recording
made with RIAA has both RIAA filters undone first; one made without RIAA gets the record's
own filter alone. The table has it for 96, 176.4 and 192 kHz.

## The numbers

A measurement is one sweep's four curves, as analyzed, before smoothing and normalizing:
`response`, `crosstalk`, `h2`, `h3`, each `{"f": [...], "db": [...]}`. With them it carries
what is known about the file and the sweep: `id`, `label`, `file_name`, `channel` (`"L"`,
`"R"`, or `None` when the file holds a single sweep and nothing says which it is),
`sample_rate` (the file's own), `test_record`, `number` (its place among the file's sweeps),
`start_time` and `end_time` (where in the file it was found, in seconds), and
`first_frequency` and `last_frequency` (the tone's frequency at its two ends). It is plain
data and can be written as JSON.

Each curve has its own frequency list. The harmonic lists stop earlier than the response's:
a harmonic has to fit under half the sample rate, so at 96 kHz the 2nd harmonic ends at
23.8 kHz and the 3rd at 15.9 kHz. They also start later, at 35 Hz (see "The harmonics at a
band's first points"). A mono file has an empty `crosstalk`. To read a level at a frequency,
take the nearest point on that curve's own list. The levels in a measurement are raw and
uncalibrated: the samples are used as the file holds them, so the size of the numbers goes
with the file's sample format (around 200 dB for a 24-bit file). Only finished curves are
meaningful as dB against the normalize point.

`SJPlot.trim_smooth_normalize(measurements, settings)` gives the curves as plotted, in this
order: trimmed to `start_f`..`end_f`, then smoothed, then normalized. The trim comes first so
that points outside the range cannot shape the smoothed curve.

If the `normalize` frequency lies outside the range, the level is read from the whole
curve.

`smoothing` is the amount of smoothing as a fraction of an octave, default 1/24; larger is
heavier, and `None` or 0 is none. See "How a curve is smoothed" below.

Normalizing modes (`normalize_mode`):

- `balance`: a recording's left response sets the level for both of its channels, so the
  right keeps its level against the left. A left and a right are one recording when they
  have the same `id`, so give each file its own.
- `same_point`: every response reads 0 dB at the `normalize` frequency.
- `reference`: the measurement at index `reference` sets the level for all.

Each finished measurement carries `level`, the number that was subtracted from its curves,
and `own_level`, the number that would have been subtracted had it set its level by itself.
The page's Explorer uses the two in `balance`: when a recording's left is not shown, it
moves the right by their difference, so the right sits at 0 dB itself, without asking the
engine again.

Each finished curve also carries `gaps`: where it has no measured points. `gaps(frequencies)`
gives the same for any curve's frequency list: one item per gap, `[the last frequency
measured before it, the first one measured after it]`, and an empty list for a curve with
none. See "Where points are missing" below.

`csv_text(finished)` gives one finished measurement as CSV text, with the columns Frequency,
Amplitude, Crosstalk, 2nd Harmonic, 3rd Harmonic. There is a row for every frequency a curve
can have a point at, from the curves' lowest point to their highest. Every value is on the row
of the frequency it was measured at, with a blank where a curve has no point there; where no
curve has one, the row is all blanks. Frequencies are whole numbers and levels have two
decimals; a level that rounds to zero is written 0.00.

The Explorer's CSV is written by the page (`comparisonCsv` in `spa/src/plot/comparison.js`),
which has the finished curves it draws. It follows the same rules, and takes the list of
frequencies from `band_frequencies()`.

### The plot's settings

| Setting | Default | What it is |
|---|---|---|
| `plot_info` | `"Cart / Load / Record"` | The title. |
| `equip_info` | `"Arm -> Phonostage -> ADC"` | The footer, at the left. |
| `author` | `""` | The footer, at the right. |
| `plot_style` | `"dual_axis_zoom"` | The standard plot's style: see "The standard plot's three styles". |
| `round_level` | `1` | Decimals in the +/- dB figures. |
| `normalize` | `1000` | The frequency set to 0 dB. |
| `normalize_mode` | `"balance"` | `"balance"`, `"same_point"` or `"reference"`. |
| `reference` | `0` | For `"reference"`: which measurement sets the level. |
| `start_f`, `end_f` | `None` | The frequency range. `None` is all of the curve. `end_f` may be `"record"`: the end frequency of the first measurement's record. |
| `smoothing` | `1/24` | The smoothing, as a fraction of an octave. `None` or 0 is none. |
| `smoothing_order` | `3` | The smoothing filter's order. |
| `view` | `None` | The comparison image only: the region to draw. |

`end_f` as `"record"` is worked out by `standard_plot` and `trim_smooth_normalize`. The
comparison's functions and `draw_standard` take a number or `None`.

`standard_plot`, `comparison_plot`, `draw_standard` and `draw_comparison` also take `now`,
the date and time for the stamp in the plot's corner (the current time if not given), and
`stamp`, the stamp's whole text in place of the usual one.

## Comparing several

```python
items = SJPlot.trim_smooth_normalize(measurements_a + measurements_b, {"normalize_mode": "same_point"})
for number, item in enumerate(items):
    item["color"] = number                     # the color of that number in COMPARISON_COLORS
    item["show"] = ["response"]                # any of response, crosstalk, h2, h3
png = SJPlot.comparison_plot(items, {"plot_info": "A against B"})["png"]
```

Give each file its own `"id"` and a `"label"` in its file settings; the label is what the
legend shows (without one, the file's name, and without that, "Curve 1" and so on). When
both channels of one recording are in the list, "L" or "R" is added to the label, and in
`reference` mode the reference is marked "(ref)" (`comparison_labels`). The legend has one
entry per curve set, on the first of its curves that is drawn, so a set shown without its
response reads `label xtalk`, `label 2h` or `label 3h`.

`"color"` left out is 0, and the twenty-first color repeats the first. `"show"` left out is the
response alone. A curve with no points is not drawn.

The legend is under the plot, below the axis label, and lists the curve sets in the order
given, reading across each row. It is never wider than the plot: it takes as many columns
as fit, and the image grows downward to hold its rows. The footer line goes under it.

The curves come in finished, so `"smoothing"` in a comparison's settings smooths nothing.
It is only shown: when it is neither the default nor none, its fraction ("1/6") is written
just left of the SJ mark, on the mark's baseline and in its color. The mark does not move.
`smoothing_mark(settings)` gives the fraction, and "" for the default and for none.

Where a curve has no measured points, the image shows it once a gap is large enough on the
image to be seen: see "Where points are missing" below.

To draw only a region, add `"view"` to the comparison's settings:
`{"x": [low Hz, high Hz], "y": [low dB, high dB], "y2": [low dB, high dB]}`. Any of the
three may be left out. `y2` is the distortion axis, which exists only when harmonics are
drawn together with a response. The page always gives `y` (and `y2` when there is one),
so the image has the dB range that is on screen, and gives `x` only when the frequency
range is zoomed. The normalize marker is drawn where it falls and never moves a range.

## Errors

A problem is raised as `ValueError` with a plain sentence:

- "No sweep was found in this file."
- "RIAA and a record's own filter need a file at 192 kHz, 176.4 kHz, or 96 kHz or below.
  This file is 384 kHz."
- "Unknown test record", "Unknown recording type", "Unknown normalizing mode", "Unknown plot
  style", each followed by the value given.
- "The record's end frequency was asked for, and the record is not known."

A file that is not a WAV file fails in `read_wav` with whatever scipy's reader says.

## How the sweeps are found

`find_sweeps(audio, rate, sample_rate)` finds the sweeps; `extract_sweeps` cuts them out and
names them. `sample_rate` is the file's own rate, before any resampling; left out, it is `rate`.
No record is named and nothing is assumed about the layout: not where in the file a sweep
is, what comes before it, where it starts or ends, or how long it is.

A sweep is one tone whose frequency glides steadily one way. It is present for as long as
the strongest thing in the recording is a tone that carries on from one moment to the next
and keeps moving one way. No level is compared with an earlier level, so a dip or a rolloff
in the cartridge's response cannot end a sweep.

The parts, in the order they run:

1. **`_track`: where the strongest tone is.** Once per 50 ms frame, for each channel: the
   strongest tone, and how much stronger that channel is than the other at that tone. Below
   150 Hz a 50 ms frame cannot tell the frequency, so the tone is read again there on a copy
   of the audio at 1/16 of the rate, in 200 ms frames.
2. **`_stretches`: the stretches that are a sweep.** The stretches of a channel's track
   that carry on from frame to frame (moving less than 0.12 octave between frames) and keep
   moving one way (at least 0.03 octave a second). A running median over 5 frames keeps a
   tick from breaking the track. A sweep lasts at least 3 seconds and covers at least an
   octave.
3. **`_scan_outward`: how far each end reaches.** From just inside each end of a stretch,
   step outward in frames sized to the tone (8 cycles long, 10 ms at least), for as long as
   the strongest thing in the frame is where the tone should be. The tone is gone for good
   when it has not been seen for 0.3 seconds or 3 frames, whichever is longer.
4. **`_place_edge`: the start and the end themselves.** Inside the last frame the tone was
   seen in, the edge is put where the level in the tone's own band crosses halfway, in dB,
   between the tone and the noise beside it, so it scales with the recording's own noise
   floor. If the level never changes by 20 dB there (a sweep that fades into noise), the
   edge is where the tone stopped being the strongest thing. A sweep that reaches the
   file's edge takes the file's own first or last sample.

A stretch that is more than 6 dB weaker than the other channel at its tone is that channel's
sweep heard faintly here: it is the other channel's crosstalk and is not a sweep of its own.

**Nothing folded is taken.** A file holds nothing above half its own sample rate. A record
that sweeps to 50 kHz, recorded at 96 kHz, has its tone recorded up to 48 kHz and then
folded: mirrored back down, at frequencies the tone is not at. The scan follows that
mirrored tone, because it is still a tone that carries on. So `_scan_outward` also notes the
first frame in which the tone is seen within 3.5 of its spectrum lines (350 Hz) of half the
file's own sample rate, and `find_sweeps` puts the sweep's end no later than the middle of
that frame, and the start of a downward sweep no earlier. The edge is otherwise found as for
any sweep, and this never moves it outward. The rate is the file's own, before resampling:
a 48 kHz file is cut just under 24 kHz though it is analyzed at 96 kHz, and a 192 kHz file
holds a 50 kHz sweep whole. A sweep that stops exactly at half the rate loses its top 350 Hz
the same way.

The 350 Hz is there because the top points read wrong right at the limit. On made-up sweeps
of known level, sampled with no filter so that the folded part is at full strength: with
150 Hz the top two points were off by up to 0.45 dB on a 44.1 kHz file, 0.19 dB on a 48 kHz
file and 0.05 dB on a 96 kHz file; with 350 Hz every point was within 0.01 dB of the rest of
the curve.

Before this, the sweep's end frequency was read off the folded tone, and the analysis
dropped every window above it, real or folded. On the two full recordings in which the tone
passes 48 kHz (the XG-7002 and the STR 120, at 96 kHz): the XG-7002's response stopped at
46,600 Hz, its real readings from 46,700 Hz up thrown out; and on the STR 120 folded windows
were averaged into points from 47,000 to 47,700 Hz, where one point read 6.9 dB low and the
same sweep, cut out of the recording a few milliseconds differently, read 6.9 dB
differently. Now all four sweeps end at 47,600 Hz. No point below 46,700 Hz changed as
analyzed, and the other 104 files of the check set came out identical. On these recordings
the TRS-1005's sweep stops near 46.8 kHz and the QR 2010's near 45 kHz, so neither reaches
48 kHz.

`extract_sweeps` then gives each sweep its audio: the channel that carries it as its signal
and, in a stereo file, the other channel over the same stretch as its crosstalk. Left and
right are named, by which channel carries the sweep, only when the file holds more than one
sweep; nothing in a file with a single sweep says which it is. Sweeps are numbered in time
order, and a file's one left is put before its one right. A file with no sweep stops with
"No sweep was found in this file."

Each sweep also carries `track`, where the tone is along the sweep as the finder read it,
which the analysis uses to walk each band only where the tone is in it.

The numbers above are the constants at the top of the engine's section "Finding the sweeps"
(`TRACK_FRAME_S`, `TRACK_LINK_OCTAVES`, `SWEEP_MIN_S`, `SCAN_CYCLES`, `SCAN_TOP_LINES`,
`EDGE_STEP_DB`, `CROSSTALK_MARGIN_DB` and the rest), each with a line saying what it is.

## How a sweep is analyzed

### What a point on a curve is

The analysis goes over a sweep once per band. In each band it cuts the audio into windows,
finds each window's strongest frequency, and files the window's level at that frequency.
A point on a curve is the average of the windows filed at its frequency.

| Band | Points every | Window length |
|---|---|---|
| 20 to 45 Hz | 5 Hz | 200 ms |
| 50 to 90 Hz | 10 Hz | 100 ms |
| 100 to 980 Hz | 20 Hz | 50 ms |
| 1 kHz and up | 100 Hz | 10 ms |

For each window the engine keeps four levels: the strongest line (the response), the other
channel at that line (crosstalk), and the strongest line near twice and near three times
that frequency (the 2nd and 3rd harmonic).

### The steps for one band

1. **`band_stretch`: find the band's part of the sweep.** The sweep finder works out where
   the tone is, once per 50 ms, in order to find the sweep. It hands that on with each
   sweep (`track`). A band is walked only where the tone is in it: from where the tone is
   1.25 times below the band's first frequency to where it is 1.25 times above its last,
   plus half a second at each end (`STRETCH_WIDER`, `STRETCH_MARGIN_S`). Before this, every
   band walked the whole sweep, so the 10 ms windows also covered the stretch where the
   sweep was in the bass, and anything loud there was filed as a treble point.

2. **`measure_windows`: measure every window, overlapped 4 to 1.** A new window starts
   every quarter of a window length (`WINDOWS_PER_LENGTH`). The window is tapered so that
   its middle quarter carries 79% of its weight, counting each weight by its size (the
   window has small negative weights toward its ends). Placed back-to-back, windows look
   hard at about a quarter of the audio and barely at the rest; a point is then the average
   of a few spot checks, and its value depends on where the cut of the sweep happens to
   start. At 4 to 1 the windows' weights add up alike at every part of the audio, to within
   6.5%. The windows are
   transformed many at a time (`SAMPLES_AT_ONCE`), as a view of the audio taken block by
   block; each window's numbers are the same as when it is transformed alone.

3. **`drop_outlier_windows`: take out the windows that are not the sweep.** A window is
   dropped, from all four curves, when any of these holds:
   - *It is outside the sweep's range.* It is filed more than one frequency step outside
     the sweep's first to last frequency, as the finder gives them.
   - *It is not where the sweep is* (`on_the_sweep`). Its strongest frequency lies more
     than 2 steps outside what the windows around it read: the median of the 10 window
     lengths before it and the median of the 10 after it (`ORDER_STEPS`, `ORDER_LENGTHS`).
     Nothing is assumed about how fast the sweep moves or which way. A tick while the
     sweep is elsewhere fails this.
   - *Its level is off* (`level_against_neighbors`). It is more than 0.5 dB from the
     median of the windows within 5 window lengths either side, and more than 4 times
     those neighbors' own scatter (`LEVEL_FLOOR_DB`, `LEVEL_TIMES`, `LEVEL_LENGTHS`). A
     dropout or a tick while the sweep is at that frequency fails this; a cartridge's
     response does not change like that from one window to the next. The second test
     keeps the rule quiet where a sweep sinks into noise and every window scatters.

4. **`average_by_frequency`: average what is left**, frequency by frequency. This step is
   unchanged.

A window in which something else is louder than the sweep is filed at that other thing's
frequency and is lost to the curve. Nothing tries to recover it. A frequency left with no
window has no point; the plots show where (see "Where points are missing").

### The harmonics at a band's first points

The analysis window smears a tone over four lines to each side of it (measured: 4 dB down
at two lines, 14 dB at three, 36 dB at four, nothing at five). A harmonic is looked for on
four lines starting two below its place. When the tone sits on line 4, 5 or 6 of a band,
the search for the 2nd harmonic reaches into the tone's own smear, and the search for the
3rd into the 2nd harmonic's. Those are each low band's first points: 20, 25 and 30 Hz; 50
and 60 Hz; 100 and 120 Hz. A sweep with no distortion at all used to read a 2nd harmonic
14 dB below the tone at 25, 50 and 100 Hz.

So a window's harmonic readings are used only when its tone is on line 7 or higher
(`HARMONIC_CLEAR_LINE`). The points this leaves empty are read from the band below
(`harmonics_for_band_above`), whose windows are longer, so the same tone sits on line 10
or 12 there: 50 and 60 Hz from the 200 ms windows, 100 and 120 Hz from the 100 ms windows.
That band is walked a little further up the sweep to reach them. 20, 25 and 30 Hz have no
longer window, so the harmonic curves have no point there and start at 35 Hz. Made-up
sweeps with a 2nd harmonic 30 dB down and a 3rd 45 dB down read 30 and 45 dB down at
every frequency. The response and the crosstalk are not touched by any of this.

### How it was judged

The test: take one sweep, cut it out of the recording two ways that start about 50 ms
apart, analyze both the same way, and compare the curves as the Standard plot draws them.
The cartridge is the same, so any difference comes from the analysis. On 13 full
recordings (26 sweeps), up to 20 kHz:

| Curve | Back-to-back windows, no rules | Overlapped 4 to 1, the three rules |
|---|---|---|
| Response, points more than 0.05 dB apart | 204 of 6,077 | 8 |
| Crosstalk, points more than 1 dB apart | 24 | 1 |
| 2nd harmonic, points more than 1 dB apart | 178 | 5 |
| 3rd harmonic, points more than 1 dB apart | 231 of 5,024 | 8 |

Seven of the 8 response points are a sweep's first point or two, where the two cuts hold
different audio; the largest is 0.21 dB. The overlap and the rules need each other: with
the rules alone 184 response points still differ, and with the overlap alone more points
differ than before, because every tick and dropout is then seen.

Other overlaps were measured. At 5 to 1 the windows' weights add up exactly evenly; it did
no better than 4 to 1. At 8 to 1 the ordinary difference between the two cuts halves again
on the harmonics, the points that are far apart hardly change, and the analysis takes
about twice as long.

On cut files (one sweep per file) the largest changes against the old analysis came from
the first 50 ms of the file: windows 35 to 50 dB below the tone were filed at 1 kHz or at
single frequencies from 11 to 17 kHz and averaged in. At 1 kHz, the point that sets 0 dB,
that put a whole curve 0.07 to 0.15 dB too high; at a single frequency it pulled a point
down by as much as 1.7 dB.

### Speed

Measured in Pyodide, one 65 s sweep: 0.70 s before this work, 0.58 s after. Overlapping
alone, with every band still walking the whole sweep, took 2.9 s. Walking only each band's
part brought that to about 1.05 s, and transforming the windows many at a time to under
what it was before. A view of the whole sweep at once is refused in the browser, where
sizes are 32-bit; the view is taken block by block.

### Checking a change

`tests/check_curves.py compare RECORDINGS` runs a set of recordings through the engine and
lists every point that differs from a saved set of curves (`--over 0.05` to judge by a
line on the plotted response). When this work was done, the engine with
`WINDOWS_PER_LENGTH` set to 1, `band_stretch` made to return the whole sweep and
`drop_outlier_windows` made to return its rows untouched gave the curves of the analysis
before it, to the last digit. That no longer holds for the harmonic curves: the rule for a
band's first points came later and those three switches do not undo it.

## How a curve is smoothed

`smooth(frequencies, levels, settings)` is the one place the filter is run.

**What it does.** A curve's points are not evenly spaced: 5 Hz apart at the bottom, 100 Hz
apart from 1 kHz up. The curve is put on an evenly spaced log-frequency grid (400 points
per octave, straight lines between the curve's points), filtered there, and read back at
its own frequencies. The filter is a third-order low-pass run forward and back.

**The setting.** `smoothing` is the amount of smoothing as a fraction of an octave: 1/24
is 1/24 octave smoothing. The usual meaning of that is that each point becomes the average
over a band 1/24 octave wide. Such an average lets half of a ripple through when the
ripple is 1.6574 times as wide as the band, crest to crest (`RIPPLE_HALVED_PER_BAND`), and
the filter here is set to let half through at that same ripple. Narrower ripples are cut
more and wider ones less, alike everywhere on a plot's frequency axis. The two agree
exactly only at that ripple: the filter keeps wide ripples a little better and cuts narrow
ones harder than a plain average does. `None` or 0 is no smoothing.

The standard plot uses 1/24 octave. The page's Explorer offers None, 1/24, 1/12, 1/6, 1/3
and 1/2. How much a setting does at a given frequency depends on how close together the
curve's points are there, since a curve cannot hold a ripple narrower than two of its
points. Measured at 1/24 octave on the narrowest ripple the points can hold (up, down, up,
down from point to point): it keeps 78% of its size at 500 Hz, under half from 780 Hz to
1 kHz, where the points are 20 Hz apart, 85% at 1.5 kHz, where they are 100 Hz apart, 72%
at 3 kHz, 20% at 5 kHz and 1% at 10 kHz.

**The ends.** Past each end the curve is continued as its own mirror image through its
end point, over two of those ripples. A curve's first and last points therefore come out
unchanged.

**Why.** The filter used to run along the list of points, with a cutoff of 0.5: ripples
narrower than 4 points went. Four points are 20 Hz wide at the bottom, 80 Hz wide below
1 kHz and 400 Hz wide above, so the same setting smoothed each stretch differently. A
ripple 1/12 octave wide put all along a flat curve came out of the standard setting at 34
to 44% of its size from 20 Hz to 5 kHz and untouched above 10 kHz. At the heavier
settings a smooth bass rise was bent by more than 1 dB, which is why everything below
1 kHz used to be hidden there. Run along log frequency, with the setting as it first was
(next paragraph), the same ripple kept 82 to 97% of its size everywhere, a smooth curve of
known shape was changed by 0.08 dB at most at any setting, and nothing was hidden. At
today's 1/24 that ripple keeps about 62 to 96% of its size, least from 5 to 10 kHz.

When the filter was first moved to log frequency its setting was the ripple it cut to
half, and 1/24 was chosen as the old width (400 Hz) at 14 kHz. That acted like an average
over about 1/40 octave, not 1/24. The setting was then given its usual meaning, which made
the standard plot's smoothing 1.66 times as wide. On the 13 full recordings, as the
standard plot draws them, that moved no point of the response by more than 0.05 dB below
5 kHz; 9 of 1,300 points from 5 to 10 kHz (0.11 dB at most); 166 of 2,615 from 10 to
20 kHz (0.37 dB at most, at a narrow dip); and about half the points above 20 kHz on the
50 kHz records (0.90 dB at most).

The old filter's job at the standard setting was to take noise out of the data; overlapped
windows and dropped outlier windows now do that in the analysis.

**What went with the old filter.** Hiding everything below 1 kHz at the heavier settings;
the rule that a curve needs 13 points to be smoothed, and its two error messages.

## How the plots are drawn

This section describes the drawing as it is in the engine now (`SJPlot.py`, the section
"Drawing").

### The standard plot's three styles

`plot_style` names the style. The page shows them under the names in the middle column.

| `plot_style` | On the page | What it is |
|---|---|---|
| `"dual_axis_zoom"` (the default) | Dual Y-Axis + Zoom | The response alone in an upper plot, above a dual-axis plot |
| `"single"` | Single Y-Axis | One plot: response, crosstalk and harmonics on one dB axis |
| `"dual_axis"` | Dual Y-Axis | One plot: response and crosstalk on the left dB axis, harmonics on a second dB axis at the right |

Any other value stops with "Unknown plot style". The first measurement is drawn in blues,
the second in reds.

### How the code is put together

Top to bottom in the section:

- **Figures.** `new_figure` makes a figure and its axes; `right_axis` adds a second dB axis.
  A figure is made directly, not through matplotlib's pyplot. Nothing keeps a list of open
  figures, so there is nothing to close and nothing left behind when a draw fails, and
  every call is on a named figure or a named axes.
- **What every plot has**, each written once: `draw_normalize_marker` (the magenta line, or
  an x at 0 dB in `same_point`), `draw_sj_mark`, `draw_grid`, `set_frequency_axis` and
  `label_frequency_axis`, `draw_title`, `draw_footer`, `draw_stamp`.
- **Curves.** `draw_curve_set` draws the curves of one curve set onto the axes it is given,
  with the colors and line styles it is given. The standard plot and the comparison both
  draw with it.
- **Where points are missing.** `draw_gaps` marks the stretches where a curve has no
  measured points (below). The standard plot and the comparison both call it, last, when
  their ranges are final.
- **The standard plot.** `draw_standard_curves` and `draw_standard_legend`; its dB ranges
  (below: `single_plot_range`, `response_range`, `dual_axis_range`); the three kinds of
  plot, `single_plot`, `dual_axis_plot` and `response_plot`; `draw_plus_minus_boxes`;
  `draw_standard`, which picks the plots by style and adds the +/- dB boxes and what every
  plot has.
- **The comparison.** `draw_comparison` keeps what is its own: any number of curve sets,
  each in one color (`comparison_labels`, `shown_curves`); the second dB axis only when
  harmonics are drawn with a response; the region the page sends (`view`); the legend under
  the plot (`draw_comparison_legend`); the smoothing fraction beside the SJ mark
  (`draw_smoothing_fraction`).
- **Saving.** `figure_png`, `figure_svg`; `standard_plot` and `comparison_plot` draw and save.

### Where points are missing

A curve can have a point at every frequency of the analysis's bands: every 5 Hz from 20 Hz,
every 10 Hz from 50 Hz, every 20 Hz from 100 Hz, every 100 Hz from 1 kHz. Between a curve's
first point and its last, a frequency that no window landed on has no point. A gap is one
such frequency, or several in a row. A plot's line runs straight from the point before a gap
to the point after it, and smoothing treats that straight line as part of the curve, so
without a mark a reader cannot tell it from measured points.

`gaps(frequencies)` lists a curve's gaps. The usual curve has none, and that is told from
its two ends alone: it has as many points as there are band frequencies from its first to
its last.

On the 13 full recordings, two have gaps, both where the sweep is sinking into noise at the
top of a 50 kHz record: QR 2010 (12 missing points on each channel's response and crosstalk,
between 35 and 44 kHz) and STR 120's left channel (one, at 47.3 kHz). No harmonic curve has
any, and no curve has one below 20 kHz.

**How a gap is shown** (`draw_gaps`):

- A band behind the plot, under the grid, from the point before the gap to the point after
  it (`GAP_BAND_COLOR`), and never narrower than 6 pixels of the saved image
  (`GAP_BAND_MIN_POINTS`).
- The line is still drawn across the gap, but lighter: half its own color and half white
  (`GAP_LINE_STRENGTH`, `gap_line_color`). It keeps its line style, so crosstalk stays
  dash-dot. A line at full strength through a band has its points there; the lighter one is
  the curve they are missing from.
- A measured point with a gap on each side, which no full-strength line reaches, is drawn
  as a point as thick as the line.

**When.** Only when a gap can be seen at the size it is drawn. The stretch of line across
each gap is measured on the image, along the line, so a gap where the curve is falling
steeply counts for its whole length and not only for its width. When the longest such
stretch in view is at least 2 times as long as the thickest line is thick
(`GAPS_SHOWN_FROM`), every gap in view is shown; otherwise none is, and the image is as it
was before gaps were shown at all. A gap whose stretch lies outside the frequency range or
the dB range is not in view: it is not counted and gets no band. A figure is judged once,
so the two plots of the Dual Y-Axis + Zoom style agree.

In practice: QR 2010's standard plot shows its gaps, and so does STR 120's. In the
Explorer's image QR 2010 shows them at the full view; a single missing point on a flat
stretch of curve shows only when the frequency range is narrowed enough.

**On the page.** The Explorer's plot is drawn by the page and can be zoomed, so there the
band is always shown, at least 3 pixels wide, and the line across the gap is at half its
brightness (`spa/src/components/ComparisonPlot.jsx`). A band is hidden while the dB range
is zoomed away from the line across its gap. The gaps themselves are the engine's, from each
finished curve's `gaps`. The Standard and Advanced tabs show the engine's own drawing,
recolored for the dark page: the band and the six lighter line colors have entries in the
page's color table (`spa/src/plot/themeSvg.js`) and dark values beside the others
(`spa/src/components/PlotView.jsx`).

In a CSV a curve with no point at a frequency has a blank there.

**Run time**, measured in Pyodide against the engine as it was before gaps were shown, on
QR 2010 (gaps) and TRS-1007 (none):

| Step | Before | After |
|---|---|---|
| Analyzing QR 2010, two sweeps | 966 ms | 963 ms |
| Finishing one file's curves, no gaps | 5.6 ms | 5.5 ms |
| Finishing one file's curves, four with gaps | 5.9 ms | 6.0 ms |
| The standard plot, TRS-1007 | 854 ms | 866 ms |
| The standard plot, QR 2010, gaps drawn | 905 ms | 901 ms |
| The comparison image, TRS-1007 | 277 ms | 283 ms |
| The comparison image, QR 2010, gaps drawn | 293 ms | 307 ms |

Only the last is more than the scatter from one run to the next: an image that draws gaps
has more to draw.

### The standard plot's dB ranges

What they are for: everything drawn is on the plot, and the range is as tight as it can be,
so that a difference between two curves is as large on the image as it can be, and about as
large from one plot to the next. Every range is set by the code from the curves. None is
left to matplotlib's own choice of range: its steps are coarse, and a range it widens by one
step makes every difference on the plot look smaller. A recording with deep crosstalk needs
a taller range, so its plot is more compressed; that cannot be avoided.

- **A dual-axis plot, left axis** (`dual_axis_range`). Top: 2 dB over the highest response
  point (`DB_ROOM`). Bottom: 2 dB under the lowest crosstalk point, and never above -30 dB
  (`LEFT_AXIS_FLOOR`): the left scale always shows at least 30 dB. When no sweep has
  crosstalk (mono files) the bottom is -30 dB and the top goes by how high the response
  peaks above 0 dB, the level normalizing set: under 0.5 dB, +2 dB; under 2 dB, +3;
  under 4 dB, +5; under 7 dB, +7 (`TOPS_WITHOUT_CROSSTALK`); from 7 dB up, the first whole
  dB that leaves at least 1 dB over the peak.
- **A dual-axis plot, right axis.** The left axis times one factor. 0 dB is then at the same
  height on both axes, which is what keeps the two sets of curves readable against each
  other, and the left axis is not moved to bring it about. The factor is the one that puts
  the lowest harmonic point 2 dB clear of the bottom, unless the highest harmonic point
  would then come within 2 dB of the top; then it is the one that puts that point 2 dB
  under the top. With no harmonic points the factor is 1.
- **A plot of the response alone** (`response_range`). -5 to +5 dB. When a response passes
  one end, only that end moves: to the curve and half a dB more, or a whole dB more once
  the plot is over 20 dB tall.
- **A single plot** (`single_plot_range`). 2 dB under the lowest point drawn to 2 dB over
  the highest.
- Every sweep drawn is counted in each of these, and the frequency axis covers every
  response drawn.

Before this, the left axis was also stretched when 0 dB was lined up (by 3 to 6 dB on
typical recordings), a response past +/-5 dB or a mono file peaking 7 dB or more handed the
range to matplotlib, and only the first of two sweeps was looked at when a file was mono, so
a second curve could run off the plot.

The comparison's ranges are the page's: it sends the dB range that is on screen (`view`).
Given none, the main axis is +/-5 dB, or left to matplotlib's own fit when a response goes
outside that, when crosstalk is drawn, or when harmonics are drawn with no response; and
`align_yaxis` brings 0 dB to the same height on both axes. Given a `view` with `y` and no
`y2`, the right axis is matplotlib's own fit and 0 dB is not lined up.

### Checking a change

`python3 tests/check_images.py compare` draws a fixed list of cases (the standard plot in its
three styles with one and two sweeps, and the comparison image, on real recordings and on
made-up curves that reach each branch of the drawing code; the QR 2010 and STR 120 cases
are the ones with gaps drawn) and compares each with a saved
copy: the PNG by the pixel, the SVG as text. `list` names the cases. The saved copies are not
in the repository; `save` makes a set from a folder of recordings. An image depends on the
matplotlib that draws it, so a set saved on one computer says nothing about another.

`python3 tests/check_records.py` checks the records table: each record's place in the list,
its name as shown, its RIAA settings and its end frequency.
