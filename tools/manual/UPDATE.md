# Updating the release notes, the manual and the README

How to bring `RELEASE_NOTES.md`, `MANUAL.md` and `README.md` up to date with the page and the engine. All three come from one list of changes.

## 1. Find what changed

The comment at the top of `MANUAL.md` names the commit the three files were last checked against.

```bash
git log --oneline <that commit>..HEAD
git diff <that commit>..HEAD -- SJPlot.py spa/src ENGINE.md README.md RELEASE_NOTES.md
```

Go by the code; commit messages leave things out. Keep the changes a user of the page would notice:

- a control added, removed, renamed or moved, or with a different default or choices
- a test record added, or its RIAA settings, end frequency or correction changed
- a different result: what is plotted, where a curve starts or stops, how it is leveled or smoothed
- a file that now works or no longer does; a new or reworded message
- what a download holds
- a difference in speed large enough to feel

Leave out everything internal: Google Analytics and other usage tracking, refactoring, tests, studies, build and publishing. The one exception is the README's "For Developers": correct it if a command, file or engine call it gives has changed. If nothing is left, go to step 6.

## 2. Write the release notes

The changes a user would notice go in `RELEASE_NOTES.md`, under the version they came out in. Internal work does not, even when it is most of the release. The version is the engine's `__version__` at that commit. Read the entries already there first: some of the changes may be in them.

The newest version is first. An entry looks like this:

```markdown
## 19.1.1

December 15, 2026

### Explorer

* The plot stays up when every curve is turned off. Before, the plot and the downloads disappeared.

### CSV

* Fixed: the Explorer's CSV could show -0.00. It is now 0.00.
```

- The heading is the version number alone, because links to the entry are made from it.
- The date is the day the version went live on the site. Until then the line is "Not released yet."
- Group the changes under headings by subject once there are more than a few: Test records, Explorer, Plots, CSV, and so on. A short entry needs none.
- Each bullet says what is different for the user, then how it was before if that is not plain. A repair starts with "Fixed:".
- When results move, say by how much, over what range, and for which recordings, with figures from a measurement.
- "For developers", last, is only for a change that someone calling the engine from their own code has to act on.
- A change that went live without a new version number goes in the entry for the version it went out under.
- Entries for versions already out are otherwise left as they are.

## 3. Find where the manual and the README describe it

| What changed | `MANUAL.md` | `README.md` |
|---|---|---|
| A control | The numbered list under its picture | |
| Standard's or Advanced's settings | "Advanced": the comparison table | |
| A test record | "Advanced": the RIAA table, and number 2 if it has a correction of its own. "Your recording": Generic | Supported Test Records |
| How sweeps are found, or file formats and rates | "Your recording" | Features |
| What is plotted, or where curves start and stop | "Reading the plot" | Features |
| A plot style | "Standard": Plot styles | Features, Example Output |
| A message | "When something goes wrong" | |
| A main feature | Its own section | Features |
| The version | The comment at the top | Near the top |
| The build, a file or an engine call | | For Developers |

How the page is used goes in the manual only.

## 4. Write the manual and the README

Check every statement against the code, or by running the engine. `RECORDS` in `SJPlot.py` settles anything about a record, and `spa/src/components` what a control is called and does. Take care with "only", "always" and "needed": say what else is possible.

- Fix what is wrong or missing. Leave what is right as it is, and keep the order of the sections.
- Short, plain sentences. American spelling. The page's own names for its controls, in bold.
- A numbered entry is the control's name in bold, a colon, then what it does in one to three sentences.
- A test record's row in the README is its name, then the maker, title and frequency range.
- A message is quoted as the page shows it, with what to do about it.
- Say what a curve is and how it is measured, not what level is good or normal.

## 5. Remake the pictures that are out of date

Only those whose content changed: a control in the picture was added, removed, renamed or moved, or the plot is drawn differently. A new version number in a plot's corner is not a reason.

| Picture in `images/manual` | What it shows | Script |
|---|---|---|
| `standard.png` | Standard's settings | `page_pictures.mjs` |
| `standard-plot.png` | A finished plot and the buttons around it | `page_pictures.mjs` |
| `advanced.png` | Advanced's settings, numbering those Standard does not have | `page_pictures.mjs` |
| `explorer-files.png` | The Explorer's files and curves | `page_pictures.mjs` |
| `explorer-plot.png` | The Explorer's plot, its settings and downloads | `page_pictures.mjs` |
| `plot.png` | A plot with arrows to its parts | `plot_pictures.py` |
| `unmeasured.png` | A stretch that could not be measured | `plot_pictures.py` |

From the repository's root, naming the pictures to make:

```bash
python3 tools/manual/make_recordings.py
python3 tools/manual/plot_pictures.py plot.png

(cd spa && npm ci && npm run build)
(cd tools/manual && npm ci)
node tools/manual/page_pictures.mjs advanced.png
```

The plot pictures need Python with NumPy, SciPy and Matplotlib; the page pictures need Node and Google Chrome.

- The numbers come from the lists of marks in `page_pictures.mjs`, in order. To number a new control, add a mark there and an entry at the same place in the manual's list.
- A script that stops because it cannot find a control means the control changed. Correct its mark, and its entry in the manual.
- Look at each picture made. A number is beside its control and covers nothing; an arrow points at what its label says.

The README's example plots, `images/example_*.png`, are not made by these scripts.

## 6. Finish

- Set the commit and version in the comment at the top of `MANUAL.md`, even when nothing else changed.
- The README's version and the newest release notes entry are the engine's `__version__`.
- Every link between sections, and to a picture, works.

## 7. Give the new release notes as BBCode

Last of all, put what is new in the release notes in the session's final message as BBCode, in one code block, ready to copy into a forum post. Do not save it to a file.

Give only what this update added: a whole entry when the version is new, or just the added bullets, under their version, when it is not. The words are the same as in `RELEASE_NOTES.md`. If nothing was added, say so.

```bbcode
[SIZE=5][B]SJPlot 19.1.1[/B][/SIZE]
[URL='https://myhi.fi/tools/sjplot']myhi.fi/tools/sjplot[/URL]

[B]Explorer[/B]
[LIST]
[*]The plot stays up when every curve is turned off. Before, the plot and the downloads disappeared.
[/LIST]
[B]CSV[/B]
[LIST]
[*]Fixed: the Explorer's CSV could show -0.00. It is now 0.00.
[/LIST]
```

| In `RELEASE_NOTES.md` | In BBCode |
|---|---|
| `## 19.1.1` | `[SIZE=5][B]SJPlot 19.1.1[/B][/SIZE]`, with the link to the page under it. No date: the post has its own |
| `### Explorer` | `[B]Explorer[/B]` |
| A list, and each `*` | `[LIST]` and `[/LIST]` around it, `[*]` for each |
| `**bold**` | `[B]bold[/B]` |
| `` `code` `` | `[ICODE]code[/ICODE]` |
| `[text](address)` | `[URL='address']text[/URL]`, with the whole address. A link to a file in the repository starts `https://github.com/FidelisAnalog/SJPlot/blob/main/` |
