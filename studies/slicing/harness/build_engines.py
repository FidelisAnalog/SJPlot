"""
Build every engine the study compared, from the engine as it stood at the study's commit and the
patches in ../patches. Nothing in the repository is changed: the files go to work/, which is not tracked.

    python3 build_engines.py

It takes SJPlot.py as it was at a7bd1b0 (engine 19.1.0) out of the repository's history, applies each
stack of patches with `git apply` in a folder of its own, and stops if a patch does not apply. So a
run that ends with "all built" is also the check that every patch still applies to that commit.

    work/SJPlot_today.py            the engine at a7bd1b0, nothing applied
    work/SJPlot_rumble.py           1
    work/SJPlot_fixes.py            1 + 2             ("the fixes" of round three)
    work/SJPlot_slope.py            1 + 2 + 3a        (the first study branch)
    work/SJPlot_measured.py         1 + 2 + 3b        (the second study branch)
    work/SJPlot_left_out.py         1 + 2 + 3c
    work/SJPlot_speed_alone.py      alone/2           (each of these on a7bd1b0 by itself)
    work/SJPlot_measured_alone.py   alone/3b
    work/SJPlot_left_out_alone.py   alone/3c
    work/comparison_today.js        the page's Explorer CSV code at a7bd1b0
    work/comparison_changed.js      the same with patch 4

make_ends.py and make_proto.py then build the two adjustable engines from these.
"""
import os
import shutil
import subprocess
import sys
import tempfile

import benchlib as B

PATCHES = os.path.join(B.HERE, "..", "patches")
STACKS = {
    "today": [],
    "rumble": ["1-rumble-search.patch"],
    "fixes": ["1-rumble-search.patch", "2-speed-correction.patch"],
    "slope": ["1-rumble-search.patch", "2-speed-correction.patch", "3a-first-point-level-moved-along-the-slope.patch"],
    "measured": ["1-rumble-search.patch", "2-speed-correction.patch", "3b-first-point-plotted-where-measured.patch"],
    "left_out": ["1-rumble-search.patch", "2-speed-correction.patch", "3c-first-point-left-out.patch"],
    "speed_alone": ["alone/2-speed-correction_alone.patch"],
    "measured_alone": ["alone/3b-first-point-plotted-where-measured_alone.patch"],
    "left_out_alone": ["alone/3c-first-point-left-out_alone.patch"],
}
PAGE_FILE = "spa/src/plot/comparison.js"


def at_base(path):
    """A file as it was at the study's commit."""
    shown = subprocess.run(["git", "-C", B.ROOT, "show", f"{B.BASE}:{path}"], capture_output=True, text=True)
    if shown.returncode != 0:
        raise SystemExit(f"Commit {B.BASE} is not in this repository's history, or it has no {path}:\n{shown.stderr}")
    return shown.stdout


def apply(folder, patch):
    done = subprocess.run(["git", "apply", os.path.abspath(os.path.join(PATCHES, patch))], cwd=folder, capture_output=True, text=True)
    if done.returncode != 0:
        raise SystemExit(f"{patch} does not apply:\n{done.stderr}")


if __name__ == "__main__":
    os.makedirs(B.WORK, exist_ok=True)
    engine, page = at_base("SJPlot.py"), at_base(PAGE_FILE)
    for name, stack in STACKS.items():
        folder = tempfile.mkdtemp()
        try:
            with open(os.path.join(folder, "SJPlot.py"), "w") as out:
                out.write(engine)
            for patch in stack:
                apply(folder, patch)
            compile(open(os.path.join(folder, "SJPlot.py")).read(), name, "exec")
            shutil.copy(os.path.join(folder, "SJPlot.py"), os.path.join(B.WORK, f"SJPlot_{name}.py"))
        finally:
            shutil.rmtree(folder)
        print(f"work/SJPlot_{name}.py: {' + '.join(stack) or 'the engine at ' + B.BASE}")

    folder = tempfile.mkdtemp()
    try:
        os.makedirs(os.path.join(folder, os.path.dirname(PAGE_FILE)))
        with open(os.path.join(folder, PAGE_FILE), "w") as out:
            out.write(page)
        shutil.copy(os.path.join(folder, PAGE_FILE), os.path.join(B.WORK, "comparison_today.js"))
        apply(folder, "4-explorer-csv-two-decimals.patch")
        shutil.copy(os.path.join(folder, PAGE_FILE), os.path.join(B.WORK, "comparison_changed.js"))
    finally:
        shutil.rmtree(folder)
    print("work/comparison_today.js, work/comparison_changed.js: the page's Explorer CSV code, without and with 4-explorer-csv-two-decimals.patch")
    print("all built")
