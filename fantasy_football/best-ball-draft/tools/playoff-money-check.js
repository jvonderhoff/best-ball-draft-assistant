#!/usr/bin/env node
/* Checks static/playoff-money.js offline.
 *   node tools/playoff-money-check.js data.json pool.json [drafts.json]
 * data.json, pool.json: /api/playoff/data and /api/playoff/pool, saved.
 * drafts.json (optional): lab drafts [{ me, opp, arm: 'Rni' | 'Rfc' }]; every pick is
 * replayed: 9 in 10 must match and the rest be near ties. Exits 1 on a failure. */
'use strict';
const fs = require('fs'), path = require('path');
const S = path.join(__dirname, '../static/');
const Sim = require(S + 'playoff-sim.js'), Rec = require(S + 'recommender-playoff.js'), Money = require(S + 'playoff-money.js');
const [data, pool, drafts] = process.argv.slice(2).map(f => JSON.parse(fs.readFileSync(f)));
const ctx = Sim.build(data.bracket, data.players), adp = Sim.adpFromPool(ctx, pool);
let bad = 0;
const check = (ok, what) => { console.log((ok ? 'ok    ' : 'FAIL  ') + what); if (!ok) bad++; };

for (const [c, p] of Object.entries(Money.PRIZES)) {        // the average finalist gets the pool / places
  const paid = Rec.parsePayouts(p.ladder).reduce((a, [x, y, amt]) => a + (y - x + 1) * amt, 0), avg = Money.payer(p)(0, 1);
  check(Math.abs(avg * p.final / paid - 1) < 1e-3, `${c}: the average finalist is paid $${avg.toFixed(2)}, the ladder pays $${(paid / p.final).toFixed(2)}`);
}
let t = Date.now();
const M = Money.prepare(ctx, adp), part = Money.buildPart(M, 0, Money.WORLDS);
Money.join(M, [part]);
check(Math.abs(part.reach * 216 - 1) < 1e-3, `an average roster reaches the final ${(100 * part.reach).toFixed(4)}% (1 in 216 is 0.4630%); set-up ${((Date.now() - t) / 1000).toFixed(1)} s on one core`);
const half = Money.buildPart(M, 500, 520);
check(half.beat[0].every((x, i) => x === part.beat[0][500 * (part.beat[0].length / Money.WORLDS) + i]), 'a part built alone equals the same worlds of the whole');
const fm = { ...Rec.PRESETS.nickel };
if (drafts) {
  let same = 0, all = 0, worst = 1; t = Date.now();
  for (const d of drafts) {
    const contest = d.arm.endsWith('fc') ? 'fair-catch' : 'nickel', me = d.d % 6, ros = d.opp.slice(); ros.splice(me, 0, d.me);
    for (let k = 0; k < 12; k++) {
      const pk = k % 2 ? k * 6 + 6 - me : k * 6 + me + 1, now = [[], [], [], [], [], []], taken = [];
      for (let q = 1; q < pk; q++) { const s = Rec.seatOfPick(q, 6), i = ros[s][now[s].length]; now[s].push(i); taken.push(i); }
      const runs = []; for (let m = 0; m < 24; m++) runs.push(Money.run(M, fm, { mySeat: me, rosters: now, taken, nextPick: pk }, contest, m));
      const got = Rec.mergeRuns(runs, Money.TIE).results, lab = got.find(r => r.idx === d.me[k]);
      all++;
      if (got[0].idx === d.me[k]) same++;
      else if ((worst = Math.min(worst, lab ? lab.ev / got[0].ev : 0)) < 2) console.log('  differs: draft', d.d, d.arm, 'pick', pk, `the lab's pick is worth ${lab ? (100 * lab.ev / got[0].ev).toFixed(2) : '?'}% of ours`);
    }
  }
  check(same >= 0.9 * all && worst >= 0.95, `${same} of ${all} picks match the lab's (its field is another sample, so near ties flip); ${((Date.now() - t) / all).toFixed(0)} ms a pick on one core`);
}
process.exit(bad ? 1 : 0);
