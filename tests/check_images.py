"""
Check the engine's images against a saved set.

    python3 tests/check_images.py save    RECORDINGS [--reference DIR]
    python3 tests/check_images.py compare [--reference DIR] [--only TEXT] [--engine FILE]
    python3 tests/check_images.py list

save     Draws every case and saves what the engine gives: the PNG, the SVG, and for a standard
         plot its CSV and its +/- dB figures. A case in which the engine stops is saved as the
         message it stopped with. The curves each case is drawn from are saved beside the
         images, so compare needs nothing else. A saved set is never replaced: save stops if
         the folder already holds one. After a change to what is drawn that is meant, save a
         new set in a new folder and keep the old one.

compare  Draws every case again and lists each one that differs from the saved set.
         PNG: by the pixel. It says how many pixels differ and where, and writes the new image
         and a picture of the difference to the "differences" folder inside the saved set.
         SVG: the drawing's text, character for character. That is stricter than the pixels:
         it also shows when the same things are drawn in another order.
         It ends with status 0 when nothing differs and 1 when anything does.

         --only TEXT: only the cases whose name contains TEXT.
         --engine FILE: draw with that copy of the engine instead of the working copy's SJPlot.py.

list     The cases, by name.

RECORDINGS is the folder the recordings are in. It is only read, and only by save.

What it covers: the standard plot in its three styles, with one sweep and with two, and the
comparison image, on real recordings and on made-up curves chosen to reach every branch of
the drawing code. The cases are in standard_cases and comparison_cases below.

What it does not cover: the analysis (tests/check_curves.py does); the page; and the browser.
An image depends on the matplotlib that draws it and on its fonts, so a set saved on one
computer says nothing about another computer or about Pyodide. The same cases can be drawn in
Pyodide by two copies of the engine and compared there: cases and draw_case are written so
that a page can call them.

The saved set holds images of real cartridges' curves and is not part of the repository. It
goes to _captures/image-reference in the working copy unless --reference says otherwise.

Run by hand when the drawing code is touched. It is not part of any build.
"""

import argparse
import hashlib
import io
import json
import os
import platform
import re
import subprocess
import sys
import time
import warnings
from datetime import datetime

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

INDEX = "index.json"
INPUTS = "inputs.json"

# The stamp's date and time, so that an image is the same whenever it is drawn.
NOW = datetime(2026, 12, 14, 12, 0)

# Full recordings of a test record's sweep bands: file name, record. All were recorded without
# RIAA. The same 13 as tests/check_curves.py.
FULL_RECORDINGS = [
    ("STR100.wav", "STR100"),
    ("TRS1007.wav", "TRS1007"),
    ("TRS1005.wav", "TRS1005"),
    ("STR120.wav", "STR120"),
    ("STR130.wav", "STR130"),
    ("STR170.wav", "STR170"),
    ("QR2009.wav", "QR2009"),
    ("QR2010.wav", "QR2010"),
    ("XG7001.wav", "XG7001"),
    ("XG7002.wav", "XG7002"),
    ("XG7005.wav", "XG7005"),
    ("SFC-TR100Issue1.wav", "SFC-TR100"),
    ("SFC-TR100Issue2.wav", "SFC-TR100"),
]


# ---------------------------------------------------------------------------
# The curves the cases are drawn from
# ---------------------------------------------------------------------------

def engine_frequencies(first, last):
    """The frequencies the analysis gives points at, from first to last."""
    f = np.concatenate([np.arange(20, 50, 5), np.arange(50, 100, 10),
                        np.arange(100, 1000, 20), np.arange(1000, 50001, 100)]).astype(float)
    return f[(f >= first) & (f <= last)]


