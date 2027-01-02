# Best ball + projections — where things are

The running status of the best-ball pair: what is live, what is open, the routine, and
the traps that have already cost time. Entries are dated and point-in-time; when two
disagree, the newer one wins.

**How everything connects is `../../docs/architecture.html`** — all four projects,
every seam, the schedule — and this file does not restate it. Detailed reasoning lives
in `PROJECTIONS_SPLIT.md` (the contract), the projections app's `ARCHITECTURE.md` (its
internals) and `V2_DESIGN.md` (the model, and §4 the dead ends).

---

## 2027-01-02: Chain-Mover is a contest on `/playoff`

Chosen by hand or by itself from a live draft's name, whichever numeral it carries. It
steers by the Fair Catch's prize table like every contest, so the picks match that
setting's. Size ($10, 5,832 entries, final 27) is Chain-Mover II's; III's is assumed equal,
not checked.

---

## 2027-01-01: `/playoff` expects my later picks to stack

When the prize-money table plays out the rest of a draft, my own later picks now lean toward
teams I hold (half as hard as real rooms do) instead of following plain ADP, and the Fair
Catch's prize table steers every contest (`ME`, `STEER` in `static/playoff-money.js`).
Simulated winnings up 9-17%, round 1 down about 2 points, real past playoffs no clear
difference. Expect fewer Panthers and more Broncos. PLAYOFF_LAB row 58.

---

## 2026-12-30: `/playoff` shows one pick, and covers a one-team position

By prize money the first row is now the one to take, marked ▶, with the reason above the
table (`PlayoffRec.pickFirst`). It is the best row, unless a row within 10% covers a position
where all of mine are from one team (from round 9), or the best row's team will probably miss
the playoffs. No other row is marked ≈. PLAYOFF_LAB rows 55-57.

---

## 2026-12-30: ⚠ no reliable QB, and "Too much, not enough"

The user followed `/playoff` and ended with Drake Maye (Out) as the only real QB. The page
valued him as healthy. Three changes: QB chances set by hand where the depth chart cannot
settle the job (projections `season_over.json`, `qb_january`; `availOf` does not discount those
again); a warning above the table when no reliable QB is held and few will last
(`PlayoffRec.qbWatch`), which never re-ranks (PLAYOFF_LAB row 53); and a card on
`/playoff/teams` listing the teams the user holds too much and not enough of
(`PlayoffMine.balance`), by the same rule as the ◇ label.

---

## 2026-12-30: ◇ light team on `/playoff`

On the user's ask, after a review found their entries light on the Bills and Bears. The page
labels every row from a team their finished entries hold less of than opponents do, and names
the best one within 15% of the top row, with what he costs. Nothing re-ranks or queues him: following it always cost winnings
(PLAYOFF_LAB row 52). At most two a team, and the likely bye teams share that limit.
`PlayoffMine.lightTeams`, `PlayoffRec.lightPick`. When it shows, ◆ vary does not.

---

## 2026-12-27: Battle Royale (`/battle`)

DK's one-week contest: six teams, seven rounds, 42 picks. On the user's ask, after a first
draft where they "struggled to know what to pick".

- `static/battle-engine.js` picks, in the browser. `app/battle.py` gets the week's players
  from Sleeper itself (nothing is pushed from the Mac) and holds the live board.
- **Same bookmark as `/playoff`, no re-drag.** `playoff_push` hands a 42-slot board, or one
  whose contest says Battle Royale, to `battle.push`, so it never reaches the playoff pools
  or Playoff teams. Tested with a replayed draft, **not yet in a real room**.
- Finished rooms are kept with DK's ADP (`playoff_inputs`, slots `battle:draft:<id>`), to
  replace the guess at how real drafters stray from ADP (`stray` in the engine).
- Backtest, 99 Sundays of 2021-26 (`tools/battle-backtest.js`): beats 56% of bot teams, top
  tenth 14% (a bot 10%). Best value alone: 55% and 13%. Simulating every candidate did
  worse (about 52%), so only the top three are simulated. Several versions were compared
  on the same Sundays, so expect a little less.

---

## 2026-12-26: changes need a sign-in; Yahoo and the old DK intake are gone

The user asked for a security pass. The rule and how to check it: `CLAUDE.md`, "Signing in".

- Removed, because nothing called them: the Yahoo routes, fetcher and Setup card; the
  endpoints the old extension and bookmarklets posted to (`/api/dk-intercept`,
  `/api/dk-dom-text`, `/api/live-draft/*`, `/api/dk-auth` and the rest); `/api/dk-draft-state`,
  `/api/dk-probe`, `/api/drafts/import`, and `/draft-mapper`, whose template no longer existed.
- The Yahoo token is still in Postgres `kv_store`. Nothing reads it.
- `/history` escapes names before it shows them; `/news` links only to http(s).
- The playoff page, simulator, bookmark and playoff endpoints were not changed.

---

## 2026-12-27: playoff — ranked by prize money

`static/playoff-money.js` ranks picks by expected prize money instead of the chance to
reach the final (PLAYOFF_LAB row 51). Published on the user's yes. Simulated only: winnings +8 to +20% by contest.

- The real contests' payouts are in `PRIZES`. `STEER` says which table steers which contest:
  the Fair Catch its own, the other three the Nickel's. A big contest's own table did worse.
- ▲ no longer moves a row. It marks the best row when he joins players already held. The
  "Queue ▲ stack first" switch is hidden, since the queue follows the table.
- "≈" is now within 5% of the best row (`TIE`), and "vs best" is prize money. "Final" is under
  Details, so "vs best" fits on a phone.
- The workers build the tables once per ADP: 10-12 s at page load with 3 workers in a cloud
  browser. A pick then settles in under half a second. Without workers the page ranks as before.
- `tools/playoff-money-check.js` checks the payouts, the 1-in-216 average and, given lab
  drafts, the picks. Tested on a practice draft and a replayed live board, not in a real room.
- A change to the prizes, the ADP format or `playoff-sim.js` needs that check run again.

---

## 2026-12-27: playoff — the ▲ stack pick is shown first

The user: "Shouldn't we put that stack pick up top if we think it's the best pick?"

- The ▲ row leads the table, the early list and the "Take ..." line (`stackFirst`,
  `static/recommender-playoff.js`). The order of the rest is unchanged.
- "Queue ▲ stack first" is now on by default, so DK's autopick takes the row shown first.
  A browser where it was switched off by hand stays off.
- In the Play-Action and Millionaire only, ▲ also leans toward a stack in each conference
  (`BOTH_LEAN` 0.10, presets with `bothConf`; the user's choice, PLAYOFF_LAB row 50): winnings
  +13% and +22% over the plain lean, round 1 -2.8 points. Simulated only.
- "vs top" is now "vs best": still a share of the row with the best chance to reach the final,
  which may be the second row.
- ● no reach is judged against the row shown first, so it is gone when ▲ is not a reach.
- Evidence, real prize tables and a full-size field: winnings up in all four contests tested,
  +4% (Fair Catch) to +33% (Millionaire); P(final) 2.95% to 2.84%. Simulated only.

## 2026-12-26: playoff — a faster table, players ruled out valued lower, a "no reach" marker

After draft 199228933 ("it kept suggesting reaches"), on the user's yes:

- `rosterScores` has a fast path for DK's lineup (identical numbers, checked by
  `tools/playoff-sim-check.js`): the 24 simulated drafts at pick 21 took 27 s before and
  4 s after in a 4-core cloud browser.
- A player listed Out or Doubtful before the seeds are final is worth 77/92.9 of a healthy
  one (`availOf`, `static/playoff-sim.js`; PLAYOFF_LAB row 45). `EXPECTED_BACK` exempts
  Charbonnet and Deebo Samuel, whom the user expects back, and Drake Maye, whom they
  approved at 87%: revisit with the news, and clear it before next season. **Open:** the ratio belongs in projections' export
  (`params.out_ratio` wins if it is there).
- ● no reach marks the best row at most 6 picks ahead of ADP. Display only, never queued:
  drafting that way was no better (PLAYOFF_LAB row 49).

## 2026-12-26: playoff — the ▲ stack marker at half strength

`STACK_LEAN` 0.10 -> 0.05 (`static/recommender-playoff.js`), on the user's yes. ▲ shows
less often; the page's order is unchanged. "Queue ▲ stack first" follows the marker. The
evidence, and why the first test read 0.10 as free: PLAYOFF_LAB row 48.

---

## 2026-12-23: playoff — likely picks before my turn; auto-queue can take the ▲ stack row

The user's picks from a list of ideas for easier drafting (`templates/playoff.html`,
`startEarly`, `queueTop`).

- From two picks away the page runs the usual 24 simulated drafts as if the pick were
  mine now, and lists the likely picks with P(still there). On my turn the list stays,
  less anyone taken, until the real table replaces it. The real table is computed from
  scratch, so the recommendation itself is unchanged.
- The early list is posted to the auto-queue for MY pick number, which the server serves
  only once that pick is up.
- "Queue ▲ stack first" is off by default: the lean is a simulated gain (PLAYOFF_LAB row
  40). It changes what autopick takes, never the page's order.
- Tested on a replay of draft 199139349 through the local app, at picks 5, 29, 32 and 53.
  Live drafts only, and only when the workers run.

---

## 2026-11-30: playoff lab — four teams only LOSES badly; the wider candidate list does not confirm

**Asked:** confirm the ideas pass's survivor (ledger row 20, `cands:40`) and test the
user's theory of drafting only four teams, two per conference (row 25, `teams:4`).

**Run:** one run, both arms plus control, seeds 580-619, n 40, stamp 39950905b1 (661
players), DK ADP 156836-2026-11-27, all-ADP room, on a FROZEN copy of the 2026-11-29
data. A first start read `../projections/data` directly and was stopped when the
Sunday odds refresh rewrote it mid-run; those results were discarded (the agent file
now requires a frozen copy). Control: win group 41.2%, final 2.99%, win final 0.169%.

| arm | win group | reach final | win final | paired reach final vs control |
|---|---|---|---|---|
| control | 41.2% | 2.99% | 0.169% | |
| `cands:40` | 39.4% | 2.87% | 0.182% | −0.12 (se 0.08), 16/20 |
| `teams:4` | 28.3% | 1.93% | 0.187% | **−1.06 (se 0.10), 1/39** |

- **`teams:4` LOST**, 39 of 40 drafts worse: round 1 −12.95 (se 1.26), reach final down
  a third. Win final +0.018 (se 0.017) is noise. Two teams per conference means one
  loss in either half sinks half the roster before the conference games.
- **`cands:40` NO EFFECT**: the screen's win-final gain (+0.042, 3.5 se at n 10) shrank
  to +0.013 (se 0.013) at n 40; round 1 −1.81 (se 0.89) leans worse. A 10-draft
  screen at 3.5 se was noise, which is what the confirm step is for. Not shipped.

**Decision:** neither ships; the page is unchanged. Stage reached: sim only.

---

## 2026-11-29: playoff lab, ideas pass — a wider candidate list wins the final more in a screen; five proposals in the ledger

**Asked:** the lab's first ideas pass (theories mined from past runs, not supplied). Five
went into `docs/PLAYOFF_LAB.md` as rows 20-24 with the pattern each came from; the two
cheapest to test were screened. **Tested:** `node tools/playoff-lab.js --arms
control,cands:40,r1tie:0.9`, seeds 570-579, n 10, stamp 392697b373 (661 players), DK ADP
156836-2026-11-27, all-ADP room. Control 37.1% win group / 2.78% reach final / 0.163% win
final; bots 12.6% / 0.45% / 0.010%.

- **`cands:40`** (recommend() scores the 40 players nearest ADP, not 20; mined from the
  replayed control drafts of seeds 560-569, where 22 of 120 picks came from ranks 14-19 of
  the 20): win final **+0.042 (se 0.012), 8 better / 2 worse**; reach final +0.06 (se
  0.11), no effect; win group −1.3 (se 0.9). Picks change only in rounds 7-12, usually by
  taking McMillan (CAR) earlier. A screen, not a result: it needs the 40-draft confirm on
  new seeds, and real postseasons after that, before it can be proposed for the page.
- **`r1tie:0.9`** (among near-ties take the best group-round odds): LOST. Win group +7.2
  (se 2.6) but reach final −0.71 (se 0.28) and win final −0.109 (se 0.046).
- Also checked and dropped without a run: the tool does not over-fit its own seed-1 worlds
  (its rosters read 1.098x higher there than on other world sets; the bots' read 1.099x).
- Not built (rows 22-24 need real postseasons, a data rebuild or an engine change): the
  January brackets under-rated bye teams (14 Super Bowl trips vs 10.2 expected, 2016-25);
  the tool's edge stops after round 2 on real seasons (P(final | won round 2) 12.1% vs
  bots 23.3% on November data); the one real DK board spreads out late (sd 3.0 → 8.7).

The page is unchanged.

## 2026-11-29: playoff — drafting in November: round-1 edge holds, no edge reaching the final

**Asked:** does drafting now (November data) give up the tool's edge, against waiting for
January? **Tested:** `tools/playoff-backtest.sh dk-12 24 --from 18 --method redraft
--completions 2 --objective pfinal --data ../projections/data/playoff_backtest_mid`
(240 new drafts, real 2016-25 postseasons), pooled with the 120 control drafts from
`--from 6` the same day: 360 drafts, the tool's seat against the mean of the five ADP
seats in the same draft.

- Round 1: 25.3% vs 14.9% (+10.3, se 2.8). Round 2: 5.0% vs 3.1% (+1.9, se 1.0).
- **Reach the final: 0.56% vs 0.67% (0.84x; −0.11, se 0.28)**, ahead in 2 of 10 seasons.
  The new 240 alone: 0.97x.
- January data (120 drafts, `--from 6`): final 4.8x, but ahead in only 3 of 10 seasons
  (2022-24 carry it).
- **January on the same 240 drafts** (`jan-dk-12-nov-edge`, default data): round 1 27.1%
  vs 14.6% (+12.5, se 3.4), round 2 6.0% vs 2.8% (+3.1, se 1.3), reach final 1.32% vs
  0.47% (2.79x; +0.85, se 0.57), ahead in 4 of 10 seasons (2018, 2023-24 carry it).
  Paired by draft against November: the tool's edge reaching the final is +0.86 larger
  with January data (se 0.70), and round 1 is +3.0 larger (se 4.6). **Both are under 2 se:
  January looks better, but it is not proven.**
- Read: from November, the edge is real in rounds 1-2 and does not reach the final on
  real seasons. Limits as always: synthetic ADP bots, 2 completions (the page uses 24),
  one real postseason per season.

## 2026-11-29: playoff — valuing picks as a stacker, and a late QB2: neither helps

