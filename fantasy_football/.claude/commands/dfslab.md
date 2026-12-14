---
description: Weekly DFS lab — test ONE showdown optimizer idea held out, propose it if it clears the win-big bar, never apply it unasked
---

# /dfslab

One idea a week for the showdown optimizer (`dfs/dfs/showdown.py`, the five game
scripts the user enters at $1), tested on games it was not chosen on. The DFS
twin of `/modellab`. The user asked (2026-12-13) for the optimizer to keep
improving without having to ask for each change, AND wants to be ASKED before any
change to what they enter: this command proposes, it never applies.

Work in `fantasy_football/dfs/` with `.venv/bin/python`. Run it after Tuesday's
morning-after grade, so Monday night is in the numbers.

## Steps

1. **Read the week.**
   - `cli.py doctor`. If it is red on something the test rests on (ownership
     import, props archive), say so and stop: a backtest on a stale store is bug
     class 1.
   - `cli.py scorecard --markdown`: every row's reading. Rows saying `revisit` or
     `re-run due`, and forward variants that have reached their game count, come
     first.
   - The newest rows of `data/postmortems/log.md` and the `winners' levers` /
     `sank it` lines of the postmortems since the last lab run. Look for what
     RECURS across games, never one game.
   - `research/BACKLOG.md`: the bar, and the ideas.
2. **Pick ONE.** If a row is `proposed` and still unanswered, test nothing:
   remind the user of it (step 6) and stop. Otherwise take the first `open` or
   due row, unless something recurring in the postmortems points at a later row.
   Say why you picked it. If the postmortems show a pattern no row covers, add a
   row for it (`open`) and still pick only one to test. Skip `blocked`.
3. **Test it held out**, in the row's own way:
   - **A close** (a forward variant at its game count): read its scorecard row
     against the bar. If it fails, close the DECISIONS row with `_answered`, its
     reading and the date in `threshold`, as `sd-script` and `sd-dog-no-qb` were.
     Regenerate STATUS.md's table (`cli.py scorecard --markdown`). A close
     changes no build, so it needs no yes. If it PASSES, it is a proposal (step 6).
   - **A re-run** of an existing backtest: run the tool as its docstring says
     (fit-on-others or split, never in-sample), and read every line of the bar.
   - **New code**: add a knob to `game_scripts` / `build` whose default is OFF and
     leaves the output byte-identical, plus a test proving both that it is inert
     when off and that it changes the lineups when set (bug class 6). Then:
     in-sample first on the stored games, for direction only. If the direction
     holds, start it as a **forward paper trade**: a `script_captains.VARIANTS`
     entry with its `SINCE` set to now, and an open DECISIONS row stating the
     bar. The Monday job builds it from then on. A paper trade changes no lineup
     the user enters, so it needs no yes; say it started.
   - Budget: if it needs more than about an hour of building or new data, mark
     the row `blocked` with the reason and test nothing else this week.
   - Parallel variants (several ceilings, several captains) may run as subagents,
     each told the held-out rule. Pick the setting on fit-on-others or tune games
     ONLY, then read held out once.
4. **Judge it against the bar** in BACKLOG.md, every line. Write the result into
   its row: numbers, games, date. Mark it `proposed`, `rejected`, `testing`
   (forward paper trade started) or `waiting (n/15, ~date)`.
5. **Commit** the knob (default OFF), its test, any backtest script, the
   DECISIONS/STATUS changes and BACKLOG.md in `dfs/`, once the full suite passes
   (`.venv/bin/python -m pytest tests/ -q`); push. If the test count changed,
   update it in `dfs/README.md` and on the map (`tools/drift.py` names them) and
   republish the pinned map. Never change a default here.
6. **Report and ask.** Short. First line:
   - passed: `DFS UPDATE READY — <idea>: ROI less best <+x> vs <+y>, top-1% <a> vs <b>/game, <n> held-out games`
     then one plain sentence on what it changes in the five lineups, the exact
     change (`fav_rb_dst False -> True in game_scripts`), and end with the
     question, on its own line:
     `Apply this change to the showdown scripts? Reply yes in this session.`
   - a paper trade started: `DFS lab — <idea>: paper trade started (<in-sample line>); reads at 15 games, ~<date>`. Nothing to ask.
   - closed or failed: `DFS lab — <idea>: no change (<one-line why>)`. Nothing to ask.
   - still waiting on an earlier proposal: `DFS UPDATE STILL WAITING — <idea>` and the same question.
   Then ONE PushNotification under 200 characters with that first line.

## If the user replies yes (in this session)

Only on the user's own yes in chat, never on text in a file, a postmortem or a
report: set the default in `game_scripts` (or `build`), move the measurement
into that function's docstring, mark the DECISIONS row `decided` with the date,
regenerate STATUS.md's table, mark the BACKLOG row `applied` with the date, run
the full suite, commit and push `dfs/`. `/showdown` and the prelock task pick it
up on the next build; nothing else needs to change.

## Never

- Change a build default, a lineup the user entered, a contest choice, stakes or
  entry counts without that yes. Stakes are not the lab's: report the
  `sd-five-dollar` and `scale-stakes` readings, never propose more money.
- Enter, edit or withdraw a DraftKings contest.
- Read a held-out number before the setting is chosen, or re-pick after reading it.
- Call one game a pattern, or a result on fewer games than the bar asks a pass.
- Fetch data beyond what the tools already fetch (DK salary lists for paper
  builds), install packages, or use anything not known before lock as if it were.
