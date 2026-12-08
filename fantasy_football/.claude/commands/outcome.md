---
description: Check that the unattended runs' outcomes exist (lineups as set in Sleeper, playoff odds on prod, HQ This week) and report only what is wrong.
---

# /outcome — did the unattended runs actually happen?

The ONE copy of this procedure. Scheduled tasks call it and must not restate it.

Every task writes a report. This reads the RESULTS, because a report can say a swap
was made when the click never landed, and a run stuck on a permission prompt writes
no report at all (the playoff-odds refresh, three runs in a row, 2026-11-29..12-06).

## Steps

1. In `sleeper/`, run `.venv/bin/python tools/outcome_check.py`. It is read-only.
2. Exit 0: say `Outcomes OK` plus the lines it printed. Send nothing else.
3. Exit 1: the FIRST words of your final message are `OUTCOME RED —`, then each
   `RED` line as printed, then what would fix each one, in a few words:
   - a lineup RED: the swap to make (name the bench player `/gaps` or the HQ would
     pick). Do NOT make it. Lineup changes are the /inactives and /startsit runs' job.
   - a Playoff odds RED: run the playoff-odds refresh task now (it is
     `playoff-odds-refresh-tuesday` or `playoff-odds-refresh`), then run step 1 again.
   - an HQ RED: say which refresh did not land. Do not rebuild the dashboard here.
4. `WARN` lines go under the REDs, unchanged. A WARN alone is not RED.

## Hard rules

- Never change a Sleeper lineup, add, drop, claim or message.
- Never edit code, commit or push.
