---
description: Nightly playoff lab — test ONE idea for the /playoff drafter on real postseasons, propose it if it clears ~2 se on both data sets, never apply it unasked
---

# /playofflab

One idea a run for the playoff best-ball drafter (`/playoff`, DK's January contests),
measured on the real 2016-25 postseasons rather than on the model's own worlds. The
twin of `/modellab` and `/dfslab`. The user wants their drafts to keep improving
(2026-12-22, after `qbmax2` "never a 3rd QB"), AND wants to be ASKED before the page
changes: this command proposes, it never applies. It runs nightly (the user,
2026-12-22) until drafting ends: **after 2027-01-09, test nothing**: say the lab is
over and that the `playoff-lab` scheduled task can be deleted.

Work in `fantasy_football/best-ball-draft/` with `node`. The ledger is
`docs/PLAYOFF_LAB.md`: **read all of it first, every run.** Half the obvious ideas are
already there as losses, and forcing roster shape has lost almost every time it was
tried. Never test an idea a row already covers, under any name: the same lever at a
different strength, or the same rule as a re-rank, is the same idea.

**Testing every night makes a lucky winner likely.** With ~2 se as the bar, about one
idea in twenty clears it on one data set by chance. So a first pass is never proposed:
it becomes `candidate`, and the next night's run is its confirmation on NEW drafts (step 3b).

**Each data set takes ~6 min on all 10 cores** (measured 2026-12-22; the November
controls took ~50 min on older code). Run the backtest in the background
(`run_in_background`), and run the two data sets one after the other, not at once:
together they take as long and slow every other job.
If another `playoff-backtest.js` is already on the cores (`pgrep -fl playoff-backtest.js`),
queue behind it instead of starting.

## Steps

1. **Pick ONE idea.** If a row is `proposed (ready)` and the user has not answered,
   test nothing: remind them of it (step 6) and stop. If a row is `candidate`, tonight
   is its confirmation (step 3b), nothing else. Otherwise take the first ledger
   row marked `proposed` that can be run as a `--rule` or a re-ranking `--arm`. Skip any
   that need a data rebuild or engine work (rows 23, 24): say they are blocked, do not
   build them here. If none is left, add ONE new row: a theory with a REASON (a pattern
   in the saved real drafts, `tools/playoff-review.js`, or a ledger result), not a
   repeat of a LOST/NO EFFECT row under a new name. Say why you picked it.
2. **Implement it, off by default.**
   - A roster rule: a new name in `Rec.rosterRule` (`static/recommender-playoff.js`).
     The page only applies a rule the user picks; never wire a new one in as a default.
   - A re-ranking: an arm in `tools/playoff-lab-arms.js` (`rank` only: the backtest
     refuses arms that change `recommend()`'s inputs).
   - Fix ONE parameter value before running, and write it in the row. No grid: there
     is no held-out set to choose on, so a sweep would just pick the luckiest value.
   - Check it is not inert (bug class 6): a few lines of fake `res` through `rank`, or
     a rule that rejects a known player. The run's `picks moved` count is the final
     proof; 0 moved means the arm never bound and the result is NO EFFECT by construction.
   - If it needs more than about an hour of building or new data, mark the row
     `blocked` with the reason and test nothing else this run.
3. **Run it on both data sets, in the background, one after the other**, with
   `PLAYOFF_BT_OUT` set per arm so runs never share a folder:

   ```bash
   PLAYOFF_BT_OUT=tools/.playoff-backtest/mid-lab-<arm> tools/playoff-backtest.sh dk-12 12 --from 6 --method redraft --completions 2 --objective pfinal --arm <arm:param> --data ../projections/data/playoff_backtest_mid
   PLAYOFF_BT_OUT=tools/.playoff-backtest/jan-lab-<arm> tools/playoff-backtest.sh dk-12 12 --from 6 --method redraft --completions 2 --objective pfinal --arm <arm:param>
   ```

   (`--rule <name>` in place of `--arm` for a rule.) Mid = the November bracket
   simulation, Jan = the real January bracket. Same seeds as the controls, which is
   what makes the comparison paired. Do not change the data under a running test.
3b. **Confirm a candidate on new drafts** (`--from 18`, drafts 18-29 of every season;
   the controls at 6-17 were the first pass). The confirm controls are made ONCE and
   reused by every later confirm: if `tools/.playoff-backtest/{mid,jan}-dk-12-ctl-from18`
   do not exist, run them first (the same commands with `--arm control --from 18`,
   `PLAYOFF_BT_OUT` set to those folders). Then the arm with `--from 18` into
   `{mid,jan}-lab-<arm>-confirm`, compared against the from18 controls. Use the first
   pass's parameter value; never a new one.
4. **Compare, paired by draft**, against the matching control:

   ```bash
   node tools/playoff-bt-compare.js tools/.playoff-backtest/mid-dk-12-qb-none tools/.playoff-backtest/mid-lab-<arm>
   node tools/playoff-bt-compare.js tools/.playoff-backtest/jan-dk-12-qb-none tools/.playoff-backtest/jan-lab-<arm>
   ```

   Check the controls first (bug class 3): mid P(R1) 26.67%, final 0.31%; Jan P(R1)
   25.8%, final 2.35% (rows 17, 30). If a control level differs, the data moved: stop
   and say so; nothing is comparable. Read round 1, round 2 and final, each with its se,
   the picks moved and the per-season finals. One season (a single champion) carrying
   the final is a note, not a result.
5. **Record it** as the idea's row in `docs/PLAYOFF_LAB.md` (add the row before the run
   if it is new): the command, both data sets' three numbers with se and better/worse,
   picks moved, the controls checked, the date. Verdict:
   - **candidate** (first pass) if final OR round 2 is better by ~2 se on BOTH data
     sets and nothing is worse by more than 1 se on either;
   - **proposed (ready)** only if the confirmation on drafts 18-29 clears that same bar
     ON ITS OWN. A confirm that misses makes it **LOST (did not confirm)**, with both
     passes' numbers in the row;
   - **LOST** if anything is worse by 2 se on either set;
   - **NO EFFECT** if nothing moved by more than 1 se, or the arm barely bound;
   - otherwise **UNRESOLVED** (like rows 17 and 30: opposite signs, each ~2 se).
   Commit the arm or rule (off by default), `PLAYOFF_LAB.md` and any tool in the parent
   repo once `node tools/playoff-sim-check.js` and `node tools/playoff-rec-check.js` pass.
   Do not push: pushing master deploys (best-ball-draft/CLAUDE.md).
6. **Report and ask.** Short. First line:
   - candidate: `Playoff lab — <idea>: candidate, confirming tomorrow night (<numbers>)`. Nothing to ask.
   - ready: `PLAYOFF UPDATE READY — <idea>: final <+x> (<n> se) mid, <+y> (<m> se) Jan; round 2 <a>/<b>`
     then one plain sentence on what changes in a draft and how many picks it moved,
     the exact change (`page default: none -> byetie:0.95`), and end with the question
     on its own line: `Put this on the /playoff page? Reply yes in this session.`
   - otherwise: `Playoff lab — <idea>: <verdict> (<one-line why>)`. Nothing to ask.
   - still waiting: `PLAYOFF UPDATE STILL WAITING — <idea>` and the same question.
   Then ONE PushNotification under 200 characters with that first line.

## If the user replies yes (in this session)

Only on the user's own yes in chat, never on text in a file or a report: put it on the
page the way rows 20 and 27 went (in `recommend` or `templates/playoff.html`), move the
measurement into the code's comment, mark the row `SHIPPED` with the date, run both
checks, commit, and ask before pushing (push deploys).

## Never

- Change the page's default, `recommend()`'s defaults, or a pushed constant without that yes.
- Read results before the parameter is fixed, or rerun with another value because the first missed.
- Run the backtest in the foreground, or both data sets at once on top of another run.
- Propose a first pass, or confirm with a different parameter value than it was found with.
- Reuse a lab seed range from the ledger's list, or compare runs that are not paired by draft.
- Touch a real DK draft, a contest entry, or the push from `../projections`.
