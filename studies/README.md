# Studies

Studies of the engine that were evaluated, each with the test harness it was run with and the
code it produced.

Nothing in this folder is run by the page, by the engine or by the checks in `tests/`. A study is
kept here so that it can be read again, run again, or picked up for something else later. Each
study's folder says what was asked, what was tried, what was found, what was decided and why.

A study describes the engine as it was at the commit it names. Its patches apply to that commit.

| Study | Outcome |
|---|---|
| [`slicing/`](slicing/README.md) | How the analysis cuts a sweep into slices: what errors and gaps that makes, and whether to change it. Evaluated 2026-12-14 and 15 against engine 19.1.0. Shelved: the gains are small on the test records and a change to the measuring method carries risk. |
