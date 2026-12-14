# Calling the SJPlot engine

`SJPlot.py` is one file. Import it and call it; importing runs nothing, and it keeps
nothing between calls. It needs numpy and scipy. Drawing also needs matplotlib.

Settings are dicts, or the same thing as JSON text. Anything left out takes the default
in `FILE_DEFAULTS` (per file) or `SETTINGS_DEFAULTS` (finishing and drawing), both near
the top of `SJPlot.py`.

## Analyse a recording and draw it

```python
import SJPlot

# A full recording of a test record's sweep bands: the sweeps are found and cut.
results = SJPlot.analyse_file("recording.wav", {
    "kind": "recording",       # "sweep" if the file is one sweep, already cut
    "test_record": "STR100",   # needed to find the sweeps; also applies that record's correction
    "riaa_mode": 3,            # which RIAA filter to apply: 0 none, 1 bass, 2 treble, 3 both
    "riaa_inverse": True,      # apply the inverse of that filter instead
})
# -> two Results, left then right. A "sweep" file gives one.

out = SJPlot.standard_plot(results, {
    "plot_info": "Cart / Load / Record",
    "plot_style": "dual_axis_zoom",   # or "single", or "dual_axis"
    "end_f": 20000,
    "normalize_mode": "balance",
})
open("plot.png", "wb").write(out["png"])
out["csv"]          # one CSV text per Result
out["plus_minus"]   # one [plus, minus] dB pair per Result, both given as positive numbers:
                    # the response's highest and lowest points inside start_f..end_f,
                    # measured from its value at the normalise frequency (default 1000 Hz)
out["svg"]          # the same figure as a vector drawing
```

`source` can be a path, the file's bytes, or an open file.

Test records: `STR100`, `TRS1007`, `TRS1005`, `STR120`, `STR130`, `STR170`, `QR2009`,
`QR2010`, `XG7001`, `XG7002`, `XG7005`, `DIN45543`, `SFC-TR100`, `ИЗМ33С0327`,
`ORTOFON-FLOKASON`.

`ORTOFON-FLOKASON`, shown as "Ortofon (flokason)", is an Ortofon test record whose sweep runs
from 800 Hz to 20 kHz. It was cut with the compensation running at half speed, so its bass
equalization sits at twice the standard frequencies. The engine puts that right with the
record's own filter, applied to the whole file before the sweeps are found: the bass RIAA
filter with both turnover frequencies doubled (100 Hz and 1 kHz), 0 dB at 1 kHz. A recording
made with RIAA has both RIAA filters undone first; one made without RIAA gets the record's
own filter alone. The coefficients are for 96 kHz.

## The numbers

A Result holds four curves as analysed, before smoothing and normalising:
`response`, `crosstalk`, `h2`, `h3`, each `{"f": [...], "db": [...]}`. Each curve has its
own frequency list. The harmonic lists stop earlier than the response's: a harmonic has to
fit under half the sample rate, so at 96 kHz the 2nd harmonic ends at 23.8 kHz and the 3rd
at 15.9 kHz. A mono file has an empty `crosstalk`. To read a level at a frequency, take the
nearest point on that curve's own list. The levels in a Result
are raw and uncalibrated (around 200 dB); only finished curves are meaningful as dB
against the normalise point.

`SJPlot.finish_all(results, settings)` gives the curves as plotted, in this order: cut to
`start_f`..`end_f`, then smoothed, then normalised. The cut comes first so that points
outside the range cannot shape the smoothed curve. The analysis files anything that is not
the sweep (a click before it, noise after it) as a point at whatever frequency it peaks at,
so a Result can hold stray points beyond the sweep's own range; set `end_f` to keep them out.

If the `normalize` frequency lies outside the range, the level is read from the whole
curve.

`smoothing` is the amount of smoothing as a fraction of an octave, default 1/24; larger is
heavier, and `None` or 0 is none. See "How a curve is smoothed" below.

Normalising modes (`normalize_mode`):

- `balance`: a recording's left response sets the level for both of its channels.
- `same_point`: every response reads 0 dB at the `normalize` frequency.
- `reference`: the Result at index `reference` sets the level for all.

Each finished result carries `level`, the number that was subtracted from its curves, and
`own_level`, the number that would have been subtracted had it set its level by itself.
The page's Explorer uses the two in `balance`: when a recording's left is not shown, it
moves the right by their difference, so the right sits at 0 dB itself, without asking the
engine again.

## Comparing several