**Asked:** "shouldn't we account for being able to stack teammates when we draft QB? We
picked 2 QBs early." The recommender's simulated drafts make MY later picks by ADP, so
a QB's stack upside counts only when ADP happens to land his teammates.
**Tested** (PLAYOFF_LAB rows 18-19; `node tools/playoff-lab.js --arms
control,mestack:6,qb2late:5`, seeds 560-569, n 10, stamp 392697b373):

- **`mestack:6`** (`recommend` option `meStyle`, harness only: my later picks in every
  completion stack like the room's stackers): reach final −0.40 (se 0.29), win final
  −0.057 (se 0.050), both worse on 6-7 of 10 drafts; rosters stacked more (4.5 vs 4.2).
  No effect, leaning worse, so no confirm run.
- **`qb2late:5`**: bound in only 1 of 10 drafts; the tool rarely takes QB2 before round
  5 on DK's ADP. No effect.
- The page is unchanged. `meStyle` stays in `recommend()` as an inert harness switch.

## 2026-11-29: playoff — commit early on real postseasons: UNRESOLVED, not shipped

**Asked:** does ledger row 17 (commit to a main team at round 3, take its best player
within 10% of the top row), which won in the lab, hold on real postseasons?
**Tested:** `tools/playoff-backtest.js` gained `--arm name:param`, which runs a
re-ranking arm from `tools/playoff-lab-arms.js` with the lab's own code (arms that change
`recommend()` inputs are refused). `tools/playoff-backtest.sh dk-12 12 --from 6 --method
redraft --completions 2 --objective pfinal --arm {control,commit:0.1}`, on mid-November
and January data, 120 drafts each, paired by draft. Control matched the 2026-11-25
qb-none run exactly.

- **Mid-November data:** reach final 0.310% → 0.598% (+0.29, se 0.14), 8 better / 5
  worse, never worse in any season.
- **January data:** reach final 2.35% → 1.46% (−0.89, se 0.48), 9 better / 12 worse,
  mostly 2022 and 2024.
- Opposite signs at ~2 se each: not a result. Same verdict class as row 7. The page is
  unchanged; a retest would need more drafts (new `--from` seeds), not a ship.

## 2026-11-27: playoff lab — rows 10-17 have verdicts; only "commit early" (row 17) holds, and only in simulation

Lab harness `tools/playoff-lab.js`, arms in `tools/playoff-lab-arms.js`, play-action, DK ADP
(156836, 2026-11-27), stamp 392697b373 (661 players), scored on fresh worlds (10,000; seed
999 / field 555). Ledger rows and the full numbers: `docs/PLAYOFF_LAB.md`.

- **Row 14, a room where 40% of the seats stack** (`--room-share 0.4`, control only, seeds
  500-509): the edge holds. Reach final 2.32% vs 0.45% for the mean other seat (+1.87,
  se 0.18), win group 38.6% vs 12.3%, 10/10 drafts.
- **Screen, 8 arms paired, seeds 510-519, all-ADP room** (control: win group 39.7%, reach
  final 2.74%, win final 0.213%): `win:0.25` reach final −0.32 (se 0.15), `latewin:10`
  −0.26 (se 0.09), `qbcap:1` −0.44 (se 0.11, worse in 9/10) — all LOST. `bring:0.15`
  (the likely Super Bowl opponent of my main team) LOST on the number it was meant to
  raise: win final −0.038 (se 0.016). `compute:48` NO EFFECT (reach final −0.00, se 0.10):
  24 completions are enough. `lev:0.1` (teams the room has under-drafted vs an ADP room)
  NO EFFECT: worse on all three, none past 2 se.
- **Row 17, commit early** (`commit:0.1`: from my round-3 pick my main team is fixed —
  most players, ties to the likelier Super Bowl team — and I take its best player when
  his P(final) is within 10% of the top row). Confirm, seeds 520-559, n 40:

| arm | win group | reach final | win final | biggest stack |
|---|---|---|---|---|
| control | 37.5% | 2.47% | 0.164% | 4.0 |
| commit:0.1 | 35.0% | 2.41% | 0.197% | 4.6 |

  Paired: win final +0.032 (se 0.012, 2.7 se; 19 better / 8 worse / 13 same), reach
  final −0.07 (se 0.06, noise), win group −2.4 (se 0.9, worse 19/8). The screen pointed
  the same way (win final +0.018, se 0.014). **It trades group-round survival for winning
  the final**, which the stack bonus (row 9) could not do: that one tilted toward every
  team I held at all times and cost reach-final; this one picks one team, only when its
  player is nearly as good. Why that matters, untested: a guess.

**Stage reached: simulation only.** Before it can be proposed for the page it needs real
postseasons (`tools/playoff-backtest.sh`, 2016-25), which has no commit rule yet — that is
the next step, and it needs an edit to the backtest that this lab session did not make.
Not shipped; nothing on `/playoff` changed.

## 2026-11-27: playoff — a stack bonus builds bigger stacks and does NOT win the final more; not shipped

100 replays (seeds 300-399, `explain-drafts2`-style scratch script) showed the tool's
rosters with a 5+ player stack winning the final ~5x as often as 3-stacks (0.39% vs
0.07%) while reaching it only ~1.3x as often. That was a correlation — the big stacks
were the drafts where one team's players fell — so it was tested as a cause:
`tools/playoff-automock.js --stack-bonus b` (harness only) picks by
`pFinal x (1 + b x teammates already on my roster)`. 20 paired drafts (seeds 400-419),
play-action, DK ADP (156836, 2026-11-27), all-ADP room, scored on fresh worlds:

| arm | win group | reach final | win final | biggest stack |
|---|---|---|---|---|
| no bonus (today) | 37.5% | 2.68% | 0.212% | 4.3 |
| b = 0.10 | 31.7% | 2.27% | 0.197% | 4.9 |
| b = 0.25 | 29.7% | 1.96% | 0.206% | 5.1 |

Paired vs no bonus: reach final -0.40 pts (se 0.12, worse 16 of 20) and -0.72
(se 0.13, worse 17 of 20); win final -0.015 (se 0.033) and -0.007 (se 0.044), 9 better
/ 11 worse in both. **The bonus buys the stack and pays for it in reach-final; win-final
does not move.** The big-stack effect in the replays is what a stack that FALLS to you
is worth, not one you force. Same lesson as V2_DESIGN §4 (forced roster shape) and the
payouts test above: do not add a stack term to the playoff recommender.

## 2026-11-27: playoff — ranking by payouts (expected winnings) is much WORSE; leave Payouts blank

Asked: winning money is about placing high in the FINAL, and the tool ranks by P(reach
the final). The page already ranks by expected winnings when Details -> Payouts is
filled in, so that was tested (`tools/playoff-automock.js --payouts / --score-payouts`,
new). 20 paired drafts (seeds 200-219), play-action, DK ADP (156836, 2026-11-27), all-ADP
room, same seat and bot randomness per pair, scored on fresh worlds with one ASSUMED
top-heavy table (`1:100000, 2:30000, 3:15000, 4-5:7500, 6-10:3000, 11-25:1000,
26-100:400, 101-733:260`; DK's real Play-Action table was not found):

| ranked by | win group | reach final | win final | winnings (harness $) |
|---|---|---|---|---|
| P(final), today's default | 38.7% | 2.83% | 0.22% | 257 |
| expected winnings | 19.7% | 1.15% | 0.12% | 140 |

Worse in all four, including the dollars it ranks on: -117 (se 52), worse in 15 of 20;
round 1 worse in 20 of 20. Rosters shared 54 of 240 players. Round 1 at 19.7% is close to
a random roster's 16.7%: the winnings estimate is ruled by a ~0.2% first-place event, too
rare for 24 completions to rank 20 candidates, so the ranking is mostly noise. Dollar
levels are harness numbers (ADP-bot field) and mean nothing on their own. **Do not fill
in Payouts on /playoff.**

## 2026-11-27: playoff — only "out for the season" lowers a player's value

**The user's rule:** the only injury news that matters for playoff best ball is out for
the year. Before, anyone who had missed his team's last two games got the measured
"inactive" P(playing by January), 0.494, an average that folds season-ending injuries in
with a concussion. Puka Nacua (out for the year) and Kenneth Walker III (Out now, 6th
rest-of-season on both rankers) were valued alike, and Puka was drafted in mocks.

- `../projections/season_over.json` (checked in, by gsis_id): listed players get avail
  0. Every other player WITH an injury status gets the active rate (0.873, or 0.529
  under 4 games). A player with no status who stopped playing (benched, lost role)
  keeps the measured inactive rate: not injury news.
- Each export prints CANDIDATES: injured, worth 6+ DK/g, absent from LateRound's ROS
  list and outside FantasyPros' ROS top 200. They are valued as playing until checked.
  Runbook §2a now says to read it. `returning` silences a checked returner.
- First list, 2026-11-27: Puka (the user's call; the Nov 9-10 reports said four-plus
  weeks, one later summary said season-ending surgery), and from the news Drake Maye,
  Gardner Minshew, Michael Wilson, Terry McLaurin, De'Von Achane, Wan'Dale Robinson,
  Jaylin Noel. Maye and Minshew had been restored as January starters; now DeVito is
  NE's. Malik Willis is `returning` (core muscle, earliest Dec 13).
- 59 players changed value; Walker, Adams, Omar Cooper Jr. and others went 0.494 →
  0.873. Republished; sim-check passes (124 unusable players, 0 points), 6-draft
  rec-check 3.00x the ADP seats. 198275001 now scores 34.5% / 2.53%: opponents' hurt
  players are worth more.
- Unchecked candidates still valued as playing: Jawhar Jordan, Tyquan Thornton,
  Brian Robinson, and eight under 8 DK/g.

## 2026-11-27: playoff — My teams: every real draft saved on the server

**What changed.** Every board the bookmarklet sends with the user's seat on it is now
saved in Postgres (`playoff_drafts`, one row per DK contest, the whole board), from the
first pick and rewritten as picks arrive (at most once per 20 s, plus the last pick and
any late names). Before this, a live board lived only in server memory, and the page's
"My entries" was a localStorage list that counted only drafts that browser had followed
to the end. The first real draft was in neither and survived only as a file copied to
the Mac by hand.

- `/playoff` → **My teams** (now in the simple view): team exposure across drafts (click
  a team to avoid it), players on 2+ drafts, and one row per draft (date, contest, fee,
  seat, team counts, roster). A finished roster is scored like `playoff-review.js`:
  fresh worlds (seed 999), a fresh field (seed 555), against the other five rosters in
  that room. A row marked `*` had no recognisable contest name, so it was scored with
  the page's preset.
- Scoring takes ~1.6 s on the Mac on the main thread, so it runs automatically only
  when no live draft is being followed; otherwise there is a Score button.
- Build around's chips and the tie-break (`varyPick`) read these drafts now, finished
  ones only, and never the draft being followed (it would steer away from the stack
  being built).
- The bookmarklet sends the contest name and fee from `/mycontests`. A draft whose
  entry id was sniffed before `/mycontests` was read has no name and shows its id.
- `GET /api/playoff/drafts` (open, like `/api/drafts`); `POST /api/playoff/drafts/import`
  (BBA_API_KEY, fail-closed) for a board that finished before saving existed.
- Only boards with the user's seat are saved: the 2026-11-26 relay pushed the same room
  under a made-up id. There is no delete yet.

Local dev keeps a mirror at `app/data/pushed_playoff_drafts.json` (gitignored: real
boards).

**Which drafts count: every real DK draft, paid or free** (the user's rule, 2026-11-27).
Nothing filters on the fee, and there is deliberately no delete button. 198275001 was
imported by hand (`$400K Play-Action`, $3, seat 4).

**Zero-game players are in the export now** (projections `zero_game_rows`): De'Zhaun
Stribling (SF WR, on IR all season) went 43rd in 198275001 and could not be placed,
because the export was built only from players with games. 80 ACT/RES/PUP players added
at games 0, dk_ppg 0, avail 0 (661 total); republished 2026-11-27 with sim-check and a
6-draft rec-check passing (2.59x the ADP seats). The same publish picked up a day of
Sleeper injury news, which moved 198275001's score from 38.4% / 2.80% to 36.1% / 3.08%.

## 2026-11-26: playoff — first real draft (198275001); DK's ADP saved; the tool on real ADP

**The user's first real playoff draft** ($3 Play-Action, seat 4, draft group 156836)
broke live tracking twice, both fixed and pushed:
- Following a draft before its first pick never re-rendered: the page showed the
  previous practice mock's roster (4de8394).
- Every pick arrived as "Player #<id>" and DK's ADP was never sent: the bookmarklet's
  draftables fetch fails on DK's own page, cookies or not ("NO NAMES (Failed to
  fetch)"), and the pool was only fetched after it. `/playoff` now fetches draftables
  itself (DK serves them to any other origin, no login) and posts them to
  `/api/playoff/draftables/<dg>`; the pool goes on its own and waits on the server for
  them (b94093c, 03df0f1). Mid-draft a Mac-side relay named the picks under a second id.
  The board is saved, named, in `tools/.playoff-boards/` (gitignored).

**DK's ADP is saved** (`playoff_pools`, 579 players). Only 139 carry an ADP (ending at
pick 69); the rest are listed but undrafted (9999), and were read as undraftable,
cutting Drake Maye, Tyquan Thornton and 9 of the synthetic top 100 from every board.
Now last real ADP + 12 (1787f19). The room drafts teams that are nearly out early:
Bijan Robinson (10% to make it), McBride (0%), Bowers (3%), Barkley (0%) at picks 46-60.

**The real room stacked.** Opponents' biggest team averaged 3.6 (ADP bots 2.7, stacker
bots 4.6); every starting QB had 2-3 teammates. One draft: the mock share (2 of 5) and
`STACK_PICKS` stay until more boards say otherwise.

**Review of the user's draft** (`tools/playoff-review.js`, DK ADP): 11 of 12 picks the
top or ≈; the one reach, Tuten at 3.04 (65% of Lawrence's value), cost nothing because
Lawrence came back at 4.03. Roster on fresh worlds: round 1 38.4%, final 2.80% (bots
0.68%). The tool path in that review (0.84%) is NOT a verdict on stacking: it runs at 6
completions and split off at a 1.04 tie; 20 tool drafts on the same ADP average 2.69%.

**20 auto drafts on DK's ADP** (`playoff-automock.js --adp`, top every time, room all
ADP): tool round 1 35.6%, final 2.69%; bots 12.9%, 0.36%. Every draft 1.47-3.73%.
(Synthetic ADP, same seeds, 11-25: 33.3% / 2.09%, bots 0.42%.) The edge holds on real
ADP. The tool's biggest team averaged 3.5; drafts with 4-5 from one team averaged 2.92%
vs 2.37% with 2-3, but the tool stacks when the stack is good, so that is not a reason
to force stacks (forcing roster shape has measured worse every time here).

