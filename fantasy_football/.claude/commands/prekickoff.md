---
description: Right before a kickoff window, pull the latest LateRound weekly ranks, DK props and Sleeper statuses, and re-save the week's own-projections snapshot for Tuesday's grading.
argument-hint: "[week] (default: the schedule's current week)"
---

# /prekickoff — last pull before lock, for grading

The week's grading snapshot (`projections/data/usage_weekly/<season>-w<NN>.json`) is
graded as it stood when it was last written. On 2026-12-13 it was written at 10:58 CT
with LateRound's 8:40 ET ranks and a 9:17 Sleeper status copy: LateRound updated at
11:39 ET and Gibbs went Out at ~10:40, so it graded a model that "projected" an Out
player as the top RB. This command is the last write before the noon CT window.

Run it ONLY before the week's main kickoff (noon CT Sunday). The snapshot is one file
per week and the props for a game that has started are live-game numbers: re-running
after kickoff would grade the early games against prices set while they were being
played. If the time is past the first Sunday kickoff, stop and say so.

Arguments: `$ARGUMENTS` (optional week). Otherwise take the week from `weekly.sh`'s
own output, never by counting.

Work in `/Users/jvonderhoff/Development/projects/fantasy_football`.

## 1. LateRound weekly (Claude in Chrome, signed in)

Follow the memory note on LateRound captures and `projections/tools/lateround-capture.js`:
one FRESH tab at `lateround.com/rankings-tiers/weekly-rankings/`, read the
`LAST UPDATED` line, build the four CSVs into ONE JSON bundle and download it once as
`~/Downloads/lateround-weekly-<date>-<HHMM>.json`. Then write each entry into
`projections/data/` with `projections/.venv/bin/python -I`. Close the tab.
- "No access" or a login page: skip LateRound, never type a password, and say so.
- `LAST UPDATED` no newer than the capture already held: skip the download.

## 2. Props, Sleeper sync and the LateRound export

`cd sleeper && tools/weekly.sh` ONCE (it makes a live sportsbook scrape and runs
`export_lateround.py --week N`). Note its week and every `!!` line.

## 3. The snapshot

From `projections/`: `.venv/bin/python tools/export_usage_weekly.py`. It refetches
Sleeper's injury statuses itself if its copy is over 30 minutes old.

## Rules

Read-only toward the leagues: never set a lineup, add, drop or claim. Do not commit,
push or edit code; report anything broken. This feeds grading only, never a lineup.

## Report (short)

```
Pre-kickoff pull, week <N>, <HH:MM> CT
LateRound: <LAST UPDATED> (<captured | unchanged | skipped: why>)
Props: <n> players priced, <age>
Snapshot: <n> players, <with_props> with props, <with_lr> with LR, statuses <age>
```
Then any `!!` lines, quoted. Nothing else.