def made_up(file_id, channel=None, peak=3.0, tilt=0.0, offset=0.0, first=20, last=20000,
            mono=False, label="", name="", wiggle=0.0):
    """
    One measurement made up from formulas, shaped like a cartridge's: a response with a
    peak near 14 kHz, crosstalk about 30 dB down, harmonics lower still. Its levels are
    raw, as the analysis gives them (around 200 dB). No random numbers: the same arguments
    always give the same curves.

    peak: about how high the response's peak stands above its level at 1 kHz, in dB.
    tilt: the response's slope, in dB over the plot's width.
    offset: added to every curve, so that two sweeps can differ in level.
    wiggle: shifts the small ripples, so that two sets do not lie on top of each other.
    """
    f = engine_frequencies(first, last)
    decades = np.log10(f/1000)
    response = (200 + offset + tilt*decades/3
                + peak*np.exp(-((np.log10(f) - np.log10(14000))/0.12)**2)
                + 0.1*np.sin(9*decades + wiggle))
    crosstalk = 170 + offset + 6*decades**2 + 1.5*np.sin(5*decades + wiggle)
    fh2 = f[(f >= 35) & (f <= 23800)]
    fh3 = f[(f >= 35) & (f <= 15900)]
    h2 = 155 + offset + 12*np.log10(fh2/1000) + 2*np.sin(7*np.log10(fh2/1000) + wiggle)
    h3 = 147 + offset + 12*np.log10(fh3/1000) + 2*np.cos(6*np.log10(fh3/1000) + wiggle)

    def curve(frequencies, levels):
        return {"f": [float(x) for x in frequencies], "db": [float(x) for x in levels]}

    return {"id": file_id, "label": label, "file_name": name, "channel": channel,
            "sample_rate": 96000, "test_record": "STR100", "number": 1,
            "start_time": 0.0, "end_time": 65.0, "first_frequency": float(f[0]), "last_frequency": float(f[-1]),
            "response": curve(f, response),
            "crosstalk": curve([], []) if mono else curve(f, crosstalk),
            "h2": curve(fh2, h2), "h3": curve(fh3, h3)}


SHORT4 = ["30k", "33k", "39k", "47k"]
LOADS6 = ["30k 105pF", "33k 105pF", "39k 105pF", "47k 105pF", "47k 205pF", "47k 305pF"]
LONG14 = [f"{cart} STR100 {load}"
          for cart in ["AT-VM95ML", "AT-VM540ML", "Ortofon 2M Black", "Shure V15VxMR",
                       "Stanton 881S", "Grado Prestige Gold3", "Nagaoka MP-500"]
          for load in ["47k 150pF run1", "47k 250pF run2"]]
MANY40 = [f"{r} {p}pF {c}" for r in ["30k", "33k", "39k", "47k", "56k"]
          for p in [105, 205, 305, 405] for c in "LR"]
VERY_LONG3 = [f"A cartridge with a very long name indeed, loaded with 47k and 150 pF, on the STR 100 record, "
              f"band 6A, as recorded on the {day} of December at the second attempt of the evening, take {take}, "
              f"with the arm set half a gram heavier than the maker asks for and the room at 21 degrees"
              for day, take in [("12th", 1), ("13th", 2), ("14th", 3)]]


def single_sets(labels):
    """One made-up single sweep per label, each its own file."""
    return [made_up(i, peak=1 + (i*7 % 10)*0.3, tilt=-1.5 + (i*3 % 7)*0.5, offset=-(i % 5)*0.4,
                    label=label, name=label + ".wav", wiggle=i*0.7)
            for i, label in enumerate(labels)]


def paired_sets(labels):
    """A made-up left and right per label, both of one file."""
    sets = []
    for i, label in enumerate(labels):
        for channel, lower in (("L", 0.0), ("R", 0.6)):
            sets.append(made_up(i, channel, peak=1.5 + (i % 4)*0.6 - lower/2, tilt=-1 + (i % 3)*0.8,
                                offset=-(i % 3)*0.5 - lower, label=label, name=label + ".wav",
                                wiggle=i*0.9 + lower))
    return sets


