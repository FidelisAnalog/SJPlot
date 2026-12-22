# SJPlot release notes

SJPlot is at [myhi.fi/tools/sjplot](https://myhi.fi/tools/sjplot).

## 19.1.6

December 22, 2026

* The line at the foot of the page shows the SJPlot version.

## 19.1.5

December 19, 2026

* Internal changes only. Nothing looks or works differently.

## 19.1.4

December 17, 2026

* Explorer colors go by place in the list, always in the same order: the first sweep is blue, the second orange, and so on. Moving, adding or removing a file gives the colors out again from the top. Before, a sweep kept its color when its file was moved, and a new file took the first color not in use.

## 19.1.3

December 16, 2026

* Fixed: turntable rumble could spoil an XG-7001 recording. The record's bass correction also boosted the rumble below 20 Hz, where the record has nothing. With strong rumble, a sweep could be found in two pieces, and curves could have missing points. The correction now holds the rumble down, by at least 25 dB from 4.5 to 9.5 Hz. From 20 Hz up it is the same as before, to within 0.0013 dB.
* XG-7001 curves move where rumble had been spilling into them. On four recordings without RIAA, the plotted response moved by up to 0.31 dB at 20 Hz, 0.19 dB at 25 Hz, 0.07 dB from 30 Hz to 1 kHz, and 0.03 dB above that. Crosstalk moved by up to 1.5 dB, and the harmonics by up to 1.1 dB. Other records are not affected.

## 19.1.2

December 16, 2026

* The Explorer has 20 curve colors, up from 10. The first ten are as they were. A new curve takes the first color not in use.
* Removing the last file from the Explorer gives a fresh start: the colors, the zoom and a typed title are reset. The smoothing, normalization and curve choices stay.

## 19.1.1

December 15, 2026

### Test records

* New record: ИЗМ33С0327.
* New record: "Generic", for a record that is not listed. It is right for one cut with bass equalization only, as many test records are, and is plotted to 20 kHz.

### Explorer

* File cards can be reordered, by dragging the strip on the left of a card or with the arrow keys. The legend, the curves, the CSV and the downloaded image follow the order of the cards. On a touch screen, hold the strip for a moment, then drag.
* The "All files" card is now below the file cards. The arrow on its strip moves it above or below them, and the choice is remembered. It shows only when there are two files or more.
* The plot stays up when every curve is turned off. Before, the plot and the downloads disappeared.

### CSV

* Every frequency has a row, and a cell is blank where a curve has no point. Before, a frequency that no curve had a point at was left out.
* Fixed: the Explorer's CSV could show -0.00. It is now 0.00.

## 19.1.0

December 14, 2026

### New

* 176.4 and 192 kHz recordings now work with RIAA and record filters. These files used to stop with a message whenever RIAA processing or a record's own filter (XG-7001, Ortofon) was needed. They are now filtered at their own sample rate, with no resampling. The new filters follow Scott Wurcer's method (Linear Audio Vol. 10), with the treble filter matched to the RIAA curve all the way to 50 kHz.
* Missing points are identified. Where a curve has missing measured points, the plot is shaded and the line across the gap is drawn weaker, so you can tell a measured point from a line drawn between two. The Explorer's plot always shows this. The Standard and Advanced plots and the downloaded images show it only once a gap is at least twice as long as the plotted line is thick, so a gap too small to see adds no visual noise to the plot.
* Send to Explorer. A new button under a Standard or Advanced plot, next to Download Plot CSV. It puts that plot's recording into the Explorer without analyzing it again, so you can zoom, smooth and compare it with other recordings.

### Fixed

* A sweep is no longer plotted past what the file can hold. A file holds nothing above half its sample rate. Records that sweep to 50 kHz (XG-7002, STR 120), recorded at 96 kHz, had the last part of the sweep folded back down and read at the wrong frequencies, which could put points near 47 kHz off by several dB. A sweep now ends 350 Hz below half the file's sample rate: about 47.6 kHz for a 96 kHz file. A 176.4 or 192 kHz file holds the whole sweep.
* RIAA treble above 30 kHz in 96 kHz recordings. The 96 kHz RIAA treble filter was matched to the RIAA curve only up to 20 kHz. A 96 kHz recording made with RIAA of a record that sweeps to 50 kHz (TRS-1005, STR 120, XG-7002, QR 2010) read low at the top: about 0.2 dB at 40 kHz and 1 dB at 47.6 kHz. A new, longer treble filter stays within 0.003 dB of the curve from 20 Hz to 47.6 kHz. Recordings made without RIAA never used this filter and are unchanged.
* A small step between 50 and 90 Hz. The level correction between analysis bands was slightly off, so 50 to 90 Hz read about 0.013 dB high against the rest of the curve. A flat test sweep now reads level within 0.002 dB from 20 Hz to 2 kHz.

### Good to know

* Apart from the fixes above, existing results at 96 kHz and below move by 0.003 dB at most.

## 19.0.0

December 14, 2026

https://myhi.fi/tools/sjplot

sjplot.com now leads there.

### Sweeps are found automatically

* SJPlot now finds the sweeps in a file by itself. It no longer needs the record's timings, and you no longer tell it whether a file is a full recording or an already cut sweep.
* A mono file or a cut sweep now works in Standard.
* "Sweep Extraction" in Advanced and "Each file is" in the Explorer are gone, along with their saved settings.
* When a file holds more than one sweep, left and right are named by which channel carries the sweep.
* If a file holds more than two sweeps, Standard plots the first two and ignores the rest.
* A file with no sweep stops with "No sweep was found in this file."

### Steadier measurements

* A point's value no longer depends on exactly where the sweep is cut, and a tick or a dropout no longer bends a point.
* The response looks much the same. The same sweep cut two slightly different ways used to differ by up to 0.9 dB; now it is 0.2 dB at worst.
* Crosstalk and distortion gain the most. On the 2nd harmonic the same test went from 11.4 dB at worst to 1.4 dB, and on the 3rd from 5.5 dB to 2.1 dB.
* It is not slower: one 65-second sweep takes 0.58 s in the browser, against 0.70 s before.
* The Explorer analyzes two files at a time. Fifteen stereo recordings that took 37.6 s now take 20.4 s.

### Distortion curves

* The spikes at 50 and 100 Hz, and the rise toward 20 Hz, on the 2nd and 3rd harmonic are gone. They came from the analysis, not from the cartridge.
* The harmonics are now measured at 45, 50, 90, 100, 980 and 1,000 Hz. Before, those points were skipped.
* 20, 25 and 30 Hz have no harmonic point, because they cannot be read reliably. The harmonic curves start at 35 Hz.

### CSV

* Fixed: harmonic values on the wrong rows. The 2nd and 3rd harmonic columns were written from the top of the file down, so wherever a harmonic had no point, every value after it sat against the wrong frequency. Each value is now on the row of the frequency it was measured at, and the cell is blank where there is none.
* A level that rounds to zero is written 0.00, not -0.00.

### Smoothing and range

* Smoothing now acts evenly along the frequency axis. Before, one setting smoothed the bass, the midrange and the treble by different amounts. Inconsequential with the default smoothing, but important for Explorer.
* A smoothing setting now means what it usually means: 1/24 is 1/24 octave smoothing. The filter is matched to an average over a band that wide. Before, the setting labeled 1/24 acted like about 1/40 octave.
* Standard is 1/24 octave. The Explorer's choices are None, 1/24, 1/12, 1/6, 1/3 and 1/2 octave.
* What the wider 1/24 does to a Standard plot: nothing over 0.05 dB below 5 kHz; a handful of points from 5 to 10 kHz, by 0.11 dB at most; and narrow dips and peaks from 10 to 20 kHz, by 0.37 dB at most.
* Curves are cut to the start and end frequency first and smoothed after. Before, stray points outside the range (a click before the sweep, noise after it) pulled the ends of the curve: about 1 dB at 20 kHz on real recordings.
* A curve's first and last points come out of the smoothing unchanged.
* The heavier settings no longer hide everything below 1 kHz, and the "too few points" messages are gone.

### Test records

* New record: "Ortofon (flokason)", listed after TRS-1005. Its cutting error in the bass equalization is corrected automatically, for recordings made with or without RIAA. Standard plots it from 800 Hz to 20 kHz; set End Frequency in Advanced to go higher.
* New record: "CTC-300" (CBS Technology Center, Phonograph Test Record, 20 Hz to 20 kHz), listed after STR 170. With RIAA it gets the inverse treble filter, without RIAA the bass filter, and it ends at 20 kHz.
* The record list, each record's RIAA settings, its end frequency and its own correction now live in one table in the engine, so the page and the engine cannot disagree.
* A record is no longer needed to find the sweeps. It sets the RIAA processing, the record's own correction where it has one (STR 100, XG-7001, Ortofon (flokason)) and where the Standard plot ends.
* ИЗМ33С0327 is not a named record. The old script used it only to locate the sweeps, which is now automatic. Its recordings can be plotted in Advanced with the RIAA mode set by hand.

### Plots

* Three plot styles, by name: Dual Y-Axis + Zoom (the default, formerly style 4), Single Y-Axis (formerly style 1) and Dual Y-Axis (formerly style 2). Styles 3 and 5 are gone.
* Every dB range is now set from the curves, as tight as it can be with everything drawn still on the plot. Differences between two curves are as large on the image as they can be, and about the same size from one plot to the next.
* Dual axis, left scale: 2 dB over the highest response point, down to 2 dB under the lowest crosstalk point, and always down to at least -30 dB.
* Dual axis, right scale: 0 dB sits at the same height on both scales without the left scale being stretched to bring that about. Before, the left scale was stretched by 3 to 6 dB on typical recordings.
* The zoomed response plot is -5 to +5 dB. When a response passes one end, only that end moves.
* Single Y-Axis: 2 dB under the lowest point drawn to 2 dB over the highest.
* With two sweeps on a plot, both are counted when the ranges are set. Before, a second curve could run off the plot.
* Two mono files, one left and one right, now plot in Single Y-Axis.
* The Explorer's image download: the legend is under the plot, in file order, and never wider than the plot; the image shows the region that is on screen; the normalize marker no longer changes the scale; and a smoothing other than 1/24 is written beside the SJ mark.
* The stamp on a plot reads sjplot.com, the version, and the date and time.
* A plot is also produced as a vector image (SVG).

### How plots compare with 18.7

Expect small differences from plots made before. On 13 full recordings, 630 of about 6,100 plotted response points up to 20 kHz moved by more than 0.05 dB, 160 by more than 0.1 dB and 41 by more than 0.2 dB. Two thirds of them are from 10 to 20 kHz, where the wider smoothing rounds off narrow dips and peaks, by 0.55 dB at most. The two largest are the first two points of one sweep (QR 2010, left): 3.3 dB at 20 Hz and 0.76 dB at 25 Hz. With a start or end frequency set, the ends of the range differ more, which is the trimming fix above.

### Smaller changes

* A file above 96 kHz that needs RIAA or a record's own correction stops with a plain sentence.
* A downward sweep is analyzed as it is, without being turned around first.

### For developers

* `SJPlot.py` is now an importable engine: each step is its own function and nothing is kept between calls. The command line, the settings file (`SJPlot.cfg`) and writing cut sweeps to disk are removed. The last command-line version, 18.7.0, is at commit `4c8b768`.
* One call analyzes a file (`analyze_file`), one makes curves ready to draw (`trim_smooth_normalize`), and one each draws the standard plot and the comparison plot (`standard_plot`, `comparison_plot`).
* New function names throughout; a sweep, a curve and a measurement each have one described shape. `plot_style` takes a name: `dual_axis_zoom`, `single` or `dual_axis`.
* The drawing code is restructured: what every plot has is written once, and figures are made without pyplot.
* `ENGINE.md` describes every call and setting. `ClaudeAnalysis.md` is a stage-by-stage account of the processing, with every filter, window and threshold.
* The page is in `spa/` and runs the same `SJPlot.py` in the browser.

## 18.7.0

December 24, 2025. The last version of the command-line script.

* Crosstalk is read at the sweep's own frequency. Before, it was the loudest frequency in the other channel, whatever that was, so hum or rumble could be plotted as crosstalk.
* RIAA and the XG-7001 correction are applied to the whole recording before the sweeps are cut out of it, not to each cut sweep. Sweeps saved with `save_sweeps` now have them applied.
* Fixed: the XG-7001 correction stopped with an error on a file already cut to one sweep.
* The start and end of each extracted sweep are placed more accurately.

Added later, without a new version number:

* License changed from MIT to CPAL-1.0 (March 7, 2026).
* New record: SFC-TR100 (April 6, 2026).

## 18.6.7

December 24, 2025

* Fixed: a stereo file with a downward sweep had its channels swapped instead of being turned around, so the crosstalk was plotted as the response.

## 18.6.6

December 1, 2025

* Fixed: sweeps were not extracted correctly from a recording that starts partway through the first pilot tone.

## 18.6.5

December 1, 2025

* (Internal) Renamed a function. No change to the results.

## 18.6.4

November 30, 2025

* Fixed: memory use grew with every plot made in the online version.

## 18.6.3

November 30, 2025

* The normalization marker is left off the plot when the normalization frequency is outside the plotted range. The online version no longer changes the normalization frequency to fit the range.

## 18.6.1, 18.6.2

November 30, 2025

* (Internal) Logging changes.

## 18.6.0

November 30, 2025

* Plot data can be downloaded as CSV from the online version.
* In the script, `plot_data_out` writes CSV files named after the plot, instead of printing to the console. Two sweeps give an `_L` and an `_R` file.
* The response is exactly 0.00 dB at the normalization frequency. Before, it was smoothed after it was normalized, which could move it slightly.

## 18.5.1

November 29, 2025

* New record in the online version: STR 170.
* Online version: corrected the RIAA settings for TRS-1005. A recording made with RIAA gets both inverse filters (before, treble only), and one made without gets none (before, bass).
* Adjusted the sweep timings for several test records.

## 18.5.0

November 29, 2025

* New method for finding the pilot tones and the ends of the sweeps when extracting them from a recording.

## 18.4.7

November 20, 2025

* Fixed: mono files stopped with an error, since 18.4.1.
* The frequency axis fits the range plotted.
* Online version: the normalization frequency is kept within the start and end frequencies.

## 18.4.6

November 19, 2025

* The equipment and author lines sit the same distance below the plot in every plot style.

## 18.4.5

November 18, 2025

* Fixed: nothing above 20 kHz was plotted, since 18.4.1. Sweeps are plotted up to 50 kHz.
* Online version: in Standard, each test record has its own end frequency, 20 kHz or 50 kHz, which keeps noise above the sweep off the plot.
* Frequency labels are correct for any plotted range.

## 18.4.4

November 18, 2025

* Start frequency setting (`start_f`). It replaces the option to start the plot at 1 kHz (`onekfstart`).
* Fixed: the end frequency had been ignored since 18.4.1.
* Online version: Advanced has start frequency and normalization mode (relative or absolute).

## 18.4.3

November 17, 2025

Online version:

* Buttons to copy and download the plot image.
* A button to clear the second file.
* Advanced settings are remembered between visits.

## 18.4.2

November 16, 2025

* Online version: Advanced tab (beta), with a second file, sweep extraction on or off, RIAA mode, normalization and plot range.
* Fixed: the second of two files was not plotted in the online version.

## 18.4.1

November 7, 2025

* Author line, at the bottom right of the plot.
* The script and the online version now use the same `SJPlot.py`.
* Faster analysis.
* Online version: a link can open the page with a file already loaded (`?file=`), including from Dropbox.
* Online version: when an analysis fails, the recording's waveform is shown.

## 18.4.0

November 6, 2025

* First online version. SJPlot runs in the browser, with nothing to install.
* Choosing XG7001 as the test record turns on its correction.

## 18.3.9

March 4, 2025

* New record for sweep extraction: ИЗМ33С0327.

## 18.3.8

January 30, 2025

* Renamed settings: `input_file_0` and `input_file_1` are now `file_0` and `file_1`, and `info_line` is now `plot_info`.

## 18.3.7

January 19, 2025

* New records for sweep extraction: STR 120, STR 130, STR 170, QR 2009, QR 2010, XG-7001, XG-7002, XG-7005 and DIN 45543.
* Choosing STR100 as the test record turns on its correction.
* Fixed: the XG-7001 correction stopped with an error. It works on extracted sweeps from this version, and on files already cut to one sweep from 18.7.0.
* `riaa_inverse` is on by default.

## 18.3.6

January 19, 2025

* Fixed: `--plot_style` and `--riaa_mode` did not work from the command line.

## 18.3.5

January 18, 2025

* Settings moved out of the script, to a configuration file (`SJPlot.cfg`) or the command line.
* Plot images are saved at twice the resolution.
* `file0norm` works the other way around from here through 18.7.0: `false` normalizes both files to file_0, and `true` normalizes each file on its own. The README and configuration file said the opposite.

## 18.3.0

January 15, 2025

* Fixed: `file0norm` had no effect in 18.2.1.
* Both files are normalized to file_0 by default.

## 18.2.1

January 15, 2025

* (Internal) Rewrote much of the analysis code.

## 18.0

January 13, 2025

* Automatic sweep extraction. Give the script one recording of both sweeps and it finds and cuts out the left and right sweeps itself. Works with STR100, TRS1007 and TRS1005.
* The extracted sweeps can be saved as WAV files.
* Files already cut to one sweep still work, but silence at the ends is no longer trimmed automatically.
* librosa is no longer needed.

## 17.1

August 22, 2024

* First version in this repository. What changed from 17.0 was not recorded.

## 17.0

* Added two new plot styles: (4) a dual plot with FR zoom and dual-axis, and (5) a small FR-only plot
* Added EQ filter for Denon XG-7001 (filter courtesy of [@stereoplay](https://www.audiosciencereview.com/forum/index.php?members/37644/))
* Corrected +/- annotation to be relative to the normalization frequency for the respective file rather than file_1 being relative to file_0. IOW, this no longer factors channel balance in to file_1 calcs.
* If file0norm = 0, there will be a magenta "X" at 0dB on the plot at the normalization frequency. This denotes that each file was normalized individually, and what the normalization frequency was.
* If file0norm = 1, there will be a vertical magenta line at the normalization frequency to denote that file_1 was normalized to file_0 level at the normalization frequency, and what the normalization frequency was.
* (Internal) refactored the plot axes to make them iterable.

## 16.5

* Added version to plot image.

## 16.4

* Fixed plot scaling error with mono files.

## 16.3 Beta

* Removed pre-filter.

## 16.2 Beta

* Fixed copy/paste error with plot style 1

## 16.1 Beta

* Added equipment info line to describe the capture signal chain.
* Crosstalk @1kHz outputs on the console line.
* Adjusted font sizes.

## 16 Beta

* Added the ability to process two files, each file representing a channel. File_0 is left, and if specified file_1 is right.
* Added the ability to normalize each file independently, or to normalize both to file_0.
* Fixed cosmetic and layout issues.
* Plotdataout will output data for both files.
* Date/Time on plot is now the date/time the plot was generated instead of the input file date/time.

## 15.3 Alpha

* Added the ability for an Butterworth HP pre-filter. Variable prefilterfreq is the filter frequency and prefilterorder is the order of the filter. If prefilterfreq = 0 no filter will be applied. Be careful to ensure the filter isn't attenuating frequencies of interest.

## 15.2 Alpha

* Let matplotlib decide the location for the legend box in plot style 2 instead of hard-coding.

## 15.1 Alpha

* Fixed axis colors for plot style 1.

## 15 Alpha

* Detects mono or stereo file. If stereo the script will assume the right channel is crosstalk and will plot it as such. If you want to plot R<L, you'll need to swap channels prior to plotting.
* Script will SRC files <96kHz to 96kHz, but will not SRC files above 96kHz. The only (I)RIAA filters in the script presently are for 96kHz.
* Variable onekfstart will star the plot at 1kHz if set to 1. Variable endf is the highest frequency to plot. The basement for this setting is around 3000.
* Plot style 3 will not plot crosstalk.

## 14 Alpha

* Internal only.
## 13 Beta

* Full range plots.
* Compensation for STR-100.
* RIAA and inverse RIAA implemented separately for bass and treble.
* SRC all files to 96kHz (temporary to make filtering easier).
