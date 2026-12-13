# Playoff strategy lab — the ledger

Every idea for how `/playoff` should pick, whether it has been tested, and what
happened. **Read this before testing anything**: half the obvious ideas are already
here as losses, and the point of the ledger is that nobody runs them twice.

The engine is `tools/playoff-lab.js`; strategies ("arms") live in
`tools/playoff-lab-arms.js`. The page itself ranks by P(reach the final) and nothing in
the lab reaches it. A theory ships only after the user says yes, and only after it
has also held up on real postseasons (`tools/playoff-backtest.sh`).

## How a test is run

```bash
cd best-ball-draft
DATA=../projections/data ADP=tools/.playoff-adp/<dg>-<day>.json     # newest saved pool
seq 500 509 | xargs -n 1 -P 10 -I{} node tools/playoff-lab.js --data $DATA --adp $ADP \
  --preset play-action --arms control,<arm>:<param> --from {} --drafts 1 --out lab.jsonl
node tools/playoff-lab.js --summary lab.jsonl
```

1. **Screen**: 10 drafts, the arm against `control`. Drop it if reach-final is worse by
   more than 2 se, or if nothing moves by more than 1 se.
2. **Confirm**: 40+ drafts on NEW seeds (never the screening seeds). Only a confirmed
   result goes in the table as WON.
3. **Real postseasons**: before anything reaches the page, the same rule through
   `tools/playoff-backtest.sh` on 2016-25. Simulated postseasons share the model's
   assumptions; real ones do not.

## The rules, and the failure behind each

- **Paired, always.** Every arm drafts from the same seat against the same bot
  randomness; read the paired difference and its se, never two levels.
- **Fresh worlds.** Score on seed 999 / field 555 (default 10,000 worlds), never on the
  recommender's own seed-1 worlds, which flatter whichever arm agrees with it.
- **One data stamp per comparison.** `--summary` refuses rows drafted on different
  data. A data push mid-experiment moved V1's EV 12% on identical code (CLAUDE.md).
- **A correlation is a theory, not a result.** The 100 replays showed 5-stacks winning
  the final 5x as often; forcing the stack did nothing (below). Test the cause.
- **Win-the-final is rare.** At 2,000 worlds it was the noisiest number in every test;
  read reach-final and win-group alongside it, and distrust a pWin gain that costs
  reach-final.
- **Levels are not real-world rates.** Opponents are ADP bots (or `--room-share`
  stackers). Compare arms with each other only.
- **Forcing roster shape has lost every time** (V2_DESIGN §4, PLAYOFF_DESIGN §9, and
  the stack bonus here). A new shape rule needs a reason it is different.

## The ledger