def made_up_inputs():
    """The made-up sets of measurements, by name."""
    inputs = {}
    # One mono sweep, by how high its response's peak stands above 1 kHz.
    for peak in (0.3, 1.5, 3, 6, 8):
        inputs[f"mono peak {peak:g}"] = [made_up(0, None, peak=peak, mono=True)]
    inputs["two mono"] = [made_up(0, None, peak=2, mono=True), made_up(1, None, peak=3, offset=-0.5, mono=True, wiggle=1)]
    inputs["stereo then mono"] = [made_up(0, None, peak=2), made_up(1, None, peak=3, offset=-0.5, mono=True, wiggle=1)]
    inputs["mono then stereo"] = [made_up(0, None, peak=2, mono=True), made_up(1, None, peak=3, offset=-0.5, wiggle=1)]
    inputs["pair"] = [made_up(0, "L", peak=2), made_up(0, "R", peak=2.5, offset=-0.6, wiggle=1)]
    inputs["pair, right peak 8"] = [made_up(0, "L", peak=2), made_up(0, "R", peak=8, wiggle=1)]
    inputs["pair, left peak 8"] = [made_up(0, "L", peak=8), made_up(0, "R", peak=2, wiggle=1)]
    inputs["three sweeps"] = inputs["pair"] + [made_up(1, None, peak=6, wiggle=2)]
    inputs["4 short"] = single_sets(SHORT4)
    inputs["6 pairs"] = paired_sets(LOADS6)
    inputs["14 long"] = single_sets(LONG14)
    inputs["40"] = single_sets(MANY40)
    inputs["3 very long"] = single_sets(VERY_LONG3)
    inputs["4 short, one peak 8"] = single_sets(SHORT4)[:3] + [made_up(3, None, peak=8, label="47k", name="47k.wav")]
    inputs["4 short, one mono"] = single_sets(SHORT4)[:3] + [made_up(3, None, peak=2, mono=True, label="47k", name="47k.wav")]
    unnamed = single_sets(SHORT4)
    unnamed[0]["label"] = ""                                   # falls back to the file's name
    unnamed[1]["label"], unnamed[1]["file_name"] = "", ""      # falls back to "Curve 2"
    inputs["4 short, names missing"] = unnamed
    return inputs


def recorded_inputs(engine, recordings):
    """Each full recording through the engine, as the Standard tab asks for it. Read only."""
    inputs = {}
    for file_name, record in FULL_RECORDINGS:
        started = time.time()
        label = file_name[:-4]
        measurements = engine.analyze_file(os.path.join(recordings, file_name),
                                           {"id": label, "name": file_name, "label": label,
                                            "test_record": record, "recording_type": "without_riaa"})
        # Through JSON, as the page passes them.
        inputs[label] = json.loads(json.dumps(measurements, default=float))
        print(f"analyzed  {file_name}: {len(measurements)} sweeps, {time.time() - started:.1f} s")
        sys.stdout.flush()
    return inputs


# ---------------------------------------------------------------------------
# The cases
# ---------------------------------------------------------------------------

# What the Standard tab sends.
STANDARD = {"plot_info": "Cart / Load / Record", "equip_info": "Arm -> Phonostage -> ADC", "author": "Author",
            "normalize": 1000, "normalize_mode": "balance", "start_f": None, "end_f": "record"}

# What the Advanced tab sends: "Relative" is "reference" with the first curve; "Absolute" is "same_point".
RELATIVE = {**STANDARD, "normalize_mode": "reference", "reference": 0, "end_f": 20000}
ABSOLUTE = {**STANDARD, "normalize_mode": "same_point", "reference": 0, "end_f": 20000}

# What the Explorer sends.
EXPLORER = {"plot_info": "Comparison", "equip_info": "Arm -> Phonostage -> ADC", "author": "Author",
            "normalize": 1000, "normalize_mode": "same_point", "reference": 0,
            "start_f": None, "end_f": 20000, "smoothing": 1/24, "view": None}

ALL_FOUR = ["response", "crosstalk", "h2", "h3"]