**Open:** read more real boards (stacking share and strength); refresh the pool before
drafting (one bookmark click a day); De'Zhaun Stribling is in DK's pool but not the
export. The regular-season app's DK pool has also been stale since 2026-09-22 (1,898h).

---

## 2026-11-25: playoff — stacker bots (off by default); better in simulation, unresolved on real postseasons

**Asked:** "some [drafters] will stack in a smart way and others will draft off ADP."
**Built:** a stacker style (`Sim.STACK_PICKS` 6, `STACK_MAX` 3, `Sim.roomStyles`): an ADP
bot that reaches one round earlier per teammate already rostered, up to three. On
200 drafts its biggest team averages 4.6 players (ADP bots 2.7), with that team's QB
67% of the time. `room: {share}` threads through `buildField`, `recommend`,
`survival`, `completeBoard` (`styles`), `tools/playoff-automock.js` (`--room-share`,
`--model-share`) and `tools/playoff-backtest.js` (same flags). Unset, every output is
byte-identical to before (checked against HEAD), so the page is unchanged. The stacking
strength and the 40% share are JUDGEMENT: no real DK playoff board has been read.

**Measured, simulated postseasons, synthetic ADP, 20 paired drafts each:**
- room 2 of 5 stackers, tool assumes ADP: round 1 33.8%, final 1.71%;
  tool assumes 40% stackers: 34.8%, 2.00% -- final +0.30 pts (se 0.13), better in 13/20.
- room all ADP, tool assumes 40% stackers: final +0.26 pts (se 0.16) vs not, 10/20 --
  no cost when the guess is wrong.

**Measured, real postseasons 2016-25, 120 drafts per arm (`--from 6`, redraft, pfinal):**
- mid-Nov, room 0.4: aware vs not round 1 +4.2 pts (se 5.7), round 2 -0.77 (se 2.32),
  P(final) better in 5/10 seasons. Room all ADP: round 1 -2.5 (se 5.1), round 2 +3.38
  (se 2.09), 5/10.
- January, room 0.4: round 1 -2.5 (se 4.5), round 2 -1.56 (se 1.66), 5/10. Room all ADP:
  round 1 0.0 (se 5.8), round 2 -0.51 (se 2.24), 5/10.
- Every difference is inside its se and every arm splits 5/10: ten real postseasons
  cannot resolve an effect this size. P(final) levels swing 0.3%-2.8% between arms on
  the same seeds -- a handful of finals each -- so do not read them.

**Decision:** the tool's default room stays ADP (off). The simulated gain is real but
small and the real seasons neither confirm nor contradict it; the share and strength
are guesses. Revisit once real DK playoff boards say how much rooms actually stack.
**Built (user's yes):** practice mocks on `/playoff` are mixed rooms -- 2 of the 5 bots
stack (`MOCK_STACK_SHARE` 0.4, seats fixed per mock by hashing its id), the bar says
which ("seats 2 and 6 stack"), and a saved mock records `stackers` for
`tools/playoff-review.js`. Realism only: the recommendation still assumes an ADP room.
Checked on a local mock: stackers ended KC5 and SF7, ADP bots at most 2 from a team;
sim-check and rec-check pass.

## 2026-11-25: playoff — 20 auto-drafted mocks; "wait on a sure thing" does not help

**Asked:** auto-draft mocks taking the top row every time, and look into why Jaxon
Smith-Njigba was the top row at 1.05 with a 100% Next (sure to last to pick 8).
**Why it happens:** `recommend` values a candidate as "him now, then every later pick,
mine included, by ADP", so the option of taking a falling player next time is
invisible to the ranking; Next is display only.
**Built:** `tools/playoff-automock.js`, the page's mock draft headless (same bots,
24 simulated drafts a pick, random seat), each draft run as top-every-time and as a
wait rule (pass on a top player >= 90% to last if a ≈ row is <= 50% to), paired on
seat and bot randomness, scored on fresh worlds.
**Measured (20 drafts):** top 33.3% round 1, 2.09% final (bots 13.3%, 0.42%); wait
+0.5 pts round 1 (se 1.2), −0.10 final (se 0.09), better in 5, worse in 8. Not
shipped. The passed-over player was there next pick 39 of 40 times but taken only
21: by then another player ranked higher. 17 of 20 rosters took 2 QBs; Detroit was
the biggest stack in 9 of 20 (3+ Lions on 13), Carolina in 6. Simulated postseasons and synthetic-ADP
bots only.

## 2026-11-25: playoff — QB-count rules measured; neither ships

**Asked:** "if my team won't have a week-1 bye, I don't need a 2nd QB, right?"
**Tested:** `tools/playoff-backtest.sh dk-12 12 --from 6 --method redraft --completions 2
--objective pfinal --rule {none,qb1,qb2}`, from mid-November and from January data, 120
drafts each, paired on the same drafts. Numbers in the `rosterRule` comment.

- **Never a 2nd QB (`qb1`)**: no better in round 1 either time (−3.3 pts mid-Nov, +0.8
  January, both inside one se), and worse after it once byes are known (round 2 −2.2
  pts, se 1.4; P(final) roughly halved). A backup QB also covers QB1's team being
  knocked out, not just the bye.
- **Always 2 (`qb2`)**: no difference. In January it matched no rule on every draft.
- **The tool already decides this per draft**: one QB on 13% of rosters mid-Nov and
  24% in January, when the worlds say the backup adds nothing. Leave it to the tool.

## 2026-11-25: playoff — a pick settles in ~4 s, not ~13 s

DK's playoff drafts are 30 seconds a pick, and the user found the table too slow to
use inside that (2026-11-25). Measured on the Mac at pick 1: the field build ~4.7 s
(on the first pick of the draft), then 24 simulated drafts at ~0.53 s each = ~13 s to
settle. A phone is slower.

- The 24 drafts now run in parallel in `static/playoff-worker.js` (one worker per
  spare core, at most 6). Same seeds, same merge: the settled table is the same 12
  players in the same order as the one-at-a-time path (checked at pick 1, 2026-11-25).
- The field is built in a worker as soon as the page loads, so the first pick does not
  wait for it.
- Measured on the Mac: first table ~1 s, settled ~3.7 s, at picks 3, 10, 15 and 22.
- Any worker failure turns the pool off and the page computes as before (checked).
- Not measured: a phone. Each worker holds its own ~25 MB copy of the worlds and field.

Found while testing and fixed the same day in `../projections` (ab2e3e0): the export
valued Drew Lock as Seattle's playoff QB (Darnold is Out, not IR, so likely back;
`restore_injured_starter`), and players with one big game ranked as starters (Max
Hurleman: 1 game, 18.1 DK points; under-4-game players now get the measured few-game
availability, 0.529 active / 0.378 inactive, `AVAIL_FEW`).

## 2026-11-24: playoff — practice drafts saved and reviewed pick by pick

**Asked:** draft fake lineups first, then go through them together for what to do
differently. **Built:** finished mock boards are saved in the browser (**Practice drafts**,
`bba_playoff_mocks`, newest 30, separate from entries so practice never counts as
exposure) with a **Copy for review** button (clipboard, or a selected text box where the
clipboard refuses, as in the app's browser pane). `tools/playoff-review.js` replays one:
per pick the recommender at 24 completions with that pick's Build around / Avoid, rank,
vs top, ≈, and P(my player still there at my next pick had I taken the top); then my
roster vs "top every time" (same room; a bot whose player the tool took takes best ADP)
on fresh worlds (seed 999), bots as the control. **Checked:** a bot-drafted mock with a
deliberate round-2 DEN reach (scratch): flagged at 31% of the top, "100% he was there at
#15"; a page-copied mock through stdin with chat around the JSON; bots 16.6-17.9% round 1,
0.41-0.47% final. **Learned:** one roster's P(final) moved 0.41% → 0.96% between the
page's worlds and fresh ones, so the review compares rows scored together, never a level
across sets. **Not measured:** whether "top every time" beats a human's picks across many
mocks; one mock is one board.

## 2026-11-24: playoff — the table settles; Next; Build around

**Asked:** why Parker Washington at 1.01, why not Lawrence; and "go a little off ADP" to
build a portfolio of stacks. **Found:** the page's 3-completion run is noise at the top.
Re-run at 48 completions (4 seeds x 12, empty board, dk-12, synthetic ADP): Allen 0.55%,
Walker 0.54%, Burrow 0.52% (se ~0.03) lead; Washington 0.39% is 11th, Lawrence 0.37% 13th
(Mahomes, ADP 10, is the same 21 pts/g QB six picks later). **Built:**
`PlayoffRec.mergeRuns` and the page's refine loop (shows at 3, adds one completion at a
time to 24, stops when the board changes; ~13 s at pick 1 on the Mac); `PlayoffRec.survival`
and a **Next** column (P(still there at my next pick), ADP bots between); **Build around**
teams whose best 3 players are scored below the ADP cut (`recommend` `include`) and shown
with **vs top** and Next; chips ordering likely playoff teams by least use across
finished entries. Display only: the ranking is unchanged. `playoff-rec-check.js` checks
3 merged single runs = one 3-run exactly, include scores a deep player, and survival
against two controls (best ADP 0% left at 1.01 → 12, 71st 100%; the turn leaves all).
**Not measured:** whether 24 completions beat 3 on the backtest (same estimator, less
noise), and Next against a real room until DK's ADP is saved.

## 2026-11-24: playoff — simple view, conference chips, week-1 lineup check

**Asked:** too much on `/playoff` while drafting; highlight conferences and teams; and a
bye-heavy roster must still field a week-1 lineup. **Built:** the page opens in a simple
view (picks, roster, Available; the rest under *Details*, remembered per browser). Team
chips coloured by conference, filled with a count for teams on your roster. My roster is
split AFC | NFC. A **Wk1** column (P(he plays wild-card week), `wcPlay`). A slot-by-slot
**Week 1 lineup** check (`PlayoffRec.wk1Lineup`: P(each of QB RB WR WR TE FLEX is empty
in round 1)), with a warning and **wk1** row marks once the empty slots near the picks
left. It is a warning, never a pick rule: forcing wild-card coverage cost P(final) when
measured (2026-11-19, below). By slot, not by count, because 7 wild-card players with no
QB among them is still an empty QB slot. `playoff-sim-check.js` checks the slot
counts against the simulator's own round-1 scores (they agree exactly on 6 bot rosters)
and an empty-roster control. **Not measured:** whether drafting by the warning helps.

## 2026-11-23: playoff — DK's ADP is saved; tied picks are marked

**Asked:** use a Legendary Upside stream (2026-11-20, their Sidekick simulator in DK's
main contest) to improve `/playoff`. **Found:** our team odds match the market they quote
(SF bye 48% vs 45-60%; KC's bye 10.5% vs 3-8% is the one gap) and our 1.01 shortlist
is theirs; the gap is ADP. DK's pool reached only the live draft that sent it, so every
mock and check drafted on synthetic ADP (Allen 1st, Purdy 3rd).

**Built:** the bookmarklet's pool is saved (Postgres `playoff_pools`, a row per draft
group per day); `/playoff` loads the newest at page start; `tools/playoff-adp.js` pulls
it and compares it to synthetic; `playoff-rec-check.js --adp` runs on it. And `≈` ties:
**the page's top pick matched a 12-completion reference only 5 times in 32**, so rows
within 75% of the top's value are marked as interchangeable (reference's top inside the
set 59% of runs, ~6 rows), with **◆ vary** on the tied row your entries use least.
Measurements and what was rejected: PLAYOFF_DESIGN §10. Checks pass (head-to-head 2.39x,
unchanged). **Not verified on DK:** nothing is saved until a real bookmark run sends a
pool, and its ADP field has never been seen from a playoff draft group.

## 2026-11-19: playoff best ball is 12 players; the 20-round preset is gone

**Asked:** fix the 20-round format (worse than ADP drafters from mid-season, 0.17x).
**Found:** DK's own rules page and lobby say Playoff Best Ball is **12 players**
(QB RB WR WR TE FLEX + 6 bench); 20 rounds came from one write-up. The preset is removed,
and `/playoff` now has a preset per 2026-27 contest that advances 1 of 6 three times
(Millionaire, Fair Catch, Play-Action, Nickel; final = field / 216). Contest table, rake
and rules in PLAYOFF_DESIGN §1. The user plays 12 rounds: a couple of Millionaire
entries, the rest $3-$12.

**Fixed:** the recommender ignored DK's roster rules. A roster without 1 QB, 1 RB, 2 WR
and 1 TE is void (zero all postseason), and QB/TE are capped at 3; `canTake` now keeps
every offered pick legal with the picks left.

**Tried and not shipped:** a paired 'swap' valuation, built because redraft's ranking is
noisy (seed-to-seed rank correlation -0.2 to 0.5). Steadier, but on real 2016-25
postseasons (12 rounds, from mid-November, 180 drafts) round 1 25.9% vs redraft 28.9%,
P(final) 1.76x vs 4.44x on the 120-draft batch. Redraft stays.

**Measured, 12 rounds, redraft, 120 new drafts (seeds 6-17):** round 1 30.0% vs ADP seats
14.0% (better 7 seasons, worse 3); P(final) 4.44x, 2.77x without the best season, better
in 4 of 10. Still against synthetic-ADP bots blind to byes.

**Seen in one mock draft on this week's data** (recommender seat 3, Fair Catch format):
9 NFC / 3 AFC, a CIN core plus cheap GB/CAR/LA players on 33-55% teams; fewer than 6 of
its 12 score in wild-card week in 45% of worlds (an ADP bot: 18%). In-model it still
rates higher (round 1 35% vs 26%), but that is scored on the worlds it chose from. The
user's framework (cross-conference stacks, bye stacks paired with wild-card players) has
not been tested as a rule; forcing roster shape has lost three times in V2_DESIGN §4,
so any such rule ships only if it wins this backtest.

**Tested the same day (`--rule`, same 120 drafts):** at most 7 from one conference
(`conf`) and staying on course for 7 expected wild-card-week scorers (`wc`). Neither
helped: round 1 30.0% unruled vs 28.3% conf (paired -1.7 pts, se 4.4) and 25.0% wc
(-5.0, se 4.7); P(final) 4.44x vs 1.44x and 0.37x. Not shipped as rules. Instead the page
shows the numbers for the user's own call: **In / Bye / G** per recommended player (his
team's P(make), P(bye), expected games), conferences and expected wild-card-week players
for My roster (and P(fewer than 6 play) once full), **My entries** (team and player
exposure across finished live drafts, in this browser's localStorage) and **Avoid
teams** (never recommend a team this draft; click a team in My entries). The user asked
for entries not to look alike because the first pick anchors the build; automatic
spreading is unmeasurable on a single-entry backtest, so it is the user's control, not a
penalty.

---

## 2026-11-18: DK refuses the server; `/playoff` reads drafts through a bookmarklet

**Found:** with fresh cookies synced, `/playoff` still said "could not fetch picks —
sign in at /setup". The sign-in was fine. api.draftkings.com answers the server's own
requests with Akamai's 403 "Access Denied" (measured from the Mac: drafts/live,
draftgroups and draftables, all 403 with the app's headers). The trigger is the Chrome
User-Agent sent from Python's TLS stack; the same request with requests' own UA is a 200.
`tools/capture-standings.py` hit this on 2026-09-22 and fixed it for itself; the draft
pull (`api_fetcher._dk_session`) never was. Every caller turns the 403 into `None`, so
the live-draft pull, `/recommend`'s board, the DK pool refresh (preflight's 70-day-old
pool) and `/playoff` have all been failing silently since — bug class 1.