| # | Theory | Arm / tool | Result | Date |
|---|---|---|---|---|
| 1 | Wait on a top player sure to last; take a ≈ row now | automock `wait` | **LOST**: final −0.10 pts (se 0.09), 5 better / 8 worse of 20 | 2026-11-25 |
| 2 | Never a 2nd QB | backtest `--rule qb1` | **LOST** on real postseasons: round 2 −2.2 pts (se 1.4), P(final) ~halved | 2026-11-25 |
| 3 | Always 2 QBs | backtest `--rule qb2` | **NO EFFECT** | 2026-11-25 |
| 4 | ≤7 players per conference | backtest `--rule conf` | **LOST**: round 1 −1.7 pts (se 4.4), P(final) 4.44x → 1.44x ADP | 2026-11-19 |
| 5 | On course for ≥7 wild-card-week players | backtest `--rule wc` | **LOST**: round 1 −5.0 pts (se 4.7), P(final) 0.37x ADP | 2026-11-19 |
| 6 | Force a week-1 lineup | page re-rank | **LOST** (STATUS 2026-11-19); the check warns, never re-ranks | 2026-11-19 |
| 7 | Assume 40% of the room stacks | automock `--model-share 0.4` | **UNRESOLVED**: sim +0.30 pts final (se 0.13); real postseasons 5/10 | 2026-11-25 |
| 8 | Rank by expected winnings (top-heavy table) | automock `--payouts` | **LOST**: final 2.83% → 1.15%, win final 0.22% → 0.12%, 15 of 20 worse | 2026-11-27 |
| 9 | Stack bonus: pFinal × (1 + b × teammates) | `stack:0.1`, `stack:0.25` | **LOST**: final −0.40 (se 0.12) / −0.72 (se 0.13); win final flat (−0.015 se 0.033) | 2026-11-27 |
| 10 | Lean toward winning: pFinal^(1−a) × pWin^a | `win:0.25` | **LOST** (screen): final −0.32 (se 0.15) 3/7, win final −0.014 (se 0.022) 4/6. Screen, seeds 510-519, n 10, stamp 392697b373 (661 players), all-ADP room | 2026-11-27 |
| 11 | From round 10, rank by win-final | `latewin:10` | **LOST** (screen): final −0.26 (se 0.09) 1/7, win final −0.021 (se 0.017) 3/5. Screen, seeds 510-519, n 10, stamp 392697b373 (661 players), all-ADP room | 2026-11-27 |
| 12 | More compute per pick: 48 simulated drafts | `compute:48` | **NO EFFECT** (screen): final −0.00 (se 0.10) 4/4, win final −0.036 (se 0.032), 7.1 picks differ. 24 completions are enough. Screen, seeds 510-519, n 10, stamp 392697b373 (661 players), all-ADP room | 2026-11-27 |
| 13 | QB cap 1 on DK's real ADP (only tested on synthetic) | `qbcap:1` | **LOST** (screen): final −0.44 (se 0.11) 0/9, win final −0.046 (se 0.013) 1/8; agrees with row 2. Screen, seeds 510-519, n 10, stamp 392697b373 (661 players), all-ADP room | 2026-11-27 |
| 14 | Room stacks for real: does the tool's edge hold? | `--room-share 0.4`, control | **HOLDS**: me vs the room's mean seat, paired by draft: win group 38.6% vs 12.3% (+26.3, se 2.7), reach final 2.32% vs 0.45% (+1.87, se 0.18, 5.1x), win final 0.067% vs 0.008% (+0.058, se 0.016); 10/10 drafts on all three. Stamp 392697b373 (661 players), seeds 500-509, n 10. Bots' mean mixes 2 stackers + 3 ADP seats | 2026-11-27 |
| 15 | Leverage: favour teams the room is under-drafting (vs an ADP room by now) | `lev:0.1` | **NO EFFECT** (screen; all worse, none past 2 se): final −0.32 (se 0.20) 2/8, group −2.6 (se 1.4), win final −0.043 (se 0.042). Screen, seeds 510-519, n 10, stamp 392697b373 (661 players), all-ADP room | 2026-11-27 |
| 16 | Bring-back: favour the likely Super Bowl opponent of my main stack | `bring:0.15` | **LOST** (screen): win final −0.038 (se 0.016) 2/7 — the number it was meant to raise; final −0.20 (se 0.13), group −3.6 (se 1.6). Screen, seeds 510-519, n 10, stamp 392697b373 (661 players), all-ADP room | 2026-11-27 |
| 17 | Commit early: a main team by round 3, Build-around from then | `commit:0.1` | **UNRESOLVED on real postseasons** (sim WON). Backtest `tools/playoff-backtest.sh dk-12 12 --from 6 --method redraft --completions 2 --objective pfinal --arm {control,commit:0.1}`, 120 drafts each, 2016-25: **mid-November data** final 0.310% → 0.598% (+0.29, se 0.14) 8/5, round 1 +3.3 (se 2.3), better or equal in all 10 seasons; **January data** final 2.35% → 1.46% (−0.89, se 0.48) 9/12, round 1 −1.7 (se 2.4), carried by 2022 and 2024. Opposite signs, each ~2 se; ~108 of 1,440 picks moved. Control reproduced the 2026-11-25 qb-none run exactly (mid P(R1) 0.267, final 0.00310). Sim (confirm seeds 520-559, n 40): win final +0.032 (se 0.012) 0.164% → 0.197%; reach final −0.07 (se 0.06); win group −2.4 (se 0.9). Stamp 392697b373. Not shipped | 2026-11-29 |
| 18 | Value a pick as if I will stack around it (a QB's teammates still on the board count) | `mestack:6` (recommend `meStyle`, harness only) | **NO EFFECT, leaning worse** (screen): final −0.40 (se 0.29) 4/6, win final −0.057 (se 0.050) 3/7, group +0.07 (se 1.9); bigger stacks (4.5 vs 4.2), 9.9 of 12 picks differ. Not confirmed: nothing improved. Screen, seeds 560-569, n 10, stamp 392697b373 (661 players), all-ADP room | 2026-11-29 |
| 19 | QB2 not before round 5 (the page often takes it in rounds 2-3) | `qb2late:5` | **NO EFFECT** (screen): the rule bound in 1 of 10 drafts (0.7 picks differ); that draft was worse (final −1.2 pts). The tool takes QB2 before round 5 rarely on this ADP; mean 1.7 QBs. Screen, seeds 560-569, n 10, stamp 392697b373 | 2026-11-29 |
| 20 | Score 40 candidates, not the 20 nearest ADP (ideas pass) | `cands:40` | **SURVIVES the screen on win final; reach final NO EFFECT**: win final +0.042 (se 0.012, 3.5 se) 8/2, reach final +0.06 (se 0.11) 6/4, win group −1.3 (se 0.9) 3/7; 3.7 picks differ, all in rounds 7-12, first divergence McMillan (CAR) taken earlier in 7 of 10 drafts; 2.4 QBs vs 1.8. Needs the 40-draft confirm on new seeds before anything else. **CONFIRM 2026-11-30: LOST / NO EFFECT — the screen's win-final gain did not hold**: win final +0.013 (se 0.013) 22/14, reach final −0.12 (se 0.08) 16/20, win group −1.81 (se 0.89, 2.0 se worse) 14/22; 4.5 picks differ. Not shipped. Confirm, seeds 580-619, n 40, stamp 39950905b1 (661 players, frozen copy of the 2026-11-29 data; a first start on live data was stopped when the odds refresh rewrote it, results discarded); control 41.2% / 2.99% / 0.169%. Screen, seeds 570-579, n 10, stamp 392697b373 (661 players), all-ADP room; control 37.1% / 2.78% / 0.163%, bots 12.6% / 0.45% / 0.010%. Pattern: replaying the control drafts of seeds 560-569 exactly, 22 of 120 picks came from ADP ranks 14-19 of the 20 offered, 17 of them in rounds 9-12; McMillan (CAR, ADP 60.5) was taken at rank 16-19 in 7 of 10 drafts (and is on 77 of 100 d100 rosters). Where the pick sits at the edge of the list, the best one may be past it. Works if reach final rises > 2 se | 2026-11-29 **REAL POSTSEASONS 2026-12-13: LEANS BETTER, NOT PROVEN** (`--candidates 40` vs 20, redraft, pfinal): mid-season files, 240 drafts: round 1 −1.5 (se 3.7), round 2 +1.4 (se 1.3), final +0.29 (se 0.38) 7/10; January files, 120 drafts: round 1 +3.3 (se 2.8), round 2 +2.0 (se 1.1), final +0.38 (se 0.36) 5/4. Every gap under 2 se; 2022 and 2017 carry the final. **SHIPPED for January only, on the user's call**: `recommend` defaults to 40 when `ctx.seedsFinal`, 20 before (2x per pick, ~2.2 s -> ~4.5 s). |
| 21 | Among near-ties (pFinal ≥ 0.9 × top), take the best group-round odds (ideas pass) | `r1tie:0.9` | **LOST** (screen): reach final −0.71 (se 0.28) 4/6, win final −0.109 (se 0.046) 2/8, though win group +7.2 (se 2.6) 8/2; 8.9 picks differ. Taking the group round in every near-tie buys round 1 at the final's expense: the correlation across rosters was not a lever. Screen, seeds 570-579, n 10, stamp 392697b373. Pattern: across tool rosters corr(win group, reach final) is 0.56 (d100, n 100), 0.66 (lab18, n 30), 0.74 (stack-test, n 60); the order inside the band is mostly noise (PLAYOFF_DESIGN §10: a 12-completion reference's top is inside the 0.9 band 25% of the time); row 17's in-band picks moved win group −2.4 (se 0.9) while reach final moved −0.07. The opposite lean from rows 10-11 (toward win final), which lost. Works if reach final rises > 2 se without win final falling > 2 se | 2026-11-29 |
| 22 | The bracket under-rates bye teams (ideas pass) | `byeboost:b` re-rank, pFinal × (1 + b × P(bye)), on real postseasons; or a fix in projections | **LOST on real postseasons (2026-12-13, arm `byeboost`)**. Pooled, mid-season files, 360 drafts: b 0.5 round 1 25.3% -> 15.8% (-9.4, se 2.9), final 0.56% -> 1.05% (1.1 se, 6/10), without 2023 0.55 -> 0.66; b 1.0 round 1 -> 9.4% (-15.8, se 3.9), final 1.20% (0.8 se, 5/10), without 2023 0.55 -> 0.48. January files (byes certain), 120 drafts: b 0.5 round 1 25.8% -> 13.3% (-12.5, se 4.5), final 2.35% -> 2.48% (0.1 se); b 1.0 round 1 4.2%, final 0.91% (2/10). A sure round-1 loss for a final gain that is one season (SF 2023). The hindsight pattern is real but the tool cannot buy it this way. First batch: mid-season data, 120 drafts, paired vs control. b 0.5: final +0.65 pts (se 0.68) 6/10, round 1 -9.2 pts (se 4.9). b 1.0: final +1.69 pts (se 1.26) 6/10, P(final) 0.31% -> 2.00%, but round 1 26.7% -> 12.5% (below the 1/6 an average roster gets). 2023 (SF bye to the Super Bowl) carries it: final 0.95% -> 13.8%; without 2023 still 2.1% -> 6.2% summed over nine seasons, on tiny counts. Hindsight 2016-25: the 2 bye teams supplied 22% of each postseason's top-24 scorers and 10 of 20 Super Bowl teams. Next: 24 more drafts a season, and the January files (byes certain). Earlier note:: the lab scores on the same model, so it can only show the cost. Pattern: the January brackets of 2016-25 (`projections/data/playoff_backtest`) expected 10.2 Super Bowl trips from bye teams and 14 happened; non-bye teams 9.8 expected, 6 happened (about +1.5 sd, one test). The tool holds about 1 player of the real Super Bowl teams among its top 3 teams (jan-dk-12-nov-edge); on today's data BUF and SF (Super Bowl odds 0.34 / 0.32, bye 57% / 64%) are the main team on 15 of 100 d100 rosters while CAR (0.03) players are on 77. Not rows 5-6: those forced MORE wild-card-week players | 2026-11-29 |
| 23 | The edge dies after round 2 on real seasons: the November model is too sure (ideas pass) | projections: rating drift 1.42 (measured 2016-25) instead of 1.30 (2006-15), then the mid backtest | **proposed (needs a data rebuild)**. Pattern: P(final, given won round 2) tool 12.1% vs bots 23.3% on November data (mid-dk-12-nov-edge, 240 drafts), worse in 7 of 10 seasons; on January data 22.1% vs 16.6%, still worse in 6 of 10. In simulation the tool turns round 1 into the final at 2.3x the bots' rate (7.0% vs 3.1%, d100). Drift: PLAYOFF_DESIGN §8. Row 22 may be the same gap seen from the other side | 2026-11-29 |
| 24 | The room spreads out as the draft goes on (ideas pass) | engine: per-round bot noise in `completeBoard`, for the room and for recommend() | **proposed (needs engine)**. Pattern: the one real DK board (198275001, 71 picks with ADP): pick minus DK ADP has sd 3.0 over picks 1-30 and 8.7 after; the model and the lab use 6 throughout, so early fallers and late reaches are mispriced. One board: re-measure on the saved My teams boards first | 2026-11-29 |
| 25 | Four teams only, 2 per conference: if they all reach the conference games, every player still scores (user, 2026-11-29; their real draft 198378979 went SF4 JAX4 and won round 1 9.7% vs the top-every-time path's 23.9%) | `teams:4` | **LOST**: reach final −1.06 (se 0.10, 10 se) 1/39 worse, win group −12.95 (se 1.26) 1/39, win final +0.018 (se 0.017) noise; biggest stack 5.0 vs 3.6, 6.4 picks differ. Four teams cost a third of the final chances: a 2-team conference half dies in the group round too often. Run alongside the row-20 confirm (seeds 580-619, n 40, stamp 39950905b1, frozen data) | 2026-11-29 |
| 26 | One outlier game inflates ppg (Hubbard 23.0 with a 44; McMillan 16.1 with a 45: on 10/10 and 9/10 mock rosters, 2026-12-13) | `--ppg-trim w` in tools/playoff-backtest.js: ppg moves w toward the mean without his best game, rescaled per position (`dk_ppg_trim` from build_playoff_backtest.py) | **inconclusive, not shipped**: mid-season data, 120 drafts, real 2016-25 postseasons, paired vs control (control reproduced 0.267 / 0.00310 exactly). w 0.5: R1 -4.2 pts (se 6.0), final +0.0024 (se 0.0021), 5/10 seasons. w 1.0: R1 -7.5 pts (se 6.5), final +0.0046 (se 0.0036), 3/10 seasons. Trades round-1 wins for final trips, neither beyond 1.3 se; the bots' synthetic ADP moves with it too. Prompted by the user | 2026-12-13 |
| 27 | Screen then focus: score 40 on the first completion, the best 20 on the rest (the user, 2026-12-13: 40 is too slow) | `--focus 20`, `PlayoffRec.recommendFocused` | **WINS; on the page for January (2026-12-13)**. Real postseasons, completions 3, same seeds: mid-season files, 240 drafts, focus vs full 40: round 1 −0.4 (se 1.8), round 2 +1.6 (se 0.8), final +0.25 (se 0.27) 7/2; vs 20: round 1 −5.8 (se 4.5), final +0.06. January files, 120 drafts, focus vs full 40: round 1 +3.3 (se 2.6), round 2 +1.2 (se 1.0), final +0.08 (se 0.10); vs 20: round 1 +5.0 (se 2.2), round 2 +2.5 (se 1.7), final +0.41 (se 0.54). At least as good as full 40 everywhere. Note: this run had full 40 BELOW 20 mid-season (round 1 −5.4, se 4.3), the opposite of #20's run at completions 2, so mid-season the count is noise; the page uses 40 only once seeds are final. Page, 6 workers on the Mac: first table 1.9 s, settled 4.5 s (20: 0.9 s / 3.6 s). A kept player's numbers equal full 40's exactly (max diff 9e-19). |

Seed ranges used by the lab (never reuse): 580-619 (confirm of row 20 + row 25, one run), 500-509 (row 14), 510-519 (screen of rows 10-13, 15-17), 520-559 (confirm of row 17), 560-569 (screen of rows 18-19), 570-579 (screen of rows 20-21).

Checked in the ideas pass and dropped without a run: **the tool over-fits its own 2,000 worlds** (it picks on the same seed-1 worlds every pick). Replaying the control drafts of seeds 560-569 and scoring every roster on the seed-1 worlds vs three other 2,000-world sets: the tool's rosters read 1.098x higher on seed 1, the bots' 1.099x. The seed-1 worlds are kinder to everyone; nothing is tuned to them.

Add a row when a theory is proposed, even before it runs. When it runs, record the
command's stamp, seeds, n, and the paired numbers — enough that the result can be
reproduced and nobody has to rerun it to know.
