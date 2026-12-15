# The slicing study

A study of how the engine's analysis cuts a sweep into slices: what errors and gaps that creates,
whether there is reason to change it, and whether the slicing should be set from the sweep itself.

- **Run:** 2026-12-14 and 2026-12-15, in three rounds.
- **Against:** engine 19.1.0, commit `a7bd1b0` ("Analysis: band offsets from the windows' own sums").
- **Outcome:** shelved, 2026-12-15. Nothing from it is in the engine. The matter counts as
  thoroughly evaluated; it may be taken up again later.

The code calls a slice a "window". This write-up says "slice", except where it names something
in the code.

## What is in this folder

| File or folder | What it is |
|---|---|
| `README.md` | This file: what was asked, the answers in short, what was decided and why. |
| [`FINDINGS.md`](FINDINGS.md) | Everything that was measured, round by round, with its tables. |
| [`CHANGES.md`](CHANGES.md) | The code that was shelved: what each change does, what it moves, how to apply it. |
| [`HARNESS.md`](HARNESS.md) | The test harness: how the made-up sweeps and the scoring work, and how to run every script. |
| `patches/` | A patch for every shelved change, against `a7bd1b0`. |
| `harness/` | The scripts. They run from that folder. Their results are not tracked. |
| `tables/` | The tables the scripts printed, as text. [`tables/README.md`](tables/README.md) says which is which. |

What is **not** here, on purpose: the results themselves (about 570 MB), any recording or piece of
one, and anything measured from a recording as absolute levels. The repository keeps measurements
of real cartridges out, as `tests/check_curves.py` does. Tables that list what a change *moves* on
a recording, or how far two cuts of a recording differ, are here; they hold differences only.

## What was asked

The question that started the study: investigate the slicing. What gaps and errors may it create?
Is there reason to optimize it? And if so, since sweeps run at different speeds, does it make
sense to set the slicing dynamically from what the finder knows about each sweep?

"The slicing" is how the analysis cuts a sweep into slices, measures each, and files it at a
frequency (see "How the engine slices today" in `FINDINGS.md`). What the finder knows about a
sweep is its track: where the tone was read to be, every 50 ms along the sweep.

That gave four questions:

