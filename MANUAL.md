# SJPlot manual

<!-- Last checked against commit 2ddeb4a (version 19.1.4). To bring this file, the README
     and the release notes up to date, follow tools/manual/UPDATE.md. The numbered lists follow the
     numbers in the pictures, which are made by the scripts in tools/manual. -->

SJPlot plots the frequency response, crosstalk and harmonic distortion of a phono cartridge from a recording of a test record's sweep. It runs in your browser at [myhi.fi/tools/sjplot](https://myhi.fi/tools/sjplot).

- [Quick start](#quick-start)
- [Your recording](#your-recording)
- [Standard](#standard)
- [Reading the plot](#reading-the-plot)
- [Advanced](#advanced)
- [Explorer](#explorer)
- [When something goes wrong](#when-something-goes-wrong)

## Quick start

1. Open the page and choose your WAV file.
2. Choose the **Test Record** it was made from.
3. Choose the **Recording Type**: with or without RIAA equalization.
4. Press **Analyze Audio**.

The analysis runs on your own computer. Your recording is not uploaded.

There are three tabs:

- **Standard** picks the settings for you, from the record and the recording type.
- **Advanced** lets you set them yourself.
- **Explorer** puts curves from several recordings on one plot.

Your settings are remembered for your next visit, apart from the files, the normalization frequency and the Explorer's plot settings and title.

## Your recording

Give SJPlot a WAV file with a sweep in it. It finds the sweep, or sweeps, by itself, so it does not matter whether the file is the whole recording or already cut, or whether it has pilot tones.

- **Stereo:** the channel that carries the sweep is the signal. The other channel is taken as its crosstalk.
- **Mono:** the same, without a crosstalk curve.
- **Left and right:** when a stereo file has more than one sweep, each is named by the channel that carries it. With a single sweep, nothing in the file says which side it is, so it is not named.
- **The same sweep in both channels**, such as a lateral cut: each channel is still taken as the other's crosstalk, so ignore the crosstalk curve.

### With or without RIAA

- **With RIAA:** recorded through a phono stage that applies RIAA equalization, as most do.
- **Without RIAA:** recorded through a flat preamp.

This and the test record decide how the recording is equalized. If either is wrong you will usually get a plot that looks fine and is not, rather than an error.

### Sample rate

| File | What happens |
|---|---|
| Below 96 kHz | Resampled to 96 kHz. |
| 96, 176.4 or 192 kHz | Analyzed as it is. |
| Any other rate above 96 kHz | Analyzed as it is, but only when no RIAA filter and no filter of the record's own is needed. |

A file holds nothing above half its sample rate, so a sweep is plotted to 350 Hz below that and no further. A record that sweeps to 50 kHz is plotted to about 47.6 kHz from a 96 kHz file, and all the way from a 176.4 or 192 kHz file.

### If your record is not listed

The [README](README.md#supported-test-records) lists the records SJPlot knows. For any other, try **Generic**. It is right for a record cut with bass equalization only, as many test records are, and plots to 20 kHz. If that does not fit, set the RIAA mode yourself in [Advanced](#advanced).

### Opening a file from a link

`https://myhi.fi/tools/sjplot?file=<address of a WAV file>` opens the page with that file already chosen. The address has to start with `https`, and the file has to be somewhere a browser is allowed to fetch it from. Dropbox share links work.

## Standard

![The Standard tab, with its settings numbered](images/manual/standard.png)

1. **File:** drop a WAV file here, or click to choose one.
2. **Plot Info (Title):** the title printed on the plot, and the name of the files you download.
3. **Equipment Info:** printed at the bottom left of the plot.
4. **Test Record:** the record the recording was made from. It decides the RIAA filters, the record's own correction if it has one, and the frequency the plot ends at.
5. **Recording Type:** [with or without RIAA](#with-or-without-riaa).
6. **Plot Style:** see below.
7. **Author:** printed at the bottom right of the plot. All three tabs share it.
8. **Analyze Audio.**

Standard sets the response to 0 dB at 1 kHz. If a file has more than two sweeps, the first two are plotted.

### Plot styles

- **Dual Y-Axis + Zoom:** the response on its own above, and everything together below. The upper plot shows small differences best.
- **Single Y-Axis:** everything on one dB scale, so any two curves can be compared directly.
- **Dual Y-Axis:** everything on one plot, with the harmonics on their own scale at the right.

### The finished plot

![A finished plot, with the buttons around it numbered](images/manual/standard-plot.png)

1. **Copy** the plot, to paste somewhere else.
2. **Download** the plot as an image.
3. **Download Plot CSV:** the curves as numbers. Two sweeps give two files, `_L` and `_R`.
4. **Send to Explorer:** puts this recording in the [Explorer](#explorer), without analyzing it again. The Explorer's own settings apply there, not this plot's. The button is off while the recording is in the Explorer.

The copied and downloaded images have a white background.

## Reading the plot

![A plot with its parts pointed out](images/manual/plot.png)

- **Response:** the level of the sweep in its own channel.
- **Crosstalk:** what the other channel picks up while the sweep plays, at the same frequency.
- **2nd and 3rd harmonic:** distortion. Each is plotted at the frequency of the sweep that produced it, not at its own: the 2nd harmonic of 1 kHz is at 1 kHz on the plot, not 2 kHz.

Crosstalk and the harmonics are measured from the same 0 dB as the response, not from the response's level at each frequency. When the plot has a scale at the right, the harmonics are read on that one.

**Colors.** The first sweep is in blues and the second in reds. In a recording of both channels, that is left and right.

**The magenta mark** is the frequency where the response is set to 0 dB. With two sweeps, a line means the first one sets the level for both, so the difference between them is kept. An x means each is set to 0 dB there by itself.

**The + and − figures** are the highest and lowest points of each response over the range plotted, measured from that channel's own level at the magenta mark.

### Where a plot starts and stops

- The response ends where the record's sweep does, at the end frequency, or just below half the file's sample rate, whichever comes first.
- The harmonics start at 35 Hz. Below that they cannot be read reliably.
- The harmonics stop early, because a harmonic has to fit in the file too. In a 96 kHz file the 2nd stops at 23.8 kHz and the 3rd at 15.9 kHz.

### Points that could not be measured

![The top of a sweep, where some points could not be measured](images/manual/unmeasured.png)

Where a sweep sinks into noise, usually at the very top of a 50 kHz record, some points cannot be measured. (A curve has a point every 5 Hz in the low bass, widening to every 100 Hz from 1 kHz up.) The plot is shaded there, and the line across the gap is drawn weaker. It only joins the points on either side. A full-strength line through the shading was measured. In a CSV, these points are blank.

On an image, a gap too small to see is not marked. The Explorer's own plot always marks it.

## Advanced

Advanced does what Standard does, with the choices left to you.

| | Standard | Advanced |
|---|---|---|
| RIAA filters | Set by the record and recording type | You choose the mode and inverse |
| Test record | Sets the RIAA filters, the record's own correction and the end frequency | Applies only the record's own correction, if it has one |
| Normalization frequency | 1 kHz | Any |
| Normalization mode | Relative | Relative or Absolute |
| Start and end frequency | The whole sweep, up to the record's end frequency | Any, or blank for no limit |
| Files | One | One, and an optional second |

> **Choosing a record here does not set the RIAA filters.** Set them to match your recording, or the plot will be wrong without any error. The settings for each record are [below](#riaa-settings-for-each-record).

![The Advanced tab, numbering what Standard does not have](images/manual/advanced.png)

1. **File 1:** a second file, for when your two sweeps are in separate files. The plot takes the first two sweeps it finds, so if File 0 already has two, File 1 is not plotted.
2. **Test record:** needed only for STR 100, XG-7001 and Ortofon (flokason), which have corrections of their own.
3. **Normalize (Hz):** the frequency set to 0 dB.
4. **Start Frequency (Hz):** blank for the whole sweep.
5. **End Frequency (Hz):** blank for the whole sweep. It does not follow the record, as it does in Standard.
6. **Normalization Mode:** **Relative** sets the first sweep to 0 dB and keeps the second one's level against it, so a channel imbalance shows. **Absolute** sets each sweep to 0 dB by itself, which makes their shapes easier to compare.
7. **RIAA Mode:** which part of the RIAA curve to use: bass, treble, both or none.
8. **RIAA Inverse:** **No** applies the playback curve, as a phono stage would. **Yes** takes it back out.

### RIAA settings for each record

These are what Standard uses.

| Record | Recorded with RIAA | Recorded without RIAA |
|---|---|---|
| TRS-1007, CTC-300, QR 2009, QR 2010, DIN 45543, SFC-TR100, ИЗМ33С0327, Generic | Treble Only, inverse Yes | Bass Only, inverse No |
| STR 100, TRS-1005, STR 120, XG-7001, Ortofon (flokason) | Both, inverse Yes | None |
| STR 130, XG-7005 | None | Both, inverse No |
| STR 170 | Treble Only, inverse No | Bass Only, inverse No |
| XG-7002 | Treble Only, inverse Yes | None |

## Explorer

The Explorer compares recordings. Add as many as you like, and choose which curves of each to show. Nothing has to be analyzed again when you change what is shown.

### Files and curves

![The Explorer's files and curves, numbered](images/manual/explorer-files.png)

1. **Test Record:** the record the files you add next were made from. Set it before you add them. Changing it does nothing to files already added.
2. **Recording Type:** [with or without RIAA](#with-or-without-riaa), also for the files you add next. **Custom** lets you set the RIAA mode and inverse yourself, as in Advanced.
3. **Add files:** drop one or more WAV files here, or click to choose them.
4. **Move:** drag this strip to reorder the files. The legend and the CSV follow the same order. On a touch screen, hold it for a moment first.
5. **Name:** click to change it. It starts as the part of the file name that sets it apart from the others.
6. **Left** and **Right:** show or hide that sweep. The square is its color on the plot. A file with one sweep has a single row, **Sweep**.
7. **Curves:** response, crosstalk, 2nd harmonic (2h) and 3rd harmonic (3h).
8. **Link:** a linked file follows the All files card. Changing a file's own curves unlinks it. Click to link it again.
9. **All files:** sets the curves of every linked file at once. It is there when you have two files or more. The arrow at its left moves it above or below the files.

### The plot

![The Explorer's plot settings, plot and downloads, numbered](images/manual/explorer-plot.png)

1. **Octave Smoothing:** a larger fraction gives a smoother curve with less detail. Standard and Advanced always use 1/24.
2. **Normalization Mode:**
   - **Relative:** the left of each recording is at 0 dB, and its right keeps its level against it.
   - **Absolute:** every response is at 0 dB.
   - **Reference:** one sweep you choose is at 0 dB, and every other keeps its level against it.
3. **Normalize (Hz):** the frequency set to 0 dB.
4. **End Frequency (Hz):** starts at 20 kHz whatever the record. Raise it to see the top of a 50 kHz record.
5. **Plot:** drag to zoom in, and double-click to go back. Point at a curve to read its level.
6. **Title, Equipment and Author:** printed on the downloaded image. The title is filled in from what the file names have in common until you change it.
7. **Downloads:** the image covers what is on screen, including any zoom. The CSV has every curve that is shown.

### Comparing the shape of several responses

Leave the mode on **Absolute**, so that every response meets at 0 dB, and zoom in on the part you are interested in. If small ripples get in the way, raise the smoothing, and use the same smoothing for anything you compare it with later.

### Comparing levels

Choose **Reference**, then press **set reference** on the sweep to measure from. The others now show how much louder or quieter they are. This means something only if every recording was made at the same gain.

## When something goes wrong

### Messages

| Message | What to do |
|---|---|
| No sweep was found in this file. | Check that the recording is of a sweep, not of spot tones or noise. SJPlot looks for one tone gliding steadily up or down for at least 3 seconds and at least an octave. |
| RIAA and a record's own filter need a file at 192 kHz, 176.4 kHz, or 96 kHz or below. | Export the file at one of those rates. |
| Only WAV files are supported. | Export a WAV from your audio editor. Renaming another kind of file does not work. |
| Normalize (Hz) needs a whole number, for example 1000. | Fill in the normalization frequency. |
| Failed to load file from URL | The link does not work, or the site it is on does not let a browser fetch the file. Download the file and choose it yourself. |
| Could not load the Python runtime. | SJPlot downloads the software it runs on each time the page opens. Check your connection, turn off any script blocker for the page, and reload. |

### The plot looks wrong

- **The bass or treble is tilted:** check the test record and recording type first. In Advanced, check the RIAA mode and inverse.
- **The wrong sweeps are plotted:** Standard and Advanced take the first two they find. Cut the file down to the ones you want.
- **The Explorer shows too few curves for a file:** it cannot tell apart two sweeps in the same channel of one file. Cut the file so that it has one for each channel.
- **The plot stops early:** see [Where a plot starts and stops](#where-a-plot-starts-and-stops).

### Asking for help

Ask in the [SJPlot thread at AudioScienceReview](https://www.audiosciencereview.com/forum/index.php?threads/phono-cartridge-response-measurement-script.41148/post-1453821). Say which test record and recording type you chose, how the recording was made, and which browser and device you used. If there was an error, include its text: in Standard and Advanced, **Show Technical Details** under the message has more, with a button to copy it.
