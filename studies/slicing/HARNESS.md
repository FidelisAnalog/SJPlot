# The slicing study: the test harness

The scripts in `harness/` made every figure in `FINDINGS.md`. They run from that folder. Nothing
they write is tracked: engines go to `harness/work/`, results to `harness/out/`.

## What it needs

- Python 3 with what the engine needs: numpy, scipy, matplotlib.
- The repository's history has to hold commit `a7bd1b0`: the engines are built from it.
- For anything with a record's noise or a real recording: the folder the recordings are in, given
  in the environment variable `SJPLOT_RECORDINGS`. It is only read. The full recordings are the 13
  that `tests/check_curves.py` names.
- For the page's CSV check: node.
- For the timing pages: a browser, and a network connection (Pyodide 0.28.1 is loaded from its CDN).

## The quick start

    cd studies/slicing/harness
    python3 build_engines.py          # every engine the study compared, from a7bd1b0 and the patches
    python3 quick_check.py            # one made-up sweep, no noise, through all of them; needs no recording
    python3 quick_check.py 1.5        # the same at 1.5 octaves a second

`build_engines.py` is also the check that every patch still applies: it stops if one does not.
`quick_check.py` prints, per engine, the first and last point and the worst error between.

Everything with noise needs the noise's spectrum first, which is taken from a recording:

    export SJPLOT_RECORDINGS=/path/to/the/recordings
    python3 survey.py                 # the 13 recordings; or  python3 survey.py TRS1007 STR100
    python3 make_ends.py              # the adjustable engine for round two
    python3 make_proto.py             # the adjustable engine for round one

## The engines

`build_engines.py` writes these to `work/`. `benchlib.engine_path("fixes")` is `work/SJPlot_fixes.py`.

| Name | Patches | Called in the tables |
|---|---|---|
| `today` | none: the engine at `a7bd1b0` | today |
| `rumble` | 1 | A (from the prototype) |
| `fixes` | 1 + 2 | fixes; B (from the prototype) |
| `slope` | 1 + 2 + 3a | branch |
| `measured` | 1 + 2 + 3b | + real frequency |
| `left_out` | 1 + 2 + 3c | |
| `speed_alone`, `measured_alone`, `left_out_alone` | the `alone/` patches | real frequency alone |
| `ends` | built by `make_ends.py` from `slope` | `as_filed`, `moved`, `real:…`, `left_out` |
| `proto` | built by `make_proto.py` from `today` | C, D, E, F, G, H, T0, T1 |

A script that takes an engine takes it as a path, or from the environment variable `SJ_ENGINE`;
with neither it uses `today`.

## How the made-up sweeps are made (`benchlib.py`)

`make_sweep(speed, first, last, response, noise, Fs, lead_s, tail_s, seed, linear)` returns a
stereo file's worth of samples with what is true about it.

- **The tone.** A logarithmic sweep from `first` to `last` Hz at `speed` octaves a second, with an
  exact phase, in channel 0; with `linear` set, a linear sweep at that many Hz a second. Its
  amplitude is 0.25 where the response is 0 dB.
- **The response** (`RESPONSES`): `flat`; `shaped`, a bass rise of 3 dB at 20 Hz gone by 100 Hz
  and a treble peak of 8 dB at 14 kHz falling above it. `first_point.py` adds `str100` (level
  rising 6.02 dB an octave from 40 to 500 Hz, as that record is recorded without RIAA; the
  record's own correction then makes it flat) and `trs1007` (10·log10(1 + (26/f)²): +4.3 dB at
  20 Hz, +3.2 at 25, +1.3 at 45, about 3.5 dB an octave between 20 and 25 Hz).
- **Harmonics.** A 2nd harmonic 30 dB down and a 3rd 45 dB down, each only while it is below 0.47
  of the sample rate. Nothing is counted as true about a harmonic above 0.46 of the rate.