**Not done:** dropping the UA in `_dk_session`. The session's permission check refused
it as getting past DK's bot protection, and the user chose the bookmarklet instead.

**Built:** `static/dk-playoff-bookmarklet.js`, a bookmark built by `/playoff` (the
*BBA → DK* link). Clicked on the DK draft tab, it reads the draft with the browser's own
session: entry id and draft group from `/mycontests` (falling back to the page's own
traffic), draftStatus every 3 s, draftables and DK's playerpool once. It posts to
`POST /api/playoff/push/<contest>`; the server works out your seat from the DK user id it
already holds. `/api/playoff/board` serves the pushed board (`source: bookmarklet`,
`age_s`), tries its own pull at most once a minute (one sync worker), and its error now
says to click the bookmark. The pool it sends loads on the page by itself. *Follow live
draft* with an empty id follows the draft being sent (`GET /api/playoff/pushed`). The
bar shows "DK read N s ago", the age of DK's board rather than of the page's request.

**Tested:** end to end in the browser pane against a mocked DK (fetch stubbed on a page
at `/draft/snake/<id>`): entry found, seat 3 detected, ADP loaded (71 joined, 1 unmatched
named), picks 14 → 17 → 72 followed, draft complete stops both sides. The mock caught a
real bug: the host placeholder also sat in the header comment and only the first copy
was replaced. **Not tested against DK itself**, because no draft was live and neither
browser here can open draftkings.com. Unknowns, in order: whether DK's page lets a
bookmarklet post to another host (its CSP), whether `/mycontests` lists a draft before it
starts, and whether a background DK tab is throttled. The badge on the DK tab names each.

## 2026-11-17: playoff best ball, drafting before the field is set

**DK's playoff drafts are open now (November), and they are fast drafts.** Until
today `/playoff` took the "if it ended today" seeds as certain, so the 18 teams outside
them had no players at all. Now, until week 18 is played, the bracket is a simulation
of the rest of the season (`../projections/pipeline/season_sim.py`), all 32 teams'
players are exported, and `avail` is P(still playing by January). PLAYOFF_DESIGN §8
has the model and every table; the headline numbers:

- NFL tiebreakers reproduce every real bracket 2002-25: 300/300 seeds.
- Playoff odds from mid-November, held out 2016-25: round-by-round log loss 1.345,
  against 2.929 for today's seeds as certain and 1.407 for standings alone. Ratings
  help on who goes deep; on who gets in, standings alone do as well.
- Players playing now play in January 87% of the time; players out now 49%.
- Real-postseason drafts from mid-November, 12 rounds: round 1 won 26.7% vs 14.7%;
  P(final) 3.1x, but 1.8x without 2024 and better in only 4 of 10 seasons.
- **20 rounds from mid-November: worse than ADP** — round 1 level, P(final) 0.17x,
  worse in 9 of 10 seasons (30 drafts). The preset now says not to follow it
  mid-season. Why is not investigated.

**Fast-draft fixes to the page.** Picks are polled every 3 s near your turn and 6 s
otherwise (was 30 s, the whole pick clock), the bar shows `updated N s ago`, and errors
stay on it. **The clock had counted only matched picks**, so one unmatched pick would
have shown the wrong seat on the clock, and "your pick" one pick early or late.

**Not tested against a real DK board:** both production and the Mac had expired DK
sessions on 2026-11-17. The polling and clock were tested against a stubbed board.

## 2026-11-17: playoff best ball, draft-week runbook

`docs/PLAYOFF_RUNBOOK.md`: the calendar, the commands in order, what each output must
say before you draft, and what to do when it looks wrong. **Week 18 of the 2026 schedule
is Sunday 2027-01-10, not the 3rd**, as earlier entries here assumed. Seeds go final that
night, and drafts run from then until the wild card, ~Jan 16-18.

## 2026-11-17: playoff best ball, step 4: backtest on real postseasons

`tools/playoff-backtest.sh <preset> <drafts>`. Each season uses its draft-time inputs
from `../projections/tools/build_playoff_backtest.py`: lines through the wild card,
availability and the starting QB approximated from box scores. One seat drafts by the
recommender, five by ADP bots. Every roster is then scored on what players actually
scored. Later rounds are drawn from 120 bot boards scored on that same real postseason.

| format | recommender P(R1) / P(final) | ADP seats P(R1) / P(final) | ratio | without best season | seasons better |
|---|---|---|---|---|---|
| 12 rounds, 30 drafts/season | 0.240 / 0.0091 | 0.152 / 0.0044 | **2.1x** | 1.6x (no 2022) | 6/10 |
| 20 rounds, 12 drafts/season | 0.233 / 0.0108 | 0.153 / 0.0032 | **3.4x** | 2.2x (no 2018) | 5/10 |

**Read it as:**
- **Round 1 is the solid part.** The recommender's seat won its pod in 23-24% of drafts
  against 15% for the ADP seats, better in 6 seasons and worse in 2, in both formats.
- **Reaching the final is not established.** The edge comes mostly from one or two
  seasons, and season by season it is about a coin flip.
- **The control holds** (12 rounds): the ADP seats sit at 0.0044 against 1/216 =
  0.0046.
- **The 20-round result contradicts the in-model 0.99x.** Both are thin, so the page
  calls that format "mixed evidence".
- **Every number is against bots drafting synthetic ADP** (expected postseason points,
  blind to byes in round 1). That blindness is plausibly most of the round-1 edge. Real
  DK ADP will be less naive. The first real draft is the next evidence.

## 2026-11-17: playoff best ball, step 3: the `/playoff` page

`/playoff` drafts DK playoff best ball. Each candidate is scored by simulated
postseasons: P(win each round's pod), P(reach the final), and EV once payouts are
entered. It follows a live DK draft (`/api/playoff/board/<id>`) or runs a mock board
against bots. DK's playoff pool and ADP load by draft group (`/api/playoff/pool?dg=`).
Inputs arrive from `../projections` via `cli.py playoff-publish` (dry run by default).

Runbook, in order:

```bash
cd ../projections
.venv/bin/python cli.py --season 2026 playoff-bracket
.venv/bin/python tools/export_playoff_players.py --season 2026 --refresh
DRAFT_APP_URL=https://<host> zsh -ic '.venv/bin/python cli.py playoff-publish --no-dry-run'
```

**Head-to-head** (`node tools/playoff-rec-check.js --drafts 12`): one seat drafts by
the recommender, five by ADP, and every roster is scored on fresh postseasons.

| format | recommender P(R1) / P(final) | ADP seats P(R1) / P(final) | ratio |
|---|---|---|---|
| 12 rounds, final 816 | 0.409 / 0.0174 | 0.118 / 0.0037 | **4.6x** |
| 20 rounds, final 81 | 0.156 / 0.0061 | 0.169 / 0.0062 | **0.99x**, no better |

**The 20-round result is a real negative, not noise to explain away.** The page shows
it as a warning on that preset. The suspect, untested: 108 bot picks per completion
make each candidate's value too noisy at 2-3 completions to separate picks. Step 4
should measure more completions before anything else.

**Not proof:** the scoring model is the recommender's own, and the ADP is synthetic. The
bots ignore byes in round 1, which is most of the round-1 gap. The real test is step 4's
backtest on past postseasons.

## 2026-11-17: playoff best ball, step 2: player scores and the simulator

`static/playoff-sim.js` simulates whole postseasons: the bracket, every player's
correlated DK score, best lineups, ADP-bot boards, and survivors round by round. Its
inputs are two `projections` files, and every constant comes from them.
`node tools/playoff-sim-check.js` checks it against what it must reproduce:
- the Python bracket
- the measured correlations and the upper tail
- zero for unusable players and bye teams
- 1/6, 1/36, 1/216 survival for an average roster

It found three silent bugs on its first runs (`docs/PLAYOFF_DESIGN.md` step 2). Nothing
on `/recommend` uses it yet. The field's ADP is SYNTHETIC until DK's playoff pool exists.

## 2026-11-17: playoff best ball, step 1: the bracket

A playoff mode for DK playoff best ball is planned in `docs/PLAYOFF_DESIGN.md`. Step 1
is in `projections`: `cli.py --season 2026 playoff-bracket` writes each team's chance to
play in each round from ratings fitted to market spreads. Held out on 2015-2025 it beats
the seed-only control (log loss 0.352 vs 0.439). Nothing in this app reads it yet. Drafts
open after week 18 (Sunday 2027-01-10) and close at the wild card, ~Jan 16-18: the
whole drafting window is one week. Draft-week steps: `docs/PLAYOFF_RUNBOOK.md`.

## 2026-10-08: ladder hold measured per stat; below-first-rung integration fixed

`dkprops_weekly.HOLD` replaces the flat 6%: 0.229 for receiving, rushing and
receptions, 0.06 for passing yards, 0.363 for passing TDs. These were fitted on
four weeks of committed exports against nflverse (`tools/backtest_ladder_hold.py`),
fitted on weeks 1-2 and scored on 3-4. `_below_first_rung` stops reading a QB
ladder as flat below 150 yards, which had put passing yards 15% low every week.
The export now carries the raw `ladders` for a re-fit on the rungs. `sleeper`
reads the same expected values, so its start/sit moves with this too. 5 tests.

## 2026-10-08: the props export carries interceptions and yardage-bonus odds

`pipeline/bonus.py` writes each QB's `exp_int` (a model: 2.944 per 1,000
expected passing yards, fitted on 2024 and scored on 2025; DK posts no market).
`dkprops_weekly.survival_at` reads each ladder's P(300+)/P(100+) into
`<stat>_p300`/`_p100`, with the same 6% hold as the expected value. Where a ladder
stops short of the threshold, a lognormal fills the gap, and `bonus_basis` says
which source each value came from. Fallback spreads were measured on 2026's
committed market means (weeks 1-2), and on weeks 3-4 they beat both the step rule
and the base rate.
`../dfs` scores the interceptions and, after measuring, not yet the bonus odds:
see its STATUS. Consumers that do not read the new fields are unchanged: `sleeper`
reads named keys only, and `has_yardage` ignores derived fields. 7 tests
(`tests/test_bonus.py`).

## 2026-10-07: the props export carried preseason teams -- fixed

The crosswalk's `team` is the DK best-ball pool's, written when the pool was built.
The nightly that rebuilt it has been off since 09-14, so every signing since then
was invisible to `export_props.py`. On the Week 5 export, `dfs` refused six salaried
players on the Thursday slate because their teams didn't match: Ekeler, Cooks,
Slayton, Valdes-Scantling, Tinsley and Ertz. Ertz and Cooks were written out on
team `FA` even though DK propped them inside PHI @ JAX and SF @ SEA. Worse, `FA`
then counted as a team playing in the export, so the Sleeper fallback added free
agents under it.

`current_teams()` now replaces each crosswalk team with Sleeper's current one,
read by `sleeper_id`, so it is an id join and not a name match. It runs before any
record is built. Where Sleeper names no team, the crosswalk's team is kept and the
player is reported: a kept team still meets the consumer's mismatch refusal. The
fallback's team scope never includes `FA`. Both lists travel in `meta`
(`team_moves`, `team_unconfirmed`). On the re-export, 16 teams moved and 4 were
unconfirmed. `dfs doctor` on dg=154467 went from 6 refused and 283/741 joined to
none refused and 398/741 joined. Much of that jump is just a fresher export.
6 tests, 213 total.

**Still true:** `store.db` itself keeps the stale teams. Anything else reading the
crosswalk's `team` column for current rosters has the same problem.

## 2026-10-02: weekly xFP charged RBs a quarterback's goal-line rate — fixed

Found by comparing `/weekly`'s xFP against two outside models over 2026 weeks 1-3:
NFLSavant (`/api/fantasy/opportunity`, public, keyed on gsis_id) and LateRound's Data
Dump (paid, now HTML tables rather than an .xlsx). Overall agreement was close — r 0.993
to 0.998, MAE ~0.3-0.5 pts/game, about the same as the two outside models agree with each
other — and week-1-2 xFP predicted week 3 as well as NFLSavant's did (r .453 vs .448).
**But RBs ran 5.4% above LateRound and 2.8% above NFLSavant while WR/TE did not.**

Cause: the rushing table was pooled across every carrier. Inside the 10 a QB scores two
to three times as often as a back (inside the 5: .507 vs .386 in 2024, .472 vs .374 in
2025), so RB rushing TDs ran **+7.9% in-sample and +6.5% held out**, QBs −19%/−23%, and
the two cancelled in the league total — the same disguise as the 09-21 receiving bug.

Now fit per carrier group (`xfp.rush_group`: RB/FB vs everyone else), thin group cells
falling back to the pooled rate: RB rushing TDs **0.0% / −1.0%**, others 0.0% / +2.0%.
The backtest reports rushing TD bias per group on its own line, and `tests/test_xfp.py`
has a held-out-2025 regression that reads +6.4% on the pooled table. Weeks 1-3 rebuilt;
RBs now 1.031 of LateRound against NFLSavant's 1.024.

Not a model problem, and left alone: 2026 RBs have scored fewer rushing TDs than any
fitted rate expects so far (still 1.26 of actual with the fix, ~55 TDs).

**Receiving TDs, same day: backs split, WR/TE measured and left pooled.** Over 2022-25
(2022-23 play-by-play pulled for the check only) RB receiving TDs ran 0.99 / 0.86 / 0.85 /
0.80 of the pooled rate, but TEs 0.98 / 1.02 / 1.04 / 0.88 and WRs over in every season
except the fit one — season drift, not position. Per-position cells made held-out 2025
TEs WORSE (0.884 → 0.852) and a 2022-24 fit dropped the league line from 0.990 to 0.946,
so neither shipped. Backs now get their own cells shrunk toward the pooled cell
(`fit_receiving_td_rb`): RB receiving TDs −14.6% → −7.2% in-sample, −20.2% → −14.4% held
out. Worth ~20 TDs a season across all backs; RBs move 1.031 → 1.034 of LateRound.

---

## 2026-09-22: `/season` week 2 — DK froze its scorecards; rosters rebuilt from nflverse

