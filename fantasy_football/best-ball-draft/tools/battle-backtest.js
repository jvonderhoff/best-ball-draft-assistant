#!/usr/bin/env node
/* Does the Battle Royale tool draft better than the room? Replays real Sundays.
 *
 *   node tools/battle-backtest.js weeks.json [--reps 2] [--drafts 12] [--worlds 1000]
 *                                 [--only k/n] [--out rows.json]
 *
 * weeks.json: [{week, players: [{id, name, pos, team, game, proj, actual}]}], one entry a
 * Sunday 1 PM + 4 PM slate. proj = that week's Sleeper line in DK scoring, actual = what
 * the player scored. Every arm drafts from the SAME projections as the bots around it, so
 * what is measured is the drafting, never better information about players.
 *
 * Arms: adp    one more bot: takes the board as it comes
 *       value  best player over replacement each pick, no simulation (greedy)
 *       tool   recommend()'s first row, as the page shows it
 * Graded on real points against 1,800 bot teams from the same week: share of teams beaten,
 * how often in the top 10% and top 1%, and prize money by the $5 Flea Flicker table.
 *
 * What it cannot show: real rooms. The bots stray from an ADP built out of the
 * projections; no archive of real Battle Royale ADP exists yet.
 */
'use strict';
const fs = require('fs'), path = require('path');
const B = require(path.join(__dirname, '../static/battle-engine.js'));
const arg = (k, d) => { const i = process.argv.indexOf('--' + k); return i < 0 ? d : process.argv[i + 1]; };
const REPS = +arg('reps', 2), DRAFTS = +arg('drafts', 12), WORLDS = +arg('worlds', 1000);
const ARMS = ['adp', 'value', 'tool'];
const [part, parts] = String(arg('only', '0/1')).split('/').map(Number);
const mean = a => a.reduce((x, y) => x + y, 0) / a.length;

function toolDraft(ctx, me, rep, noise, order) {
  const st = B.fresh(ctx.pool);
  for (; st.next <= B.PICKS; st.next++) {
    const s = B.seatOf(st.next);
    const best = s === me ? B.recommend(ctx, st, me, { drafts: DRAFTS, seed: st.next * 7 + rep })[0] : null;
    const i = s === me ? (best ? best.i : -1) : B.botPick(ctx.pool, order, st, s, noise);
    if (i < 0) continue;       // nobody left who fits: the seat passes, as finish() has it
    st.taken[i] = 1; st.teams[s].push(i);
  }
  return st.teams[me];
}

function runWeek(wk) {
  const ctx = B.setup(wk.players, null, { worlds: WORLDS, rooms: 150 }), pool = ctx.pool, rows = [];
  const real = pool.map(p => Float32Array.of(p.actual)), order = B.orderOf(pool), one = new Float32Array(1);
  const realScore = t => B.score(t, pool, real, 1, one)[0];
  const r = B.rng(991), field = [];
  for (let k = 0; k < 300; k++) for (const t of B.finish(pool, order, B.fresh(pool), -1, B.noiseFor(pool, r))) field.push(realScore(t));
  field.sort((a, b) => b - a);
  const prize = B.prizeByAbove(field.length);
  for (const arm of ARMS) for (let me = 0; me < B.SEATS; me++) for (let rep = 0; rep < REPS; rep++) {
    const noise = B.noiseFor(pool, B.rng(1000 + me * 50 + rep));     // the same room for every arm
    const team = arm === 'tool' ? toolDraft(ctx, me, rep, noise, order)
      : B.finish(pool, order, B.fresh(pool), arm === 'value' ? me : -1, noise)[me];
    const sc = realScore(team), above = field.filter(x => x > sc).length;
    const qb = team.filter(i => pool[i].pos === 'QB').map(i => pool[i].team);
    rows.push({ week: wk.week, arm, seat: me + 1, pts: sc, beat: 1 - above / field.length, prize: prize[above],
      shape: B.POS.map(p => team.filter(i => pool[i].pos === p).length).join(''),
      stack: team.filter(i => 'WR TE'.includes(pool[i].pos) && qb.includes(pool[i].team)).length,
      team: team.map(i => pool[i].name) });
  }
  return rows;
}

/* Mean over weeks, with the error taken over weeks: drafts of one Sunday share its results. */
function report(rows) {
  for (const arm of ARMS) {
    const x = rows.filter(q => q.arm === arm), weeks = [...new Set(x.map(q => q.week))];
    const show = (g, k, d) => {
      const m = weeks.map(w => mean(x.filter(q => q.week === w).map(g))), a = mean(m);
      const e = Math.sqrt(m.reduce((s, v) => s + (v - a) ** 2, 0) / Math.max(1, m.length - 1) / m.length);
      return `${(a * k).toFixed(d)} ±${(e * k).toFixed(d)}`;
    };
    const shapes = {};
    x.forEach(q => { shapes[q.shape] = (shapes[q.shape] || 0) + 1; });
    const top = Object.entries(shapes).sort((a, b) => b[1] - a[1]).slice(0, 5).map(([k, n]) => `${k} ${Math.round(100 * n / x.length)}%`);
    console.log(`${arm.padEnd(6)} ${x.length} drafts, ${weeks.length} weeks | points ${show(q => q.pts, 1, 1)}`
      + ` | beats ${show(q => q.beat, 100, 1)}% | top 10% ${show(q => +(q.beat >= 0.9), 100, 1)}%`
      + ` | top 1% ${show(q => +(q.beat >= 0.99), 100, 1)}% | prize $${show(q => q.prize, 1, 2)}`
      + ` | stacked ${show(q => +(q.stack > 0), 100, 0)}% | QB-RB-WR-TE ${top.join(', ')}`);
  }
}

if (process.argv.includes('--merge')) {
  report(process.argv.slice(3).flatMap(f => JSON.parse(fs.readFileSync(f))));
} else {
  const weeks = JSON.parse(fs.readFileSync(process.argv[2])).filter(w => w.players.length >= 80)
    .filter((_, i) => i % parts === part);      // under 80 is a slate too thin to be this contest
  const rows = weeks.flatMap(runWeek);
  if (arg('out')) fs.writeFileSync(arg('out'), JSON.stringify(rows));
  report(rows);
}
