"""
Check the engine's curves against a saved set.

    python3 tests/check_curves.py save    RECORDINGS [--baseline DIR] [--cut-files LIST]
    python3 tests/check_curves.py compare RECORDINGS [--baseline DIR] [--kind KIND] [--over DB]

save     Runs every listed file through the engine and writes its curves: the four curves of
         each sweep as analyzed, at full precision, and the same curves as the Standard tab
         plots them (smoothing 0.5, 0 dB at 1 kHz, the record's end frequency). The first set
         saved is the baseline. It is never replaced: save stops if the folder already holds one.

compare  Runs the same files again and lists every point that differs from the saved one: the
         frequency, both values and the difference. It also lists any RIAA setting or end
         frequency that the engine's records table now gives differently from the one saved
         beside the curves. It ends with status 0 when nothing differs and 1 when anything does.

         --kind recording, or --kind sweep: only the full recordings, or only the cut files.
         --over DB: judge by a line instead of to the last digit. Only the response as the
         Standard tab plots it is looked at, up to 20 kHz, and only points that moved by
         more than DB are listed, with a count by region at the end.

RECORDINGS is the folder the recordings are in. It is only read; nothing is written there.

The saved curves are measurements of real cartridges and are not part of the repository. They
go to _captures/baseline in the working copy unless --baseline says otherwise. So does the list
of cut files (--cut-files; cut_files.json in the baseline folder unless given), because it holds
the names of people's own recordings: a JSON list of {"file", "record", "recording_type"}, where
recording_type is "without" or "with" (RIAA).

Run by hand when the code it covers is touched. It is not part of any build.
"""

import argparse
import json
import math
import os
import subprocess
import sys
import warnings

import numpy as np
import scipy

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, ROOT)
import SJPlot as sj

# Full recordings of a test record's sweep bands: file name, record. Each is run as a full
# recording, with its record's "Without RIAA" settings. All 13 were recorded without RIAA.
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

# What the Standard tab asks for, apart from the record's end frequency.
STANDARD = {"smoothing": 0.5, "normalize": 1000, "normalize_mode": "balance", "start_f": None}

# A recording run with the wrong recording type is tilted by tens of dB. One run with the right
# type is flat to a few dB between these two stretches. More than this, and the type is wrong.
TILT_LIMIT_DB = 8.0

INDEX = "index.json"


def table_settings(record, recording_type):
    """
    What the engine's records table gives for a record and a recording type ("with" or "without").

    Out: {"riaa_mode", "riaa_inverse", "end_f"}
    """
    row = sj.RECORDS[record]
    mode, inverse = row[recording_type + "_riaa"]
    return {"riaa_mode": mode, "riaa_inverse": inverse, "end_f": row["end_f"]}


def files_to_save(cut_files_path):
    """
    Every file the check runs, with the settings it is run with.

    Out: a list of {"file", "record", "kind", "recording_type", "riaa_mode", "riaa_inverse", "end_f"}
    """
    wanted = [{"file": name, "record": record, "kind": "recording", "recording_type": "without"}
              for name, record in FULL_RECORDINGS]
    with open(cut_files_path) as source:
        for entry in json.load(source):
            wanted.append({"file": entry["file"], "record": entry["record"], "kind": "sweep",
                           "recording_type": entry["recording_type"]})
    for entry in wanted:
        entry.update(table_settings(entry["record"], entry["recording_type"]))
    return wanted


def run_engine(recordings, entry):
    """
    One file through the engine, as the Standard tab asks for it: the record and the recording
    type are given, and the engine takes the RIAA settings and the end frequency from its own
    records table.

    Out: a list with one item per sweep: {"channel", "as_analyzed": the four curves,
         "standard": the same four as the Standard tab plots them}. A curve is {"f": [...], "db": [...]}.
    """
    file_settings = {"id": entry["file"], "name": entry["file"],
                     "test_record": entry["record"], "recording_type": entry["recording_type"] + "_riaa"}
    results = sj.analyze_file(os.path.join(recordings, entry["file"]), file_settings)
    finished = sj.trim_smooth_normalize(results, {**STANDARD, "end_f": "record"})

    def curves(source):
        return {name: {"f": [float(f) for f in source[name]["f"]],
                       "db": [float(a) for a in source[name]["db"]]} for name in sj.CURVE_NAMES}

    return [{"channel": result["channel"], "as_analyzed": curves(result), "standard": curves(done)}
            for result, done in zip(results, finished)]


def tilt_db(response):
    """
    How far a response is tilted: its level low down against its level high up, in dB.
    Around 0 for a recording run with the right recording type; tens of dB with the wrong one.
    """
    f, a = np.asarray(response["f"]), np.asarray(response["db"])

    def level(low, high):
        inside = a[(f >= low) & (f <= high)]
        return float(np.median(inside)) if len(inside) >= 3 else None

    # A sweep from 20 or 40 Hz: 100 to 300 Hz against 3 to 6 kHz. One from 500 Hz or 1 kHz:
    # its first octave against 8 to 12 kHz.
    low_level, high_level = level(100, 300), level(3000, 6000)
    if low_level is None:
        low_level, high_level = level(f[0], 2 * f[0]), level(8000, 12000)
    if low_level is None or high_level is None:
        return math.inf
    return low_level - high_level


