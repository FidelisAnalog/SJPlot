# SJPlot Signal Processing Pipeline Analysis

This describes the processing in `SJPlot.py` version 19.1.3, stage by stage: what is done to
the audio, with which numbers, and in which function. It was written by an AI from that
version's code. Where it differs from the code, the code is right.

[ENGINE.md](ENGINE.md) is the companion to this: how to call the engine, why each part is the
way it is, and what was measured when it was built. An analysis of version 18, the
command-line script, is in this file's history (commit `4c8b768`).

## Table of Contents
1. [Overview](#overview)
2. [Stage 1: Reading the audio](#stage-1-reading-the-audio)
3. [Stage 2: Resampling and equalization](#stage-2-resampling-and-equalization)
4. [Stage 3: Finding the sweeps](#stage-3-finding-the-sweeps)
5. [Stage 4: Analyzing a sweep](#stage-4-analyzing-a-sweep)
6. [Stage 5: Trimming, smoothing and normalizing](#stage-5-trimming-smoothing-and-normalizing)
7. [Stage 6: Output](#stage-6-output)
8. [In the browser](#in-the-browser)
9. [Limits](#limits)

---

## Overview

SJPlot turns a recording of a test record's sweep bands into four curves per sweep: the
frequency response, the crosstalk, and the 2nd and 3rd harmonics.

```
WAV file
   |
   |  read_wav                    samples as the file holds them, and its sample rate
   v
audio, rate
   |
   |  resample_and_equalize       to 96 kHz if lower; RIAA filters; the record's own filter
   v
audio at 96 kHz (or the file's own rate if higher)
   |
   |  extract_sweeps              find_sweeps finds each sweep; each is cut out with the
   |                              other channel over the same stretch as its crosstalk
   v
sweeps
   |
   |  analyze_sweep               four bands, overlapped windows, outlier windows dropped,
   |                              averaged frequency by frequency; the record's curve correction
   v
measurements (four curves each, raw levels)
   |
   |  trim_smooth_normalize       cut to the frequency range, smooth along log frequency,
   |                              subtract the level at the normalize frequency
   v
finished curves  ->  standard_plot / comparison_plot / csv_text
```

Every file takes this one path. No setting chooses another, and no stage knows the record
except where it is said to below. The engine keeps nothing between calls.

**The four curves.** For every analysis window the engine finds the strongest spectral line.
That line's level is the response. The other channel's level at the same line is the
crosstalk. The strongest level near twice and near three times that line are the 2nd and 3rd
harmonics. A curve is those levels averaged frequency by frequency.

---

## Stage 1: Reading the audio

**Function:** `read_wav(source)`

`source` is the file's bytes, a path, or an open file. The file is read with
`scipy.io.wavfile.read`. Warnings about chunks that are not audio (metadata) are silenced.

Out: the samples (one column per channel, in the number type the file holds) and the file's
sample rate. Nothing is scaled, so a 16-bit file and a 24-bit file of the same sound give
levels that differ by a constant. That constant drops out when the curves are normalized.

---

## Stage 2: Resampling and equalization

**Function:** `resample_and_equalize(audio, Fs, file_settings)`

Everything here is done to the whole file, before the sweeps are found.

### Sample rate

| The file's rate | What happens |
|---|---|
| Below 96 kHz | Resampled to 96 kHz with `scipy.signal.resample` (the Fourier method), to `int(len(audio) * 96000 / Fs)` samples |
| 96 kHz | Used as it is |
| 176.4 or 192 kHz | Used at its own rate, filters included |
| Any other rate above 96 kHz | Used at its own rate. If a RIAA filter or a record's own filter is asked for, it stops: "RIAA and a record's own filter need a file at 192 kHz, 176.4 kHz, or 96 kHz or below." |

The filters exist as coefficients for 96, 176.4 and 192 kHz (`FILTER_COEFFICIENTS`), which
is the reason for these rules.

### The RIAA filters

**Function:** `riaaiir(sig, Fs, mode, inv)`

The RIAA curve has three time constants: 3180 µs (50.05 Hz) and 318 µs (500.5 Hz), which
together are the bass part, and 75 µs (2122 Hz), the treble part. Each part is one
filter, applied with `scipy.signal.lfilter` along the samples. Each is second-order (three
numbers in each list), except the 96 kHz treble filter, which is fourth-order (five). Each
reads 0 dB at 1 kHz.

| Rate | Filter | b | a |
|---|---|---|---|
| 96 kHz | Treble (`riaa_treble`) | 0.1240729521187305, 0.2627542105600484, 0.1814064007739998, 0.04361691509391463, 0.002194784870810572 | 1, 1.068692160368992, -0.5395564770449256, -0.8042083326076942, -0.1694053368876787 |
| 96 kHz | Bass (`riaa_bass`) | 0.90861261463964900, -0.52293147388301200, -0.34491369168550900 | 1, -0.60450091, -0.39094593 |
| 176.4 kHz | Treble | 0.07032932075245871, 0.027466518942170618, 0.0012309462006170808 | 1, -0.69674359564522, -0.2136771476311 |
| 176.4 kHz | Bass | 0.9025701334986438, -0.7616444569768529, -0.12277004786350422 | 1, -0.85975184994654, -0.13822043129457 |
| 192 kHz | Treble | 0.0648684372540555, 0.02445827191073936, 0.0010458330602338172 | 1, -0.7143715651349059, -0.20387798734929968 |
| 192 kHz | Bass | 0.9019826370591387, -0.5369549362378594, -0.34468313894757874 | 1, -0.60991836665895, -0.38780944269036 |

A digital filter cannot copy the analog curve exactly, so its numbers are searched for: the
ones that keep its level closest to the curve over a chosen range of frequencies (Scott
Wurcer's method, Linear Audio Volume 10). The 96 kHz bass filter is Wurcer's published
design, matched from 20 Hz to 20 kHz. The 96 kHz treble filter is by the same method, matched
from 20 Hz to 47.6 kHz, where a sweep in a 96 kHz file ends; a second-order filter cannot
hold that far at 96 kHz (matched over that range it is 0.09 dB off, below 20 kHz too), so
this one is fourth-order. The 176.4 and 192 kHz pairs are by the same method, with the
treble filter matched from 20 Hz to 50 kHz. How far each treble filter is from the analog
75 µs curve, in level, with 1 kHz lined up (the worst point in each stretch):

| Stretch | 96 kHz | 176.4 kHz | 192 kHz |
|---|---|---|---|
| 20 Hz to 20 kHz | 0.003 dB | 0.0001 dB | 0.00004 dB |
| 20 to 30 kHz | 0.003 dB | 0.0001 dB | 0.00003 dB |
| 30 to 40 kHz | 0.003 dB | 0.0001 dB | 0.0001 dB |
| 40 to 47.6 kHz | 0.003 dB | 0.0001 dB | 0.0001 dB |
| 47.6 to 48 kHz | 0.04 dB at 48 kHz | 0.0001 dB | 0.0001 dB |
| 48 to 50 kHz | | 0.0001 dB | 0.0001 dB |

The 96 kHz treble filter is more than 0.01 dB off only above 47.7 kHz, past where a sweep
in a 96 kHz file is plotted. The bass filters are within 0.0002 dB of the
analog curve at every rate. A filter's inverse is off by the same amounts the other way.

| `riaa_mode` | Applied |
|---|---|
| 0 | Nothing |
| 1 | Bass |
| 2 | Treble |
| 3 | Treble, then bass |

With `riaa_inverse` each filter's b and a are swapped, which gives its exact inverse.

Which mode and whether inverse come from the file's settings (`riaa_settings`). With a
`recording_type` (`"with_riaa"` or `"without_riaa"`) they are read from the record's row in
the table below. With none, the file's own `riaa_mode` and `riaa_inverse` are used.

### The records

`RECORDS` holds everything that is particular to a test record. (mode, inverse) is as above.

| Record | With RIAA | Without RIAA | End frequency | Its own processing |
|---|---|---|---|---|
| STR 100 (`STR100`) | both, inverse (3, True) | none | 20 kHz | curve correction |
| TRS-1007 (`TRS1007`) | treble, inverse (2, True) | bass (1, False) | 20 kHz |  |
| TRS-1005 (`TRS1005`) | both, inverse (3, True) | none | 50 kHz |  |
| Ortofon (flokason) (`ORTOFON-FLOKASON`) | both, inverse (3, True) | none | 20 kHz | filter on the file |
| STR 120 (`STR120`) | both, inverse (3, True) | none | 50 kHz |  |
| STR 130 (`STR130`) | none | both (3, False) | 20 kHz |  |
| STR 170 (`STR170`) | treble (2, False) | bass (1, False) | 20 kHz |  |
| CTC-300 (`CTC-300`) | treble, inverse (2, True) | bass (1, False) | 20 kHz |  |
| QR 2009 (`QR2009`) | treble, inverse (2, True) | bass (1, False) | 20 kHz |  |
| QR 2010 (`QR2010`) | treble, inverse (2, True) | bass (1, False) | 50 kHz |  |
| XG-7001 (`XG7001`) | both, inverse (3, True) | none | 20 kHz | filter on the file |
| XG-7002 (`XG7002`) | treble, inverse (2, True) | none | 50 kHz |  |
| XG-7005 (`XG7005`) | none | both (3, False) | 20 kHz |  |
| DIN 45543 (`DIN45543`) | treble, inverse (2, True) | bass (1, False) | 20 kHz |  |
| SFC-TR100 (`SFC-TR100`) | treble, inverse (2, True) | bass (1, False) | 20 kHz |  |
| ИЗМ33С0327 (`IZM33S0327`) | treble, inverse (2, True) | bass (1, False) | 20 kHz |  |
| Generic (`GENERIC`) | treble, inverse (2, True) | bass (1, False) | 20 kHz |  |

Three records have processing of their own:

- **STR 100**, a curve correction (`normstr100`), applied in stage 4 after the analysis. It
  answers the record's own characteristic, which falls 6.02 dB per octave from 500 Hz down
  to 40 Hz. Every point from 40 Hz up to 500 Hz gets
  `20*log10((f/500)^((-6.02/20)/log10(2)))` added, which is 6.02 dB for each octave below
  500 Hz: nothing at 500 Hz, 6.02 dB at 250 Hz, 21.9 dB at 40 Hz.
- **XG-7001**, a filter on the whole file (`normxg7001`). From 20 Hz up it is the record's
  bass boost: first-order, turning over at 250 Hz, +21.9 dB at 20 Hz, +0.264 dB at 1 kHz and
  0 dB at the top. The boost alone (b = 1.0080900, -0.9917285; a = 1, -0.9998364 at 96 kHz)
  goes on rising below 20 Hz, to +33 dB at 5 Hz. That raises the turntable's rumble, and both
  the finder and the analysis follow the strongest tone. So the filter is at least 25 dB below
  the boost from 4.5 to 9.5 Hz. It is by the same method as the RIAA filters, matched to the
  boost from 20 Hz to 47.6 kHz (50 kHz at 176.4 and 192 kHz), and is within 0.0013 dB of it at
  every rate. It is two second-order filters, run one after the other, because one pair of
  lists cannot hold its poles in double precision. At 96 kHz:
  b = 1.007366763971963, -1.9983927377932664, 0.9910259738213035;
  a = 1, -1.998520710661794, 0.9985214703370738; then
  b = 1, -1.9999996744467519, 1; a = 1, -1.9995897532035234, 0.9995904946390993.
- **Ortofon (flokason)**, a filter on the whole file (`norm_ortofon_flokason`): the bass RIAA
  filter with both turnover frequencies doubled (100 Hz and 1 kHz), 0 dB at 1 kHz.
  At 96 kHz: b = 0.73137993061956, -0.39063797071820, -0.27569578143734;
  a = 1, -0.59106473412185, -0.39977762693709.

The 176.4 and 192 kHz numbers for both are in `FILTER_COEFFICIENTS`.

A record's filter is applied after the RIAA filters. The record's end frequency is used only
when a plot asks for `end_f: "record"`.

---

## Stage 3: Finding the sweeps

**Functions:** `find_sweeps(audio, Fs, sample_rate)`, then `extract_sweeps(audio, Fs, sample_rate)`

`sample_rate` is the file's own rate, before any resampling. Left out, it is `Fs`.

A sweep is one tone whose frequency glides steadily one way. Nothing here uses the record,
and nothing is assumed about where a sweep is in the file, what comes before it, or how long
it is. No level is compared with an earlier level, so a dip in the cartridge's response
cannot end a sweep.

### 3.1 The track: `_track`

The file is cut into frames of 50 ms (`TRACK_FRAME_S`), back to back. Each channel's frame is
multiplied by a Hann window and transformed (400 frames at a time). `_strongest_line` takes
the strongest spectral line, leaving out the first and the last, and refines it: a parabola
through the logs of that line and its two neighbors gives how far the true peak lies from
the line, between -0.5 and +0.5 of a line. The frame's frequency is
`(line + offset) * Fs / N`.

For a stereo file the frame also gets a margin: how much stronger this channel is than the
other at that line, in dB.

A 50 ms frame has lines 20 Hz apart, too coarse for the bass. So where a frame reads under
300 Hz, the tone is read again on a copy of the channel at 1/16 of the rate (each 16 samples
averaged), in 200 ms frames, which have lines 5 Hz apart. That reading replaces the first
when it is under 150 Hz (`LOW_TONE_HZ`).

### 3.2 The stretches: `_stretches`

Per channel, on the track in octaves (log2 of the frequency):

1. A running median over 5 frames (`TRACK_MEDIAN_FRAMES`), so that one tick cannot break the
   track.
2. Two neighboring frames are linked when the tone moved 0.12 octave or less between them
   (`TRACK_LINK_OCTAVES`).
3. The slope at a frame is read across 0.25 s to each side (`TRACK_SLOPE_HALF_S`), in octaves
   per second, and only where every frame across that span is linked.
4. A frame is moving when its slope is at least 0.03 octave per second
   (`TRACK_MOVING_OCTAVES_PER_S`), upward or downward, each looked for separately.
5. Moving frames no further apart than 0.3 s (`TRACK_GAP_S`) are one stretch.
6. A stretch is kept when it lasts at least 3 s (`SWEEP_MIN_S`) and covers at least one octave
   (`SWEEP_MIN_OCTAVES`).

A stretch whose median margin is under -6 dB (`CROSSTALK_MARGIN_DB`) is the other channel's
sweep heard in this one. It is dropped here and becomes that sweep's crosstalk later.

### 3.3 How far each end reaches: `_scan_outward`

The track's frames are too coarse to say where a sweep starts and stops. From two track
frames inside each end of a stretch (`SCAN_INSIDE_FRAMES`), the engine steps outward in
frames sized to the tone:

- A frame is 8 cycles of the tone long (`SCAN_CYCLES`), and at least 10 ms
  (`SCAN_FRAME_MIN_S`). It moves on by 1/8 of its length at a time (`SCAN_STEPS_PER_FRAME`).
- Where the tone should be by then is worked out from where it was last seen and the slope
  there: `seen_frequency * 2^(rate * time since)`.
- The tone is seen when the frame's strongest line (Hann window, refined as in 3.1) is within
  1.5 lines of that (`SCAN_LINES_OFF`) plus a quarter of how far the tone should have moved
  since it was last seen (`SCAN_DRIFT_ALLOWED`).
- Once the tone has been missed, a single frame back on the track does not count as its
  return, because noise lands there by chance: it has to be seen for a whole frame's length
  (8 steps running).
- The scan ends when the tone has not been seen for 0.3 s (`SCAN_LOST_S`) or 3 frames
  (`SCAN_LOST_FRAMES`), whichever is longer, or at the file's edge.
- Along the way it notes the first frame in which the tone is seen within 3.5 lines
  (`SCAN_TOP_LINES`; 350 Hz with 10 ms frames) of half the file's own sample rate. Section
  3.5 uses that.

Out: the last frame the tone was seen in, the tone's frequency there, where it was first
missed, and the middle of the frame noted above with the tone's frequency there, if there
was one.

### 3.4 The edge itself: `_place_edge`

Inside that last frame, the edge is placed from the level in the tone's own band:

- `_band_level`: the channel, 0.4 s to each side (`EDGE_REACH_S`), is band-passed from the
  tone's frequency divided by 1.5 to it times 1.5 (`EDGE_BAND`; a second-order Butterworth,
  run forward and back), its envelope taken with the Hilbert transform, and smoothed over one
  cycle of the tone, 2 ms at least.
- The level inside the sweep and the level outside it are each a median, read 0.1 to 0.3 s
  away from the frame (`EDGE_APART_S`).
- If the two differ by 20 dB or more (`EDGE_STEP_DB`), the edge is where the level crosses
  halfway between them in dB (their geometric mean). The smoothing turns a sudden step into
  a short ramp, which shifts that crossing by a known amount; the shift is taken out.
- If they do not differ by 20 dB (a sweep that fades into noise), the edge is where the tone
  was first missed.
- At a start only: something else loud may have only just stopped, such as a pilot tone. The
  level above 4 times the tone's frequency (`EDGE_PILOT_ABOVE`) is looked at the same way,
  and if it fell by 20 dB or more across the frame, the start is not put before that fall's
  halfway point.

A sweep that reaches the file's edge takes the file's own first or last sample.

### 3.5 Nothing folded: where the tone comes to half the file's sample rate

A file holds nothing above half its own sample rate. A tone that sweeps past that is
recorded folded: mirrored back down, at frequencies it is not at. The scan of 3.3 follows the
mirrored tone, because it is still a tone that carries on from frame to frame.

So after an edge is placed as in 3.4, `find_sweeps` looks at the frame the scan noted, the
first in which the tone was within 350 Hz of half the file's own rate:

- A sweep's end is put at the middle of that frame if it would otherwise be later.
- A sweep's start (a downward sweep) is put there if it would otherwise be earlier.
- `last_frequency`, or `first_frequency`, is then the tone's frequency in that frame.

An edge is never moved outward by this. The rate is the file's own: a 48 kHz file is cut just
under 24 kHz though it is analyzed at 96 kHz. With no frame noted, nothing changes; a 192 kHz
file of a 50 kHz sweep is such a case.

The 350 Hz keeps the top points clean. Right at the limit they read wrong: on made-up sweeps
of known level with the folded part at full strength, by up to 0.45 dB with a 150 Hz margin
and within 0.01 dB with 350 Hz.

### 3.6 What a sweep carries: `extract_sweeps`

Each sweep found is cut out as a copy:

| Field | What it is |
|---|---|
| `signal` | The samples of the channel that carries the sweep |
| `crosstalk` | The other channel over the same stretch; `None` for a mono file |
| `channel` | `"L"` or `"R"`, by which channel carries it, only when the file is stereo and holds more than one sweep; otherwise `None` |
| `number` | Its place among the file's sweeps, in time order, from 1 |
| `start_time`, `end_time` | Where in the file it was found, in seconds |
| `first_frequency`, `last_frequency` | The tone's frequency at its two ends |
| `track` | Where the tone is along the sweep: times from its first sample, and frequencies, one reading per track frame, with the two ends added |

Sweeps are in time order, except that a file's one left is put before its one right. A file
in which nothing is found stops with "No sweep was found in this file."

---

## Stage 4: Analyzing a sweep

**Function:** `analyze_sweep(sweep, Fs, file_settings, sample_rate)`

### 4.1 The bands

The sweep is gone over once per band (`BANDS`). In each band the windows are `1/step` seconds
long, so a window's spectrum has one line every `step` Hz, and the lines are the band's
frequencies.

| Band | Step | Window | Samples at 96 kHz | Offset |
|---|---|---|---|---|
| 20 to 45 Hz | 5 Hz | 200 ms | 19,200 | 26.0292 dB |
| 50 to 90 Hz | 10 Hz | 100 ms | 9,600 | 20.0082 dB |
| 100 to 980 Hz | 20 Hz | 50 ms | 4,800 | 13.9867 dB |
| 1 kHz to 50 kHz | 100 Hz | 10 ms | 960 | 0 dB |

A longer window reads a steady tone higher, by the sum of its weights (`ft_window`) against
the sum of the 960-sample window's. At 96 kHz that is 26.0292, 20.0082 and 13.9867 dB: a
little more than the lengths alone give (26.02, 20 and 13.98 dB), because of how the window's
weights are laid out. The band's offset is taken off its levels, which puts the four bands at
one level: a flat sweep reads within 0.002 dB across them. At 176.4 and 192 kHz the sums are
0.004 dB smaller, so there the three lower bands read 0.004 dB low against the band from 1 kHz.

Long windows give fine frequency steps where the sweep moves slowly in Hz, and short windows
keep up with the sweep where it moves fast.

### 4.2 The part of the sweep a band walks: `band_stretch`

A band is walked only where the tone is in it, by the track from stage 3: from where the
tone is 1.25 times below the band's first frequency to where it is 1.25 times above its last
(`STRETCH_WIDER`), plus 0.5 s at each end (`STRETCH_MARGIN_S`). A band the tone never enters
is skipped.

### 4.3 The windows: `measure_windows`

- A window is `F = Fs/step` samples. A new one starts every `F/4` samples
  (`WINDOWS_PER_LENGTH`), counted from the sweep's first sample, so the same windows come out
  whatever part is asked for.
- Each window is multiplied by a five-term flat-top window (`ft_window`), with coefficients
  0.21557895, 0.41663158, 0.277263158, 0.083578947, 0.006947368. A flat-top window reads a
  tone's level almost the same wherever the tone falls between two lines, which is what a
  level measurement on a moving tone needs. Its price is that a tone is smeared over four
  lines to each side.
- The windows are transformed with `numpy.fft.rfft`, many at a time, as a view of the audio
  (`_windows_as_rows`), about a million samples per block (`SAMPLES_AT_ONCE`).

For each window:

| Reading | How |
|---|---|
| Strongest line | The line with the largest magnitude. Times `step`, it is the window's frequency |
| `response` | The magnitude at that line |
| `crosstalk` | The other channel's window, same samples, same flat-top window: its magnitude at that same line |
| `h2`, `h3` | The largest magnitude among four lines at twice, and at three times, the strongest line: from two lines below that place to one above. None when that place lies within two lines of the top of the spectrum |

Levels are kept as magnitudes here, not dB. Nothing is left out and nothing is averaged yet.

### 4.4 Windows that are not the sweep: `drop_outlier_windows`

A window is dropped, from all four curves, when any of these holds:

1. **It is outside the sweep's range.** Its frequency is more than one step below the
   sweep's lowest frequency or above its highest, as stage 3 read them.
2. **It is not where the sweep is** (`on_the_sweep`). Where the sweep is, at a window, is
   read from the windows around it: the median strongest line of the 10 window lengths before
   it (`ORDER_LENGTHS`, which is 40 windows) and of the 10 after it. The window's own line
   has to lie between those two, give or take 2 lines (`ORDER_STEPS`). A tick while the sweep
   is elsewhere fails this.
3. **Its level is off** (`level_against_neighbors`). Its response, in dB, is compared with
   the median of the windows within 5 window lengths to either side (`LEVEL_LENGTHS`). It is
   dropped when it is more than 0.5 dB from that median (`LEVEL_FLOOR_DB`) and also more than
   4 times its neighbors' own scatter (`LEVEL_TIMES`). The scatter is 1.4826 times the median
   distance of the neighbors from their median. A dropout or a tick while the sweep is at
   that frequency fails this. The second condition keeps the rule quiet where a sweep sinks
   into noise and every window scatters.

### 4.5 From windows to points: `average_by_frequency`

Only windows whose strongest line lies inside the band are used. The windows that landed on
each frequency are averaged (`bin_and_average`): the mean of their magnitudes, then
`20*log10` of that mean, then the band's offset taken off. A frequency no window landed on
has no point. `gaps` lists where a curve has none, and the plots show it (Stage 6).

### 4.6 The harmonics at a band's first points

The flat-top window smears a tone over four lines to each side, and a harmonic is looked for
from two lines below its place. With the tone on a low line, the search for the 2nd harmonic
reaches into the tone's own smear. So a window's harmonic readings are used only when its
tone is on line 7 or higher (`HARMONIC_CLEAR_LINE`).

That leaves each band's first points without harmonics of their own: 20, 25 and 30 Hz; 50
and 60 Hz; 100 and 120 Hz. They are read from the band below instead
(`harmonics_for_band_above`), whose longer windows put the same tone on a higher line; that
band is walked a little further up the sweep to reach them. 20, 25 and 30 Hz have no band
below, so the harmonic curves start at 35 Hz.

### 4.7 The record's curve correction, and the measurement

When the record has a curve correction (the STR 100, stage 2), it is applied to each of the
four curves. Nothing else is done: no smoothing, no normalizing.

The result is a measurement: the four curves, each `{"f": [...], "db": [...]}` with its own
frequency list, and `id`, `label`, `file_name`, `channel`, `sample_rate` (the file's own,
before any resampling), `test_record`, `number`, `start_time`, `end_time`, `first_frequency`
and `last_frequency`.

The harmonic curves stop before the response does. A harmonic has to fit under half the
sample rate, so at 96 kHz the 2nd ends at 23.8 kHz and the 3rd at 15.9 kHz.

---

## Stage 5: Trimming, smoothing and normalizing

**Function:** `trim_smooth_normalize(measurements, settings)`

The order matters: trim, then smooth, then normalize.

### 5.1 Trim: `trim_to_range`

Each curve is cut to `start_f`..`end_f`, at the nearest points on its own frequency list.
`None` leaves that end alone. `end_f` may be `"record"`: the end frequency of the first
measurement's record. The trim comes first so that points outside the range cannot shape the
smoothed curve inside it.

### 5.2 Smooth: `smooth`

A curve's points are not evenly spaced (5 Hz apart at the bottom, 100 Hz apart from 1 kHz
up), so the filter is not run along the list of points:

1. The curve is put on a grid evenly spaced in log frequency, 400 points per octave
   (`SMOOTHING_GRID_PER_OCTAVE`), with straight lines between its points.
2. `smoothing` is a fraction of an octave, 1/24 by default. The filter's width is that times
   1.6574 (`RIPPLE_HALVED_PER_BAND`): a plain average over a band 1/24 octave wide lets half
   of a ripple through when the ripple is 1.6574 times as wide as the band, and the filter is
   set to let half through at that same ripple.
3. The filter is a low-pass of order 3 (`smoothing_order`), made with `scipy.signal.iirfilter`
   as second-order sections, with its cutoff at `2 * grid step / width` of the highest ripple
   the grid can hold. It is run forward and back (`sosfiltfilt`), so it shifts nothing
   sideways.
4. Past each end the curve is continued as its own mirror image through its end point, over
   two of those ripples. The first and last points therefore come out unchanged.
5. The result is read back at the curve's own frequencies.

`None` or 0 is no smoothing. A curve of fewer than two points comes back as it is.

### 5.3 Normalize: `normalize_level`, `normalize_levels`

The level a measurement sets is its smoothed response at the point nearest the `normalize`
frequency, 1000 Hz by default. If that frequency lies outside the trimmed range, the level is
read from the whole response instead. The level is subtracted from all four of the
measurement's curves, so the crosstalk and the harmonics come out in dB against the response
at the normalize frequency.

| `normalize_mode` | Whose level is subtracted |
|---|---|
| `balance` | A recording's left sets the level for its right as well, so the right keeps its level against the left. Left and right are one recording when they have the same `id` |
| `same_point` | Each measurement's own, so every response reads 0 dB at the normalize frequency |
| `reference` | The level of the measurement at index `reference`, for all |

Each finished measurement carries `level`, what was subtracted, and `own_level`, what it
would have set by itself. Each finished curve carries `gaps`: where, between its first point
and its last, it has no measured points, as `[the last frequency measured before, the first
one measured after]` (`gaps`).

### 5.4 The +/- dB figures: `plus_minus_db`

The response's highest and lowest points inside the plotted range, measured from its value at
the normalize frequency, rounded to one decimal (`round_level`). Both are given as positive
numbers.

---

## Stage 6: Output

- **CSV** (`csv_text`): one row for every frequency of `BANDS` from the four curves' lowest
  point to their highest, with the columns Frequency, Amplitude, Crosstalk, 2nd Harmonic,
  3rd Harmonic. A value is on the row of the frequency it was measured at, and blank where
  a curve has no point there; where no curve has one, the row is all blanks. Frequencies
  are whole numbers, levels have two decimals, and a level that rounds to zero is written
  0.00.
- **The standard plot** (`draw_standard`, `standard_plot`): one or two measurements, in one of
  three styles, as a PNG at 192 dpi and as an SVG.
- **The comparison** (`draw_comparison`, `comparison_plot`): any number of curve sets on one
  plot, each in one color.
- **Where points are missing** (`draw_gaps`), on both kinds of plot: a band behind the plot
  over each gap, and the line across it drawn lighter in the curve's own color. It is drawn
  once the longest stretch of line across a gap in view is at least 2 times as long on the
  image as the thickest line is thick.

How the plots are laid out, and how their dB ranges are set from the curves, is in ENGINE.md.

---

## In the browser

The page at myhi.fi/tools/sjplot runs this same file with Pyodide 0.28.1, with numpy, scipy
and matplotlib. Standard and Advanced run on the page's own Python. The Explorer analyzes its
files two at a time, each on a worker with a Python of its own; finishing the curves and
drawing stay on the page's Python.

Measured in Pyodide on one stereo 96 kHz recording, 168 seconds long, holding two 65-second
sweeps:

| Step | Time | Share |
|---|---|---|
| Reading the WAV | 0.26 s | 12% |
| Finding the sweeps and cutting them out | 0.60 s | 28% |
| Analyzing the left sweep | 0.63 s | 30% |
| Analyzing the right sweep | 0.63 s | 30% |
| Whole file | 2.13 s | |

A 44.1 kHz copy of the same recording took 4.64 s, of which 2.75 s was resampling. No one
step is most of the time.

---

## Limits

- **Levels are not calibrated.** A measurement's levels depend on the file's sample format.
  Only finished curves mean something, as dB against the normalize point.
- **The filters are for 96, 176.4 and 192 kHz.** A file at any other rate above 96 kHz can
  be analyzed only with no RIAA filter and no record filter.
- **A window in which something else is louder than the sweep is lost.** It is filed at that
  other thing's frequency and dropped. Nothing tries to recover it.
- **The harmonic curves start at 35 Hz** and stop below the response's end (section 4.6 and
  4.7).
- **A sweep has to move.** A tone that stands still, or a sweep shorter than 3 seconds or
  narrower than an octave, is not found.
- **A jump in frequency in the middle of a sweep ends it there.** The finder follows a tone
  that carries on from one moment to the next.
- **A sweep is taken to 350 Hz below half the file's own sample rate, and no further.** Past
  half the rate a file holds the tone folded, at frequencies it is not at. A 50 kHz sweep in
  a 96 kHz file is plotted to about 47.6 kHz; in a 192 kHz file, whole.
- **Left and right are named only when a file holds more than one sweep.** Nothing in a file
  with a single sweep says which it is.
