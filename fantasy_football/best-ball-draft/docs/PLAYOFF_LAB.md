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

Seed ranges used by the lab (never reuse): 500-509 (row 14), 510-519 (screen of rows 10-13, 15-17), 520-559 (confirm of row 17), 560-569 (screen of rows 18-19).

Add a row when a theory is proposed, even before it runs. When it runs, record the
command's stamp, seeds, n, and the paired numbers — enough that the result can be
reproduced and nobody has to rerun it to know.