def baseline_file(baseline, name):
    return os.path.join(baseline, name + ".json")


def save(recordings, baseline, cut_files_path):
    if os.path.exists(os.path.join(baseline, INDEX)):
        sys.exit(f"{baseline} already holds a saved set. It is never replaced. "
                 "To save another set, give another folder with --baseline.")
    os.makedirs(baseline, exist_ok=True)

    saved, left_out = [], []
    for entry in files_to_save(cut_files_path):
        if not os.path.exists(os.path.join(recordings, entry["file"])):
            left_out.append({"file": entry["file"], "why": "not found in the recordings folder"})
            print(f"LEFT OUT  {entry['file']}: not found in the recordings folder")
            continue
        try:
            sweeps = run_engine(recordings, entry)
        except Exception as error:
            left_out.append({"file": entry["file"], "why": f"the engine stopped: {error}"})
            print(f"LEFT OUT  {entry['file']}: the engine stopped: {error}")
            continue
        tilt = tilt_db(sweeps[0]["as_analyzed"]["response"])
        if abs(tilt) > TILT_LIMIT_DB:
            left_out.append({"file": entry["file"], "why": f"tilted by {tilt:+.1f} dB: wrong recording type"})
            print(f"LEFT OUT  {entry['file']}: tilted by {tilt:+.1f} dB with \"{entry['recording_type']} RIAA\": wrong recording type")
            continue
        with open(baseline_file(baseline, entry["file"]), "w") as out:
            json.dump({**entry, "sweeps": sweeps}, out)
        saved.append(entry["file"])
        print(f"saved     {entry['file']}: {len(sweeps)} sweep{'s' if len(sweeps) != 1 else ''}, tilt {tilt:+.1f} dB")
        sys.stdout.flush()

    try:
        commit = subprocess.run(["git", "-C", ROOT, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        dirty = bool(subprocess.run(["git", "-C", ROOT, "status", "--porcelain", "--untracked-files=no"],
                                    capture_output=True, text=True).stdout.strip())
    except OSError:
        commit, dirty = "", False
    with open(os.path.join(baseline, INDEX), "w") as out:
        json.dump({"engine_version": sj.__version__, "commit": commit, "uncommitted_changes": dirty,
                   "numpy": np.__version__, "scipy": scipy.__version__,
                   "files": saved, "left_out": left_out}, out, indent=1)
    print(f"\nSaved {len(saved)} files to {baseline}. Left out: {len(left_out)}.")


def differences(saved_sweeps, new_sweeps):
    """
    Every difference between two runs of one file, as lines of text.
    Also gives the number of points compared.
    """
    lines, compared = [], 0
    if len(saved_sweeps) != len(new_sweeps):
        lines.append(f"  sweeps: saved {len(saved_sweeps)}, now {len(new_sweeps)}")
    for number, (old, new) in enumerate(zip(saved_sweeps, new_sweeps), start=1):
        sweep = f"sweep {number} ({old['channel'] or 'no channel'})"
        if old["channel"] != new["channel"]:
            lines.append(f"  {sweep}: channel saved {old['channel']}, now {new['channel']}")
        for stage, stage_name in (("as_analyzed", "as analyzed"), ("standard", "as Standard plots")):
            for curve in sj.CURVE_NAMES:
                was = dict(zip(old[stage][curve]["f"], old[stage][curve]["db"]))
                now = dict(zip(new[stage][curve]["f"], new[stage][curve]["db"]))
                for f in sorted(set(was) | set(now)):
                    where = f"  {sweep}, {stage_name}, {curve}, {f:g} Hz:"
                    if f not in now:
                        lines.append(f"{where} saved {was[f]!r}, now no point")
                    elif f not in was:
                        lines.append(f"{where} saved no point, now {now[f]!r}")
                    else:
                        compared += 1
                        same = was[f] == now[f] or (math.isnan(was[f]) and math.isnan(now[f]))
                        if not same:
                            lines.append(f"{where} saved {was[f]!r}, now {now[f]!r}, difference {now[f] - was[f]:+.3e} dB")
    return lines, compared


REGIONS = (("below 50 Hz", 0, 49), ("50 Hz to 1 kHz", 50, 999), ("1 to 20 kHz", 1000, 20000))


def moves_over(saved_sweeps, new_sweeps, line_db, tally):
    """
    The points of the plotted response, up to 20 kHz, that moved by more than line_db,
    as lines of text. tally (region -> [points, points over the line]) is added to.
    """
    lines = []
    if len(saved_sweeps) != len(new_sweeps):
        lines.append(f"  sweeps: saved {len(saved_sweeps)}, now {len(new_sweeps)}")
    for number, (old, new) in enumerate(zip(saved_sweeps, new_sweeps), start=1):
        sweep = f"sweep {number} ({old['channel'] or 'no channel'})"
        was = dict(zip(old["standard"]["response"]["f"], old["standard"]["response"]["db"]))
        now = dict(zip(new["standard"]["response"]["f"], new["standard"]["response"]["db"]))
        for f in sorted(set(was) | set(now)):
            if f > 20000:
                continue
            if f not in now or f not in was:
                lines.append(f"  {sweep}, {f:g} Hz: saved {'no point' if f not in was else format(was[f], '+.2f')}, "
                             f"now {'no point' if f not in now else format(now[f], '+.2f')}")
                continue
            moved = now[f] - was[f]
            for name, low, high in REGIONS:
                if low <= f <= high:
                    tally[name][0] += 1
                    tally[name][1] += abs(moved) > line_db
            if abs(moved) > line_db:
                lines.append(f"  {sweep}, {f:g} Hz: saved {was[f]:+.2f}, now {now[f]:+.2f}, moved {moved:+.2f} dB")
    return lines


def compare(recordings, baseline, kind=None, line_db=None):
    index_path = os.path.join(baseline, INDEX)
    if not os.path.exists(index_path):
        sys.exit(f"{baseline} holds no saved set. Run save first.")
    with open(index_path) as source:
        index = json.load(source)
    print(f"Saved set: engine {index['engine_version']}, commit {index['commit'][:7]}, {len(index['files'])} files. "
          f"Engine now: {sj.__version__}.")
    if line_db is not None:
        print(f"Judged by a line: the response as Standard plots it, up to 20 kHz; points that moved by more than {line_db:g} dB.")

    files_run, files_differing, total_lines, total_compared, total_sweeps = 0, 0, 0, 0, 0
    tally = {name: [0, 0] for name, _, _ in REGIONS}
    for name in index["files"]:
        with open(baseline_file(baseline, name)) as source:
            entry = json.load(source)
        if kind is not None and entry["kind"] != kind:
            continue
        files_run += 1
        saved_sweeps = entry.pop("sweeps")
        try:
            new_sweeps = run_engine(recordings, entry)
        except Exception as error:
            lines, compared = [f"  the engine stopped: {error}"], 0
        else:
            # Through JSON and back, so both sides are read the same way.
            new_sweeps = json.loads(json.dumps(new_sweeps))
            if line_db is None:
                lines, compared = differences(saved_sweeps, new_sweeps)
            else:
                lines, compared = moves_over(saved_sweeps, new_sweeps, line_db, tally), 0
            total_sweeps += len(new_sweeps)
        # The settings the curves were saved with, against what the records table gives now.
        for key, now in table_settings(entry["record"], entry["recording_type"]).items():
            if entry[key] != now:
                lines.insert(0, f"  settings: {key} was {entry[key]!r} when saved; the records table now gives {now!r}")
        total_compared += compared
        if lines:
            files_differing += 1
            total_lines += len(lines)
            print(f"{name}: {len(lines)} {'points' if line_db is not None else 'differences'}")
            print("\n".join(lines))
            sys.stdout.flush()

    if line_db is not None:
        print("\nBy region: points compared, and points that moved by more than the line")
        for name, _, _ in REGIONS:
            print(f"  {name:<15} {tally[name][0]:>6}  {tally[name][1]:>5}")
        print(f"{total_lines} points listed in {files_differing} of {files_run} files ({total_sweeps} sweeps).")
        return 1 if files_differing else 0
    if files_differing == 0:
        print(f"Nothing differs: {files_run} files, {total_sweeps} sweeps, {total_compared} points compared.")
        return 0
    print(f"\n{total_lines} differences in {files_differing} of {files_run} files "
          f"({total_compared} points compared). Every one is listed above.")
    return 1


def main():
    parser = argparse.ArgumentParser(description="Check the engine's curves against a saved set.")
    parser.add_argument("job", choices=["save", "compare"])
    parser.add_argument("recordings", help="the folder the recordings are in; only read")
    parser.add_argument("--baseline", default=os.path.join(ROOT, "_captures", "baseline"),
                        help="the folder of saved curves (default: _captures/baseline)")
    parser.add_argument("--cut-files", help="save only: the list of cut files (default: cut_files.json in the baseline folder)")
    parser.add_argument("--kind", choices=["recording", "sweep"], help="compare only: only the full recordings, or only the cut files")
    parser.add_argument("--over", type=float, metavar="DB",
                        help="compare only: list only points of the plotted response, up to 20 kHz, that moved by more than DB")
    args = parser.parse_args()

    warnings.simplefilter("ignore")
    if args.job == "save":
        save(args.recordings, args.baseline, args.cut_files or os.path.join(args.baseline, "cut_files.json"))
    else:
        sys.exit(compare(args.recordings, args.baseline, args.kind, args.over))


if __name__ == "__main__":
    main()
