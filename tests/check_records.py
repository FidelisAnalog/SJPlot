"""
Check the engine's records table against the tables the page held before they moved into
the engine: TEST_RECORDS and AUTOMATIC_SETTINGS in spa/src/config/testRecords.js, as they
were at commit fcf70b7.

    python3 tests/check_records.py

Every entry is compared: each record's place in the list, its name as shown, its "With RIAA"
and "Without RIAA" settings, and its end frequency. Every difference is listed. It ends with
status 0 when there is none and 1 otherwise.

Records added to the engine since then are named in ADDED_SINCE. The page never held them, so
there is nothing to compare them with; each is only expected to sit in the list straight after
the record named for it there.

It reads the old tables from the repository's own history, so it needs git and that commit.
"""

import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, ROOT)
import SJPlot as sj

COMMIT = "fcf70b7"
FILE = "spa/src/config/testRecords.js"

# Records added to the engine after its table took over from the page's:
# the record -> the record it follows in the list.
ADDED_SINCE = {"ORTOFON-FLOKASON": "TRS1005", "CTC-300": "STR170", "IZM33S0327": "SFC-TR100",
               "GENERIC": "IZM33S0327"}


def page_tables():
    """
    The page's two tables as they were at COMMIT.

    Out: names - [(record, name as shown), ...] in the page's order;
         settings - record -> {"with_riaa": (mode, inverse), "without_riaa": (mode, inverse), "end_f": Hz}
    """
    text = subprocess.run(["git", "-C", ROOT, "show", f"{COMMIT}:{FILE}"],
                          capture_output=True, text=True, check=True).stdout
    names = re.findall(r"\{ value: '([^']+)', label: '([^']+)' \},", text.split("RECORDING_TYPES")[0])
    row = re.compile(r"'([^']+)':\s*\{ withRIAA: \{ mode: (\d), inverse: (\w+) \},\s*"
                     r"withoutRIAA: \{ mode: (\d), inverse: (\w+) \}, end_f: (\d+) \}")
    settings = {record: {"with_riaa": (int(m1), i1 == "true"), "without_riaa": (int(m2), i2 == "true"), "end_f": int(end)}
                for record, m1, i1, m2, i2, end in row.findall(text)}
    return names, settings


def main():
    names, settings = page_tables()
    lines, compared = [], 0

    engine_names = [(entry["value"], entry["label"]) for entry in sj.record_names()]
    expected = [record for record, _ in names]
    for record, follows in ADDED_SINCE.items():
        expected.insert(expected.index(follows) + 1, record)
    if [record for record, _ in engine_names] != expected:
        lines.append(f"the list of records: expected {expected} (the page's, with those added since in their places), "
                     f"the engine has {[r for r, _ in engine_names]}")
    for record, shown in names:
        row = sj.RECORDS.get(record)
        if row is None:
            lines.append(f"{record}: not in the engine's table")
            continue
        for what, was, now in (("name as shown", shown, row["name"]),
                               ("With RIAA", settings[record]["with_riaa"], tuple(row["with_riaa"])),
                               ("Without RIAA", settings[record]["without_riaa"], tuple(row["without_riaa"])),
                               ("end frequency", settings[record]["end_f"], row["end_f"])):
            compared += 1
            if was != now:
                lines.append(f"{record}, {what}: the page had {was!r}, the engine has {now!r}")
    for record in sj.RECORDS:
        if record not in settings and record not in ADDED_SINCE:
            lines.append(f"{record}: in the engine's table, not in the page's and not named as added since")
    if len(settings) != len(names):
        lines.append(f"the page listed {len(names)} records and had settings for {len(settings)}")

    if lines:
        print("\n".join(lines))
        print(f"\n{len(lines)} differences ({compared} entries compared).")
        return 1
    print(f"Nothing differs: {len(names)} records, {compared} entries compared. "
          f"Added since, not compared: {', '.join(ADDED_SINCE)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
