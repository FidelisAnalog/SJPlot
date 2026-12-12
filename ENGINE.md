# Calling the SJPlot engine

`SJPlot.py` is one file. Import it and call it; importing runs nothing, and it keeps
nothing between calls. It needs numpy and scipy. Drawing also needs matplotlib.

Settings are dicts, or the same thing as JSON text. Anything left out takes the default
in `FILE_DEFAULTS` (per file) or `SETTINGS_DEFAULTS` (finishing and drawing), both near
the top of `SJPlot.py`.

## Analyse a recording and draw it

```python
import matplotlib
matplotlib.use("Agg")          # draw off-screen; do this before any drawing call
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
    "plot_style": 4,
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
`QR2010`, `XG7001`, `XG7002`, `XG7005`, `DIN45543`, `SFC-TR100`, `ИЗМ33С0327`.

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

A response with 12 points or fewer inside the range cannot be smoothed and raises a
`ValueError` saying the range is too narrow. Any other curve that short is returned
unsmoothed. If the `normalize` frequency lies outside the range, the level is read from
the whole curve.

`smoothing` is the filter's cutoff, default 0.5; smaller is heavier. Below 0.5, everything
under 1 kHz is dropped before smoothing, because the points are spaced differently there
and the filter runs along the list of points, not along frequency.

Normalising modes (`normalize_mode`):

- `balance`: a recording's left response sets the level for both of its channels.
- `same_point`: every response reads 0 dB at the `normalize` frequency.
- `reference`: the Result at index `reference` sets the level for all.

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

To draw only a region, add `"view"` to the comparison's settings:
`{"x": [low Hz, high Hz], "y": [low dB, high dB], "y2": [low dB, high dB]}`. Any of the
three may be left out. `y2` is the distortion axis, which exists only when harmonics are
drawn together with a response.

## Errors

Problems with a file are raised as `ValueError` with a plain sentence, for example when
no pilot tone is found or the file is not a sweep.