- **Crosstalk.** The tone in channel 1, 30 dB down at 1 kHz, rising smoothly to about 20 dB down
  at 20 Hz and 20 kHz.
- **Before and after.** `lead_s` and `tail_s` seconds, 2 by default, holding only the noise.
  Section 9 of `FINDINGS.md` says why 2 seconds before a sweep is too little for some questions;
  `fast_start.py` uses 10.
- **Noise.** `floor_noise()` is white noise 90 dB below the tone ("no noise": a file that is not
  digital silence). `noise_from_psd(out/rec_NAME.npz)` is noise with the spectrum of a real
  recording's quietest 4 seconds outside its sweeps, each channel with its own random phases, at
  the level it had against that recording's tone at 1 kHz. `seed` picks the noise.

**The noise spectra are not in the repository.** They are measured from recordings, and the
repository keeps measurements of real cartridges out. `survey.py` makes them again: it finds the
quietest 4 seconds of each recording outside its sweeps and saves the spectrum (Welch, 2-second
pieces) in `out/rec_NAME.npz` as `quiet_freq` and `quiet_psd`. The study used TRS-1007's,
STR 100's, XG-7005's (the heaviest rumble) and QR 2010's. Another recording of the same record
gives a somewhat different spectrum, so figures with noise will come out close to the tables, not
identical.

## How a sweep is scored (`benchlib.py`)

- `run(engine, made)` puts the made-up file through `extract_sweeps`, `analyze_sweep` and
  `trim_smooth_normalize`, as a file goes through the engine.
- `score(engine, made, result)` gives, per curve and point by point, `raw` (as analyzed, against
  the absolute truth) and `std` (as the Standard plot draws it: smoothed, 0 dB at 1 kHz, against
  the truth put through the same smoothing and set to 0 dB at 1 kHz).
- `by_region` turns that into points, points over the line, and the worst error with its
  frequency, for each of `REGIONS`.
- The first-point scripts compare with the plain truth at the plotted frequency, since smoothing
  leaves a curve's two end points as they are.

Section 2 of `FINDINGS.md` has the definitions the tables use.

## The scripts, round by round

Each has its usage at its top. `TAG` names the saved result.

### Round one

| Script | What it does | Needs |
|---|---|---|
| `survey.py [NAME ...]` | The 13 recordings (or the named ones) through an engine: each sweep's track, its curves, a second cut 31.25 ms later, every slice's row per band and which were kept, and the quiet groove's spectrum. Writes `out/rec_NAME.json` and `.npz`; with `SJ_TAG=X`, to `out/X/`. | recordings |
| `bench_score.py TAG [ENGINE]` | 288 made-up sweeps: 5 speeds (0.14 to 1.0) × 4 start frequencies × 2 responses × (no noise; TRS-1007's and XG-7005's noise, 3 seeds each), plus 20 Hz to 45 kHz at 0.7 with QR 2010's noise. Writes `out/bench_TAG.pkl`. | `survey.py` |
| `bench_table.py TAG [curve] [std\|raw]` | One engine's table: worst error by speed and region. | `bench_score.py` |
| `bench_compare.py [-c curve] [-k std\|raw] [-rms] TAG TAG ...` | Engines side by side. | `bench_score.py` |
| `first_point.py TAG` | A sweep's first point on made-up sweeps like the two most-used records (round one's version; engine from `SJ_ENGINE`). | `survey.py` |
| `rec_speed.py`, `rec_quiet.py` | Each recording's sweep speed by frequency; where its quiet stretch is and how loud. | `survey.py` |
| `rec_gaps.py`, `rec_fate.py NAME sweep band lowHz highHz` | Each recording's gaps, and what became of every slice taken while the tone crossed one. | `survey.py` |
| `rec_twocut.py [folder] [-each]` | The two-cut test by region. | `survey.py` |
| `rec_scatter.py [folder]` | The slices behind each bass point: how many, how far they scatter. | `survey.py` |
| `rec_diff.py TAG [-all]` | What an engine moves on the 13 recordings against `today`. | `survey.py` twice |
| `cutfiles.py [how many]` | 60 other files of STR 100 and TRS-1007, `today` against `slope`. | recordings |
| `orto.py FILE.wav ...` | Ortofon (flokason) recordings: recording type, speed, two cuts, gaps. | recordings |
| `make_proto.py`, `cand.sh TAG 'JSON'` | The prototype, and the bench plus the recordings through it with the given switches (`CHANGES.md` lists them). | recordings |