# The standard plot's styles: the engine's name and the page's name.
STYLES = {"zoom": ("dual_axis_zoom", "Dual Y-Axis + Zoom"),
          "single": ("single", "Single Plot"),
          "dual": ("dual_axis", "Dual Y-Axis")}
ALL_STYLES = ("single", "dual", "zoom")


def standard_cases():
    """The standard plot's cases: {"name", "plot": "standard", "input", "take", "settings"}."""
    cases = []

    def case(name, source, take, base, style, **more):
        engine_name, shown_name = STYLES[style]
        cases.append({"name": f"standard, {name}, {shown_name}", "plot": "standard", "input": source,
                      "take": take, "settings": {**base, "plot_style": engine_name, **more}})

    # Real recordings, as the Standard tab draws them.
    for file_name, _ in FULL_RECORDINGS:
        case(f"{file_name[:-4]}, two sweeps", file_name[:-4], [0, 1], STANDARD, "zoom")
    for recording in ("STR100", "QR2010"):          # a 20 kHz record and a 50 kHz one
        for style in ("single", "dual"):
            case(f"{recording}, two sweeps", recording, [0, 1], STANDARD, style)
        for style in ALL_STYLES:
            case(f"{recording}, one sweep", recording, [0], STANDARD, style)

    # Advanced, on a real recording: the two normalizing modes, and frequency ranges.
    for style in ALL_STYLES:
        case("STR100, Absolute", "STR100", [0, 1], ABSOLUTE, style)
    case("STR100, Relative, 1 to 20 kHz", "STR100", [0, 1], RELATIVE, "zoom", start_f=1000)
    case("STR100, Relative, 2 to 20 kHz", "STR100", [0, 1], RELATIVE, "zoom", start_f=2000)    # the normalize frequency below the range
    case("STR100, Relative, up to 500 Hz", "STR100", [0, 1], RELATIVE, "dual", end_f=500)     # and above it
    case("STR100, Relative, 10 to 20 kHz", "STR100", [0, 1], RELATIVE, "single", start_f=10000, normalize=10000)   # under half a decade wide
    case("QR2010, Relative, the whole sweep", "QR2010", [0, 1], RELATIVE, "zoom", end_f=None)

    # A mono file: no crosstalk, so the axis range comes from how high the response reaches.
    for peak in (0.3, 1.5, 3, 6, 8):
        for style in ("dual", "zoom"):
            case(f"made-up mono, peak {peak:g} dB", f"mono peak {peak:g}", [0], STANDARD, style, end_f=20000)
    case("made-up mono, peak 8 dB", "mono peak 8", [0], STANDARD, "single", end_f=20000)

    # Two files, as Advanced takes them, with and without crosstalk.
    for style in ALL_STYLES:
        case("made-up, two mono files", "two mono", [0, 1], RELATIVE, style)
    for style in ("dual", "zoom"):
        case("made-up, a stereo file then a mono file", "stereo then mono", [0, 1], RELATIVE, style)
        case("made-up, a mono file then a stereo file", "mono then stereo", [0, 1], RELATIVE, style)

    # A response that leaves +/-5 dB in the second sweep only.
    case("made-up pair, right reaches 8 dB", "pair, right peak 8", [0, 1], STANDARD, "zoom", end_f=20000)

    # More than two sweeps: the first two are drawn.
    case("made-up, three sweeps", "three sweeps", [0, 1, 2], STANDARD, "zoom", end_f=20000)
    # The lines of text.
    case("made-up pair, blank footer, long title", "pair", [0, 1], STANDARD, "zoom", end_f=20000, equip_info="", author="",
         plot_info="Audio-Technica VM540ML / 47k 150 pF / STR 100, second pressing, band 6A and band 6B")
    case("made-up pair, stamp given", "pair", [0, 1], STANDARD, "zoom", end_f=20000)
    cases[-1]["stamp"] = "a stamp of the caller's own"
    return cases