The Tuesday capture failed, and fixing it turned up two things wrong, one hiding the other.

**1. A 403 from `api.draftkings.com`.** Akamai now answers the session's Chrome
User-Agent from a Python client with `Access Denied`; the same request with requests' own
UA returns 200. The UA now goes only on `/mycontests`, which still needs it.

**2. Behind it: DK's per-contest scores stopped at week 1.** `scores/v1/leaderboards/{cid}`
and `scores/v2/entries/{dg}/{eid}` both still return week 1 — same pods, same lineups, same
82.36 — while `/mycontests` carries the season total (244.64). No week parameter moves
them. The capture read the week off week-1 kickoffs, called it "week 1 final", and
**archived season points over the real `week01.json`**: `archive()` runs before anything
checks. Only the 403 kept it off `/season`. The file was rebuilt from Render's copy and
cross-checked 81 of 81 (pods, lineups, line, margin).

**What is current: the mega contest's board**, `scores/v2/megacontests/{mid}/leaderboard`
(key `leaderboard`, entries matched on `megaEntryKey` = our `UserContestId`). It matched
`/mycontests` on rank and points for 81 of 81 entries, all 12-row pods. Pods come from it
now. `MegaContestId == ContestId` for every entry this season.

**Week-by-week rosters: rebuilt from nflverse (same day).** DK has no current
per-player source, so when the scorecards sit two or more weeks behind the calendar the
capture files the week just finished as `pre` — **on Tuesday or Wednesday only**, refusing
from Thursday, when a live week and a finished one look alike without scorecards — and
rebuilds each entry's lineup from box scores:

```
projections: nflverse stats_player_week ─ pipeline/dk_score.py ─ tools/export_dk_scores.py
             ──> data/dk_scores.json  (dk_player_id -> points per completed week)
best-ball:   frozen scorecard's 20 players ─ playerId -> draftables -> dk_ ids ─ best lineup
             ──> check_lineups() against DK's own entry totals ──> archive / push
```

- **The scoring is DK's to the cent:** 266 of 266 rostered players against DK's week-1
  scorecards, every one joined by id. DK best ball scores exactly like DK Classic.
- **The lineups are DK's to the cent:** 81 of 81 week-2 entries' best lineups equal the
  points DK credited them for week 2. That check runs on every capture, so a scoring or
  join error refuses the week rather than publishing it (tested: numbers 10% off -> 81 of
  81 disagree -> refused).
- **"Could not be scored" is never 0.** A rostered player missing from the export costs
  his entries their lineup, named in a warning; a pool player with a gsis_id but no stat
  row scored 0 and is written as 0.
- **A week is exported only when every game is in the stats file**, not just final on the
  schedule — nflverse rebuilds that file on its own clock, and a copy that predates Monday
  night would zero a whole team.
- `/season` labels these scores "nflverse, checked vs DK totals". Week 2 was re-pushed
  this way (81 of 81 rosters).

**Timing: `com.bba.standings` moved to Tuesday AND Wednesday 08:30** (same day). At 07:30
it ran before `weekly-xfp.sh` (Tuesday 08:00) wrote the export, so it could only file
standings. Wednesday is the retry for a week the export held back. Still unmeasured:
whether nflverse's stats file has Monday night by Tuesday morning — the first Tuesday
report (`weekly-xfp-*.txt`, `held back` line) answers it.

**New guard, `refuse_reason()`:** a finished-week capture where most entries' totals are
not in their own pod, or most lineups do not explain their points, is refused before
archive or push. Warnings were not enough — rc 3 still archived and would have pushed.

Commits `a6973cb`, `923fe75`, and the nflverse rebuild after them. Claude in Chrome
refuses draftkings.com ("safety restrictions"); the mega endpoint was found in the
user's own DevTools.

---

## 2026-09-21: weekly xFP overstated red-zone touchdowns — fixed

`/weekly`'s expected points (`pipeline/core/xfp.py`, fit by `tools/backtest_xfp.py`)
scored a target's TD term as the depth bucket's completion rate times a per-completion
TD rate. That is a product of marginals: red-zone throws complete less often (0.55 at
the goal line, 0.69 open), so league receiving TDs ran **+16.0% in-sample, +14.8% held
out**, all inside the 20. Worse, the per-completion cells were thin enough that several
goal-line cells fell back to a depth marginal near zero — a 5-yard throw from the 5 was
worth 0.044 TDs where every 2024 catch in that cell scored. Too high on some goal-line
targets, near zero on others, and the league total read "~2-3%" because the point per
reception diluted it. **FPOE for red-zone-heavy players was wrong in both directions
through weeks 1-2.**

Now fit per target per (depth, field) cell, thin cells shrunk toward their field
marginal: TDs **+0.16% / −0.78%**. The backtest reports TD bias on its own line, the
rate-table keys were renamed so a stale table raises, and `tests/test_xfp.py` fails on
the old code. Weeks 1-2 rebuilt; on week 2, 174 of 226 players moved < 0.1.

**Same day, the Tuesday job could have skipped a week silently.** `weekly-xfp.sh`
judged "week complete" from `data/nflverse/games.csv` but never fetched it — it only
refreshes as a side effect of `export_props`. It now refetches the schedule every run.
First run with the fix: 2026-09-22 08:00, which should build week 2 with **32 teams**.

**Open:** QB passing xFP is still unbuilt (scoped: reuse the target cells, own buckets
for throwaways, scrambles and INTs). The rushing fit has no position filter, so QB kneels
and scrambles sit in the RB rates — unmeasured how much that moves them. *(Measured and
fixed 2026-10-02 — see above.)*

---

## 2026-09-14: drafting is over — `/season` is the only live use

Best-ball drafting for 2026 is finished. Render now serves one purpose: `/season`, pod
standings for the 81 entries, fed by `com.bba.standings` (Tuesday 07:30; Tue + Wed 08:30 from 2026-09-22).

**Expected red until next August. Do not chase these:**

- `preflight.py` `[FAIL] seed age` — the committed `player_cache.json` goes stale because
  nobody drafts against it (5.7 days old on 2026-09-14).
- `[WARN] source ages` and `projections_warning` — the V2 payload was last published
  around 2026-09-06 (185h old on 2026-09-14). Nothing republishes, and nothing needs to.
- `[FAIL] DK pool / ADP` on the first run after a cold start. It clears on a re-run, as
  the check says.

**`com.bba.nightly` is disabled as of 2026-09-14** — it refreshed draft inputs. `bootout`
stopped it and `disable` keeps it off across logins; the plist is still installed.

**What `/season` still needs:** Firefox signed in to DraftKings (the capture reads its
live cookies), and `BBA_API_KEY` in `~/.zshrc` matching the value on Render. Rotate one
without the other and the Tuesday push fails.

**Before next season's drafts**, in order:

```bash
launchctl enable gui/$(id -u)/com.bba.nightly
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.bba.nightly.plist
python3 tools/refresh-seed.py                         # then commit it
../projections/tools/refresh-sources.sh --publish
python3 tools/preflight.py                            # should now go green
```

---

## The two apps

```
  best-ball-draft  (PUBLIC)                   projections  (PRIVATE)
  deployed on Render                          local only, on the Mac
  ────────────────────────────────            ──────────────────────────────
  DK pool + ADP                               Analysis UI      :8100
  custom rankings board                       Sleeper · ESPN · FFToday · props
  V1 + V2 recommender                         nflverse pbp + Next Gen Stats
  drafts, history, live draft                 the six-field payload
  /api/projections-v2                         analysis/  +  pipeline/
        ▲                                              │
        └──────── POST /api/projections/upload ────────┘
                  X-Api-Key: $BBA_API_KEY
```

The analysis app **does not need deploying**. It computes on the Mac and pushes, the
same pattern props already used and for the same reason — DK blocks Render's IPs. The
cost: **the Analysis table is not reachable from a phone.**

### Other readers of this pair

`sleeper/` and `dfs/` read the projections app's exports, and `sleeper/` also reads
`drafts.db`'s `player_rankings`, read-only. So a change to the crosswalk schema or to
any export's shape can break a project this file does not describe — check the seams
page of `../../docs/architecture.html` before making one.

---

## What is live right now

| | state |
|---|---|
| Draft app on Render | deployed, healthy, `/analysis` → 410 |
| **V2's inputs in prod** | **the PUBLISHED payload** — 439 players, `source: pushed`, stamped with the publishing commit |
| Sources per player | 382 multi-source of 424 scored |
| Analysis app | local, 60 tests, `doctor: ok` |
| Both repos | pushed and clean |
| `tools/preflight.py` | **PASS — 0 failing, 0 worth a look** |

**Published 2026-08-27, publisher `dd03737`** — the first payload built with the
blended component basis (§2.5). Production's V2 scores on the projections app's payload,
built against prod's own pool and board. `/api/projections-v2` reports `source:
pushed` — if it ever reads `local` again, publishing has stopped and prod has silently
reverted to the frozen fallback. That field is the only thing that would say so.

**Re-publish after any source refresh.** Nothing does it automatically, and the payload
is flagged stale at 48h.

---

## In-season standings — `/season` (built 2026-09-11)

Pod rank and points for every best-ball entry, on one page that reaches a phone.
DraftKings already keeps the score; what it does not do is show 81 entries at once.
**Nothing is scored here** — every number is DK's.

```
  Mac: tools/capture-standings.py ── POST /api/season/upload ──> Postgres season_snapshots ──> /season
       (Firefox DK session)            X-Api-Key, fails CLOSED     one row per (season, week)
       archive: data/season/<season>/weekNN.json
```

| what | command |
|---|---|
| capture + archive, dry run | `.venv/bin/python tools/capture-standings.py` |
| ...and push | `tools/capture-standings.sh` (needs `BBA_API_KEY`, so `zsh -ic`) |
| Tue + Wed 08:30 | `tools/com.bba.standings.plist` — install steps in its header |

It runs on the Mac, not Render, because the dependable DK session is Firefox's. The key
check on the upload **fails closed** — unlike the older endpoints in open thread 11.
Nothing the recommender scores with reads `season_snapshots`.

**Next season is one dict entry:** `SEASONS` in `app/season.py`. A capture for an
undeclared season is refused by name, because DK changes tournament structures between
years and scoring 2027 against 2026's rules would be silent.

Measured on the first captures, and each one is a trap:

- **`PaidPositionThresholdPoints` is not the advance line.** On `/mycontests` it equals
  the pod LEADER's points, 12 of 12 tournament types. The line is read off the 12-row
  leaderboard — the MEGA contest's (`scores/v2/megacontests/{mid}/leaderboard`); the
  per-contest `scores/v1/leaderboards/{cid}` froze at week 1 (2026-09-22 entry above).
- **Every tournament advances 2 of 12** (`LastWinningMegaEntry.Rank`), measured not assumed.
- **Draftable ids are not identities.** Drake Maye had two in ONE draft group, and every
  season's pool mints new ones. Standings key players by DK `playerId`.
- **A finished game has two states,** `CompetitionOver` and later `ScoresOfficial`.
  Reading only the first called a finished week live forever.
- **The scorecards reconcile:** DK's non-bench player scores summed to the entry total on
  81 of 81 lineups in week 1.

Settled by the first week-2 capture (2026-09-22):

1. ~~Week's points or season's?~~ Neither: the scorecard stays on **week 1**. It did not
   fail loudly as planned — the week was read off those same week-1 kickoffs, so the
   capture believed it was week 1. The pod-contains-total check now catches it.
2. ~~When DK rolls its scorecards on.~~ It did not, through week 2. Frozen scorecards are
   handled as `pre` on Tuesday/Wednesday; a genuine roll still takes the old `pre` path.

Still open:

3. What happens to contest ids when an entry advances into week 15. `round`,
   `mega_contest_id`, `lineup_id` and `tournament_key` are stored for that day.
   Prepared 2026-12-20, before the first playoff capture: survivors play in NEW pods
   (the user confirmed), so `mark_eliminated` flags entries with an unchanged contest
   id and total, `check_lineups` scores a new-pod survivor against its own total, each
   entry carries DK's `advance` (`LastWinningMegaEntry.Rank`) for the season page, and
   a refused playoff week is ARCHIVED but not pushed. Read the week-15 capture output
   before trusting any of it.

   **Settled 2026-12-21 (first week-15 look, via the bookmarklet):** survivors play in
   new "<name> Round 2" contests, game type **162**, draft group **146156**, 12 teams;
   v2/megacontests 404s them (SCO126), `v1/leaderboards/{cid}` answers with
   `leaderBoard` + `lastWinningEntry` (the advance line). No id ties a round entry to
   its season entry, so `link_rounds` matches the 20-man roster. Game type **301** is
   DK's January NFL-playoff best ball, not scored until then. While DK blocks this Mac:
   click **DK Pods** (`tools/make-pods-bookmarklet.py`), then
   `capture-standings.py --from-pods latest [--push]` (raw file kept in
   `data/season/raw/`) and `tools/pods-report.py` for who can still catch whom.
   /season carries all 81 entries through the rounds (`view()`), not just survivors.

Draft `192300034` (2026-07-14, $1M Play Action, no fee) is in history but not on DK —
probably a cancelled contest. The page lists it rather than dropping it.

**Our own scoring from nflverse — built 2026-09-22, as a fallback only.** DK's score is
the one that pays, so this fills player scores only when DK's scorecards are frozen, and
every rebuilt lineup must equal DK's own entry total. See the 2026-09-22 entry above.

---

## Running it

```bash
./run.sh                                    # draft app, :8000

