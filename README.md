# SJPlot

🌐 **Use it online, nothing to install:** [myhi.fi/tools/sjplot](https://myhi.fi/tools/sjplot)

19.1.1

## Overview
SJPlot was originally conceived by Scott Wurcer as a tool to accurately plot the frequency response of phono cartridges using the logarithmic sweep tracks found on common (and some not so common) test records.

It is now a web page. You give it a recording of a test record's sweep bands and it plots the cartridge's response. The analysis runs in your own browser: the recording is not uploaded anywhere.

Earlier versions, up to 18.7.0, were a Python script run from the command line with a configuration file. That script is no longer here. Its last version is at commit [`4c8b768`](https://github.com/FidelisAnalog/SJPlot/tree/4c8b768). sjplot.com and sjplot.com/online now lead to the page above.

## Features
- **Four curves per sweep**: frequency response, crosstalk, and 2nd and 3rd harmonic distortion.
- **The sweeps are found for you**: record the sweep bands in one take and drop the file in. A file that is already cut down to one sweep works too.
- **Mono or stereo files**: a stereo file gives the crosstalk as well, from the channel that does not carry the sweep.
- **RIAA processing**: for a recording made with or without a RIAA stage, set by the test record and recording type, or by hand.
- **Record-specific corrections**: the CBS STR-100's constant velocity characteristic, the Denon XG-7001's bass equalization, and others, applied by choosing the record.
- **Normalization**: choose the frequency set to 0 dB, and whether each channel is leveled on its own or both keep their true difference.
- **Three plot styles**: dual axis with a zoomed response plot above it, single axis, or dual axis.
- **Compare many recordings**: the Explorer puts any mix of curves from several files on one plot.
- **Missing points are shown**: where a curve has no measured points, the plot is shaded and the line across the gap is drawn weaker.
- **Take the result with you**: copy or download the plot as an image, and download the curves as CSV.

## Using the page

The page has three tabs.

**Standard** is the simple one. Choose a WAV file, the test record it was made from, and whether it was recorded with or without RIAA equalization. Pick a plot style, fill in the title, equipment and author lines if you want them on the plot, and press **Analyze Audio**. The plot is normalized at 1 kHz and runs to the record's own end frequency.

**Advanced** adds a second file (for a left and a right sweep recorded separately) and the settings Standard chooses for you: the RIAA mode and whether it is inverted, the frequency set to 0 dB, relative or absolute normalization, and the start and end frequency of the plot.

**Explorer** is for comparing. Add as many files as you like; each is analyzed as it is added. Choose which curves of which files to show, how much smoothing to apply, and how the curves are leveled against each other (relative, absolute, or against one curve you pick as the reference). Download what is on screen as an image or as CSV.

Drag a file's card by the strip on its left to move it. The order of the cards is the order of the legend and of the CSV's columns. The **All files** card sets the curves of every linked file at once; the arrow on its left moves it above or below the files.

**Send to Explorer**, under a Standard or Advanced plot, puts that plot's recording in the Explorer and shows the Explorer. The recording arrives as it was analyzed, so nothing is analyzed again, and it is treated like any file added there: the Explorer's own smoothing, leveling and end frequency apply, not the plot's. Two files in Advanced arrive as two. While a plot is in the Explorer, the button under it is off.

**Where points are missing.** A curve has a point every 5, 10, 20 or 100 Hz, depending on the frequency. Where a sweep sinks into noise, usually at the very top of a 50 kHz record, some of those points cannot be measured. Every plot marks such a stretch: a faint band behind the plot, and the line across the gap drawn weaker, in the curve's own color. A line at full strength through a band has its points; the weaker one is the curve they are missing from. On the Explorer's plot the band is there at any zoom. On an image (the Standard and Advanced plots, and the Explorer's download) the marks are drawn once a gap is large enough on the image to be seen. In a CSV, a missing point is a blank.

### The recording
- A WAV file, mono or stereo.
- Either the whole band of sweeps in one take, with a little lead-in and lead-out, or a single sweep already cut out.
- A file below 96 kHz is resampled to 96 kHz. A file at 176.4 or 192 kHz is analyzed at its own rate, with RIAA processing and a record's own filter when they are asked for. A file at any other rate above 96 kHz can only be analyzed without them.
- A file holds nothing above half its sample rate, so a sweep is plotted to 350 Hz below that and no further. A record that sweeps to 50 kHz is plotted to about 47.6 kHz from a 96 kHz file, and to the end of its sweep from a 176.4 or 192 kHz file.

### Linking to a file
A link of the form `https://myhi.fi/tools/sjplot?file=<address of a WAV file>` opens the page with that file loaded as the first file. The file has to be somewhere a browser is allowed to fetch it from. Dropbox share links work.

### Help
The [SJPlot thread at AudioScienceReview](https://www.audiosciencereview.com/forum/index.php?threads/phono-cartridge-response-measurement-script.41148/post-1453821) is the place to ask.

## Supported Test Records

| **Test Record** | **Description** |
|-----------------|-----------------|
| STR 100         | CBS Laboratories - Professional Test Record (40Hz - 20kHz) |
| TRS-1007        | JVC/Victor - Frequency Response Test 20Hz-20kHz. Also the clearaudio CA-TRS-1007 |
| TRS-1005        | JVC/Victor - High Frequency Response Test 1kHz - 50kHz |
| Ortofon (flokason) | Ortofon test record, 800Hz - 20kHz, cut with its bass equalization at twice the standard frequencies |
| STR 120         | CBS Laboratories - Wide Range Pickup Test (500Hz - 50kHz) |
| STR 130         | CBS Laboratories - RIAA System Response Test (40Hz - 20kHz) |
| STR 170         | CBS Laboratories - 318-Microsecond Frequency Response Test (40Hz - 20kHz) |
| CTC-300         | CBS Technology Center - Phonograph Test Record (20Hz - 20kHz) |
| QR 2009         | Brüel & Kjær - Stereophonic Gliding Frequency Record 20-20 000 Hz |
| QR 2010         | Brüel & Kjær - Stereo Test Record 5 Hz - 45 kHz |
| XG-7001         | Denon - Denon Technical Test Record (20Hz - 20kHz) |
| XG-7002         | Denon - Denon Audio Technical Test Record - Pick Up Test I (1kHz - 50kHz) |
| XG-7005         | Denon - Denon Audio Technical Test Record - RIAA System Test (20Hz - 20kHz) |
| DIN 45543       | DIN - Frequenzgang - Und Übersprech-Mess-Schallplatte (20Hz - 20kHz) |
| SFC-TR100       | Technics - Audio Test Record (40Hz - 20kHz) |
| ИЗМ33С0327      | Test record cut with bass equalization only, like TRS-1007 |
| Generic         | For a record that is not listed. Right for one cut with bass equalization only, as many test records are. Plotted to 20kHz |

The record you choose sets the RIAA processing for its recording type, the record's own correction where it has one, and the frequency the Standard plot ends at. It is not needed to find the sweeps.

## Example Output

<br/>
<div align="center" style="padding: 20px 0;">
    <img src="images/example_dual_axis_zoom.png" alt="Example plot, Dual Y-Axis + Zoom.">
    <p><b>Figure 1 - Dual Y-Axis + Zoom</b></p>
    <p>The frequency response alone, zoomed in, above a dual-axis plot of everything. This is the default plot style.</p>
</div>
<br/>

<br/>
<div align="center" style="padding: 20px 0;">
    <img src="images/example_single.png" alt="Example plot, Single Y-Axis.">
    <p><b>Figure 2 - Single Y-Axis</b></p>
    <p>One plot with the response, crosstalk and harmonics on a single dB axis.</p>
</div>
<br/>

<br/>
<div align="center" style="padding: 20px 0;">
    <img src="images/example_dual_axis.png" alt="Example plot, Dual Y-Axis.">
    <p><b>Figure 3 - Dual Y-Axis</b></p>
    <p>One plot with the response and crosstalk on the left axis, and distortion on the right axis.</p>
</div>
<br/>

## How It Works
Usual FFT packages aren't the right tool to plot these sweep tracks. There are two primary issues: First, due to the test signal being a logarithmic sweep, the plot will have a 6dB/octave slope.  Second, any energy in the signal will be integrated into the plot, including undesirable signals. The first issue can be solved by doing an RTA or fractional octave smoothing, the latter of which has consequences.  However, the second issue is more difficult to overcome as the test signal cannot be synchronized with the measurement.

To solve both issues, SJPlot performs FFTs on sequential time-slices of the signal, taking the highest level at the desired measurement frequency (instantaneous frequency measurement).  Multiple measurements of the same frequency are averaged, and the plot data is thus created.  This method mirrors the behavior of the chart recorders for which these test tracks were intended.

The full description, from how the sweeps are found to how a curve is smoothed and the plots are scaled, is in [ENGINE.md](ENGINE.md).

A stage-by-stage account of the processing, with every filter, window and threshold, is in the [signal processing pipeline analysis](ClaudeAnalysis.md).

## For Developers

### The engine
`SJPlot.py` is the whole analysis and drawing engine, in one file. It is a library: importing it runs nothing, and it has no command line. It needs Python 3 with NumPy, SciPy and Matplotlib.

```bash
pip install numpy scipy matplotlib
```

```python
import SJPlot

measurements = SJPlot.analyze_file("recording.wav", {
    "test_record": "STR100",
    "recording_type": "without_riaa",   # or "with_riaa"
})

plot = SJPlot.standard_plot(measurements, {
    "plot_info": "Cart / Load / Record",
    "plot_style": "dual_axis_zoom",     # or "single", or "dual_axis"
    "end_f": "record",
})
open("plot.png", "wb").write(plot["png"])
```

[ENGINE.md](ENGINE.md) describes every call and setting.

### The page
The page is in `spa/`: a React app that runs the same `SJPlot.py` in the browser with Pyodide. It builds to one script that a host page mounts.

```bash
cd spa
npm ci
npm run build
```

That gives `spa/dist/embed/sjplot.js` and, beside it, `python/SJPlot.py`. A page uses it like this:

```html
<div id="sjplot"></div>
<script src="sjplot.js"></script>
<script>SJPlot.mount(document.getElementById('sjplot'));</script>
```

A push to `main` builds the page and opens a pull request in the myhi.fi site's repository with the new script and engine (`.github/workflows/publish.yml`).

### Checks
- `tests/check_records.py` checks the engine's table of test records.
- `tests/check_curves.py` saves the engine's curves for a set of recordings and lists every point that later differs.
- `tests/check_images.py` does the same for the plots, pixel by pixel.

Each file's first lines say how to run it.

## Contributing
Contributions to improve SJPlot are welcome. Please feel free to fork the repository, make your changes, and submit a pull request.

## License
This project is licensed under the Common Public Attribution License 1.0 (CPAL-1.0) - see the LICENSE file for details.
