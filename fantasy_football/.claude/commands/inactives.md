---
description: Check official inactives for starters in one kickoff window and swap any confirmed-Out starter in Sleeper, then prove every lineup is still full.
argument-hint: "<window, e.g. 'Sun noon CT'> [league names; default NNCC, Justice League]"
---

# /inactives — swap confirmed-inactive starters before kickoff

This is the ONE copy of the inactives procedure. Scheduled tasks call it with a kickoff
window, and they must not restate the steps. Before 2026-12-06 the steps were copied
into six task prompts, and one of those copies still said "LateRound first" after the
rule had changed to market-first.

Arguments: `$ARGUMENTS`. They name the kickoff WINDOW and, optionally, the leagues.
- Default leagues: **NNCC** and **Justice League**.
- Never Hastings Dynasty, which has Sleeper auto-subs.
- Haters Club Dynasty only if the arguments name it.

The run is usually unattended. Your final message (and the chat report the calling
task asks for) is all the user sees, so keep it short: answer first.

## Steps

Work in `fantasy_football/`. Run Python with `sleeper/.venv/bin/python` from `sleeper/`.

1. **Lineup data.** Run `cli.py startsit --json data/startsit.json` and read it in full.
   Do NOT run `weekly.sh`, because the morning props are fine. If startsit refuses
   because the props are stale, run `tools/weekly.sh` once and retry.
2. **Snapshot first:** `tools/lineup_guard.py snapshot --league NNCC --league "Justice League"`
   (use the leagues this run covers). Do this before you touch anything.
3. **Which starters play in this window.** Use each player's `kickoff` in startsit.json
   (it is in UTC). Ignore every other game: earlier ones are locked, and later ones are
   another run's.
4. **Are they active?** Official inactives are posted about 90 minutes before kickoff.
   - Web-search "<team> inactives" for every team with a starter in the window.
   - Also read Sleeper's `injury_status`.
   - Cite your sources as markdown links.
   - Replace a starter ONLY if they are confirmed inactive or Out. An active Questionable
     player stays in.
   - If the inactives are not posted yet, or sources conflict, change nothing for that
     player and say so.
5. **Replacement.** Pick from the bench, never IR. The player must be healthy (not Out,
   IR or Doubtful), not on bye, with a game that has NOT kicked off, and eligible for
   the slot.
   - Take the highest **market** projection in startsit. A real market price beats a
     season baseline.
   - If two players are within 1 point, take the better LateRound WEEKLY rank.
   - Never use rest-of-season ranks for this.
   - You may move one existing starter between slots to make the lineup legal.
6. **Make the change** in Claude in Chrome. Load in one ToolSearch call:
   `tabs_context_mcp`, `tabs_create_mcp`, `browser_batch`, `computer`, `find`, `read_page`,
   `tabs_close_mcp`.
   - Open `https://sleeper.com/leagues/<league_id>/team`.
   - Click the slot, then the replacement, then take a screenshot. Close your tab afterwards.
   - If Chrome is not connected, a sign-in page shows, or anything asks for approval,
     do not improvise. Report the swap the user should make.
7. **Prove it:** `tools/lineup_guard.py verify --replaced <out_sleeper_id>:<in_sleeper_id>`.
   Pass `--replaced` once for each swap you made, and pass none if you made no swap.
   - Run it on EVERY run, including when nothing changed.
   - It exits 1 and prints `LINEUP NOT OK — ...` if a slot is empty or ineligible, or
     if a starter changed that you did not declare.
   - On a failure, fix the lineup in Chrome right away and run verify again.
   - If it still fails, the FIRST words of your final message are
     `LINEUP NOT FULL — <what verify printed>`.

## Hard rules

- Lineup changes ONLY, and only to replace a confirmed inactive or Out starter.
- Never add, drop, claim or trade a player, and never send a message in Sleeper.
- Never move a player whose game has started. Never leave a slot empty.
- Never type a password, and never recapture LateRound.
- Do not commit, push or edit code. Do not touch DFS or the HQ dashboard.

## Final message

- One line per league: `<league>: no changes`, or `<league>: X inactive -> started Y (verified)`.
  If you could not act: `<league>: X inactive — swap to Y NOT made (<reason>)`.
- Then the lines `lineup_guard verify` printed (`<league>: n/n starters filled, all eligible`).
- Then your sources.

Before you send it, save the message to `evals/inactives/runs/<date>-<window>.md` and grade it:
`projections/.venv/bin/python evals/inactives/grade.py <that file> NNCC "Justice League"`.
Fix any FAIL in the message, then add one footer line: `> eval: n/n checks passed`.