1. What errors and gaps does the slicing create, where, and how large?
2. Is there reason to optimize?
3. Does setting the slicing from the sweep itself (slice length and so on, from the finder's track) make sense?
4. If so, what would it look like, what does it gain, and what does it cost?

The study ran in three rounds. Round one answered the four questions and built three small
changes. The other two each took up a question the round before had left open:

- **Round two: a sweep's first and last point.** Round one put the first point right by moving
  its level along the curve's slope. That changes a measured level by an estimate. The
  alternative with no estimate in it is to leave the level as read and plot the point at the
  frequency it was measured at. Round two built that, and scored it against every other way of
  handling the point, leaving it out included.
- **Round three: sweeps from other sources.** The test records do not use linear sweeps, and all
  but one are slow. So do the changes make the engine more robust for sweeps from elsewhere:
  faster ones, linear ones? Round three scored both, today's engine against the changes.

## The sizes that matter

For the response as the Standard plot draws it: 0.01 dB does not matter, 0.05 dB is the line,
0.1 dB is far too much. Crosstalk and the two harmonics are judged by 1 dB,
as `ENGINE.md` does. Throughout, a figure is given by region and by sweep speed, with the worst
point and where it is; never one number for a whole sweep.

## The answers in short

Everything here is laid out with its tables in `FINDINGS.md`.

**1. Errors and gaps.** Yes, in three places, and nowhere else that matters on the test records.

- *A sweep's first plotted point* is off by 0.3 to 0.6 dB on both of the most-used records. The
  slices averaged into it are all of the tone above the point. STR 100: the 40 Hz point reads
  about 0.3 dB high (it is really the level near 41.6 Hz). TRS-1007: the "20 Hz" point is really
  the level near 22 Hz. A sweep's last point has the same cause and is 0.02 to 0.06 dB off on a
  steeply falling treble.
- *QR 2010 only* (the one fast record, 0.67 octave a second, to 45 kHz): the response reads up to
  0.13 dB high above 30 kHz, and its gaps there are made by the slicing, not by the sweep sinking
  into noise: rumble is louder than the weak tone in a 10 ms slice, so the slice is filed at the
  rumble and thrown away.
- *20 to 45 Hz:* the slices of one point differ among themselves by 0.2 to 0.5 dB, and that is
  rumble, not the slicing. A plotted point is off by 0.01 to 0.03 dB typically.
- *Everything else:* from 50 Hz to 20 kHz at 0.14 to 0.2 octave a second, within 0.02 dB of the
  truth on made-up sweeps, and two cuts of the same real sweep never more than 0.05 dB apart from
  300 Hz to 20 kHz (two QR 2010 points at 16 kHz excepted, 0.057 dB).

**2. Reason to optimize.** Narrowly: the first point on the most-used records, and QR 2010's top.
The slice lengths themselves are not the problem.

**3. Setting the slicing from the sweep.** Using what the finder knows about the tone's speed:
yes, it works (the speed correction). Changing the slice length from it: mostly no. Slices twice
as long in the bass on slow sweeps cut the error under rumble by 25 to 45% and would let the
harmonic curves start at 20 Hz, but they move bass points by up to 0.27 dB and treat the one fast
record differently. Shorter slices at the top of a fast sweep gain nothing once the speed is
corrected for. Other point frequencies gain nothing worth moving points for.

**4. What it would look like.** Three small changes that keep every point's frequency, plus a
choice of what to do with a sweep's first and last point:

| Change | What it does on the test records |
|---|---|
| The strongest line is looked for above the rumble | QR 2010's gaps 4 to 1 (left) and 5 to 0 (right); the left curve runs to 44.3 kHz, not 39.9. STR 120's one gap goes. Nothing else changes. |
| Each point put right for the tone's speed | QR 2010's top from +0.13 to +0.03 dB (made-up). On the 0.14 to 0.2 octave-a-second records nothing moves by more than 0.02 dB. |
| The first and last point: level moved along the slope | STR 100's 40 Hz point about 0.3 dB down, TRS-1007's 20 Hz point about 0.5 dB up. An estimate. |
| The first and last point: plotted where measured | The level is kept; the point is drawn at 41.6 Hz (STR 100) or 22 Hz (TRS-1007). No estimate, but one CSV row is at an odd frequency. |
| The first and last point: left out | The curve starts at 45 Hz (STR 100) or 25 Hz (TRS-1007). The steadiest. |

**Faster and linear sweeps (round three).** The speed correction helps between about 1 and 2
octaves a second: the response from up to 0.25 dB high to within 0.07 dB, the harmonics from up
to 0.8 dB high to within 0.25 dB. Above about 2.4 octaves a second neither engine reads anything,
because the finder does not find the sweep. Linear sweeps are already read right from 1 kHz up
(from 100 Hz when the sweep lasts 50 s or more) and give nothing below 100 Hz, with or without
the fixes; reading them there would take a different table of slice lengths and point frequencies.

**Run time.** Every version timed in Pyodide is inside the timing's own scatter of today's engine
(about 1 to 4 ms on 190 to 620 ms a sweep).

## What was decided, and why

Decision, 2026-12-15: shelved, all of it. Nothing from the study goes into the engine. The study
is kept, with its harness and its code, because it may be taken up again or may help with
something else; the matter counts as thoroughly evaluated.

The reasons:

- On the fundamental (the response) there is little benefit, and a rework of the measuring
  method carries risk.
- The harmonic curves below a 1 kHz fundamental are of little interest, and from 1 kHz up
  today's engine reads them well at the test records' speeds.
- What gain there is, is for faster sweeps from other sources, not for the test records.

In more detail:

- **The response.** On the test records the gain is one point per sweep (the first), plus QR
  2010 above 30 kHz. Against that stands a change to the measuring method of a tool whose curves
  people compare with one another.
- **The harmonics.** Judged from a 1 kHz fundamental up, which is where anyone looks at them:
  today's engine is within 0.03 dB on the 0.14 to 0.2 octave-a-second records, and within 0.25 dB
  up to 1 octave a second. The speed correction only matters for sweeps faster than any test
  record but QR 2010 (see "The harmonics from 1 kHz up" in `FINDINGS.md`).
- **Other sweep sources.** The fixes do help between 1 and 2 octaves a second, do nothing for
  linear sweeps, and nothing reads above 2.4 octaves a second either way.

## If this is picked up again

- `HARNESS.md` says how to run everything. `python3 build_engines.py` in `harness/` rebuilds every
  engine the study compared from `a7bd1b0` and the patches, and stops if a patch no longer applies.
- `CHANGES.md` says which patches stack and what each needs changed beside it (the docs were never
  updated for any of them).
- The two branches the study was done on were never merged or pushed and are not kept. The patches
  rebuild their engine files exactly; `build_engines.py` was checked against both.
- The engine has moved on since `a7bd1b0`. The patches apply to that commit. On a later engine
  they are a description of what to change, and the harness says whether the change still does
  what it did.
- Things seen and not followed up are listed at the end of `FINDINGS.md`. The two most likely to
  matter for something else: rumble pushes every bass point up by 0.05 to 0.15 dB on a made-up
  sweep with TRS-1007's noise, whatever is done with the first point; and the finder puts the
  start of a fast sweep 0.6 to 2.2 s early when there is rumble before it.