cd ../projections
.venv/bin/python cli.py analysis-serve      # Analysis UI, :8100 (needs the draft app)
```

Against production — point **both** at prod, since the boards differ:

```bash
export DRAFT_APP_URL=https://best-ball-draft-assistant.onrender.com
.venv/bin/python cli.py analysis-serve
.venv/bin/python cli.py analysis-publish --no-dry-run    # changes what prod's V2 scores with
```

`BBA_API_KEY` lives in `~/.zshrc` — present in `zsh -ic`, **absent in `zsh -lc`** and in
any non-interactive shell. `.zshrc` is sourced for interactive shells only.

Pipeline: `cli.py fetch --source {dk|sleeper|nflverse|fftoday|all}` → `crosswalk` →
`doctor`. Also `analysis-verify`, `analysis-import`.

---

## How fresh is anything? — `/api/freshness`

**Only the DK pool refreshes on its own** (6h TTL, background thread, and the *next*
page load serves it). Sleeper is fetched live on each analysis build. ESPN, props and
FFToday are **manual**. The published payload is **manual**.

One endpoint answers it for everything, and two places surface it:

| surface | behaviour |
|---|---|
| `/setup` → Data Freshness | full panel: every source, age, rows, ok/stale/unused |
| `/recommend` | a bar that appears **only when something is stale**, linking to setup |
| `GET /api/freshness` | the JSON behind both |

Ages are computed server-side against server time and returned with a per-row `state`,
so the UI cannot drift from the endpoint on what counts as stale.

**The payload carries per-source ages with it** (`sources_meta`). The draft app cannot
see the projections app's stores, so without that a deployed recommender has no way to
answer "how old is the ESPN data behind these numbers" — which is exactly how an
18-day-old props table went unnoticed while every downstream number looked normal.
Stored in Postgres, not just on the instance: the first version kept them only in
memory, so the detail rows survived until the next deploy and then vanished silently
while the payload itself lived on.

**Each source is aged against the clock that fits what it FEEDS (2026-08-24).** One
7-day threshold for everything cried wolf: `sleeper` went "stale" at a week and raised
the bar mid-draft, when the Sleeper data behind the projections is refetched live on
*every build* and those rows are the pipeline's identity crosswalk. A warning that is
wrong once is a warning that gets ignored twice. `sources_meta` now carries a role —

| role | stale after | meaning |
|---|---|---|
| `projection` | 7d | inside `consensus_ppr`; stale matters |
| `market` | 4d | betting lines, refreshable only from the Mac |
| `identity` | 30d | player-id crosswalk, not a model input |
| `display` | 30d | Analysis columns only |

— plus a `live` flag for the two Sleeper rows, which report **no age at all** and say
why, because a snapshot age for something refetched every build is a number that looks
like an answer. An unlisted source defaults to `projection`: new sources are
load-bearing until someone says otherwise. A payload published before roles existed
carries none and keeps the old 7-day rule, so an older payload cannot look healthier
than a current one.

**The payload also carries the publishing commit** (`publisher`: sha, branch, dirty).
`/api/freshness` reads `pushed by projections-app @ c39da53`. Added after an afternoon
spent establishing something the payload should have said: a payload arrived with no
`sources_meta` while the publisher on the Mac built eleven keys for the same cache, and
nothing recorded which code had run. `analysis-serve` uses `use_reloader=False`, so a
process started before a feature existed keeps publishing without it indefinitely.

`unused` is a distinct state from `unknown`, and deliberately so: FantasyPros' season
table and Yahoo are permanently empty by design, so counting them as unknown left the
rollup permanently unresolved — the same failure as a check that is always red.

## Projection sources — what is real

| source | state |
|---|---|
| Sleeper | live |
| ESPN | live, 458 rows |
| **FFToday** | **live since 2026-08-17 — the third real source** |
| DK / Underdog props | live, 545 rows — component correction, not a projection |
| FantasyPros season | **dead** — paywalled to a 10-per-position teaser |
| Yahoo | **not a projection source, ever** — see below |

`consensus_ppr` = Sleeper + ESPN + FFToday. **Props are NOT in it** — no book quotes a
season receptions market, so a prop-implied total misses 70-100 of a receiver's ~280
points while an RB's is nearly complete, and averaging that in would drag every
pass-catcher down relative to every runner. They are a per-COMPONENT correction on top,
de-meaned **per position** since 2026-08-24 (V2_DESIGN §2.1).

**Yahoo, settled 2026-08-17.** The app is still 403 at developer.yahoo.com so its
capability cannot be queried — but the practical question is closed regardless: the
fetcher requests `sort=AR` with no stats subresource and then parses a `player_stats`
block that was never asked for, so `fpts` is structurally always 0; `yahoo_projections`
has 0 rows in every store and never produced a record; and `consensus_ppr` filters on
`v > 0`. Yahoo exposes Analyst Rank, not points. **Unblocking it would add a rank.**

---

## FFToday, and the bug worth remembering

Free, no auth, 2026 season projections **with components** — so PPR is computed by us
rather than read from their scoring preset, and the components feed the prop
correction, which until now had ESPN as its only source.

Coverage: **120/120 inside ADP 120**, 330/428 overall. The ~98 it omits are fringe
players it genuinely does not project, which is why `doctor` registers it as a
partial-coverage source and gates it on ADP-120 rather than a spine bar it can never
clear. A permanently red check is one that stops being read.

Effect: **329 of 418 players gained a source**, `ppg` mean +0.12%, mean absolute 4.37%.

**The bug: RB and WR rows are both 11 cells with the halves swapped.** RB is
`Att Yds TD | Rec Yds TD`, WR is `Rec Yds TD | Att Yds TD`. Dispatching on cell width
read every receiver's receptions as his rush attempts — Chase's 116 catches became 2,
across all 126 WRs. Nothing errored; totals came out ~35% low and looked like a
conservative source. It shipped, and was caught only by a per-position cross-source
ratio: QB 1.000, RB 1.071, TE 0.999, **WR 0.653**.

Two fixes, both worth keeping: the parser reads the page's own **header** and maps by
column name, so a layout change fails loudly; and `_sanity()` asserts the top-20 WRs and
TEs have real reception counts. The bug was self-consistent under its own mapping, so no
internal cross-check could catch it — only a fact about football could.

Also note FFToday is **100% name-matched** (it publishes no ids). `doctor` warns about
it; re-check the ADP-120 number after every refresh.

---

## New display data — nflverse and NGS

Both **display only**. Neither feeds the model; see the nulls below.

**Play-by-play:** real **aDOT**, **WOPR**, **AY%**. Sleeper publishes *completed* air
yards, so aDOT is not recoverable from it — Chase reads 8.49 real against 4.17
(Sleeper ÷ targets) and 6.18 (÷ receptions). This replaced the old AY/Rec column.
Negative aDOT is correct for check-down backs.

**Next Gen Stats:** **separation**, **cushion**, **YAC over expected** — tracking data,
so they describe the *player* where aDOT and WOPR describe his *usage*. Own column
group, because NGS covers qualifying receivers only: 117 vs 255, and 54 of the top-120.

NGS independently confirmed the pbp aDOT to **0.28 yards** mean absolute difference.

---

## The routine — one command each

Every manual step is now scripted, because the order and the guards are where the
mistakes were, not the steps.

| what | command |
|---|---|
| refresh sources, build, dry run | `../projections/tools/refresh-sources.sh` |
| ...and publish | `../projections/tools/refresh-sources.sh --publish` |
| is prod serving real data? | `python3 tools/preflight.py` |
| have local sources moved ahead of prod? | `../projections/tools/source-ages.py --target <host>` |
| import finished drafts, re-score survival | `tools/import-new-drafts.sh` |
| does the basis of the prop correction matter? | `../projections/research/prop_basis.py --alt blend` |

`refresh-sources.sh` **refuses to run without `DRAFT_APP_URL`** rather than defaulting —
unset, it is localhost, and a publish then reports success while going nowhere near
production.

---

## Automation — what exists, and when each one runs

Three different mechanisms, and the difference between them is *who decides to run it*.
That distinction turned out to matter: three regressions shipped in one week with the
relevant lesson already written in this file, which is the case against relying on
anything that needs remembering.

### Runs by itself — a hook

| | |
|---|---|
| **`.claude/settings.json`** → `tools/hooks/on-model-edit.sh` | `PostToolUse` on `Write\|Edit` |

Fires on every edit and exits silently unless the file can change a recommendation —
either recommender, or the projections app's `payload.py`, matched by path suffix so it
works from either repo. When it matches it runs `tools/check-model-change.js` and
returns the diff as `additionalContext`, so it lands in the model's context rather than
only in the transcript.

**It never fails the edit.** A verification tool that can block work gets disabled, and
then it verifies nothing — the same fate as a warning that cries wolf.

`launch.json` stays gitignored; `settings.json` and `commands/` are shared, via two
negations in the root `.gitignore`. Note `git check-ignore` exits 0 when a NEGATION
matches too, so its exit code alone reports the opposite of the truth — use
`git add -n` to settle it.

### Runs when you type it — a slash command

| | |
|---|---|
| **`/update-projections`** | `.claude/commands/update-projections.md` |

Drives `refresh-sources.sh` and covers what a script cannot: what to read before
publishing (the target host, `sd_invariant_ok`, the player count in range), how to
interpret preflight afterwards, and which warnings are expected rather than wrong.

Deliberately NOT a hook. It publishes to production, and something that publishes
should be triggered on purpose. **Commands register at startup**, so a newly added one
needs a Claude Code restart before `/name` resolves.

### Runs when you invoke it — scripts

Everything in the table above, plus:

| what | command |
|---|---|
| did this change move anyone I did not intend? | `node tools/check-model-change.js` |
| re-score the survival model on real boards | `python3 tools/calibrate-survival.py` |

`check-model-change.js` is the substance behind the hook and is useful standalone —
`--base <ref>` compares against any commit.

### No skills, and that is deliberate

A skill loads automatically when its description matches the task, which makes it the
weakest of the three for this problem: the same judgement that failed three times would
be deciding whether it applies. The parts worth encoding either have teeth (the hook) or
need an explicit trigger (the command). The two judgement-shaped rules that remain —
grep every use of a constant before moving it, and check the change reaches V1 — are in
CLAUDE.md beside the command that runs the diff. Revisit if something slips past this.

### Considered — a backlog, with the reasoning kept (2026-08-27)

Reviewed for what agents and LLM tooling could actually add here. Ordered by value,
and the two rejections are listed because they are the obvious ideas and they are wrong.

1. ~~**News and injury advisories.**~~ **Built 2026-08-27** —
   `../projections/tools/injury-watch.py`, advisory only, writes `data/advisories.json`.
   On the first real board it found **7 material cases V2 cannot see**, Malik Nabers at
   ADP 23.1 with a torn ACL listed "Questionable" among them. Mostly a documented map,
   not a model call: two usable fields over 23 distinct pairs, and `injury_notes` is
   empty out of season. The LLM slot is the open set — an unrecognised body part, and
   free text in-season — surfaced as `review`. **Not wired into `/recommend` yet.**

   **Extended the same day into `tools/market-watch.py`, which is the version that
   earns its place.** An injury flag alone fires on 47 of 217 and gets ignored; an ADP
   move alone says something happened but not what. The signal is the DISAGREEMENT:
   bad news with a flat ADP is a room that has not reacted; OK news with a big drop is
   an overreaction worth buying. Median 14-day ADP drift across the pool is **1.9
   picks**, so movement is rare enough to read — Higgins +73.7 and Tyson +64.4 priced
   in, against Nabers +0.5 and Mahomes +0.8 unmoved on torn ACLs, and Kittle drafted
   7.6 picks EARLIER on an Achilles. News comes from RotoWire and CBS RSS, accumulated
   as snapshots because RotoWire serves only its last few items.

   **This also fixed the reason the ADP half could not have worked:**
   `refresh-sources.sh` fetched only fftoday, so the DK snapshot series had three
   points and stopped on 17 Aug. An ADP time series nobody was recording. It is in the
   routine now, and the tool improves every time the refresh runs.

   **The model call is still not wired** — there is no `ANTHROPIC_API_KEY`, no SDK and
   no `claude` on PATH here. The raw beat text is attached per player in
   `data/market-watch.json` for a reader to classify, which is what item 2's scheduled
   session would do. Original reasoning: `avail` is a positional base rate
   overridden to 0 only on a literal `IR` flag, so everything between "healthy" and
   "season over" is invisible to the model: a hamstring, a holdout, a committee, a snap
   count. This is the only item that adds a capability rather than automating a
   keystroke, and it sits on top of the most repeated bug class here. Advisory only —
   it must not move `avail`, or it becomes an unmeasurable heuristic of exactly the
   kind §4 records three failures of.
2. ~~**Nightly refresh on the Mac, stopping at the dry run.**~~ **Built 2026-08-28** —
   `../projections/tools/nightly.sh` plus `tools/com.bba.nightly.plist`. Wakes the app,
   refreshes every manual source, snapshots DK for the ADP series, polls news, builds,
   stops at the dry run, runs market-watch and preflight, and writes one dated report
   to `data/nightly/` with a `what needs you` section at the end.

   **It never publishes, and therefore never needs `BBA_API_KEY`** — it cannot change
   production even if something goes wrong with it, which is a stronger guarantee than
   being written not to. On 2026-08-27 a build fell back to the committed cache and
   passed every check the runbook lists; automating the publish would have automated
   shipping that on a schedule.

   **The reason it wakes the app first is measured, not defensive.** `spine.py` reads
   the pool with a 15-SECOND timeout and falls back to the committed cache on any
   failure, swallowing the exception; Render's free tier spins down and a cold start
   takes 30-60s. A 4am job firing into a sleeping app would build against a stale pool
   and report success, every night. That is very likely what happened on 2026-08-27, at
   the one moment nobody had touched the app in hours. It also greps the refresh output
   for `from cache-file` and refuses, because the app answering is not proof the build
   read it.

   **launchd, not cron:** cron does not fire on a sleeping Mac and silently skips;
   `StartCalendarInterval` runs at next wake. Scheduled 07:30, deliberately a time
   somebody will read it. launchd does not source `~/.zshrc`, so every variable is set
   explicitly in the plist — the same trap that has bitten the publish path.

   **Zero tokens.** Everything mechanical is shell. The judgement — read the report,
   decide whether to publish — stays with a human, and a scheduled Claude session would
   have cost 20-40k tokens a run for work a script does for free.

   **Split into three jobs on 2026-08-29, because one cadence was serving two needs.**
   `nightly.sh` is Tue/Fri and that is right for the SOURCES — it scrapes the DK
   sportsbook and FFToday, and doing that ~30 times a month from one home IP is a
   different thing from doing it a few times. It is wrong for the NEWS: RotoWire serves
   ~5 items a poll, so anything between runs is gone for good.

       com.bba.newspoll      every 3h                     capture. Two RSS requests.
       com.bba.marketreport  Sun/Mon/Wed/Thu/Sat 07:30    read them. News + ADP.
       com.bba.nightly       Tue/Fri 07:30                that, plus sources + dry run.

   Capture often, report daily, refresh rarely. `market-report.sh` wakes the app and
   asserts on `from cache-file` exactly as nightly does, and carries no API key either.

   **It does snapshot the DK pool, which is not the contradiction it looks like.**
   `dkpool.py` reads `$DRAFT_APP_URL/api/players` — our own app, not DraftKings — so it
   has no sportsbook footprint, and it is the highest-value thing the light job does:
   market-watch measures against the DK snapshot series, so without a fresh snapshot an
   off-day report reads today's news against Friday's board.

   **Both jobs write `nightly-latest.txt`, so line 1 names the job.** On a market-report
   day there is no publish decision — the sources were not refreshed. The days are
   covered exactly once; adding a day to one means removing it from the other.

   **Four jobs now, and turning them off is a per-job decision (2026-08-29):**

       com.bba.newspoll      every 3h    capture the feeds. Two RSS requests.
       com.bba.newspush      every 3h    send the bundle to the draft app.
       com.bba.marketreport  off days    read them. News + ADP.
       com.bba.nightly       Tue/Fri     that, plus sources + a dry run.

   `newspush` is the **only** scheduled job that can write to production, and it is
   separate from `newspoll` precisely so the others keep their "cannot write to
   production at all" property. Its key is not in the plist — the plist runs
   `zsh -ic`, the only shell form that reads `~/.zshrc` — because that file is
   committed. What it can do is narrow by construction: `/api/news/upload` writes
   `news_bundle` and nothing else, so a corrupted push gives a wrong-looking page and
   a correct recommendation.

   **To retire the news in-season** (the plan as of 2026-08-29 — it is a preseason
   tool, and once games are played the beat matters less than the box score):

   ```bash
   launchctl unload ~/Library/LaunchAgents/com.bba.newspush.plist   # stop publishing
   launchctl unload ~/Library/LaunchAgents/com.bba.newspoll.plist   # stop capturing
   ```

   Unload `newspush` alone to freeze the page while still capturing. Nothing else
   breaks either way: `market-watch` degrades to the ADP half, and `/news` keeps
   serving the last bundle with its `captured` clock going orange and then red, which
   is the point of having three clocks rather than one.

   **News is kept 10 days and pruned on the capture path.** ARCHITECTURE §5 makes
   snapshots immutable to buy re-derivation, "what did Sleeper say on the 12th", and
   snapshot diffing — all three about DERIVATION sources. Nothing derives from news
   and nothing diffs it, so the window costs none of them here and would cost all
   three on DK or Sleeper. Do not generalise it.

3. ~~**The news join was throwing away 74% of what it captured.**~~ **Fixed 2026-08-29.**
   Measured across 77 stored items: RotoWire joined 20/20, **CBS joined 0/57**.
   `news_by_player` requires RotoWire's `"Name: headline"` shape, and CBS emits article
   titles — so every general NFL story was fetched, stored, and silently dropped at
   render. That is the entire non-injury half of the feed, which is also the half the
   quadrant table cannot help with.

   Now rendered as a **general-news digest**: unattached items, newest first, with any
   draftable player named in the text tagged in brackets. Yahoo added alongside (37/poll;
   ESPN's NFL feed is a one-item stub and FantasyPros' is a 404 — both probed and
   recorded in `FEEDS` so nobody retries them).

   **Two bugs surfaced while building it, both silent, both the house pattern.**
   `_text` decoded two entities by hand (`&amp;`, `&#39;`) and CBS emits `&#039;`, so
   stored titles read "Raiders&#039;" — harmless to the join, ugly in a digest a human
   reads; now `html.unescape`. And the player tagger missed **Cam Skattebo**, because
   `_normalize` rewrites nicknames to formal spellings (`cameron skattebo`) — correct
   when both sides are names, impossible when one side is prose, since no aliaser fires
   on "Cam" mid-sentence. CLAUDE.md's "normalize runs on both sides" symmetry cannot
   hold for free text, so `general_news` indexes the loose form alongside the aliased
   one. Do not fix this class by editing `_normalize`.

   **Readable as a page since the same day:** a `News` tab on the Analysis app
   (`/news` in the projections repo — `analysis-serve`, port 8100). Filters All /
   Player news / General / **Price moved**, which is the view worth having: it
   collapses ~130 headlines to the handful that both said something and had the room
   react. Headlines come from `store.db` (3-hourly, no network, 3-5ms); the player and
   ADP context comes from `market-watch.json`, so anything captured since the morning
   report shows the headline with no badge — the honest answer rather than a
   computed-live one that would disagree with the report already read. Two clocks in
   the freshness bar, because the halves fail differently.

   The read side lives in `analysis/news.py` so the page and the report cannot drift.
   Mac-only, like the rest of the Analysis app.

   Also: the no-news mover list printed only 12 of 19. A truncation you cannot see is
   the same failure as a filter you cannot audit — now 20, with an explicit "… and N
   more" line.

