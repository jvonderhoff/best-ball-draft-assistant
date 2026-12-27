#!/usr/bin/env node
/* Check and measure static/recommender-playoff.js.
 *
 *   node tools/playoff-rec-check.js                       # checks + a short head-to-head
 *   node tools/playoff-rec-check.js --drafts 30 --method redraft
 *   node tools/playoff-rec-check.js --adp tools/.playoff-adp/<dg>-<day>.json   # DK's real ADP
 *
 * 1. contestValue (computed later rounds) agrees with the simulator's sampled
 *    contestPath: an average roster gets 1/6, 1/36, 1/216.
 * 2. Speed: one recommendation must fit inside DK's 30-second pick clock with
 *    room to spare on a phone, so it is timed here on the Mac.
 * 2b. The page's refine loop (merged single-completion runs = one run), build-around
 *    candidates scored below the ADP cut, and survival to my next pick vs controls.
 * 3. Head-to-head, the only test that says it is worth using: one seat drafts by
 *    the recommender, five by ADP, and every roster is then scored on FRESH
 *    worlds (a different seed from the ones the recommender chose on) against a
 *    fresh field. The control is the ADP seats in the same rooms -- the V1-column
 *    discipline: they must come out ~1/216 each, or the experiment is broken.
 *
 * ADP is SYNTHETIC (expected postseason points) unless --adp gives DK's,
 * so by default the bots are better informed than a real room. Read the result as "beats a
 * room that already knows the points", which is the harder version.
 */
'use strict';
const fs = require('fs');
const path = require('path');
const Sim = require(path.join(__dirname, '..', 'static', 'playoff-sim.js'));
const Rec = require(path.join(__dirname, '..', 'static', 'recommender-playoff.js'));

const args = Object.fromEntries(process.argv.slice(2).reduce((acc, a, i, xs) => {
  if (a.startsWith('--')) acc.push([a.slice(2), xs[i + 1]]);
  return acc;
}, []));
const DATA = args.data || path.join(__dirname, '..', '..', 'projections', 'data');
const N = parseInt(args.worlds || '2000', 10);
const DRAFTS = parseInt(args.drafts || '6', 10);
const format = { ...Rec.PRESETS[args.preset || 'dk-12'] };
const ctx = Sim.build(JSON.parse(fs.readFileSync(path.join(DATA, 'playoff_bracket.json'))),
  JSON.parse(fs.readFileSync(path.join(DATA, 'playoff_players.json'))));
console.log(`season ${ctx.season} (${ctx.seedsFinal ? 'final seeds' : ctx.seasonSim ? 'SEASON SIM' : 'PROVISIONAL seeds'}), ${ctx.players.length} players, `
  + `${N} worlds, format ${args.preset || 'dk-12'} (${format.label}), `
  + (args.adp ? `ADP DK from ${path.basename(args.adp)}` : 'ADP SYNTHETIC (--adp <file from tools/playoff-adp.js> for DK\'s)'));