```python
items = SJPlot.finish_all(results_a + results_b, {"normalize_mode": "same_point"})
for number, item in enumerate(items):
    item["colour"] = number                    # matplotlib's default colour of that number
    item["show"] = ["response"]                # any of response, crosstalk, h2, h3
png = SJPlot.comparison_plot(items, {"plot_info": "A against B"})["png"]
```

Give each file its own `"id"` and a `"label"` in its file settings; the label is what the
legend shows. In the legend a crosstalk or harmonic line reads `label xtalk`, `label 2h`,
`label 3h`.

The legend is under the plot, below the axis label, and lists the curve sets in the order
given, reading across each row. It is never wider than the plot: it takes as many columns
as fit, and the image grows downward to hold its rows. The footer line goes under it.

The curves come in finished, so `"smoothing"` in a comparison's settings smooths nothing.
It is only shown: when it is neither the default nor none, its fraction ("1/6") is written
just left of the SJ mark, on the mark's baseline and in its color. The mark does not move.
`smoothing_mark(settings)` gives the fraction, and "" for the default and for none.

To draw only a region, add `"view"` to the comparison's settings:
`{"x": [low Hz, high Hz], "y": [low dB, high dB], "y2": [low dB, high dB]}`. Any of the
three may be left out. `y2` is the distortion axis, which exists only when harmonics are
drawn together with a response. The page always gives `y` (and `y2` when there is one),
so the image has the dB range that is on screen, and gives `x` only when the frequency
range is zoomed. The normalize marker is drawn where it falls and never moves a range.

## Errors

Problems with a file are raised as `ValueError` with a plain sentence, for example when
no pilot tone is found or the file is not a sweep.

## How a sweep is analyzed

This section describes the analysis as it is in the engine now (`SJPlot.py`, the section
"The analysis"). The sections above still use function names from before the engine was
restructured.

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
   its middle quarter carries 79% of its weight. Placed back-to-back, windows look hard at
   about a quarter of the audio and barely at the rest; a point is then the average of a
   few spot checks, and its value depends on where the cut of the sweep happens to start.
   At 4 to 1 every part of the audio is weighed alike, to within 6%. The windows are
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
frequency and is lost to the curve. Nothing tries to recover it.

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

Other overlaps were measured. At 5 to 1 the audio is weighed exactly evenly; it did no
better than 4 to 1. At 8 to 1 the ordinary difference between the two cuts halves again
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
line on the plotted response). With `WINDOWS_PER_LENGTH` set to 1, `band_stretch` made to
return the whole sweep and `drop_outlier_windows` made to return its rows untouched, the
engine gives the curves of the analysis before this work, to the last digit.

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
1 kHz used to be hidden there. Run along log frequency, the same ripple keeps 82 to 97%
of its size everywhere, a smooth curve of known shape is changed by 0.08 dB at most at
any setting, and nothing is hidden.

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
- **The standard plot.** Its dB ranges (below); the three kinds of plot, `single_plot`,
  `dual_axis_plot` and `response_plot`; `draw_standard`, which picks them by style and adds
  the +/- dB boxes and what every plot has.
- **The comparison.** `draw_comparison` keeps what is its own: any number of curve sets,
  each in one color; the second dB axis only when harmonics are drawn with a response; the
  region the page sends (`view`); the legend under the plot; the smoothing fraction beside
  the SJ mark.
- **Saving.** `figure_png`, `figure_svg`; `standard_plot` and `comparison_plot` draw and save.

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
  peaks above its level at the normalize frequency: under 0.5 dB, +2 dB; under 2 dB, +3;
  under 4 dB, +5; under 7 dB, +7 (`TOPS_WITHOUT_CROSSTALK`); from 7 dB up, the first whole
  dB that leaves at least 1 dB over the peak.
- **A dual-axis plot, right axis.** The left axis times one factor. 0 dB is then at the same
  height on both axes, which is what keeps the two sets of curves readable against each
  other, and the left axis is not moved to bring it about. The factor is the one that puts
  the lowest harmonic point 2 dB clear of the bottom.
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
Given none, the main axis is +/-5 dB, or fitted when a response goes outside that or
crosstalk is drawn, and `align_yaxis` brings 0 dB to the same height on both axes.

### Checking a change

`python3 tests/check_images.py compare` draws a fixed list of cases (the standard plot in its
three styles with one and two sweeps, and the comparison image, on real recordings and on
made-up curves that reach each branch of the drawing code) and compares each with a saved
copy: the PNG by the pixel, the SVG as text. `list` names the cases. The saved copies are not
in the repository; `save` makes a set from a folder of recordings. An image depends on the
matplotlib that draws it, so a set saved on one computer says nothing about another.
