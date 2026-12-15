# The slicing study: findings

Everything that was measured, in the order it was done. `README.md` has the questions and the
outcome; `HARNESS.md` says how each figure here can be made again; `CHANGES.md` describes the
code. Figures are for engine 19.1.0 at commit `a7bd1b0` unless a change is named.

Contents:

1. How the engine slices today
2. How things were measured: the definitions
3. Round one: what the slicing gets wrong, and three small changes
4. Round two: a sweep's first and last point
5. Round three: faster sweeps, linear sweeps, sweeps going down
6. The harmonics from 1 kHz up
7. Run time in Pyodide
8. Tried and dropped
9. A correction to round one
10. Not done, and things seen and not followed up

---

## 1. How the engine slices today

`ENGINE.md` describes the analysis in full. What matters here:

- The analysis goes over a sweep once per band of `BANDS`. In each band the slices are `1/step`
  seconds long, so a slice's spectrum has one line every `step` Hz, and the band's points are
  `step` Hz apart.

  | Band | Points every | Slice length |
  |---|---|---|
  | 20 to 45 Hz | 5 Hz | 200 ms |
  | 50 to 90 Hz | 10 Hz | 100 ms |
  | 100 to 980 Hz | 20 Hz | 50 ms |
  | 1 kHz up | 100 Hz | 10 ms |

- Slices overlap 4 to 1: a new one starts every quarter of a slice length. Each is weighted by a
  five-term flat-top window (`ft_window`), which reads a steady tone's level right wherever the
  tone sits between two lines, at the price of smearing it over four lines to each side.
- Each slice is filed at its strongest line. Its level there is the response; the other channel's
  level at that line is the crosstalk; the strongest of four lines at twice and at three times
  that line are the 2nd and 3rd harmonic.
- Slices that are not the sweep are dropped (`drop_outlier_windows`): filed more than a step
  outside the sweep's range, not where the sweep is, or off level against their neighbors.
- A point is the average of the slices filed at its frequency.
- A harmonic is read only where the tone sits on line 7 or higher of its slice
  (`HARMONIC_CLEAR_LINE`); below that the band below lends its reading. With a sweep that starts
  at 20 Hz the harmonic curves therefore start at 35 Hz.
- The finder gives the analysis each sweep with its start, its end, and its track: where the tone
  is, one reading every 50 ms. Before the study the analysis used the track only to decide which
  part of the sweep to walk for each band.
- The Standard plot trims a curve to the record's end frequency, smooths it by 1/24 octave and
  sets it to 0 dB at 1 kHz.

Two things follow from this and are the root of most of what the study found:

**A moving tone reads high.** The flat-top window's weights are small and negative toward its two
ends, and there a tone that has moved is out of step with itself. How high a slice reads depends
only on how many of its own lines the tone crosses while it lasts:

    lines crossed = (the tone's speed in Hz a second) x (slice length in seconds) squared

| Lines crossed | 0.5 | 1 | 2 | 3 | 4 | 6 | 8.5 |
|---|---|---|---|---|---|---|---|
| Reads high by | 0.006 dB | 0.025 | 0.096 | 0.198 | 0.316 | 0.531 | 0.647 (the most) |

On the test records a tone crosses at most 0.3 of a line at 0.2 octave a second, and 2 lines at
the top of QR 2010. A harmonic crosses two or three times as many lines as its tone.

**A point's slices are of the tone a little to each side of the point.** The 45 Hz point is the
average of slices taken while the tone was between 42.5 and 47.5 Hz. At a sweep's first point
they are all to one side: a sweep that starts at 40 Hz fills its 40 Hz point with slices of the
tone at 40 to 42.5 Hz. Where the level slopes, the point then shows the level of another frequency.

---

## 2. How things were measured: the definitions

`HARNESS.md` describes the made-up sweeps and the scripts. The terms used in the tables:

- **Made-up sweep.** A sweep made by the harness, so that the truth is known: a tone gliding from
  one frequency to another at a set speed, with a chosen response, a 2nd harmonic 30 dB down, a
  3rd harmonic 45 dB down, and crosstalk 30 dB down at 1 kHz (rising to 20 dB down at 20 Hz and
  20 kHz) in the other channel. 2 seconds of nothing but noise before and after it.
- **Responses.** "Flat"; "shaped" (a bass rise of 3 dB at 20 Hz, gone by 100 Hz, and a treble
  peak of 8 dB at 14 kHz, falling steeply above); and two made like the two most-used records for
  the first-point tests: "STR 100-like" (level rising 6.02 dB an octave from 40 to 500 Hz, which
  the record's own correction then makes flat) and "TRS-1007-like" (a bass rise of about 3 dB an
  octave below 30 Hz, as measured on a real recording of that record).
- **Noise.** "No noise" is white noise 90 dB below the tone, so that the file is not digital
  silence. "A record's own noise" is noise with the spectrum of the quietest 4 seconds outside the
  sweeps of a real recording of that record, at the same level against the tone as on the
  recording. It is steady; real rumble comes in bursts.
- **Error.** The level a curve shows at a point, against the true level at the frequency the point
  is plotted at.
  - *As Standard draws it:* after the engine's own smoothing and with 0 dB at 1 kHz; the truth is
    put through the same. Used for the response.
  - *As analyzed:* before smoothing and normalizing, against the absolute truth. Used for the 3rd
    harmonic always (a harmonic has no truth above half the sample rate, which upsets smoothing),
    and for all three other curves in round three.
- **The lines.** A response point is "over" when its error is more than 0.05 dB. A crosstalk or
  harmonic point is over at 1 dB.
- **Regions.** 20 to 45 Hz, 50 to 90, 100 to 280, 300 to 980, 1 to 1.9 kHz, 2 to 9.9 kHz, 10 to
  20 kHz, above 20 kHz. Round three joins some of them.
- **A sweep's first two points** are kept apart from the regions in rounds one and two, because
  they have a cause of their own (section 4). Round three leaves out each curve's first two and
  last two points.
- **Speed** is in octaves a second for a logarithmic sweep, the only kind the test records have.
  The 13 full recordings run at about 0.14 (STR 100, 120, 130, 170), 0.2 (TRS-1007, TRS-1005,
  QR 2009, XG-7001, 7002, 7005, SFC-TR100) and 0.67 (QR 2010). All were recorded at 96 kHz. The
  Ortofon (flokason) record runs at 0.21 from 800 Hz.
- **The two-cut test.** The same real sweep is analyzed twice, the second time cut to start
  31.25 ms later (3,000 samples at 96 kHz), and the two results compared as Standard draws them.
  Nothing is known about the truth of a real recording; this says how much of a point is the
  accident of where the cut fell.
- **The 13 recordings** are the full recordings `tests/check_curves.py` names. **The 60 other
  files** are other recordings of STR 100 and TRS-1007 (files with one sweep or two), used only
  where they read flat with their record's "without RIAA" settings: 18 STR 100 sweeps in 13 files
  and 48 or 49 TRS-1007 sweeps, depending on the test.

---

## 3. Round one: what the slicing gets wrong, and three small changes

### 3.1 Made-up sweeps without noise, today's engine

Worst error in dB and where, response as Standard draws it. Each cell is the worst over four
start frequencies (20, 40, 500, 1,000 Hz) and both responses.

| Octaves a second | 20–45 Hz | 50–90 | 100–980 | 1–10 kHz | 10–20 kHz | 20–45 kHz | First 2 points |
|---|---|---|---|---|---|---|---|
| 0.14 | +0.015 @30 | +0.012 @50 | +0.003 @100 | −0.004 | +0.044 @20k | | −0.25 @20 |
| 0.2 | +0.018 @30 | +0.011 @50 | +0.003 @960 | −0.005 | +0.047 @20k | | −0.26 @20 |
| 0.35 | +0.025 @30 | +0.013 @50 | +0.007 @960 | −0.007 | +0.059 @20k | | −0.26 @20 |
| 0.7 | +0.036 @35 | +0.015 @50 | +0.032 @960 | −0.011 | +0.031 @19.9k | +0.132 @44.9k | −0.18 @20 |
| 1.0 | +0.050 @45 | −0.008 @50 | +0.065 @960 | −0.015 | +0.063 @19.9k | | +0.38 @40 |

- At the test records' speeds every point but a sweep's first and last is within 0.02 dB.
- The +0.04 to +0.06 dB at 20 kHz is the sweep's last point on a steeply falling treble: the same
  cause as the first point.
- The error grows with speed where the slices are long for the frequency: the top of each band
  (45 Hz, 960 Hz, the top of the sweep). That is the moving tone reading high.
- At 0.7 to 45 kHz, 281 of 988 points are over the line; at 1.0, 34 of 1,769.

### 3.2 With noise

- With TRS-1007's noise the 20 to 45 Hz points are off by +0.03 to +0.06 dB at worst; above
  45 Hz the figures are those without noise.
- With the heaviest rumble of the 13 recordings (XG-7005's) a 20 to 45 Hz point is off by up to
  0.14 dB at 30 Hz.
- The slices of one point: without noise they agree (scatter 0.00 dB). With TRS-1007's noise
  their standard deviation is 0.27 dB at 20 Hz, which matches the real recording (0.31 to 0.45).
  So the scatter seen in the bass of real recordings is rumble, not something the slicing does.

### 3.3 Slices behind one point

Made-up, the slices kept after the outlier rules:

| Point | 0.2 octave a second | 0.7 |
|---|---|---|
| 20 Hz | 17 | 4 |
| 45 Hz | 16 | 5 |
| 50 Hz | 59 | 17 |
| 980 Hz | 12 | 3 |
| 1 kHz | 289 | 82 |
| 19 kHz | 15 | 4 |

Near 40 kHz on the real QR 2010 a point gets about 2.5 slices, so one lost slice leaves a gap.

### 3.4 Gaps on the 13 recordings

Only two recordings have gaps:

- **QR 2010.** Left: 4 gaps between 35.5 and 38.6 kHz, and the curve stops at 39.9 kHz though the
  sweep runs to 44.7 kHz. Right: 5 gaps between 41.2 and 44 kHz.
- **STR 120.** Left: one gap at 47.3 kHz.

The cause was settled by following each slice taken while the tone crossed a gap
(`rec_gaps.py`, `rec_fate.py`): the slices were there, and they were filed at 600 Hz or below.
In a 10 ms slice rumble sits on lines 0 to 2 and smears up to line 5 or 6. Where the tone is weak
(the top of a sweep to 45 or 50 kHz, with the response falling) the rumble is the louder of the
two, the slice is filed at the rumble, and the outlier rules drop it. Between 37.5 and 39 kHz on
QR 2010's left channel 19 of 38 slices were lost that way. So the gaps are made by the slicing,
not by the sweep sinking into noise.

### 3.5 Two cuts of the same real sweep

The 13 recordings, today's engine. Points more than 0.05 dB apart:

| Region | Points | Over | Largest |
|---|---|---|---|
| 20–45 Hz | 82 | 23 (18 are a sweep's first two points) | 0.40 dB, QR 2010 at 20 Hz |
| 50–90 Hz | 100 | 3 | 0.085 dB, QR 2010 |
| 100–280 Hz | 200 | 1 | 0.056 dB, QR 2010 |
| 300 Hz–10 kHz | 3,090 | 0 | 0.03 dB |
| 10–20 kHz | 2,615 | 2 | 0.057 dB, QR 2010 at 16.1 kHz |
| Above 20 kHz | 2,048 | 101 | 1.45 dB, TRS-1005 at 46.7 kHz (its last point) |

- STR 100: one point, 40 Hz, 0.05 dB. TRS-1007: 20 Hz only, 0.14 and 0.16 dB.
- The Ortofon (flokason) record, three recordings (800 Hz to 20 kHz): no point of 201 over the
  line, no gaps.

### 3.6 The answer to "is there reason to optimize"

Narrowly. Three things are wrong by an amount that matters: a sweep's first point (and by less
its last), QR 2010's top (reads high, and has gaps), and nothing else. The slice lengths
themselves are right for the test records' speeds.

### 3.7 The three changes of round one

`CHANGES.md` describes each. In short:

1. **The strongest line is looked for above the rumble** (patch 1). Only in slices where something
   below four lines under the band's first line is the loudest.
2. **Each point is put right for the tone's speed** (patch 2). The finder's track says how fast
   the tone moves; the table in section 1 says how high a slice then reads; that is taken off.
3. **A sweep's first and last point have their level moved along the slope to their own
   frequency** (patch 3a). Round two replaces this with two other ways; see section 4.

Made-up sweeps, today against all three (the tables call the three together "branch"). Points
over 0.05 dB, a sweep's first two points left out:

| Sweep | Today | With the three changes |
|---|---|---|
| 0.14 and 0.2, no noise | 0 of 3,556 | 0 |
| 1.0, no noise | 34 of 1,769 (+0.065 @960 Hz) | 0 (+0.024 at worst) |
| 0.7 to 45 kHz, no noise | 281 of 988 (+0.132 @44.9 kHz) | 0 (+0.025) |
| 0.7 to 45 kHz, QR 2010's noise | 634 of 2,640, 13 gaps | 16 of 2,734, 0 gaps |
| 0.2, TRS-1007's noise | 0 of 5,334 (+0.031 @30 Hz) | 0 (+0.029) |
| 0.2, heaviest rumble (XG-7005's) | 4 of 5,334 (+0.069 @30 Hz) | 4 (+0.068) |

Which change does what, from the prototype (section 8 lists the tags): the rumble search alone
takes the gaps on the QR 2010-like sweep from 13 to 0; the speed correction takes the top of the
45 kHz sweep from +0.132 to +0.025 dB and the 1.0 octave-a-second sweep from 34 points over to 0.

### 3.8 What the three changes move on real recordings

The repository's curve check (`tests/check_curves.py compare --kind recording --over 0.05`)
against a set saved from `a7bd1b0`; the response to 20 kHz as Standard draws it:

| Region | Points | Moved more than 0.05 dB |
|---|---|---|
| Below 50 Hz | 82 | 18, every one a sweep's first point |
| 50 Hz to 1 kHz | 1,050 | 0 |
| 1 to 20 kHz | 4,955 | 0 |

The first point's move, left and right (this is the slope version, patch 3a):

| Recording | First point moves by |
|---|---|
| STR 100, 40 Hz | −0.28, −0.33 dB |
| TRS-1007, 20 Hz | +0.56, +0.70 |
| STR 170, 40 Hz | −0.43, −0.32 |
| XG-7001, 20 Hz | +0.34, +0.49 |
| QR 2009, 20 Hz | +0.21, +0.68 |
| QR 2010, 20 Hz | +0.34, +0.24 |
| XG-7005, 20 Hz | +0.10, +0.18 |
| SFC-TR100 Issue 1 and 2, STR 130 | 0.14 or less |

- On the 60 other files the same holds: STR 100's 40 Hz point moves −0.27 to −0.35 dB in all 16
  sweeps; TRS-1007's first point moves +0.53 dB at the median (−0.01 to +0.80) over 47 sweeps; no
  other point moves by more than 0.05 dB, and the last point by 0.003 dB at most.
- Gaps: QR 2010 left 4 to 1 (38.4 to 38.6 kHz is left), and its last point 39.9 to 44.3 kHz;
  QR 2010 right 5 to 0; STR 120 left 1 to 0.
- Two cuts with the three changes: 31 points over to 20 kHz against 29. The first point is no
  steadier (QR 2010's 20 Hz point differs by 0.65 dB against 0.40). Above 20 kHz 132 of 2,122
  against 101 of 2,048: the curve now reaches further into the part where the tone is weak.
- `tests/check_records.py` passes ("Nothing differs: 13 records, 52 entries compared").
  `tests/check_images.py compare` passes (88 cases), but it draws from curves saved beside the
  images, so it says nothing about a change to the analysis.

### 3.9 The other three curves in round one

Judged by 1 dB. No change at 0.14 to 0.2 octave a second. On a made-up sweep at 0.7 the 2nd
harmonic read up to 0.12 dB high and the 3rd 0.31 dB high today; with the speed correction 0.02
and 0.06 dB. Section 6 has the harmonics by region.

### 3.10 Slices twice as long in the bass on slow sweeps

Setting the slicing from the sweep's speed, in its plainest form: where the track says the tone
moves slowly enough, the two bass bands take slices twice as long (400 ms and 200 ms), so twice
as much of the sweep goes into each reading. It was run as a
prototype only (`make_proto.py`, switch `slow_m`, used at 1.5: a band gets the longer slice when
the tone then crosses at most 1.5 of its lines anywhere in the band).

- The error under rumble in 20 to 45 Hz falls by 25 to 45% (root mean square).
- Two cuts of the real recordings: points over the line in 20 to 45 Hz fall from 23 to 11.
- The harmonic curves could start at 20 Hz instead of 35 Hz.
- It moves bass points on the real recordings by up to 0.27 dB.
- It treats QR 2010 differently from the rest (too fast for the longer slice), and QR 2009 loses
  its 20 Hz point.
- Section 4's table has its first-point figures.

It was not taken further: a modest gain, for points that move and one record that is handled
differently.

---

## 4. Round two: a sweep's first and last point

### 4.1 The four ways

| Name here | What it does | Patch |
|---|---|---|
| Today | Nothing. The point shows the level of its slices at the point's usual frequency. | |
| Level moved along the slope | The slope of the response is read from the slices of the point and the point beside it, and the level is carried along it to the point's usual frequency. An estimate. | 3a |
| Plotted where measured | The level is left as read. The point is put at the frequency its slices were of: the tone's frequency averaged over them. | 3b (and 4 for the page) |
| Left out | The point is not given. | 3c |

### 4.2 What "the frequency its slices were of" is

Four ways of reading the tone's frequency over the slices of a point were measured against the
truth. Worst error on made-up sweeps with each record's own noise, a sweep's first point, 96 kHz
(20 STR 100-like and 19 TRS-1007-like runs):

| Reading | STR 100-like | TRS-1007-like | On real recordings |
|---|---|---|---|
| The finder's track, at each slice's middle | 0.10 Hz | 0.10 Hz | Wrong at a sweep's last point: 94 Hz off at the median and up to 348 Hz on TRS-1007 files, −95 to +56 Hz on STR 100 |
| Each slice by itself, from the levels on the two lines beside its strongest | 0.12 Hz | 0.47 Hz; reads 0.28 Hz low on average | |
| Each slice by itself, from how fast the tone's phase turns inside it | 0.08 Hz | 0.35 Hz; 0.19 Hz low | |
| **How far the tone's phase turns from one slice to the next (built)** | 0.06 Hz | 0.05 Hz; no lean | Agrees with the track at TRS-1007's first point to 0.07 Hz over 48 sweeps |

- The track fails at the last point of real sweeps because a real sweep does not end like a
  made-up one: the tone stops, or dwells (one recording holds its last tone for 150 ms), and the
  track's last readings run on at the sweep's own rate. On made-up sweeps the track is right to
  0.1 Hz at both ends.
- Both readings of a slice by itself lean low in the bass under rumble: rumble is stronger on the
  lower of the lines they read.
- Two slices a quarter of a length apart hear nearly the same stretch of the tone, and from one
  to the next the tone's phase turns by its frequency times the time between them. Rumble adds
  noise to that reading but does not lean it.
- At a sweep's last point on real recordings the slice-to-slice reading and the two-lines reading
  agree to a few Hz and always lie within the point's own 100 Hz.
- On real STR 100 sweeps the track reads 0.10 Hz above the slice-to-slice reading (0.05 to 0.13);
  that is 0.04 dB on that record's slope. Recordings cannot say which is right; on made-up sweeps
  the slice-to-slice reading is.
- Which kind of average (plain, by octaves, weighted by each slice's level) makes 0.02 Hz of
  difference at most. The plain average is built.
- Steadiness is the same for all four: between two cuts each moves by a median 0.06 to 0.13 Hz.

### 4.3 Error against the truth, every way

Made-up sweeps, each with its own record's noise, five runs, 96 kHz. Lowest to highest error in
dB of the first plotted point.

| Made like | Starts at | Today | Level moved along the slope | Plotted where measured | It is plotted at | Left out: the next point | Slope, with slices twice as long in the bass |
|---|---|---|---|---|---|---|---|
| STR 100 | 40.0 Hz | +0.25 to +0.33 | −0.06 to +0.01 | −0.04 to +0.02 | 41.4–41.6 Hz | −0.08 to +0.02 | −0.06 to 0.00 |
| STR 100 | 40.5 Hz | +0.31 to +0.37 | −0.05 to +0.04 | −0.03 to +0.03 | 41.5–41.8 Hz | −0.07 to +0.01 | |
| STR 100 | 41.0 Hz | +0.33 to +0.48 | −0.05 to +0.12 | −0.05 to +0.09 | 41.8–42.0 Hz | −0.05 to +0.02 | −0.06 to +0.05 |
| STR 100 | 42.0 Hz | +0.57 to +0.65 | −0.07 to +0.17 | −0.06 to +0.09 | 42.6–43.0 Hz | −0.02 to +0.05 | 40 Hz dropped; 45 Hz within 0.07 |
| TRS-1007 | 20.0 Hz | −0.32 to −0.25 | +0.06 to +0.16 | +0.10 to +0.20 | 21.7–21.8 Hz | +0.04 to +0.09 | −0.03 to +0.06 |
| TRS-1007 | 20.4 Hz | −0.40 to −0.30 | +0.03 to +0.16 | +0.06 to +0.21 | 21.8–22.0 Hz | −0.02 to +0.09 | −0.09 to +0.04 |
| TRS-1007 | 21.0 Hz | −0.51 to −0.37 | 0.00 to +0.12 | +0.11 to +0.19 | 22.2–22.5 Hz | +0.02 to +0.06 | |
| TRS-1007 | 22.0 Hz | −0.64 to −0.52 | 0.00 to +0.07 | +0.14 to +0.20 | 22.9–23.3 Hz | −0.04 to +0.07 | +0.03 to +0.05 |

- The real sweeps start at about 40.5 and 42 Hz (STR 100, left and right) and 20.4 Hz (TRS-1007).
- "Left out" was scored with the rule "the point is dropped when its slices sit a tenth of a step
  or more to one side". That dropped the point in every made-up sweep and every real one, so
  patch 3c simply leaves the first and last point out. The column is the error of the point that
  is then first: 45 Hz or 25 Hz.
- One of the five TRS-1007-like runs at 20.0 Hz is left out of every column: the finder put its
  start at the file's first sample (section 9).
- The last column is from round one's prototype.

**Why the TRS-1007-like figures stay at 0.1 to 0.2 dB.** The frequency is right to 0.05 Hz. The
level is pushed up by the rumble. With the same noise 10 dB lower the first point's error, taken
at the true middle of its slices, falls from +0.14 dB to +0.04; 20 dB lower, to +0.01
(`ends_bias.py`). Every way of handling the first point carries that push, and so does the next
point (the "left out" column). Section 10 says what is and is not known about its cause.

**Other sample rates** (three runs each; nothing turns on the rate):

| Rate | Made like, start | Today | Slope | Where measured | Left out |
|---|---|---|---|---|---|
| 176.4 kHz | STR 100, 41.0 Hz | +0.39 to +0.42 | −0.02 to +0.05 | −0.02 to +0.02 | −0.02 to +0.02 |
| 176.4 kHz | TRS-1007, 20.4 Hz | −0.43 to −0.38 | 0.00 to +0.07 | +0.06 to +0.13 | 0.00 to +0.03 |
| 192 kHz | STR 100, 41.0 Hz | +0.33 to +0.41 | −0.08 to −0.02 | −0.06 to −0.03 | −0.04 to +0.03 |
| 192 kHz | TRS-1007, 20.4 Hz | −0.47 to −0.27 | −0.02 to +0.21 | +0.04 to +0.25 | +0.04 to +0.11 |

`tables/report_ends_made_rates.txt` has every start frequency at both rates.

**The last point** (made-up, the "shaped" treble falling steeply, the sweep ending at 19,980,
20,000 or 20,030 Hz, with noise):

| | Today | Slope | Where measured | Left out |
|---|---|---|---|---|
| The last point | +0.02 to +0.06 dB at 20,000 Hz | −0.01 to 0.00 | −0.02 to 0.00, plotted at 19,955 to 19,983 Hz | the point before: 0.00 |
| The point beside it | +0.01 to +0.04 | −0.01 to 0.00 | −0.01 to 0.00 | 0.00 |

On real STR 100 and TRS-1007 recordings the sweep usually runs to 20.2 or 20.3 kHz and the
Standard plot stops at 20 kHz, so the sweep's last point is mostly off the plot. It is on it for
12 of 49 TRS-1007 sweeps.

### 4.4 What each way shows on the two most-used records

One full recording of each, left and right, against today:

| Recording | Level moved along the slope | Plotted where measured | Left out |
|---|---|---|---|
| STR 100 | 40 Hz, −0.28 and −0.33 dB | at 41.56 and 41.94 Hz, −0.33 and −0.41 dB | the curve starts at 45 Hz |
| TRS-1007 | 20 Hz, +0.56 and +0.70 dB | at 22.77 and 22.22 Hz, the level unchanged | the curve starts at 25 Hz |

- On STR 100 the level changes when the point is plotted where measured because the record's own
  correction (6.02 dB an octave from 40 to 500 Hz) is then applied at 41.56 Hz and not at 40 Hz.
  That is the whole of the change.
- STR 100's "+" figure on the Standard plot falls by 0.3 (left) and 0.4 dB (right) with either
  the slope or the where-measured version: the highest point of that recording's response was
  the first.
- The slope version and the where-measured version do not say the same thing about TRS-1007's
  bass: carrying the level from 22.8 Hz to 20 Hz along the line through the 25 Hz point would add
  more than the slope version's +0.56 dB. The slope version is an estimate.

### 4.5 Steadiness: two cuts of the same real sweep, 31 ms apart, the first point

| Record | Way | Level differs by (median, most) | Over 0.05 dB |
|---|---|---|---|
| STR 100, 18 sweeps in 13 files | Today | 0.017, 0.054 dB | 1 |
| | Slope | 0.018, 0.041 | 0 |
| | Where measured | 0.011, 0.024 | 0 |
| | Left out (45 Hz) | 0.014, 0.052 | 1 |
| TRS-1007, 48 sweeps | Today | 0.059, 0.284 dB | 27 |
| | Slope | 0.059, 0.218 | 26 |
| | Where measured | 0.059, 0.284 | 27 |
| | Left out (25 Hz) | 0.032, 0.126 | 13 |

How far the plotted frequency itself wanders when the point is plotted where measured:

| Record | Between two cuts (median, most) | Across recordings of the record |
|---|---|---|
| STR 100 | 0.09, 0.21 Hz | 41.27 to 41.94 Hz, median 41.60 |
| TRS-1007 | 0.11, 0.64 Hz | 21.64 to 22.71 Hz, median 21.98 |

- No way of handling the first point makes it steadier, except leaving it out. Plotted where
  measured, TRS-1007's level is the same level as today's.
- Left and right of one file differ: 41.56 and 41.94 Hz on STR 100.
- The 13 recordings, the first point's plotted frequency in the first and the second cut:

| Recording | Usual frequency | Left | Right |
|---|---|---|---|
| STR 100 | 40 Hz | 41.55, 41.76 | 41.94, 41.94 |
| TRS-1007 | 20 Hz | 22.71, 22.70 | 22.20, 22.32 |
| QR 2009 | 20 Hz | 24.17, 24.67 | 23.46, 23.90 |
| QR 2010 | 20 Hz | 22.23, 24.35 | 21.79, 22.54 |
| SFC-TR100 Issue 1 | 40 Hz | 41.19, 41.45 | 41.51, 41.53 |
| SFC-TR100 Issue 2 | 35 Hz | 37.04, 37.53 | 37.25, 38.11 |
| STR 120 | 500 Hz | 506.14, 507.02 | 507.17, 507.80 |
| STR 130 | 40 Hz | 41.13, 41.30 | 41.55, 41.52 |
| STR 170 | 40 Hz | 42.11, 42.77 | 42.21, 42.34 |
| TRS-1005 | 1,000 Hz | 1,024.78, 1,027.14 | 1,024.07, 1,025.61 |
| XG-7001 | 20 Hz | 22.48, 22.75 | 21.74, 22.21 |
| XG-7002 | 1,000 Hz | 1,014.90, 1,016.63 | 1,017.01, 1,018.07 |
| XG-7005 | 20 Hz | 23.22, 22.33 | 22.01, 22.65 |

  QR 2010's left first point has only 4 and 2 slices; its level differs by 0.31 dB between the
  cuts today as well.
- `tables/report_ends_recordings.txt` has the level differences per recording and the last point.
- Every other point: on the two records' files, the middle of the frequencies of a bass point's
  slices is within 0.05 of a step of the point at the median (0.15 of a step at most). That is
  why only a sweep's two end points are touched.

### 4.6 What plotting a point where it was measured does everywhere a frequency is used

Found by reading the code and then trying each piece on full recordings of STR 100, TRS-1007 and
TRS-1005 (`ends_use.py`, `ends_use_csv.mjs`). It was not tried in the running page, which needs a
file picked by hand.

**Needs a change (made in patches 3b and 4):**

- *The CSV from Standard and Advanced* (`csv_text`) wrote the frequency cut to a whole number:
  41.56 became 41. A frequency that is not whole now keeps two decimals. Every other row is as
  before.
- *Explorer's comparison CSV* (`spa/src/plot/comparison.js`). Two curves' first points each get
  a row of their own, with a blank in the other's column. The page's code rounded the frequency,
  which would have labeled both rows "42". Patch 4 writes two decimals.
- *The missing-points check* (`gaps`). It reported a gap that is not there when a first point
  landed just under its usual frequency (19.9 or 49.9 Hz) or a last point just over (20,010.5 Hz).
  It now allows one and a half steps where an end point is concerned. Tried on 13 made-up lists
  and on the recordings: no false gap, and every real gap still found.

**Changes by itself; nothing breaks:**

- *A record's own correction* (STR 100's) is applied at the frequency plotted.
- *The "+/−" figures* change where the first point was the highest or lowest (STR 100).
- *The plot's left edge* moves a little: from 29.3 to 30.5 Hz on STR 100, 14.2 to 15.8 Hz on
  TRS-1007.
- *Crosstalk and the harmonics* read from the same slices move to the same frequency. On a sweep
  from 20 Hz the harmonics start at 35 Hz and are untouched.
- *The points beside the two ends* move through smoothing: the second point by up to 0.016 dB on
  the recordings, and no point to 20 kHz by more than 0.05 dB (0 of 6,055 in the curve check).
- *The curve check* lists each first and last point as "saved no point, now a point". A new saved
  set would be needed after adoption. The records check and the image check pass.

**Untouched:** RIAA (applied to the audio before the analysis); normalizing (the level taken off
is the same to 0.001 dB, also on TRS-1005 where the first point is at 1,024.87 Hz); smoothing,
which already works on unevenly spaced points; all three plot styles and the comparison image.

**Not changed, left as a decision:**

- *Explorer's normalize mark on TRS-1005 and XG-7002.* Their sweep starts at 1 kHz, so the first
  point lands at 1,015 to 1,027 Hz. The page's plot draws the mark only inside the curves' range
  (`ComparisonPlot.jsx`, `inRange`), so with only such curves shown the mark at 1,000 Hz would
  not be drawn. Read from the code, not tried. The engine's own image still draws it.
- *The ragged end of the 50 kHz records.* On TRS-1005 at 46.6 kHz, 23 dB down, the point beside
  the last one moves 1.5 dB through smoothing when the last point's frequency moves. Two cuts
  already differ by 1.4 dB there.

---

## 5. Round three: faster sweeps, linear sweeps, sweeps going down

"The fixes" here are patches 1 and 2 together (the rumble search and the speed correction), with
no change to the first point. All sweeps are made-up, 20 Hz to 20 kHz, "shaped". Each curve's
first two and last two points are left out. Each sweep was run twice: as the finder found it, and
"handed" to the analysis with its true start, end and track, to tell the finder and the slicing
apart.

### 5.1 The finder's limits

| Octaves a second | The sweep lasts | Found |
|---|---|---|
| 0.2, 1.0, 1.5, 2.0 | 50 to 5 s | Yes, every run, with and without noise |
| 2.5, 3, 4, 6 | 4 to 1.7 s | No: "No sweep was found in this file" |

Two rules in the finder set that limit, and the fixes do not touch either:

- A tone may move at most 0.12 octave between two readings 50 ms apart (`TRACK_LINK_OCTAVES`,
  `TRACK_FRAME_S`). That is 2.4 octaves a second.
- A sweep must last 3 seconds (`SWEEP_MIN_S`). Ten octaves at 4 octaves a second last 2.5.

With rumble before a fast sweep, the finder also puts its start too early: 0.6 to 2.2 s early at
1 and 2 octaves a second (10 s of quiet groove before the sweep), with the first frequency
reported as 4 to 8 Hz. At 0.2 octave a second the start is right to 0.02 s. The curves are little
changed by it (the first point within 0.25 dB, as it is anyway); at 2 octaves a second the 20 Hz
point is usually missing.

### 5.2 The response

As Standard draws it, with TRS-1007's noise, three runs. Worst error in dB, today → the fixes; in
brackets, points over 0.05 dB of the points there.

| Octaves a second | 20–45 Hz | 50–90 Hz | 100–980 Hz | 1–10 kHz | 10–20 kHz |
|---|---|---|---|---|---|
| 0.2 | +0.03 → +0.03 | +0.02 → +0.02 | 0.00 → 0.00 | 0.00 → 0.00 | +0.01 → +0.01 |
| 1.0 | +0.05 (1 of 12) → +0.03 (0) | −0.02 → −0.01 | +0.07 (10 of 135) → −0.01 (0) | −0.02 → −0.01 | +0.04 → −0.02 |
| 1.5 | +0.10 (8 of 12) → +0.08 (2) | −0.02 → +0.03 | +0.15 (51 of 135) → +0.03 (0) | −0.03 → +0.02 | +0.11 (96 of 294) → +0.03 (0) |
| 2.0 | +0.14 (7 of 9) → −0.07 (1) | −0.04 → +0.02 | +0.24 (67 of 135) → +0.06 (4) | −0.04 → +0.02 | +0.14 (173 of 294) → +0.03 (0) |

Without noise the figures are the same to 0.02 dB.

Handed straight to the analysis, to see what the slicing would do if the finder found the sweep:

| Octaves a second | 20–45 Hz | 100–980 Hz | 1–10 kHz | 10–20 kHz |
|---|---|---|---|---|
| 2.5 | +0.20 → +0.08 | +0.30 (81 of 135) → −0.08 (12) | −0.06 (13 of 270) → +0.02 (0) | +0.22 (234 of 291) → +0.04 (0) |
| 3.0 | +0.25 → −0.09 | +0.47 (83 of 132) → −0.13 (38) | −0.06 (39 of 270) → +0.03 (0) | +0.33 (286 of 288) → +0.09 (50) |
| 4.0 | +0.42 → +0.17 | +0.60 (89 of 120) → −0.15 (73) | +0.12 (88 of 270) → +0.06 (63) | +0.42 (264 of 264) → +0.14 (155) |
| 6.0 | +0.56 → +0.08 | +0.70 (81 of 99) → −0.23 (57) | +0.31 (177 of 270) → −1.58 (127) | +0.69 (189 of 189) → +0.19 (84) |

- Today's engine goes over the line from about 1 octave a second, first between 100 and 980 Hz
  (50 ms slices) and then at the top (10 ms slices at 10 to 20 kHz).
- The speed correction carries the response to about 2.5 octaves a second. By 4 it is over the
  line in every region and points start to go missing (120 of 135 left between 100 and 980 Hz).

### 5.3 The 2nd and 3rd harmonic

Without noise, as analyzed. Worst error in dB, today → the fixes. No point is over 1 dB in either
engine up to 2 octaves a second.

| Curve | Octaves a second | 20–45 Hz | 50–90 Hz | 100–980 Hz | 1–10 kHz | 10–20 kHz |
|---|---|---|---|---|---|---|
| 2nd | 0.2 | +0.01 → 0.00 | +0.01 → 0.00 | +0.01 → 0.00 | 0.00 → 0.00 | +0.01 → 0.00 |
| 2nd | 1.0 | +0.17 → +0.02 | +0.21 → −0.02 | +0.28 → −0.06 | +0.05 → −0.01 | +0.18 → +0.03 |
| 2nd | 1.5 | +0.32 → +0.04 | +0.40 → +0.06 | +0.54 → −0.13 | +0.10 → −0.01 | +0.38 → −0.14 |
| 2nd | 2.0 | +0.43 → 0.00 | +0.59 → −0.02 | +0.68 → −0.24 | +0.15 → −0.02 | +0.54 → −0.14 |
| 3rd | 0.2 | +0.02 → 0.00 | +0.02 → −0.01 | +0.03 → 0.00 | +0.01 → 0.00 | +0.01 → 0.00 |
| 3rd | 1.0 | +0.25 → −0.03 | +0.43 → −0.09 | +0.49 → −0.10 | +0.11 → +0.01 | +0.21 → −0.02 |
| 3rd | 1.5 | +0.53 → +0.03 | +0.63 → −0.03 | +0.77 → +0.14 | +0.20 → +0.02 | +0.45 → −0.16 |
| 3rd | 2.0 | +0.60 → −0.02 | +0.47 → −0.18 | +0.77 → −0.20 | +0.36 → −0.08 | +0.56 → −0.14 |

- At the fastest the correction takes off slightly too much (−0.14 to −0.24 dB).
- Handed to the analysis at 3 and 4 octaves a second: today +0.8 to +0.9 dB, the fixes −0.2 to
  −0.4 dB, and at 4 the first points over 1 dB appear with the fixes (3rd harmonic, 50 to 980 Hz).

With TRS-1007's noise:

- *2nd harmonic (made 30 dB down):* today up to +0.87 dB (1.5 octaves a second, 100 to 980 Hz);
  with the fixes within 0.6 dB. No point over 1 dB in either.
- *3rd harmonic (made 45 dB down):* noise alone already puts 6 of 270 points over 1 dB between 1
  and 10 kHz at 0.2 octave a second, in both engines. The fixes help where speed is the cause:

| Octaves a second | 100–980 Hz, points over 1 dB of 135: today → the fixes | 1–10 kHz, of 270 |
|---|---|---|
| 1.0 | 3 → 5 | 15 → 14 |
| 1.5 | 14 → 4 | 18 → 14 |
| 2.0 | 31 → 8 | 22 → 21 |

Crosstalk: within 0.3 dB in both engines up to 1.5 octaves a second, and no point over 1 dB at
any speed that was found.

### 5.4 Linear sweeps

The finder finds every one. Today's engine, as found; the fixes give the same response to 0.02 dB.

| Sweep | The finder's first frequency | Below 100 Hz | 100–980 Hz | 1 kHz up |
|---|---|---|---|---|
| 20 s (999 Hz a second) | 82 Hz | no points | all 44 points +0.15 dB high | within 0.03 dB |
| 50 s (400 Hz a second) | 25 to 30 Hz | no points | within 0.03 dB, 40 of 45 points | within 0.01 dB |
| 100 s (200 Hz a second) | 20 Hz | no points | within 0.01 dB, 43 to 45 of 45 | within 0.01 dB |
| 200 s (100 Hz a second) | 17 Hz | 1 of 6 points, and 3 to 5 of 5 | within 0.01 dB | within 0.01 dB |

The harmonics are right from 1 kHz up (0.01 dB without noise). Between 100 and 980 Hz they read
up to 0.1 dB (2nd) and 0.2 dB (3rd) high on the 50 to 200 s sweeps, and 0.5 and 0.8 dB high on
the 20 s sweep. The fixes take a little off that; nothing more.

**Why there is nothing below 100 Hz.** It is the slicing, and behind that the sweep itself. The
finder is the cause only on the 20 s sweep, which it starts at 82 Hz.

- The engine reads right where the tone crosses about one line of a slice, or less, while the
  slice lasts. Below 1 kHz the slices are 50 to 200 ms long, made for a tone that lingers in the
  bass. A linear sweep races through it. Lines crossed during one slice:

| Slice | 20 s sweep | 50 s | 100 s | 200 s |
|---|---|---|---|---|
| 200 ms (20–45 Hz) | 40 | 16 | 8 | 4 |
| 100 ms (50–90 Hz) | 10 | 4 | 2 | 1 |
| 50 ms (100–980 Hz) | 2.5 | 1 | 0.5 | 0.25 |
| 10 ms (1 kHz up) | 0.1 | 0.04 | 0.02 | 0.01 |

- The whole stretch from 20 to 100 Hz lasts 0.08 s of a 20 s sweep and 0.4 s of a 100 s sweep:
  barely one bass slice.

**What reading them would take (not tried).** One slice length chosen from the sweep's speed in
Hz a second (about one over the square root of that speed: 32 ms for the 20 s sweep, 71 ms for
the 100 s one), and points only as close together as such slices can tell apart: for the 100 s
sweep, points about 14 Hz apart starting near 60 to 100 Hz. That is a second table of bands and
point frequencies for such sweeps, so a rework of the measuring method. Even then a linear sweep
has little to give below about 100 Hz, because it spends almost no time there.

### 5.5 Sweeps going down

The same made-up sweeps played backward, at 0.2, 1 and 2 octaves a second: found, and read like
the upward ones in both engines. The fixes help them the same way (`tables/report_fast_down.txt`).

---

## 6. The harmonics from 1 kHz up

Harmonic curves below a 1 kHz fundamental are of little interest. So this is the harmonic
finding that counts: the worst error of a harmonic point whose fundamental is at 1 kHz
or above, without noise, today → with the speed correction.

| Octaves a second | 2nd, 1–10 kHz | 2nd, 10–20 kHz | 3rd, 1–10 kHz | 3rd, 10 kHz up |
|---|---|---|---|---|
| 0.14 and 0.2 (most records) | 0.005 → 0.006 | see below | 0.006 → 0.004 | 0.012 → 0.003 |
| 0.35 | 0.007 → 0.008 | | 0.016 → 0.004 | 0.033 → 0.005 |
| 0.7 (QR 2010) | 0.022 → 0.015 | 0.094 → 0.017 | 0.058 → 0.008 | 0.113 → 0.022 |
| 1.0 | 0.041 → 0.022 | 0.207 → 0.034 | 0.108 → 0.017 | 0.233 → 0.030 |
| 1.5 | 0.10 → 0.01 | 0.38 → 0.14 | 0.20 → 0.02 | 0.45 → 0.16 |
| 2.0 | 0.15 → 0.02 | 0.54 → 0.14 | 0.36 → 0.08 | 0.56 → 0.14 |

- Rows to 1.0 are round one's (2nd as Standard draws it, 3rd as analyzed); 1.5 and 2.0 are round
  three's (both as analyzed). The 3rd harmonic stops at 16 kHz at a 96 kHz rate.
- The 2nd harmonic's 10 to 20 kHz figure at the slow speeds is its last point (+0.05 dB at
  20 kHz today), which is the first-and-last-point matter of section 4, not speed.
- With a real record's noise the harmonic curves from 1 kHz up are set by the noise, not by the
  slicing, in both engines: with TRS-1007's noise the 3rd harmonic (made 45 dB down) reads up to
  1.5 dB high near 4 kHz at 0.14 octave a second and 2.4 dB at 1.0, with or without the fixes.

So from 1 kHz up, today's harmonics are within 0.03 dB of the truth on every record but QR 2010,
within 0.12 dB on QR 2010, and within 0.25 dB up to 1 octave a second. The speed correction
matters only beyond that.

---

## 7. Run time in Pyodide

One sweep's analysis in Pyodide 0.28.1, the median of 21 rounds with the engines taken in turn,
with the page in view. Made-up sweeps as long as the records' own.

Round one (the three changes of section 3.7, and the prototype with slices twice as long in the bass):

| Sweep | Today | The three changes | The prototype |
|---|---|---|---|
| 65 s, 40 Hz–20 kHz at 0.14 (as STR 100) | 603.6 ms | 604.8 ms | 594.8 ms |
| 50 s, 20 Hz–20 kHz at 0.2 (as TRS-1007) | 471.0 ms | 471.7 ms | 467.0 ms |
| 17 s, 20 Hz–45 kHz at 0.67 (as QR 2010) | 186.9 ms | 188.0 ms | 189.1 ms |

Round two:

| Sweep | Today | Rumble + speed | + slope | + where measured | Where measured alone |
|---|---|---|---|---|---|
| As STR 100 | 618.8 ms | 616.1 | 623.1 | 622.8 | 622.8 |
| As TRS-1007 | 470.3 ms | 469.1 | 472.7 | 471.4 | 477.4 |
| As QR 2010 | 189.4 ms | 192.8 | 191.3 | 191.8 | 189.7 |

- Today's own rounds ran from 600 to 636 ms on the first sweep. Every version is inside that
  scatter. None is slower in a way a person could notice.
- The first build of the round-one changes was 0.8% slower: the speed correction was worked out
  for every slice. Worked out for every point it gives the same result to 0.003 dB. A difference
  of a few milliseconds, or anything inside the timing's own scatter, is not counted as a slowdown.
- The where-measured version that was timed kept the phase of every slice; the one in patch 3b
  keeps only the spectrum's value on each slice's strongest line. It was not timed again.

---

## 8. Tried and dropped

All from round one's prototype (`make_proto.py`; the tag is the name of the saved result).

| Tried | Tag | Result | Why dropped |
|---|---|---|---|
| Half-length slices at the top of a fast sweep | D | The same error as the speed correction alone; 11 gaps where that had none | No gain, more gaps |
| Filing each slice by the finder's track, not by its own strongest line | T0, T1 | Points over the line in 20–45 Hz between two cuts fall from 23 to 9; but one real QR 2010 point went off by 18.7 dB and a made-up one by 67 dB | The track is wrong at the top end of real sweeps |
| Points every 2.5 Hz at the bottom | G | Worse under heavy rumble: 0.035 dB against 0.029 typical | No gain, and points move |
| Bands starting on higher lines | H | 50 to 90 Hz slightly better, nothing else | Not worth moving points |
| Slices twice as long in the bass on slow sweeps | C, F | Section 3.10 | A modest gain for points that move |
| The speed correction worked out per slice, not per point | | The same result to 0.003 dB, 0.8% slower | Per point is enough |
| First build of "level moved along the slope" | E | Failed on STR 100-like sweeps and gave −1 dB at 21.9 kHz where the track was wrong | Limits were added: section "3a" in `CHANGES.md` |
| The first point's frequency from the track, or from one slice by itself | | Section 4.2 | Wrong at a sweep's end, or leaning low under rumble |

The other tags: `today`; A (the rumble search alone); B (A and the speed correction);
`branch` (the three changes of section 3.7).

---

## 9. A correction to round one

Round one reported a "finder oddity" on made-up sweeps: with strong rumble before the sweep the
finder sometimes put the sweep's start at the file's first sample, 2 seconds early, and the 20 Hz
point was then off by 1.5 dB or more.

That came from the made-up files having only 2 seconds before the sweep. The finder's scan for a
sweep's start runs on through rumble for a while, and when it reaches the file's edge the sweep
takes the file's first sample. With 10 seconds of quiet groove before the sweep the start is
right at 0.2 octave a second (to 0.02 s in four runs) and the 20 Hz point is as in the tables.
At 1 and 2 octaves a second the start is still 0.6 to 2.2 s early (section 5.1). None of the 13
recordings showed either.

One made-up 45 kHz sweep with QR 2010's noise was also ended at 23.5 kHz by the finder; that was
not followed up.

---

## 10. Not done, and things seen and not followed up

**Not done:**

- Nothing was tried in the running page. The engine's own calls and the page's CSV code were
  tried piece by piece.
- No truth exists for a real recording. The first-point sizes rest on made-up sweeps, plus the
  real slices' own levels, which rise as the made-up ones do.
- The made-up noise has each record's own spectrum but is steady; real rumble comes in bursts.
- Rounds one and three are at 96 kHz only. Round two has rows at 176.4 and 192 kHz.
- The curve check's set of cut files was not run (the list of those files was not at hand); 60
  other files of the two most-used records were run in its place.
- No real recording is faster than 0.67 octave a second, so everything in round three is made-up.
- Fast sweeps at other sample rates; sweeps over only part of the range.
- The rumble search by itself on fast sweeps. Its case is a weak tone under loud rumble, as at
  QR 2010's top.
- Slices set from a linear sweep's speed (section 5.4).
- `ENGINE.md`, `README.md` and the other docs were not updated for any change.

**Seen and not followed up:**

- **Rumble pushes bass levels up.** On a made-up TRS-1007-like sweep with that record's noise,
  the first point reads about 0.14 dB above the truth at the true middle of its slices, and the
  next point 0.04 to 0.09 dB. With the rumble 10 dB lower it is 0.04 dB. It is there today and
  under every change. The likely cause is the filing by strongest line: a slice taken while the
  tone is near the border between two points is filed at the one the rumble happened to add to,
  so each point keeps the slices that read high. With noise, slices of the tone up to 23.9 Hz
  were filed at 20 Hz; without, up to 22.8. Not pinned down.
- **The finder's start on fast sweeps** (section 5.1).
- **The 50 Hz point** read 0.11 dB low in one made-up STR 100-like sweep with noise, in every
  engine. Not looked at.
- **The finder's track at the end of real sweeps** runs past where the tone is (section 4.2). The
  speed correction only uses how fast the track moves, which is not affected; anything that
  wanted the tone's frequency at a moment near a sweep's end from the track would be.