4. **Close the hook's blind spot.** The `PostToolUse` hook matches `Write|Edit`, so
   edits made through the shell never trigger it — both scoring files were changed that
   way on 2026-08-26 and the diff never ran. Add `Bash` to the matcher, and consider a
   `PreToolUse` guard that refuses a publish when the last build line says `cache-file`.
5. **More slash commands** for knowledge currently held in prose: a pre-draft check, a
   post-draft import, and the "why does this player look absurd" checklist (names.py,
   `avail`, `sources`, `realAdp` vs `adp`, then `debug-v2.js`).
6. **A subagent for open thread 6** — whether FantasySharks or CBS is parseable is a
   discrete, read-only research task and fits an agent well.

**Rejected, deliberately:**

- **Do not parallelise harness arms across agents.** §5.4b: `loadData()` reads a file
  the app rewrites, which is why every arm must run inside one script. Parallel agents
  reintroduce that exact failure, and the result would look like a finding.
- **Do not let an agent tune constants.** §4 exists because the instinct to improve the
  model by adding a heuristic has measured worse three times.

---

## Calibrated against real drafts (2026-08-24)

The first model work here scored against **real completed boards** rather than the
simulator. 33 DK boards, every seat, **935,163 (player, next-pick, survived) decisions**.
Re-run 2026-08-27 at **35 boards / 986,311 decisions**: 0.10 holds, calibration error
still 0.008. Two of thirteen saved drafts had finished; eleven are still in progress.

**`v2SurvivalProb` had never been checked, and was wrong twice.** It returned the
UNCONDITIONAL probability a player lasts — ignoring the one thing you always know when
you ask, that he is on the board *right now*. And `V2_ADP_SIGMA_RATIO` was 0.30 by
judgement against an actual sd of 6.5 at ADP 49-72.

| model | σ ratio | calib err | Brier |
|---|---|---|---|
| unconditional (old) | 0.30 | 0.093 | 0.0588 |
| conditional | 0.30 | 0.037 | 0.0521 |
| conditional | **0.10** | **0.008** | 0.0387 |

Conditioning alone recovers most of it at the unchanged σ — the tell that this was a
modelling error, not a tuning one. Excluding the 90-100% bin (81% of samples, all easy):
old 0.167 vs new 0.038, which is the honest number. **Not fixed:** the extreme tail,
where a Gaussian around ADP is thinner than real drafts. Full detail in V2_DESIGN §2.2.

**Why it mattered.** The old form was a standing *"grab him now"* bias on every pick.
The roster data agrees: across 33 drafts the first RB goes at exactly the field's pace
(round 2.0 vs 2.0) yet the roster finishes **0.41 backs short** (5.57 vs 5.98) with 0.48
more WRs — early picks spent on players who would have lasted.

**The harness cannot price any of this**, by construction: its opponents are ADP bots,
so their behaviour *is* the thing being modelled. This ships on out-of-sample
calibration instead. Re-run with `tools/calibrate-survival.py` as drafts finish; 33
boards establish the direction and cannot defend a third decimal.

---

## What the drafts say about how you draft

From the same 33 boards, seat-derived and verified 100% against the `mine` flag:

| | you | field |
|---|---|---|
| first RB | round 2.0 | 2.0 |
| RB count | 5.57 | 5.98 |
| WR count | 8.62 | 8.14 |
| QB1 taken | pick 77.9 | 73.1 |
| best QB, median ADP | 77.8 | 77.8 |

**The RB feeling is real but the cause was not front-loading** — the first back goes at
the field's pace. **The QB worry is a tail, not a level**: the median QB room is
identical to the field's, but five drafts landed on Mayfield 123.5 / Love 114.7 / Purdy
107.6 against a field median near 73. A floor rule beats a shape heuristic here — and
note §4 records three roster-shape mechanisms that all measured worse.

**ADP is unbiased and weak**: sd 15.0 picks, and 25% of all picks land more than a full
round from ADP. That is an argument for the column that does not run on ADP alone.

---

## Settled — do not re-litigate

- **nflverse has no projections.** All 25 buckets are historical. `ffverse/ffopportunity`
  has expected points, but that is retrospective, not a forecast.
- **Routes run are not in pbp, PFR advanced receiving, or NGS.** YPRR is not computable
  from any free source. Do not derive one from something else.
- **aDOT/WOPR do not improve a projection** — inside the permutation null over three
  season pairs.
- **Nor do they predict the tail.** Re-tested with top-6 finish as the outcome,
  1999–2025, 136 apex positives: +0.005 AUC, CI [−0.020, +0.030]. The effect *shrank*
  as the sample grew from 33 to 136 positives, which is the signature of noise, not of
  an underpowered real effect.
- **V1's roster targets are not worth changing** — six seeds, all three alternatives
  positive in the mean and none distinguishable from noise. The targets are a weak
  lever anyway: moving one by a full player moves the realised roster by ~0.4, and V1
  already drafts 2.94 TEs against a target of 2.

---

## Open threads

1. ~~**The reach penalty scales with the player's own volatility.**~~ **Fixed
   2026-08-26.** `tilt` was multiplied by `eff.sd / 10`, so among players you would
   equally be reaching for the WORST was penalised least — Darnold's sd 6.11 against
   DeVito's 0.19, a 32x gap. Scaled by the POSITION's reference sd now
   (`ctx.marketRefSd`, top-24 by mean in the universe). The number that made it
   concrete: a sub-1ppg body ranked **16th of 309** at pick 133 and now ranks 73rd;
   inversions across 12 real boards went 1320 → 357. V2_DESIGN §2.4.
2. ~~**`scale` re-inflates a source that reacts alone.**~~ **Fixed 2026-08-26**, and
   with it thread 3. Components now blend every source that publishes them
   (`_component_basis`), each rescaled by its OWN total, so a consensus total is met by
   consensus components. Basis values above what EVERY source holds: 68 pairs / 59
   players → 15 / 15. The residual 15 are components only one source publishes, where
   blending has nothing to average. `ppg` moved for 183 of 439 (mean 1.10%, max 8.80%);
   `rec_share` correctly did not move. `V2_PROP_BASIS=sleeper` restores the old basis.
   V2_DESIGN §2.5.
3. ~~**The prop correction's basis is Sleeper alone.**~~ **Fixed by the same change.**
   `research/prop_basis.py --alt blend` was the candidate; it is now the default. Note
   its numbers move as the sources do — the 14 sign flips recorded here read as 3 of
   155 when re-run on 2026-08-26.
4. **ESPN and FFToday components are collected and largely unused by the model.** 375
   of 435 players have ESPN components, including the only interception projection
   anywhere. The 2026-08-26 basis blend is the first model field to consume them; the
   rest still feed only the Analysis page.
5. **Survival is well calibrated in aggregate and skewed in the contested middle.**
   Re-run 2026-08-27 on 35 boards / 986,311 decisions: the headline calibration error
   is 0.008, but 794,158 of those decisions sit in the 90-100% bucket where the answer
   is "obviously still there". In the band where a pick decision actually turns the
   model is over-optimistic about survival — 40-50% predicted against 0.358 actual
   (+0.094), 50-60% against 0.481 (+0.070), 30-40% against 0.292 (+0.059) — while
   0-10% under-predicts (0.030 against 0.099). Directionally that advises WAITING on
   players who will not in fact last. Not acted on: one table, and the aggregate
   constant is unchanged, so this wants a second look before anything moves. The
   fitted optimum for `V2_ADP_SIGMA_RATIO` is still 0.10.
6. **A fourth projection source.** FantasySharks and CBS both responded but need
   rendering or more parsing work; NFL.com is weekly-only and still serving 2025. Note
   the marginal value is falling — most of the pool is already at three. The place it
   would pay is the thin tail: **37 players still rest on a single source**, which is
   how Pearsall reached production at 116 points while on IR.
7. **A QB floor rule.** Five of 33 drafts ended with a materially weak QB room. Unlike
   the §4 roster-shape mechanisms, a floor is a guardrail rather than a shape term.
8. **Pipeline step 4** — rebuild ESPN / props as pipeline sources. They work today in
   `analysis/`, so this is refactoring, not new capability.
9. **Delete the frozen fallback** (`PROJECTIONS_SPLIT` §6 step 4) once the pushed path
   has run for a while. Note `analysis-verify` no longer expects identity — the two
   paths legitimately differ now that FFToday is in one of them.
10. ~~**Remove the dead Yahoo plumbing**~~ **Done 2026-12-26**, except the stored token and
   the empty `yahoo_projections` table, which the frozen `app/analysis.py` still reads.
11. ~~**Write endpoints take no auth**~~ **Closed 2026-12-26** by `app/auth.py`: signed in or
   keyed, otherwise refused. Still to decide once playoff drafts close: the live playoff
   draft endpoints, and whether reading needs a sign-in too.

12a. **DO NOT wire the advisory into `avail`.** Raised 2026-08-31: V2 had Mahomes #1
    over Purdy on a board already holding McCaffrey and Stribling, with Mahomes carrying
    a `material — Questionable/Knee - ACL` badge and `avail 0.88`, identical to healthy.
    The diagnosis looked clean — the market has priced the ACL into his ADP 103, so V2
    takes the cheap price without the availability cost, the same double-count the
    Pearsall comment describes. **The user's call was to leave it alone: the injury tag
    is misleading often enough not to build on.** Sleeper's `injury_body_part` cannot
    tell "recovering from" apart from "hurt now", and Mahomes is the case that proves
    it. That is a domain judgement from the person who drafts, and it outranks the
    tidiness of the fix. The advisory stays display-only.

    Worth knowing the primary column was already right: V1 had Purdy **#1** and Mahomes
    **#10**. V2 was the one disagreeing, which is what the side-by-side is for.

12. **The advisory on the card is only as fresh as the last publish.** It rides the
    payload, which is manual and now only rebuilt Tue/Fri. A player who goes on IR on a
    Thursday carries no badge until someone publishes — and the card gives no hint of
    that, because the advisory has no age of its own. The payload's `age_hours` is the
    real answer and is not shown next to it. Either surface it, or push advisories on a
    faster path than the payload.
13. **`market-watch` cannot tell a quiet news day from a broken feed.** Matching is
    `Player:` prefix against RotoWire's format. If that format changes, matches silently
    drop to zero and the report shows fewer players in the news — which reads exactly
    like nothing happened. **Zero matched items should be treated as suspicious**, the
    same way `unused` is a distinct state from `unknown` in the freshness rollup. Not
    guarded today.
14. **The structured injury field and the beat report disagree, and the prose is
    winning.** 2026-08-29: Sleeper had Jeanty at `Knee` while the wire said ankle
    ("counting on him" for Week 1), and Henderson at `Leg` against an ankle. Both tiers
    and both badges come from the Sleeper field.

    **Measured 2026-08-29 and DOWNGRADED to cosmetic.** Knee and ankle are both in
    `WATCH_PARTS`, so the mismatch changes the label and not the tier — and the tier is
    what anyone acts on. The direction that would matter is the opposite one, a material
    injury hiding behind a vague or empty Sleeper field: **0 of the 20 players with news
    attached**, searching the beat text for ACL/Achilles/fracture/tear/surgery/IR against
    a `Undisclosed`/`Lower Body`/absent field. (The first pass reported 10 hits because
    the keyword `season` matched *pre*season; word boundaries took it to zero.) Revisit
    in-season, when real injuries replace camp designations.