To score an engine the way round one did:

    python3 bench_score.py today
    python3 bench_score.py branch work/SJPlot_slope.py
    python3 bench_compare.py today branch                 # add  -c h2  or  -c h3 -k raw
    SJ_TAG=branch SJ_ENGINE=work/SJPlot_slope.py python3 survey.py
    python3 rec_diff.py branch
    python3 rec_twocut.py out/branch -each

The prototype's tags, with the switches each was run with:

| Tag | Switches |
|---|---|
| A | `{"search_low": true}` |
| B | `{"search_low": true, "speed_correct": true}` |
| C | `{"search_low": true, "speed_correct": true, "slow_m": 1.5}` |
| D | `{"search_low": true, "speed_correct": true, "slow_m": 1.5, "fast_m": 1.0}` |
| E | `{"search_low": true, "speed_correct": true, "at_frequency": true}` |
| F | `{"search_low": true, "speed_correct": true, "at_frequency": true, "slow_m": 1.5}` |
| G | E's switches and another table of bands: the file `opts_G.json` |
| H | E's switches and another table of bands: the file `opts_H.json` |
| T0 | `{"file_by_track": true, "track_reach": 0, "speed_correct": true, "at_frequency": true}` |
| T1 | `{"file_by_track": true, "track_reach": 1, "speed_correct": true, "at_frequency": true}` |

