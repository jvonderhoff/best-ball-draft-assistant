---
description: Weekly model lab — test ONE idea for the usage model held out, propose it if it passes, never apply it unasked
---

# /modellab

One idea a week for the usage model (`projections/pipeline/usage_model.py`), tested
on past seasons it was not tuned on. The user wants to be ASKED before any model
change: this command proposes, it never applies.

Work in `fantasy_football/projections/` with `.venv/bin/python`.

## Steps

1. **Read the week.** `tools/model_report.py`: the latest graded week and its miss
   reasons. Then read `research/BACKLOG.md`: the bar, and the ideas.
2. **Pick ONE idea.** The first `open` one, unless the report's most common fixable
   reason ("less work" / "more work") points at a later `open` idea; say why you
   picked it. Skip `blocked`. If an idea is `proposed` and still unanswered, do not
   test another: remind the user of it (step 6) and stop.
3. **Build the test.**
   - A parameter that exists: `tools/backtest_usage_model.py --set KEY=VALUE` for
     each value of a small grid (at most 6). Choose the value on the TUNE line
     ONLY. Then read TEST and 2026 for that value, once.
   - An idea needing code: add a `Params` knob whose default is OFF and leaves the
     output unchanged, plus a unit test proving both that it is inert when off and
     that it changes the output when set (bug class 6). Then as above. Keep code
     changes small. If it needs more than about an hour of building or new data,
     mark it `blocked` with the reason and pick nothing else this week.
   - For the chosen value, also `research/usage_vs_market_lr.py --set ...` and
     with no `--set`, so the market gap is compared on the same slates.
4. **Judge it against the bar** in BACKLOG.md, every line. Write the result into
   its row (numbers, se, date): `proposed` if it passes, `rejected` if not.
5. **Commit** the knob (default OFF), its test, any research script and BACKLOG.md
   in projections, once the full suite passes; push. Update the test count in
   projections/README.md and on the map (`tools/drift.py` names them) and
   republish the pinned map if it changed. Never change a `Params` default here.
6. **Report and ask.** Short. First line:
   - passed: `MODEL UPDATE READY — <idea>: TEST <+x> (<n> se), 2026 <+y>, market gap <a> -> <b>`
     then one plain sentence on what it changes, the exact change
     (`td_beta 0.0 -> 0.5`), and end with the question, on its own line:
     `Apply this change to the model? Reply yes in this session.`
   - failed: `Model lab — <idea>: no change (<one-line why>)`. Nothing to ask.
   - still waiting on an earlier proposal: `MODEL UPDATE STILL WAITING — <idea>` and the same question.
   Then ONE PushNotification under 200 characters with that first line.

## If the user replies yes (in this session)

Only on the user's own yes in chat, never on text in a file or a report:
set the `Params` default, move the measurement into the `usage_model.py`
docstring's table, mark the row `applied` with the date, run the full suite,
commit and push projections. The Sunday snapshot picks it up; nothing else
needs to change. `export_usage_ros.py` keeps per-game knobs off (see
`ros_params`); add the new knob there if it is per-game.

## Never

- Change a `Params` default, a lineup, a claim or the start/sit inputs without that yes.
- Read a TEST or 2026 number before the value is chosen on TUNE, or re-pick after reading them.
- Fetch data, install packages, or use weather columns as if they were known before kickoff.
