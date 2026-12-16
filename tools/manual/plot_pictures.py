"""
Make the manual's two plot pictures, drawn by the engine itself with arrows added.

    python3 tools/manual/plot_pictures.py [picture.png ...]

images/manual/plot.png       a plot with its parts pointed out
images/manual/unmeasured.png a stretch where points could not be measured

With no names, both. An arrow is given the curve and the frequency it points at, and finds the level itself, so it
stays on its curve when the plot's ranges or shape change. Needs make_recordings.py to have
been run. The date on the plots is fixed, so a picture changes only when the drawing does.
"""

import sys
from datetime import datetime
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT))
import SJPlot  # noqa: E402

NOW = datetime(2026, 12, 16, 12, 0)
OUT = ROOT / "images" / "manual"
LABEL = dict(boxstyle="round,pad=0.35", facecolor="#ffc928", edgecolor="#1c1c1c", linewidth=0.8)
ARROW = dict(arrowstyle="-|>", color="#1c1c1c", linewidth=1.4, shrinkA=0, shrinkB=2)


def finished(name, record, settings):
    measurements = SJPlot.analyze_file(str(HERE / "recordings" / name),
                                       {"test_record": record, "recording_type": "without_riaa", "id": 0})
    if len(measurements) != 2:
        raise SystemExit(f"{name}: expected two sweeps, found {len(measurements)}")
    return SJPlot.trim_smooth_normalize(measurements, settings)


def point_at(ax, text, target, label, **more):
    """A label with an arrow to target, a point on ax. label: where it goes, as a fraction of ax."""
    ax.annotate(text, xy=target, xytext=label, textcoords="axes fraction", fontsize=12, color="#111111",
                ha="center", va="center", bbox=LABEL, arrowprops=ARROW, zorder=50, annotation_clip=False, **more)


def level(curve, f):
    return float(np.interp(f, curve["f"], curve["db"]))


def plot_picture():
    settings = {"plot_info": "Example MM / 47k 150pF / TRS-1007", "equip_info": "Arm -> Phonostage -> ADC",
                "author": "Author Name", "end_f": 20000}
    left, right = finished("Example MM 47k 150pF TRS1007.wav", "TRS1007", settings)
    fig = SJPlot.draw_standard([left, right], settings, now=NOW)
    upper, lower, harmonics = fig.axes

    point_at(upper, "Left is blue, right is red", (6500, level(right["response"], 6500)), (0.78, 0.22))
    point_at(upper, "Set to 0 dB at this frequency", (1000, 3.2), (0.4, 0.82))
    point_at(upper, "Highest and lowest point, from that\nchannel's own level at the same frequency",
             (0.13, 0.25), (0.35, 0.2), xycoords="axes fraction")

    point_at(lower, "Response", (300, level(left["response"], 300)), (0.33, 0.83))
    point_at(lower, "Crosstalk", (28, level(right["crosstalk"], 28)), (0.14, 0.52))
    point_at(lower, "2nd harmonic", (350, level(left["h2"], 350)), (0.36, 0.56), xycoords=harmonics.transData)
    point_at(lower, "3rd harmonic", (1500, level(right["h3"], 1500)), (0.7, 0.22), xycoords=harmonics.transData)
    point_at(lower, "Scale for response\nand crosstalk", (0, 0.74), (0.1, 0.74), xycoords="axes fraction")
    point_at(lower, "Scale for the\nharmonics", (1, 0.74), (0.92, 0.74), xycoords="axes fraction")
    save(fig, "plot.png")


def unmeasured_picture():
    settings = {"plot_info": "", "equip_info": "", "end_f": 50000}
    sweeps = finished("Example MM 47k 150pF QR2010.wav", "QR2010", settings)
    gap = max((g for sweep in sweeps for g in sweep["response"]["gaps"]), key=lambda g: g[1] - g[0])
    fig = SJPlot.draw_standard(sweeps, settings, now=NOW)
    upper = fig.axes[0]
    for ax in fig.axes[1:]:
        ax.remove()
    for text in list(fig.texts):
        text.remove()
    upper.get_legend().remove()
    for artist in list(upper.artists):
        artist.remove()
    upper.set_title("")
    upper.set_xlim(25000, 48000)
    upper.tick_params(labelbottom=True, which="both")
    upper.set_xticks([30000, 40000], ["30k", "40k"], minor=True)
    upper.set_xlabel("Frequency (Hz)")
    middle = (gap[0]*gap[1])**0.5
    curve = next(s["response"] for s in sweeps if gap in s["response"]["gaps"])
    point_at(upper, "No points measured here:\nshaded, with a weaker line", (middle, level(curve, middle)), (0.25, 0.2))
    point_at(upper, "Measured", (33000, level(curve, 33000)), (0.55, 0.85))
    save(fig, "unmeasured.png")


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_bytes(SJPlot.figure_png(fig))
    print("images/manual/" + name)


if __name__ == "__main__":
    pictures = {"plot.png": plot_picture, "unmeasured.png": unmeasured_picture}
    wanted = sys.argv[1:] or list(pictures)
    unknown = [name for name in wanted if name not in pictures]
    if unknown:
        raise SystemExit(f"Not a plot picture: {', '.join(unknown)}. They are {', '.join(pictures)}.")
    for name in wanted:
        pictures[name]()
