#!/usr/bin/env node
/* Paired comparison of two tools/playoff-backtest.sh runs on the same seeds.
 *
 *   node tools/playoff-bt-compare.js tools/.playoff-backtest/mid-dk-12-qb-none tools/.playoff-backtest/mid-lab-byetie
 *
 * Pairs the recommender's roster draft by draft (season + draft number) and reports
 * arm minus control for round 1, round 2 and P(final), each in points with the se of
 * the paired difference, plus better/worse counts, the per-season final and how many
 * of my picks the arm moved. Refuses runs whose drafts do not line up: two levels
 * from different seeds are not a paired test (PLAYOFF_LAB.md, "Paired, always").
 */
'use strict';
const fs = require('fs');
const path = require('path');
const [ctlDir, armDir] = process.argv.slice(2);
if (!ctlDir || !armDir) { console.error('usage: playoff-bt-compare.js <control dir> <arm dir>'); process.exit(2); }
const load = d => Object.fromEntries(fs.readdirSync(d).filter(f => /^\d{4}\.json$/.test(f))
  .map(f => { const r = JSON.parse(fs.readFileSync(path.join(d, f))); return [r.season, r]; }));
const C = load(ctlDir), A = load(armDir);
const seasons = Object.keys(C).filter(s => A[s]).sort();
if (seasons.length !== Object.keys(C).length || seasons.length !== Object.keys(A).length) {
  console.error(`seasons differ: control ${Object.keys(C)} arm ${Object.keys(A)}`); process.exit(1);
}
const diffs = { pR1: [], pR2: [], pFinal: [] }, perSeason = [];
let moved = 0, picks = 0, fallbacks = 0;
for (const s of seasons) {
  const c = new Map(C[s].recRows.map(r => [r.draft, r])), a = A[s].recRows;
  if (a.length !== c.size || a.some(r => !c.has(r.draft))) { console.error(`${s}: drafts do not pair`); process.exit(1); }
  let fc = 0, fa = 0;
  for (const r of a) {
    const k = c.get(r.draft);
    for (const f of Object.keys(diffs)) diffs[f].push(r[f] - k[f]);
    fc += k.pFinal; fa += r.pFinal;
  }
  perSeason.push(`${s} ${(100 * fc / a.length).toFixed(2)}->${(100 * fa / a.length).toFixed(2)}`);
  moved += A[s].armMoved || 0; picks += A[s].armPicks || 0; fallbacks += A[s].ruleFallbacks || 0;
}
const stat = xs => {
  const n = xs.length, m = xs.reduce((a, x) => a + x, 0) / n;
  const sd = Math.sqrt(xs.reduce((a, x) => a + (x - m) ** 2, 0) / (n - 1));
  return { m, se: sd / Math.sqrt(n), better: xs.filter(x => x > 1e-12).length, worse: xs.filter(x => x < -1e-12).length };
};
const lvl = (R, f) => 100 * seasons.reduce((a, s) => a + R[s].rec[f], 0) / seasons.length;
console.log(`${seasons.length} seasons, ${diffs.pR1.length} paired drafts; arm ${A[seasons[0]].arm} rule ${A[seasons[0]].rule}`);
console.log(`picks moved by the arm: ${moved} of ${picks}${fallbacks ? `; rule fallbacks ${fallbacks}` : ''}`);
for (const [f, name] of [['pR1', 'round 1'], ['pR2', 'round 2'], ['pFinal', 'final']]) {
  const d = stat(diffs[f]);
  console.log(`  ${name.padEnd(8)} ${lvl(C, f).toFixed(2)}% -> ${lvl(A, f).toFixed(2)}%  ${d.m >= 0 ? '+' : ''}${(100 * d.m).toFixed(2)} pts (se ${(100 * d.se).toFixed(2)}, ${(d.m / (d.se || 1e-12)).toFixed(1)} se)  ${d.better}/${d.worse}`);
}
console.log(`  final by season: ${perSeason.join(', ')}`);
