# The slicing study: the tables as text

What the harness's table scripts printed, as they were. `FINDINGS.md` gives the figures that
matter in tables of its own; these are the full versions behind them. `HARNESS.md` says how each
is made.

The names the tables use for the engines:

| In the table | Is |
|---|---|
| `today` | The engine at `a7bd1b0`. |
| `branch` | Patches 1 + 2 + 3a: the rumble search, the speed correction, the first point's level moved along the slope. |
| `F` | The prototype: the same three with slices twice as long in the bass on slow sweeps. |
| `fixes` | Patches 1 + 2 only. |
| `as_filed`, `moved`, `real:T1`, `real:S`, `real:P`, `real:D`, `left_out` | The adjustable round-two engine: nothing done to the end points; the slope version; plotted where measured with the frequency from the track, from the two lines beside, from the phase slice to slice (the one built), from the phase inside one slice; left out. |

Everything is in dB unless it says Hz. `+0.044@20k` is an error of +0.044 dB at 20 kHz.

## Round one

| File | What it holds |
|---|---|
| `report_response_worst.txt` | Made-up sweeps, the response as Standard draws it: the worst error by region, for each noise and speed; a sweep's first two points apart; points over 0.05 dB; gaps. |
| `report_response_rms.txt` | The same, root mean square in place of worst. |
| `report_crosstalk_worst.txt`, `report_h2_worst.txt`, `report_h3_worst.txt` | The same for the other three curves. The 3rd harmonic is as analyzed. The "over" column still counts against 0.05 dB; the curves are judged by 1 dB. |
| `report_twocut_today.txt`, `report_twocut_branch.txt` | The 13 recordings, two cuts of each sweep: points further apart than the line, by region, for each curve, and the largest difference. |
| `report_rec_diff.txt` | What `branch` moves on the 13 recordings: points, gaps, last point, and the largest move by region. |

## Round two

| File | What it holds |
|---|---|
| `report_ends_made_96k.txt` | Made-up sweeps like the two most-used records: the first point's error for every way of handling it, where it is plotted, and the last point; then each reading of the frequency against the truth. |
| `report_ends_made_rates.txt` | The same at 176.4 and 192 kHz. |
| `report_ends_recordings.txt` | The 13 recordings: the first and last point's plotted frequency in two cuts, by each reading, and how far the level differs between the cuts for every way. Then every file of STR 100 and TRS-1007 together. Differences and frequencies only. |

## Round three

| File | What it holds |
|---|---|
| `report_fast_finder.txt` | What the finder made of each fast, linear and backward sweep: found or not, the start and end against the truth, the first and last frequency. These runs had 2 s before the sweep. |
| `report_fast_start.txt` | The finder's start with 2 s and with 10 s of quiet groove before a sweep, and the first four points' errors. |
| `report_fast_log_as_found.txt`, `report_fast_log_handed.txt` | Logarithmic sweeps at 0.2 to 6 octaves a second, `today` and `fixes`: per region the worst error, then (points over the line / points there / points a sweep could have); as the finder found them, and handed to the analysis. |
| `report_fast_linear_as_found.txt`, `report_fast_linear_handed.txt` | The same for linear sweeps; the speed column is Hz a second (999 is the 20 s sweep, 99.9 the 200 s one). |
| `report_fast_down.txt` | The same for sweeps played backward. |

## Not here

The curve check's output for each version, and the output of `harness/ends_use.py`: both list
absolute levels of real recordings. `FINDINGS.md` gives what they showed as differences
(sections 3.8, 4.4 and 4.6).