The two band tables, as `opts_G.json` and `opts_H.json` in `harness/` hold them (the top band,
1 kHz up in 100 Hz steps, is today's in both):

| Tag | What it tries | Bands below 1 kHz |
|---|---|---|
| G | Points every 2.5 Hz at the bottom | 20 to 47.5 Hz in 2.5 Hz steps; 50 to 95 Hz in 5 Hz steps; 100 to 980 Hz in 20 Hz steps |
| H | Bands starting on higher lines | 20 to 65 Hz in 5 Hz steps; 70 to 190 Hz in 10 Hz steps; 200 to 980 Hz in 20 Hz steps |

To run one again:

    ./cand.sh G "$(cat opts_G.json)"

`make_proto.py` shows what each switch takes.

### Round two

| Script | What it does | Needs |
|---|---|---|
| `make_ends.py` | Builds `work/SJPlot_ends.py`: the slope version with `END_MODE` set to `as_filed`, `moved`, `real` or `left_out`, and `REAL_FROM` to `T1`, `T2`, `T3` (the track: averaged by octaves, plainly, weighted by level), `S` (the two lines beside), `D` (the phase inside one slice) or `P` (the phase from slice to slice). One walk over a sweep serves every mode. Each measurement carries `"ends"`: every reading for its two end points. | `build_engines.py` |
| `ends_made.py TAG [rates]` | Made-up sweeps like the two records (4 start frequencies each, 5 seeds), and sweeps with a falling treble for the last point; every way from the same sweep. `rates` such as `176400,192000`. Writes `out/ends_made_TAG.pkl`. | `survey.py`, `make_ends.py` |
| `ends_table.py TAG`, `ends_report.py TAG` | The long table, and the short one that `FINDINGS.md` uses. | `ends_made.py` |
| `ends_rec.py TAG [how many others]` | The 13 recordings and 60 other files of the two records, two cuts each, every way. Writes `out/ends_rec_TAG.pkl`. | recordings, `make_ends.py` |
| `ends_rec_table.py TAG` | Its tables. | `ends_rec.py` |
| `ends_bias.py` | The TRS-1007-like sweep with its noise at 0, −10 and −20 dB: that the rumble is what pushes the first bass point up. | `survey.py`, `make_ends.py` |
| `ends_final.py ENGINE` | A finished engine file against the adjustable one's `real:P`, on the made-up sweeps. | `ends_made.py v3` |
| `ends_use.py` | The CSV, all the plots, the comparison image, normalizing and the missing-points check with a point at an odd frequency, on three recordings. Prints absolute levels of those recordings: keep its output out of the repository. | recordings |
| `node ends_use_csv.mjs` | The page's Explorer CSV code, as it is and with patch 4, on left and right curves whose first points differ. | `ends_use.py` |

### Round three

| Script | What it does | Needs |
|---|---|---|
| `fast.py TAG` | Logarithmic sweeps at 0.2 to 6 octaves a second, linear sweeps of 20 to 200 s, and three sweeps played backward; `today` against `fixes`; each as the finder finds it and handed to the analysis with its true start, end and track. Writes `out/fast_TAG.pkl`. | `survey.py` |
| `fast_table.py TAG finder\|log\|linear\|down [as_found\|handed]` | Its tables. | `fast.py` |
| `fast_start.py` | Where the finder puts a fast sweep's start with 2 s and with 10 s of quiet groove before it. | `survey.py` |

## The repository's own checks

Run against an engine with a change applied, in a working copy that has it:

    python3 tests/check_records.py
    python3 tests/check_curves.py save    RECORDINGS --baseline SOMEWHERE     # once, at a7bd1b0
    python3 tests/check_curves.py compare RECORDINGS --baseline SOMEWHERE --kind recording --over 0.05
    python3 tests/check_images.py compare --reference SOMEWHERE_ELSE

The curve check's saved set has to come from the engine as it stands before the change, and is
kept outside the repository. Its output lists absolute levels of recordings.

## Timing in Pyodide

`pyodide/round1.html` and `pyodide/round2.html` time one sweep's analysis in the browser, as the
page runs the engine. They take the engines from `work/`.

    python3 build_engines.py && python3 make_proto.py
    python3 -m http.server 8766 --directory .            # in harness/
    # open  http://localhost:8766/pyodide/round2.html?rounds=21

- Each page makes three sweeps as long as the records' own (65 s at 0.14 octave a second, 50 s at
  0.2, 17 s at 0.67 to 45 kHz), finds each once, then analyzes it `rounds` times with each engine,
  taking the engines in turn so that a drift in the browser's speed falls on all alike. It prints
  the median, the fastest and the slowest.
- `round2.html` also times the finishing step (trim, smooth, normalize, the missing-points check
  and the CSV).
- Keep the page in view while it runs: a browser slows a page it is not showing. The page is
  blocked while Python works and shows nothing until a sweep is done; 21 rounds take about four
  minutes.
- The spread between the fastest and slowest round of one engine is about 6%. A difference
  smaller than that is not a difference.

## What was checked from this folder

On 2026-12-15, after the scripts were moved here and their paths made relative:
`build_engines.py` (all nine engines built, and `slope` and `measured` identical to the two study
branches' engine files), `make_ends.py`, `make_proto.py`, `quick_check.py` at 0.2 and 1.5 octaves
a second, `survey.py TRS1007 STR100`, `ends_bias.py` and `rec_twocut.py`. The other scripts were
moved with the same changes of path and were not run again from here; the study itself was not
re-run.

## Left out of this folder

- The results (about 570 MB of `out/`).
- The noise spectra (see above).
- The two scripts that cut the study's second branch out of its first (`split_branch.py`,
  `add_real.py`): the patches are what they produced.
- A default list of Ortofon recordings in `orto.py`, and anything else that named a person's own
  recording.