def comparison_cases():
    """
    The comparison image's cases: {"name", "plot": "comparison", "input", "take", "show",
    "settings"}. "show" is the curves drawn for every set, or one list per set, or None to
    leave it out.
    """
    cases = []

    def case(name, source, show, take=None, **more):
        cases.append({"name": f"comparison, {name}", "plot": "comparison", "input": source,
                      "take": take, "show": show, "settings": {**EXPLORER, **more}})

    # Real recordings: two files, a left and a right from each.
    real = ["STR100", "TRS1007"]
    case("STR100 and TRS1007, response", real, ["response"])
    case("STR100 and TRS1007, all four curves, Relative", real, ALL_FOUR, normalize_mode="balance")
    case("STR100 and TRS1007, response and crosstalk, Reference", real, ["response", "crosstalk"],
         normalize_mode="reference", reference=2)
    case("STR100 and TRS1007, response and 2h, 1 6 octave, a region", real, ["response", "h2"],
         smoothing=1/6, view={"x": [200, 20000], "y": [-3, 4], "y2": [-60, 10]})
    case("QR2010, all four curves, to 50 kHz", ["QR2010"], ALL_FOUR, end_f=50000)

    # How many curve sets, and how long their names.
    case("4 sets, response", "4 short", ["response"])
    case("6 files left and right, response", "6 pairs", ["response"], normalize_mode="balance")
    case("6 files left and right, all four curves", "6 pairs", ALL_FOUR, normalize_mode="balance")
    case("14 sets with long names, response", "14 long", ["response"])
    case("14 sets with long names, response and crosstalk", "14 long", ["response", "crosstalk"])
    case("40 sets, response", "40", ["response"])
    case("40 sets, all four curves, 1 3 octave", "40", ALL_FOUR, smoothing=1/3)
    case("3 sets with names wider than the plot", "3 very long", ["response"])

    # Which curves.
    case("4 sets, crosstalk only", "4 short", ["crosstalk"])
    case("4 sets, harmonics only", "4 short", ["h2", "h3"])
    case("4 sets, response and harmonics", "4 short", ["response", "h2", "h3"])
    case("4 sets, each showing something else", "4 short", [["response"], ["crosstalk"], ["h2"], ["response", "h3"]])
    case("4 sets, one reaching 8 dB", "4 short, one peak 8", ["response"])
    case("4 sets, one mono, response and crosstalk", "4 short, one mono", ["response", "crosstalk"])
    case("4 sets, nothing shown", "4 short", [])
    case("4 sets, no show given", "4 short", None)
    case("4 sets, names missing", "4 short, names missing", ["response"])

    # The region the page sends.
    case("4 sets, response, dB range given", "4 short", ["response"], view={"y": [-2, 4.5]})
    case("4 sets, response, frequency and dB range given", "4 short", ["response"], view={"x": [500, 12000], "y": [-1, 3]})
    case("4 sets, response, 5 to 10 kHz given", "4 short", ["response"], view={"x": [5000, 10000]})
    case("4 sets, response and harmonics, both dB ranges given", "4 short", ["response", "h2", "h3"],
         view={"y": [-6, 6], "y2": [-70, 5]})
    case("4 sets, response and harmonics, left dB range only", "4 short", ["response", "h2", "h3"], view={"y": [-6, 6]})
    case("4 sets, response and harmonics, right dB range only", "4 short", ["response", "h2", "h3"], view={"y2": [-70, 5]})
    case("4 sets, crosstalk only, dB range given", "4 short", ["crosstalk"], view={"y": [-37, -12]})

    # Normalizing, and the marker.
    case("6 files left and right, Reference on the second", "6 pairs", ["response"], normalize_mode="reference", reference=1)
    case("4 sets, up to 500 Hz", "4 short", ["response"], end_f=500)

    # The smoothing written beside the SJ mark.
    case("4 sets, response, 1 12 octave", "4 short", ["response"], smoothing=1/12)
    case("4 sets, response and harmonics, 1 2 octave", "4 short", ["response", "h2", "h3"], smoothing=1/2)
    case("4 sets, response, no smoothing", "4 short", ["response"], smoothing=None)

    case("4 sets, blank footer", "4 short", ["response"], equip_info="", author="")
    return cases