let fails = 0;
const check = (name, ok, detail) => { console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}: ${detail}`); if (!ok) fails++; };

const worlds = Sim.simulateWorlds(ctx, N, 1);
// --adp: DK's real ADP, saved by a bookmarklet run and pulled by tools/playoff-adp.js.
const adp = args.adp ? Sim.adpFromPool(ctx, JSON.parse(fs.readFileSync(args.adp)))
  : Sim.syntheticAdp(ctx, worlds).adp;
if (args.adp) console.log(`DK ADP for ${adp.filter(x => x > 0).length} of ${ctx.players.length} players`);
let t0 = Date.now();
const field = Rec.buildField(ctx, worlds, adp, format);
console.log(`field built in ${Date.now() - t0} ms (${field.boards} boards, ${field.S} survivors/world)`);

// ── 0. the stacking marker (Rec.stackLean) never moves the order ─────────────
{
  const P = [{ team: 'A' }, { team: 'B' }, { team: 'C' }];
  const res = [{ idx: 0, pFinal: 1 }, { idx: 1, pFinal: 0.92 }, { idx: 2, pFinal: 0.8 }];
  const pick = mine => { const x = Rec.stackLean(res, 'pFinal', P, mine); return x ? x.r.idx : null; };
  const got = [pick({}), pick({ B: 1 }), pick({ B: 2 }), pick({ C: 4 }), pick({ C: 6 }), pick({ A: 1, B: 2 })];
  check('stack marker', JSON.stringify(got) === '[null,null,1,null,2,null]' && res.map(r => r.idx).join('') === '012',
    `none held, 92% with 1, 92% with 2, 80% with 4, 80% with 6, top is a teammate too: ${JSON.stringify(got)}`);
}

// ── 0a. the both-conferences lean: off without a conference map, and only in the big finals ──
{
  const P = [{ team: 'N1' }, { team: 'A1' }, { team: 'A2' }], conf = { N1: 'NFC', N2: 'NFC', A1: 'AFC', A2: 'AFC' };
  const res = [{ idx: 0, pFinal: 1 }, { idx: 1, pFinal: 0.93 }, { idx: 2, pFinal: 0.92 }];
  const pick = (mine, c) => { const x = Rec.stackLean(res, 'pFinal', P, mine, c); return x ? [x.r.idx, x.both] : null; };
  const got = [pick({ N2: 1 }), pick({ N2: 1 }, conf), pick({}, conf), pick({ N2: 3, A2: 1 }, conf), pick({ N2: 2, A1: 2 }, conf), pick({ N2: 1, A1: 3 }, conf)];
  check('both conferences', JSON.stringify(got) === '[null,[1,true],null,[2,true],[1,false],[1,false]]',
    `no map, one NFC held, none held, NFC3 AFC1, 2 and 2, 1 and 3 (nothing here grows the smaller stack): ${JSON.stringify(got)}`);
  const on = Object.keys(Rec.PRESETS).filter(k => Rec.PRESETS[k].bothConf).sort().join();
  check('both conferences: contests', on === 'dk-12,play-action', on);
}

// ── 0a2. the order shown: ▲ first, the rest as they were, results untouched ───
{
  const res = [{ idx: 0 }, { idx: 1 }, { idx: 2 }];
  const ids = a => a.map(r => r.idx).join('');
  const got = [ids(Rec.stackFirst(res, { r: res[2] })), ids(Rec.stackFirst(res, { r: { idx: 9 } })), ids(Rec.stackFirst(res, null)), ids(res)];
  check('stack pick shown first', got.join() === '201,9012,012,012', `third row, a row below the cut, none, results after: ${got.join()}`);
}

// ── 0b. the no-reach marker (Rec.noReach) never moves the order ──────────────
{
  const res = [{ idx: 0 }, { idx: 1 }, { idx: 2 }];
  const at = (adp, pick) => { const x = Rec.noReach(res, adp, pick); return x ? x.idx : null; };
  const got = [at([37, 23, 20], 21), at([27, 23, 20], 21), at([37, 28, 27], 21), at([37, 38, 39], 21), at([37, 0, 27], 21)];
  check('no-reach marker', JSON.stringify(got) === '[1,null,2,null,2]' && res.map(r => r.idx).join('') === '012',
    `top 16 early, top 6 early, first two reaches, all reaches, no ADP: ${JSON.stringify(got)}`);
}

// ── 1. computed vs sampled ──────────────────────────────────────────────────
{
  const rng = Sim.mulberry32(77);
  const tot = [0, 0, 0];
  let m = 0;
  for (let b = 0; b < 30; b++) {
    const rs = Sim.botDraft(ctx, adp, { seats: 6, rounds: format.rounds, caps: field.caps }, rng);
    const sc = rs.map(r => Sim.rosterScores(ctx, r, worlds, format.lineup));
    for (let s = 0; s < 6; s++) {
      const v = Rec.contestValue(sc[s], sc.filter((_, k) => k !== s), field, worlds, format);
      v.pR.forEach((x, r) => { tot[r] += x; });
      m++;
    }
  }
  const got = tot.map(x => x / m), want = [1 / 6, 1 / 36, 1 / 216];
  // Round 3 gets 25%. Measured 2026-11-17, 20-round format: computed 0.00500 vs
  // the simulator's sampled 0.00507, and field rosters 0.00496 vs outside ones
  // 0.00500 -- the method agrees with itself both ways, so the residual ~8-20%
  // over 1/216 is a level shared by every candidate (a finite field, 30 boards
  // of roster noise here), not a ranking error. The pool bug this check caught
  // twice read +15-24% in rounds 2-3 together; round 2 stays at 15%.
  check('contestValue', got.every((x, r) => Math.abs(x / want[r] - 1) < (r === 2 ? 0.25 : 0.15)),
    `average roster ${got.map(x => x.toFixed(4)).join(' / ')} vs ${want.map(x => x.toFixed(4)).join(' / ')}`);
}

// ── 2. speed ────────────────────────────────────────────────────────────────
{
  for (const nextPick of [1, 31, 61]) {
    const rng = Sim.mulberry32(5);
    const rosters = Array.from({ length: 6 }, () => []);
    const taken = [];
    if (nextPick > 1) {
      const pre = Rec.completeBoard(ctx, adp, rosters, [], 1, { ...format, rounds: Math.ceil((nextPick - 1) / 6) }, rng, 6);
      // trim to exactly nextPick-1 picks in snake order
      let count = 0;
      const trimmed = Array.from({ length: 6 }, () => []);
      for (let p = 1; p < nextPick; p++) {
        const s = Rec.seatOfPick(p, 6), rd = Math.floor((p - 1) / 6);
        if (pre[s][rd] !== undefined) { trimmed[s].push(pre[s][rd]); taken.push(pre[s][rd]); count++; }
      }
      rosters.splice(0, 6, ...trimmed);
    }
    t0 = Date.now();
    const out = Rec.recommend(ctx, worlds, adp, field, format,
      { mySeat: Rec.seatOfPick(nextPick, 6), rosters, taken, nextPick });
    const ms = Date.now() - t0;
    const top = out.results.slice(0, 3).map(r => `${ctx.players[r.idx].name} ${(100 * r.pFinal).toFixed(2)}%`).join(', ');
    check(`speed @ pick ${nextPick}`, ms < 8000, `${ms} ms, top: ${top}`);
  }
}

// ── 2b. the page's refine loop, build-around candidates, survival ──────────
// The page runs one completion at a time (seed 1000, 1001, ...) and merges them;
// that must be the same estimate as one 3-completion run, or the table the user
// sees first is not the one the backtest measured.
{
  const empty = { mySeat: 0, rosters: Array.from({ length: 6 }, () => []), taken: [], nextPick: 1 };
  const one = Rec.recommend(ctx, worlds, adp, field, format, empty, { completions: 3, seed: 1000 });
  const parts = [0, 1, 2].map(m => Rec.recommend(ctx, worlds, adp, field, format, empty, { completions: 1, seed: 1000 + m }));
  const merged = Rec.mergeRuns(parts);
  const by = new Map(merged.results.map(r => [r.idx, r]));
  const worst = Math.max(...one.results.map(r => Math.abs(r.pFinal - by.get(r.idx).pFinal)));
  check('refine: 3 single runs merge to one 3-completion run', worst < 1e-12 && merged.m === 3
    && merged.results[0].idx === one.results[0].idx, `max |diff| ${worst.toExponential(1)}, top ${ctx.players[merged.results[0].idx].name}`);

  // A player far below the ADP cut gets scored when included, and only then.
  const deep = ctx.players.map((p, i) => i).filter(i => adp[i] > 40 && ctx.players[i].avail && ctx.players[i].pos === 'WR').sort((a, b) => adp[a] - adp[b])[0];
  const without = Rec.recommend(ctx, worlds, adp, field, format, empty, { completions: 1 });
  const withIt = Rec.recommend(ctx, worlds, adp, field, format, empty, { completions: 1, include: [deep] });
  check('include: scores a player below the ADP cut', !without.results.some(r => r.idx === deep)
    && withIt.results.some(r => r.idx === deep) && withIt.results.length === without.results.length + 1,
    `${ctx.players[deep].name} (ADP ${adp[deep]}) ${withIt.results.some(r => r.idx === deep) ? 'scored' : 'missing'}`);

  // Survival controls. Seat 1 at pick 1 waits until pick 12: ADP 2 is nearly
  // always gone, a player 60+ ADP nearly always left. At pick 12 the next pick
  // is 13, nobody picks between, so everyone not taken is left.
  const top = without.results[0].idx;
  const sv = Rec.survival(ctx, adp, empty, format, top, { n: 300 });
  const at = rank => ctx.players.map((p, i) => i).filter(i => adp[i] > 0 && i !== top).sort((a, b) => adp[a] - adp[b])[rank];
  const early = sv.left[at(0)], late = sv.left[at(70)];
  check('survival: ADP control at 1.01', sv.next === 12 && early < 0.05 && late > 0.95 && sv.left[top] === 0,
    `next pick ${sv.next}, best ADP left ${(100 * early).toFixed(0)}%, 71st ADP left ${(100 * late).toFixed(0)}%`);
  const turn = { mySeat: 0, rosters: Array.from({ length: 6 }, () => []), taken: [], nextPick: 12 };
  const sv2 = Rec.survival(ctx, adp, turn, format, top, { n: 20 });
  check('survival: the turn (12 then 13) leaves everyone', sv2.next === 13 && sv2.left.every((x, i) => i === top ? x === 0 : x === 1),
    `next pick ${sv2.next}`);
}

// ── 3. head-to-head on fresh worlds ─────────────────────────────────────────
{
  const fresh = Sim.simulateWorlds(ctx, N, 999);
  const freshField = Rec.buildField(ctx, fresh, adp, format, { seed: 555 });
  const rec = { pR: [0, 0, 0] }, bot = { pR: [0, 0, 0] };
  let nb = 0;
  t0 = Date.now();
  for (let d = 0; d < DRAFTS; d++) {
    const mySeat = d % 6;
    const rng = Sim.mulberry32(300 + d);
    const rosters = Array.from({ length: 6 }, () => []);
    const taken = [];
    const total = 6 * format.rounds;
    for (let pick = 1; pick <= total; pick++) {
      const s = Rec.seatOfPick(pick, 6);
      let choice;
      if (s === mySeat) {
        choice = Rec.recommend(ctx, worlds, adp, field, format, { mySeat, rosters, taken, nextPick: pick },
          // --method redraft reproduces the runs before 2026-11-19 (with --completions 2).
          { candidates: 14, completions: args.completions ? +args.completions : undefined, method: args.method }).results[0].idx;
      } else {
        const one = Rec.completeBoard(ctx, adp, rosters, taken, pick, { ...format, rounds: Math.ceil(pick / 6) }, rng, 6);
        choice = one[s][rosters[s].length];
      }
      rosters[s].push(choice);
      taken.push(choice);
    }
    const sc = rosters.map(r => Sim.rosterScores(ctx, r, fresh, format.lineup));
    for (let s = 0; s < 6; s++) {
      const v = Rec.contestValue(sc[s], sc.filter((_, k) => k !== s), freshField, fresh, format);
      const into = s === mySeat ? rec : bot;
      v.pR.forEach((x, r) => { into.pR[r] += x; });
      if (s !== mySeat) nb++;
    }
    const teams = {};
    for (const i of rosters[mySeat]) teams[ctx.players[i].team] = (teams[ctx.players[i].team] || 0) + 1;
    console.log(`  draft ${d + 1} seat ${mySeat + 1}: ${Object.entries(teams).sort((a, b) => b[1] - a[1]).map(([t, k]) => `${t}${k}`).join(' ')}`);
  }
  const r = rec.pR.map(x => x / DRAFTS), b = bot.pR.map(x => x / nb);
  console.log(`head-to-head, ${DRAFTS} drafts, ${Date.now() - t0} ms, scored on fresh worlds:`);
  console.log(`  recommender  P(R1) ${r[0].toFixed(4)}  P(R2) ${r[1].toFixed(4)}  P(final) ${r[2].toFixed(5)}`);
  console.log(`  ADP seats    P(R1) ${b[0].toFixed(4)}  P(R2) ${b[1].toFixed(4)}  P(final) ${b[2].toFixed(5)}`);
  console.log(`  ratio P(final) recommender / ADP seat: ${(r[2] / b[2]).toFixed(2)}x  (1/216 = 0.00463)`);
}

console.log(fails ? `\n${fails} FAIL` : '\nall checks pass');
process.exit(fails ? 1 : 0);