15. **`nightly.sh` builds the analysis twice per run.** `refresh-sources.sh` and
    `market-watch.py` are separate processes, so Sleeper is fetched twice — visible as
    two `Sleeper stats: 8247 rows` lines in every report. Roughly doubles the runtime
    and the load for no benefit.
16. **The news store keeps duplicates.** De-duplication happens at read time, so every
    poll stores all ~41 items even when 40 are unchanged. Irrelevant at the current
    3-hourly cadence (~15MB/year); worth fixing before polling any faster.
17. **`/nightly-review`'s verdicts: first audit passed, on a sample of two.**
    Checked with the user 2026-08-29 — the two consequential calls, **Stribling** (bad
    news, market up 45.8, read as a role win) and **Jeanty** (reassuring coach quote,
    market down 7.8, read as an overreaction) — were both confirmed as sound. That is
    the quadrant logic working in the two directions that matter, and the Jeanty read
    was the one most at risk, since "counting on him" is also what coaches say about
    players who miss Week 1.

    **Not yet checked:** the five "nothing" verdicts (Henderson, Croskey-Merritt,
    Shakir, Rodgers, A.J. Brown — all "did not play a preseason game") and the three
    mild ones. Silence is not agreement. And two confirmations are a sample, not
    calibration: the failure worth watching is a *dismissal* that should have been a
    flag, which by definition never appears in a report anyone reads. Keep spot-checking
    the noise column, not the highlights. Original intent: It was built to show a
    verdict on EVERY news item precisely so its dismissals can be challenged, and the
    first run's ten verdicts were never checked against a human read. Until that
    happens the classification is unvalidated. Jeanty is the one to check first — a
    coach saying "counting on him" was read as reassuring, and coaches say that about
    players who then miss Week 1.

---

## Traps hit this week — each now guarded

- **The History sync outgrew the worker timeout, and the error message hid it.**
  2026-09-08: "Sync failed: JSON.parse: unexpected character at line 1 column 1"
  on `/history`. Nothing was wrong with any JSON — the response was not JSON. The
  default sync (empty textarea) re-pulls the board of **every contest DK has ever
  seen you enter**, which is now 83 and only grows. Measured against prod: ~1.7s
  each, ~141s total, against `--timeout 120` and `-w 1` in `render.yaml`. Gunicorn
  kills the worker mid-request, Render returns an HTML 502, and the page parses
  `<html>`. The work was proportional to your whole history rather than to what
  had changed, so it crossed the timeout by simply drafting more, and **every
  retry restarted from the top and died in the same place** — the failure was
  permanent once reached, not intermittent.
  `import_completed_contests` now skips contests already stored complete
  (`get_my_pick_counts_by_dk_id`): **44.8s → 1.4s** on the real 83, 81 skipped.
  Completeness is judged on YOUR picks, so a draft stored mid-draft still gets
  pulled and still self-heals; `include_opponents` never skips, because the
  stored count is of your own picks and says nothing about whether the other
  eleven seats were kept — without that carve-out the §9.2 harness field would
  have been frozen at its current size forever. `force: true` re-pulls anyway.
  **The retry advice is only true because of the skip**: `save_draft` commits per
  draft, so a timed-out run keeps what it processed and the next one resumes.
  **The second bug is the one worth generalising.** `resp.json()` ran BEFORE the
  `resp.ok` check, so every non-JSON failure — 502, Render's cold-start page, a
  Flask traceback — collapsed into the same parse error with the status code
  thrown away. The message named the wrong layer and pointed at the wrong file;
  the endpoint was healthy on the explicit-id path the whole time, which is how a
  first look reads as "sync is fine". Parse defensively at any boundary whose real
  failures come from ABOVE the app — proxies and platforms answer in HTML, and a
  parse error is the one message that guarantees you cannot see what they said.

- **The DK queue write was not ignored — it was WIPING the queue. Three months.**
  `POST /api/dk-draft/queue/<id>` shipped 2026-06-01 sending `{"draftableId": N}`.
  DK answered every one with HTTP 200 and a real draftPreferences body —
  `{"draftQueue":{},"nextPickDraftableId":…,"nextPickPlayerId":…}` — and the queue on
  screen stayed empty, which read as bug class #6, a parameter accepted and ignored.
  It is worse than that. The contract, read out of DK's own draft-room bundle
  (`dkjs/app.js` → chunk `3866`), is `{"playerIds": [...]}` — keyed on **playerId**,
  not draftableId, and the WHOLE queue every time, since DK has no per-player append.
  A body with no `playerIds` key is therefore an EMPTY queue, and the write does
  exactly what it was told: replace everything with nothing. Measured on live draft
  194778826 on 2026-09-07 — `[Strange, Andrews]` → `[]` from one old-style call. The
  `+ Queue` button was never failing to add a player; it was deleting the queue on
  every click, and it looked identical from outside.
  **What let it hide was that nothing could read the queue** — the app had no read
  path at all, and the button was pulled two hours after it shipped (`699c699`, "DK
  queue API unverified"), so no caller was left to notice. There is now a
  `GET /api/dk-draft/queue/<id>`, the POST checks its own read-back and 502s when the
  queue did not move, and `tools/verify-dk-queue.py` fires the old body at a live draft
  to keep the destructive behaviour measured rather than remembered. DK's own client
  checks the returned `draftQueue.queuedPlayerIds` after every write, which is the tell
  that a 200 here was never meant to be believed.
  `GET /drafts/v1/{contest}/entries/{entry}/draftStatus` carries the queue AND every
  `draftableId → playerId` in one call, so the translation costs no extra request.

- **Two threads on one checkout, neither fetching.** 2026-08-29: this session committed
  13 times straight to `master` over two days without ever fetching, while another
  thread branched, merged and pushed. They met on `recommend.html` — one adding
  `v2ProjMap = map`, the other `p._adv = …`, on the same anchor line in
  `loadV2Projections`. Git conflicted; the resolution was additive and both lines kept.
  Nothing was lost, and the reason was not branching: it was that every commit was small
  and self-described, so the other thread could merge work it had not seen. **The habit
  worth keeping is `git fetch` before starting, not only before pushing** — the
  divergence existed for hours before anything surfaced it, and CLAUDE.md's "commit
  freely, ask before pushing" reads differently once a second thread exists.

- **A failed pool read falls back to the committed cache and says so in one word.**
  `spine.load_pool()` returns `(players, source)` where source is `api` or
  `cache-file`, and both `_from_api` and `load_custom_ranks` swallow every exception —
  so a refresh whose `/api/players` call fails builds the payload against
  `app/data/player_cache.json` instead, with **zero** custom ranks, and reports success
  at every other check. Hit 2026-08-27 during `refresh-sources.sh`: `441 players from
  cache-file | 0 custom ranks` where every other build that day said `440 from api |
  438 custom ranks`. `DRAFT_APP_URL` was set correctly — the script prints `target:` and
  refuses without it — so this was a transient read failure, not a misconfiguration, and
  a retry fixed it. Cost if published: 4 players in prod's live pool had no entry in the
  cache-file build and would have scored with no projection at all. **The `/update-projections`
  checklist reads three things and this is not one of them** — add the pool line to what
  you check, since `sd_invariant_ok`, `null_fields` and the player count were all
  perfectly healthy on the bad build. Note also that `--target` sets only where the
  publish SENDS; the env var is what the build READS.

- **The recommender was ignoring your board on every warm reload.** Init called
  `loadCustomRankings()` fire-and-forget while `loadPlayers()` rendered immediately, and
  the sessionStorage-cached branch renders *synchronously* — so the first
  recommendations used market ADP with the star showing blue. V2 too, at
  `V2_CUSTOM_RANK_WEIGHT` 0.55. Fixed; it re-renders when ranks land — **but that
  fixed only V1's half. See the next entry.**
- **…and V2 was still ignoring it, until 2026-08-29.** Re-rendering is enough for V1,
  which re-reads `adp` through `applyCustomRanks` on every render. V2 reads `_eff`,
  baked once by `v2AttachEffective` — called in exactly ONE place, inside
  `loadV2Projections` — and nothing rebuilt it. So with the star on, whether your board
  reached V2 came down to which of two fetches won a race, and `toggleRankingMode`
  never reached it at all until the next reload: flipping the star moved V1's column
  while V2's scores stayed frozen, with the star glowing blue.
  Caught on draft 194290989, where Drake Maye's blended projection alternated
  **19.62 / 19.24** between refreshes of the same board, moving him V2 #2 ↔ #3. What
  made it provable was that everything else held still across the two loads — pool 442,
  ECR nulls 46, his `ecr_rank` 38, his QB ECR rank 3, QB curve 66 — which leaves
  `V2_CUSTOM_RANK_WEIGHT` 0.55 as the only remaining term that can move `blended`.
  `v2Reattach()` now rebuilds `_eff` on both paths and in both directions (turning the
  board OFF has to rebuild it too, or V2 keeps scoring with ranks the star says are
  off). **The general lesson: `_eff` has two async inputs, so whichever lands second
  must be able to redo the attach — a re-render is not a re-attach.**
- **CSV import left dropped players at their old rank.** A 250-row import only touched
  those 250; a player you cut kept his number. Clearing them does not fix it either —
  unranked falls back to market ADP. Non-CSV players now rank *below* the file, with an
  opt-out checkbox showing the counts.
- **A deploy silently reverts ADP** to the committed `player_cache.json`, and
  `/api/players` serves the cache *then* refreshes — so the first load after a deploy
  shows the old number and the next one is current.
- **Comparing against a cached build.** `analysis-verify` reported 345 false mismatches
  from a 6h-cached 427-player build vs a fresh 428-player one. Forces a rebuild now.
- **A ratio test that fires on rounding.** The sd invariant as `ceiling/ppg` rejected 18
  correct players; stated in points now.
- **Mean-of-ratios lies.** It reported ESPN +11.6% vs Sleeper and FFToday −2.4%; median
  and ratio-of-totals said +2–5% and −10%. Small denominators dominate. Use robust
  measures before concluding a source is biased.
- **A permutation null at high blend weight proves nothing** — there the shuffled arm is
  pure noise scoring 0.5, so it asks "beats random?" not "beats the baseline?". Only a
  bootstrap CI on the *difference* answers that.
- **Two prop stores now.** `tools/push-props.py` writes the draft app's, which only the
  fallback reads; the Analysis page's buttons write the projections app's, which the
  published payload reads.
- **Metadata that lives only on the instance disappears on deploy.** `sources_meta`
  was published, stored in memory, and lost at the next restart while the payload it
  described survived — so the freshness panel quietly lost its detail rows. Caught by
  watching the panel *across* a deploy rather than trusting the publish. Anything that
  must outlive a restart goes to Postgres.
- **A guard against "value credited to an unusable player" contained the fourth
  instance of that exact bug.** `V2_VALUE_FIT_FLOOR` (0.20) exists so a marginal player
  is not zeroed on roster fit alone — a third TE is a bad fit but he does play. It was
  applied to season-ending IR too, where 20% of a game stack is 20% of nothing. Ricky
  Pearsall ranked **V2 #3 at pick 240**: accumulation and playoff spike both correctly
  went to zero, then a stack worth +0.196 and "28 picks of value" worth +0.745 carried
  him positive — and the falling ADP *was the injury being priced in*, credited as a
  bonus. The floor now drops to 0 when `avail` is 0. 441 of 443 players unchanged; the
  two movers are the two IR players.
- **A calibration result for one question is not a licence to change another
  question's units.** `V2_ADP_SIGMA_RATIO` served both the survival model ("will he
  last?", measurable, and measured against 33 boards) and the reach penalty ("how far
  outside the market's own uncertainty is this?", a pricing judgement, never
  calibrated). Narrowing it 0.30 → 0.10 on the survival evidence tripled every reach
  penalty and put a 16-ppg QB *below* a 0.5-ppg QB — three backup quarterbacks in the
  V2 top ten on a live board. Nothing errored; both readings were plausible; the term
  simply meant something different afterwards. Split into `V2_MARKET_SIGMA_RATIO`.
  **Caught by the user looking at his own board, not by any check here.**
- **The same fix has to reach the model in charge.** The injury work landed in the
  payload and on V2's card, and V1 — the PRIMARY column — still had no concept of
  availability at all, because it scores on ADP and ADP lags a season-ending injury by
  days. Fixing V2's inputs is not fixing the recommendation unless V1 sees it too.
- **A check that dates a file by mtime cannot see a deploy.** `/api/freshness` aged the
  DK pool with `getmtime`, but that file is committed and a deploy checks it out fresh —
  so it reported a 92.6h-old ADP set as "0.2h old", and `/recommend` showed a receiver
  at ADP 78 against DK's live 113 mid-draft. `cache_age_seconds()` already read the
  embedded `fetched_at` and its docstring named this exact failure; it was three files
  away and simply not called.
- **A check can fix the thing it measures.** `preflight.py` calls `/api/players`, which
  trips the 6h TTL and starts the refresh — so a genuine FAIL cleared on the next run
  with nobody having done anything. Reads as a flaky tool rather than a fixed problem;
  the message now says so.
- **Identical values are not evidence of a shared cause.** The seed check inferred "prod
  is serving the bootstrap cache" from ADPs matching, and was wrong the same day: a
  freshly committed seed and a fresh pull agree almost perfectly. Only the *timestamp*
  separates them. Same lesson as `rankings_hydrated`.
- **Rounding three derived fields independently breaks the invariant between them.**
  `ppg`, `sd` and `ceiling` were each rounded to 2dp while `sd` and `ceiling` were
  derived from full precision — so the relationship held for numbers nobody could see
  and missed by up to 0.016 for the ones everyone reads, refusing a publish at random
  about once a pool. Derived from the rounded `ppg` now, and the tolerance TIGHTENED
  from 0.015 to 0.006 rather than widened.
- **`.gitignore` patterns containing a slash anchor to their own directory.**
  `.claude/*` covered only the repo root and left every nested `.claude` fully
  un-ignored by the `!` above it, briefly exposing `launch.json`. `**/` is required.
- **A stale warning that is wrong once gets the whole bar ignored.** The `/recommend`
  bar was fixed to fire on sub-rows, immediately started crying wolf about `sleeper`,
  and the fix was to age each source by its ROLE — not to widen the threshold.
- **Xcode updates break `/usr/bin/git`** until `sudo xcodebuild -license accept`. The
  Command Line Tools git at `/Library/Developer/CommandLineTools/usr/bin/git` is a
  working fallback.