def cases():
    return standard_cases() + comparison_cases()


# ---------------------------------------------------------------------------
# Drawing a case
# ---------------------------------------------------------------------------

def draw_case(engine, case, inputs):
    """
    One case through an engine.

    In:  engine - the SJPlot module to draw with; case - one of cases(); inputs - the sets of
         measurements, by name (made_up_inputs and recorded_inputs).
    Out: {"png": bytes, "svg": text} and, for a standard plot, "csv" and "plus_minus";
         or {"error": the message} when the engine stops.
    """
    import matplotlib
    # Without these the SVG's text is different on every run: matplotlib puts random names
    # on its parts and writes today's date.
    matplotlib.rcParams["svg.hashsalt"] = "sjplot image check"
    os.environ["SOURCE_DATE_EPOCH"] = "0"

    settings = case["settings"]
    sources = case["input"] if isinstance(case["input"], list) else [case["input"]]
    measurements = [measurement for source in sources for measurement in inputs[source]]
    if case.get("take") is not None:
        measurements = [measurements[i] for i in case["take"]]
    stamp = case.get("stamp")

    try:
        if case["plot"] == "standard":
            out = engine.standard_plot(measurements, settings, now=NOW, stamp=stamp)
            return {"png": out["png"], "svg": out["svg"], "csv": out["csv"], "plus_minus": out["plus_minus"]}

        # The comparison, as the page's Explorer asks for it: the curves are finished first,
        # passed as JSON, and each set is given its color and the curves to show.
        finished = engine.trim_smooth_normalize(measurements, settings)
        items = json.loads(json.dumps(finished, default=float))
        show = case["show"]
        for number, item in enumerate(items):
            item["color"] = number
            if show is not None:
                item["show"] = show[number] if (show and isinstance(show[0], list)) else show
        png = engine.comparison_plot(items, settings, now=NOW, stamp=stamp)["png"]
        # comparison_plot gives no SVG; the same figure is drawn again for it.
        svg = engine.figure_svg(engine.draw_comparison(items, settings, now=NOW, stamp=stamp))
        return {"png": png, "svg": svg}
    except Exception as error:
        return {"error": f"{type(error).__name__}: {error}"}


def file_stem(name):
    return re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_")


def pixels(png):
    from PIL import Image
    return np.asarray(Image.open(io.BytesIO(png)).convert("RGBA"))


def png_difference(saved, now):
    """
    How two PNGs differ, by the pixel.

    Out: (a sentence, or None when every pixel is the same; a picture of the difference as
         PNG bytes, or None).
    """
    if saved == now:
        return None, None
    was, new = pixels(saved), pixels(now)
    if was.shape != new.shape:
        return f"image size was {was.shape[1]} x {was.shape[0]}, now {new.shape[1]} x {new.shape[0]}", None
    differs = np.any(was != new, axis=2)
    if not differs.any():
        return None, None       # the same picture, saved as other bytes
    rows, columns = np.where(differs)
    from PIL import Image
    picture = np.full(was.shape, 255, dtype=np.uint8)
    picture[..., :3] = (was[..., :3].astype(int)*0.25 + 191).astype(np.uint8)     # the saved image, faint
    picture[differs] = (255, 0, 0, 255)
    out = io.BytesIO()
    Image.fromarray(picture).save(out, format="png")
    return (f"{int(differs.sum())} of {differs.size} pixels differ, from column {columns.min()} to {columns.max()} "
            f"and row {rows.min()} to {rows.max()} (image {was.shape[1]} x {was.shape[0]})"), out.getvalue()


def svg_difference(saved, now):
    """A sentence on how two SVG texts differ, or None when they are the same."""
    if saved == now:
        return None
    was, new = saved.split("\n"), now.split("\n")
    count = sum(a != b for a, b in zip(was, new)) + abs(len(was) - len(new))
    for number, (a, b) in enumerate(zip(was, new), start=1):
        if a != b:
            return (f"{count} of {max(len(was), len(new))} lines differ; the first is line {number}:\n"
                    f"      saved: {a[:160]}\n      now:   {b[:160]}")
    return f"the text has {len(new)} lines where it had {len(was)}"


# ---------------------------------------------------------------------------
# save, compare, list
# ---------------------------------------------------------------------------

def load_engine(path=None):
    """The engine: the working copy's SJPlot.py, or the copy at path."""
    import importlib.util
    import matplotlib
    matplotlib.use("Agg")
    spec = importlib.util.spec_from_file_location("SJPlot", path or os.path.join(ROOT, "SJPlot.py"))
    engine = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(engine)
    return engine


def save(recordings, reference):
    if os.path.exists(os.path.join(reference, INDEX)):
        sys.exit(f"{reference} already holds a saved set. It is never replaced. "
                 "To save another set, give another folder with --reference.")
    engine = load_engine()
    import matplotlib
    os.makedirs(reference, exist_ok=True)

    inputs = {**made_up_inputs(), **recorded_inputs(engine, recordings)}
    with open(os.path.join(reference, INPUTS), "w") as out:
        json.dump(inputs, out)

    saved = {}
    for case in cases():
        drawn = draw_case(engine, case, inputs)
        stem = file_stem(case["name"])
        if "error" in drawn:
            saved[case["name"]] = {"file": stem, "error": drawn["error"]}
            print(f"saved     {case['name']}: the engine stops: {drawn['error']}")
            continue
        with open(os.path.join(reference, stem + ".png"), "wb") as out:
            out.write(drawn["png"])
        with open(os.path.join(reference, stem + ".svg"), "w") as out:
            out.write(drawn["svg"])
        entry = {"file": stem, "png_sha256": hashlib.sha256(drawn["png"]).hexdigest(),
                 "svg_sha256": hashlib.sha256(drawn["svg"].encode()).hexdigest()}
        if "csv" in drawn:
            entry["csv"], entry["plus_minus"] = drawn["csv"], drawn["plus_minus"]
        saved[case["name"]] = entry
        print(f"saved     {case['name']}")
        sys.stdout.flush()

    try:
        commit = subprocess.run(["git", "-C", ROOT, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        dirty = bool(subprocess.run(["git", "-C", ROOT, "status", "--porcelain", "--untracked-files=no", "SJPlot.py"],
                                    capture_output=True, text=True).stdout.strip())
    except OSError:
        commit, dirty = "", False
    with open(os.path.join(reference, INDEX), "w") as out:
        json.dump({"engine_version": engine.__version__, "commit": commit, "engine_has_uncommitted_changes": dirty,
                   "matplotlib": matplotlib.__version__, "numpy": np.__version__,
                   "python": platform.python_version(), "computer": platform.platform(),
                   "cases": saved}, out, indent=1)
    stopped = sum("error" in entry for entry in saved.values())
    print(f"\nSaved {len(saved)} cases to {reference}. The engine stops in {stopped} of them.")


def compare(reference, only=None, engine_path=None):
    index_path = os.path.join(reference, INDEX)
    if not os.path.exists(index_path):
        sys.exit(f"{reference} holds no saved set. Run save first.")
    with open(index_path) as source:
        index = json.load(source)
    with open(os.path.join(reference, INPUTS)) as source:
        inputs = json.load(source)
    engine = load_engine(engine_path)
    import matplotlib
    if engine_path:
        print(f"Drawing with {engine_path}")
    print(f"Saved set: engine {index['engine_version']}, commit {index['commit'][:7]}, matplotlib {index['matplotlib']}, "
          f"{len(index['cases'])} cases. Now: engine {engine.__version__}, matplotlib {matplotlib.__version__}.")
    if matplotlib.__version__ != index["matplotlib"]:
        print("matplotlib is not the version the set was saved with: differences below may be its own.")

    wanted = [case for case in cases() if only is None or only in case["name"]]
    differing, images, stops, started = 0, 0, 0, time.time()
    out_folder = os.path.join(reference, "differences")
    for case in wanted:
        saved = index["cases"].get(case["name"])
        if saved is None:
            differing += 1
            print(f"{case['name']}:\n  no saved image for this case")
            continue
        drawn = draw_case(engine, case, inputs)
        lines = []
        if "error" in saved or "error" in drawn:
            stops += saved.get("error") == drawn.get("error")
            if saved.get("error") != drawn.get("error"):
                lines.append(f"  saved: {saved.get('error', 'an image')}\n  now:   {drawn.get('error', 'an image')}")
        else:
            images += 2
            with open(os.path.join(reference, saved["file"] + ".png"), "rb") as source:
                sentence, picture = png_difference(source.read(), drawn["png"])
            if sentence:
                os.makedirs(out_folder, exist_ok=True)
                with open(os.path.join(out_folder, saved["file"] + "_now.png"), "wb") as out:
                    out.write(drawn["png"])
                if picture:
                    with open(os.path.join(out_folder, saved["file"] + "_difference.png"), "wb") as out:
                        out.write(picture)
                lines.append(f"  PNG: {sentence}")
            with open(os.path.join(reference, saved["file"] + ".svg")) as source:
                sentence = svg_difference(source.read(), drawn["svg"])
            if sentence:
                os.makedirs(out_folder, exist_ok=True)
                with open(os.path.join(out_folder, saved["file"] + "_now.svg"), "w") as out:
                    out.write(drawn["svg"])
                lines.append(f"  SVG: {sentence}")
            if "csv" in saved and saved["csv"] != drawn.get("csv"):
                lines.append("  CSV: the text differs")
            if "plus_minus" in saved and saved["plus_minus"] != drawn.get("plus_minus"):
                lines.append(f"  +/- dB: saved {saved['plus_minus']}, now {drawn.get('plus_minus')}")
        if lines:
            differing += 1
            print(f"{case['name']}:")
            print("\n".join(lines))
            sys.stdout.flush()
    no_longer = len(set(index["cases"]) - {case["name"] for case in cases()})
    if no_longer:
        print(f"{no_longer} of the saved cases are no longer among the cases and were not drawn.")

    took = f"{time.time() - started:.0f} s"
    if differing == 0:
        print(f"Nothing differs: {len(wanted)} cases, {images} images (a PNG and an SVG each)"
              + (f", {stops} in which the engine stops as it did" if stops else "") + f". {took}.")
        return 0
    print(f"\n{differing} of {len(wanted)} cases differ ({took}). Every one is listed above; "
          f"the new images are in {out_folder}.")
    return 1


def main():
    parser = argparse.ArgumentParser(description="Check the engine's images against a saved set.")
    parser.add_argument("job", choices=["save", "compare", "list"])
    parser.add_argument("recordings", nargs="?", help="save only: the folder the recordings are in; only read")
    parser.add_argument("--reference", default=os.path.join(ROOT, "_captures", "image-reference"),
                        help="the folder of saved images (default: _captures/image-reference)")
    parser.add_argument("--only", metavar="TEXT", help="compare only: only the cases whose name contains TEXT")
    parser.add_argument("--engine", metavar="FILE", help="compare only: draw with this copy of the engine")
    args = parser.parse_args()

    warnings.simplefilter("ignore")
    if args.job == "list":
        for case in cases():
            print(case["name"])
        print(f"{len(cases())} cases")
    elif args.job == "save":
        if not args.recordings:
            parser.error("save needs the recordings folder")
        save(args.recordings, args.reference)
    else:
        sys.exit(compare(args.reference, args.only, args.engine))


if __name__ == "__main__":
    main()
