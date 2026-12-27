/* Battle Royale: which player to take, by simulated prize money.
 *
 * The contest (DK how-to-play, 2026-12-01, and the user's $5 Flea Flicker): six teams,
 * seven snake rounds, one week, full PPR with DK's bonuses, no swaps. The best QB, RB,
 * two WR, TE and one RB/WR/TE count, so one of the seven never does. Every room plays
 * in one big tournament, so a pick is judged against the whole field, not the room.
 *
 * How a pick is scored:
 *   1. simulate(): the slate is played WORLDS times. A player's points are lognormal
 *      around his projection, tied to his game by the correlations ../dfs measured
 *      (dfs/ceiling.py _rho; copied numbers, re-derive there, never here).
 *   2. buildField(): bots draft a few hundred other rooms off ADP, and in each world
 *      their scores say what a given total would have been paid.
 *   3. recommend(): the three best players by points over a replacement (worth()) are
 *      the only ones that can be the pick. For each, the draft is finished many times
 *      (bots off ADP, my later picks by greedy()) and the finished team is paid in every
 *      world, on the same worlds and the same bots' luck. Best paid goes first.
 *
 * WHY ONLY THREE. Letting the simulation choose from everyone was no better than taking
 * the best value: over 99 Sundays of 2021-26 it beat 52% of teams against 55%, because it
 * passed up projected points for spread. Choosing among the top three beat 56%, with 14%
 * of teams in the top tenth (a room's own picks: 10%). tools/battle-backtest.js.
 *
 * SMOOTH matters. First place is a quarter of the money and about one entry in 9,500,
 * so raw winnings rank on a handful of worlds and the order is noise (the same trap
 * /playoff fell into, STATUS 2026-11-27). Each world's prize is therefore averaged over
 * scores near the one the team got.
 *
 * Runs in the page and in node (tools/battle-backtest.js). No DOM in here.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.Battle = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';
  const SEATS = 6, ROUNDS = 7, PICKS = SEATS * ROUNDS;
  const POS = ['QB', 'RB', 'WR', 'TE'];
  const NEED = { QB: 1, RB: 1, WR: 2, TE: 1 };          // + one RB/WR/TE flex + one bench
  // Spread of real points around Sleeper's projection, as a share of it: Sundays of 2025-26,
  // 32 weeks, 2,851 players projected for 9 or more who played (weekly data for
  // tools/battle-backtest.js). ../dfs carries wider receivers and a narrower QB.
  const CV = { QB: 0.48, RB: 0.56, WR: 0.63, TE: 0.62 };
  // How many of each position a room takes: the user's first board (2026-12-26) went
  // QB 7, RB 13, WR 15, TE 7. The player just past that is what "replaceable" means.
  const TAKEN = { QB: 7, RB: 13, WR: 15, TE: 7 };
  // Share of Questionable players who play. 2024-25 injury reports: 57% had a stat line,
  // against 85% of listed players with no game status, who do play.
  const PLAY = { Questionable: 0.67, Doubtful: 0, Out: 0, IR: 0, PUP: 0, Sus: 0, NA: 0, DNR: 0, COV: 0 };
  // DK's $40K Flea Flicker, $5, 2026-12-27: [last place paid this, prize]. Adds to $40,000.
  const PRIZES = [[1, 10000], [2, 3000], [3, 1500], [4, 700], [5, 500], [6, 300], [7, 250], [8, 200],
    [10, 150], [15, 100], [25, 80], [35, 60], [50, 40], [70, 30], [100, 25], [150, 20], [250, 15],
    [450, 12], [980, 10], [2130, 8]];
  const ENTRIES = 9500;     // DK does not show it; $40,000 at $5 with DK's usual ~15% cut
  const SMOOTH = 10;        // points
  const BIN = 2, NBIN = 160;  // score grid for the prize table: 0-320

  function rng(seed) {      // mulberry32
    let a = seed >>> 0;
    return () => { a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  }
  function gauss(r) { let u = 0; while (!u) u = r(); return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * r()); }

  const playChance = p => (p.status in PLAY ? PLAY[p.status] : 1);

  /* Players worth simulating, best first, each with an ADP. DK's ADP where the room sent
   * one; otherwise our own guess, value over the last starter-worthy player at the spot. */
  function prepare(players, adp, limit) {
    const pool = players.filter(p => POS.includes(p.pos) && p.proj > 0 && playChance(p) > 0)
      .map(p => ({ ...p, exp: p.proj * playChance(p) }));
    const base = {};
    for (const pos of POS) {
      const s = pool.filter(p => p.pos === pos).map(p => p.exp).sort((a, b) => b - a);
      base[pos] = s[Math.min(TAKEN[pos], s.length - 1)] || 0;
    }
    for (const p of pool) {
      p.vor = p.exp - base[p.pos];
      // A big week is what wins here, so spread counts for something at every position.
      p.up = p.vor + 0.35 * CV[p.pos] * (p.exp - base[p.pos]);
    }
    pool.sort((a, b) => b.vor - a.vor);
    pool.forEach((p, i) => { p.guess = i + 1; });
    let last = 0;
    if (adp) for (const p of pool) { const a = adp[p.id]; if (a > 0) last = Math.max(last, a); }
    for (const p of pool) p.adp = adp && adp[p.id] > 0 ? adp[p.id] : adp ? Math.max(last, 42) + p.guess * 0.25 : p.guess;
    const keep = pool.filter((p, i) => i < (limit || 110) || p.adp <= 70);
    const team = {};
    for (const p of keep) if (p.pos === 'WR' || p.pos === 'TE') (team[p.team] = team[p.team] || []).push(p);
    for (const t in team) team[t].sort((a, b) => b.proj - a.proj).forEach((p, i) => { p.role = i + 1; });
    keep.forEach((p, i) => { p.i = i; });
    return keep;
  }

  function rho(a, b) {
    if (a.game !== b.game) return 0;
    const qb = a.pos === 'QB' ? a : b.pos === 'QB' ? b : null, o = qb === a ? b : a;
    if (a.team === b.team) {
      if (qb && (o.pos === 'WR' || o.pos === 'TE')) return [0, 0.37, 0.37, 0.28][o.role] || 0.24;
      return qb && o.pos === 'RB' ? 0.10 : 0;
    }
    return a.pos === 'RB' && b.pos === 'RB' ? -0.10 : 0.10;
  }

  // Cholesky with a floor on the pivots: _rho is pairwise, not a fitted matrix.
  function chol(R) {
    const n = R.length, L = R.map(() => new Float64Array(n));
    for (let i = 0; i < n; i++) for (let j = 0; j <= i; j++) {
      let s = R[i][j];
      for (let k = 0; k < j; k++) s -= L[i][k] * L[j][k];
      if (i === j) L[i][i] = Math.sqrt(Math.max(s, 1e-4)); else L[i][j] = s / L[j][j];
    }
    return L;
  }

  /* pts[player][world]. A Questionable player scores 0 in the worlds he sits. */
  function simulate(pool, W, seed) {
    const r = rng(seed), pts = pool.map(() => new Float32Array(W)), games = {};
    for (const p of pool) (games[p.game] = games[p.game] || []).push(p);
    for (const g of Object.values(games)) {
      const L = chol(g.map(a => g.map(b => (a === b ? 1 : rho(a, b)))));
      const par = g.map(p => { const s2 = Math.log(1 + CV[p.pos] ** 2); return [Math.log(p.proj) - s2 / 2, Math.sqrt(s2)]; });
      const z = new Float64Array(g.length);
      for (let w = 0; w < W; w++) {
        for (let i = 0; i < g.length; i++) z[i] = gauss(r);
        for (let i = 0; i < g.length; i++) {
          let x = 0; for (let k = 0; k <= i; k++) x += L[i][k] * z[k];
          const c = playChance(g[i]), out = c < 1 && r() > c;
          pts[g[i].i][w] = out ? 0 : Math.exp(par[i][0] + par[i][1] * x);
        }
      }
    }
    return pts;
  }

  /* One team's best six in every world, into `out`. */
  function score(team, pool, pts, W, out) {
    const by = { QB: [], RB: [], WR: [], TE: [] };
    for (const i of team) by[pool[i].pos].push(pts[i]);
    const { QB, RB, WR, TE } = by;
    for (let w = 0; w < W; w++) {
      let q = 0, r1 = 0, r2 = 0, a = 0, b = 0, c = 0, t1 = 0, t2 = 0;
      for (const x of QB) if (x[w] > q) q = x[w];
      for (const x of RB) { const v = x[w]; if (v > r1) { r2 = r1; r1 = v; } else if (v > r2) r2 = v; }
      for (const x of WR) { const v = x[w]; if (v > a) { c = b; b = a; a = v; } else if (v > b) { c = b; b = v; } else if (v > c) c = v; }
      for (const x of TE) { const v = x[w]; if (v > t1) { t2 = t1; t1 = v; } else if (v > t2) t2 = v; }
      out[w] = q + r1 + a + b + t1 + Math.max(r2, c, t2);
    }
    return out;
  }

  /* May this team still take that position and fill every starting spot? */
  function fits(counts, left, pos) {
    if (pos === 'QB' && counts.QB >= 2) return false;
    if (pos === 'TE' && counts.TE >= 3) return false;
    let need = 0;
    for (const p of POS) need += Math.max(0, NEED[p] - counts[p] - (p === pos ? 1 : 0));
    return need <= left - 1;
  }

  const seatOf = pick => { const r = Math.floor((pick - 1) / SEATS), k = (pick - 1) % SEATS; return r % 2 ? SEATS - 1 - k : k; };

  /* My QBs' teams, and my receivers' teams. */
  function tiesOf(pool, team) {
    const t = { qb: [], pc: [] };
    for (const i of team) if (pool[i].pos !== 'RB') t[pool[i].pos === 'QB' ? 'qb' : 'pc'].push(pool[i].team);
    return t;
  }

  /* What a player is worth to this team, in points: value over replacement, with a small
   * lean to a QB and his own receivers (3 points of lean cost more than it won). */
  function worth(p, counts, ties) {
    let v = p.up;
    if (p.pos === 'QB' && counts.QB) v -= 6;               // a second QB can only replace the first
    if (p.pos === 'TE' && counts.TE) v -= 1.5;
    if ((p.pos === 'WR' || p.pos === 'TE') && ties.qb.includes(p.team)) v += 1.5;
    if (p.pos === 'QB' && ties.pc.includes(p.team)) v += 1.5;
    return v;
  }

  /* My own later picks inside a rollout: the most valuable player who fits. */
  function greedy(pool, taken, team, counts, left) {
    let best = -1, bv = -1e9;
    const ties = tiesOf(pool, team);
    for (let i = 0; i < pool.length; i++) {
      if (taken[i]) continue;
      const p = pool[i];
      if (!fits(counts, left, p.pos)) continue;
      const v = worth(p, counts, ties);
      if (v > bv) { bv = v; best = i; }
    }
    return best;
  }

  function countOf(pool, team) { const c = { QB: 0, RB: 0, WR: 0, TE: 0 }; for (const i of team) c[pool[i].pos]++; return c; }

  /* What the bot in seat `s` takes: the lowest noisy ADP its roster can still use.
   * noise[s*n + i] is that seat's own view of the board. */
  function botPick(pool, order, st, s, noise, counts) {
    const n = pool.length, c = counts || countOf(pool, st.teams[s]), left = ROUNDS - Math.floor((st.next - 1) / SEATS);
    let bv = 1e9, got = -1, seen = 0;
    for (const i of order) {
      if (st.taken[i] || !fits(c, left, pool[i].pos)) continue;
      const v = pool[i].adp + noise[s * n + i] + (pool[i].pos === 'QB' && c.QB ? 14 : 0);   // few want a second QB
      if (v < bv) { bv = v; got = i; }
      if (++seen > 22) break;
    }
    return got;
  }

  /* Draft on from `state` until pick `stop`; seat `me` drafts by greedy (-1: all bots). */
  function run(pool, order, state, me, noise, stop) {
    const st = { taken: Uint8Array.from(state.taken), teams: state.teams.map(t => t.slice()), next: state.next };
    const counts = st.teams.map(t => countOf(pool, t));
    for (; st.next < stop; st.next++) {
      const s = seatOf(st.next), left = ROUNDS - Math.floor((st.next - 1) / SEATS);
      const got = s === me ? greedy(pool, st.taken, st.teams[s], counts[s], left) : botPick(pool, order, st, s, noise, counts[s]);
      if (got < 0) continue;
      st.taken[got] = 1; st.teams[s].push(got); counts[s][pool[got].pos]++;
    }
    return st;
  }
  const finish = (pool, order, state, me, noise) => run(pool, order, state, me, noise, PICKS + 1).teams;

  // How far a drafter strays from ADP, in picks: about one at the top, eight by the end.
  // A judgement until enough real boards are saved to measure it.
  const stray = adp => 1 + 0.17 * adp;
  function noiseFor(pool, r) {
    const n = pool.length, a = new Float32Array(SEATS * n);
    for (let i = 0; i < a.length; i++) a[i] = stray(pool[i % n].adp) * gauss(r);
    return a;
  }
  const orderOf = pool => pool.map((p, i) => i).sort((a, b) => pool[a].adp - pool[b].adp);
  const fresh = pool => ({ taken: new Uint8Array(pool.length), teams: Array.from({ length: SEATS }, () => []), next: 1 });

  function prizeAt(place) { for (const [to, amt] of PRIZES) if (place <= to) return amt; return 0; }

  /* Mean prize for a team with `a` of the F sampled teams above it, in a full contest.
   * The unsampled teams above it number about (a+1)/(F+1) of the field, with that
   * estimate's own spread. */
  function prizeByAbove(F) {
    const cum = new Float64Array(ENTRIES + 1);
    for (let k = 1; k <= ENTRIES; k++) cum[k] = cum[k - 1] + prizeAt(k);
    const out = new Float64Array(F + 1);
    for (let a = 0; a <= F; a++) {
      if (a < 12) {         // near the top the spread matters: average over it
        let s = 0; const r = rng(77 + a), N = 4000;
        for (let k = 0; k < N; k++) { let g = 0, h = 0; for (let j = 0; j <= a; j++) g -= Math.log(1 - r()); h = Math.max(0, (F - a) + Math.sqrt(F - a) * gauss(r));
          s += prizeAt(1 + Math.floor(ENTRIES * g / (g + h))); }
        out[a] = s / N;
      } else {
        const lo = Math.floor(ENTRIES * a / F), hi = Math.min(ENTRIES, Math.ceil(ENTRIES * (a + 1) / F));
        out[a] = (cum[hi] - cum[lo]) / Math.max(1, hi - lo);
      }
    }
    return out;
  }

  /* The other rooms, and what each score is worth in each world. */
  function buildField(pool, pts, W, rooms, seed) {
    const r = rng(seed), order = orderOf(pool), F = rooms * SEATS;
    const all = new Float32Array(F * W), own = new Float32Array(pool.length), tmp = new Float32Array(W);
    let f = 0;
    for (let k = 0; k < rooms; k++) for (const t of finish(pool, order, fresh(pool), -1, noiseFor(pool, r))) {
      score(t, pool, pts, W, tmp); all.set(tmp, f++ * W);
      for (const i of t) own[i] += 1 / F;
    }
    const prize = prizeByAbove(F), value = new Float32Array(W * NBIN), top1 = new Float32Array(W), col = new Float32Array(F);
    const K = Math.ceil(2.5 * SMOOTH / BIN), kern = [];
    let ks = 0; for (let j = -K; j <= K; j++) { const g = Math.exp(-0.5 * (j * BIN / SMOOTH) ** 2); kern.push(g); ks += g; }
    const raw = new Float64Array(NBIN);
    for (let w = 0; w < W; w++) {
      for (let i = 0; i < F; i++) col[i] = all[i * W + w];
      col.sort();
      top1[w] = col[Math.floor(F * 0.99)];
      let a = 0;
      for (let b = 0; b < NBIN; b++) { while (a < F && col[a] <= b * BIN) a++; raw[b] = prize[F - a]; }
      for (let b = 0; b < NBIN; b++) { let s = 0; for (let j = -K; j <= K; j++) s += kern[j + K] * raw[Math.min(NBIN - 1, Math.max(0, b + j))]; value[w * NBIN + b] = s / ks; }
    }
    let avg = 0;           // what an ordinary team gets on this scale: everything is shown against it
    for (let i = 0; i < F; i++) for (let w = 0; w < W; w++) avg += value[w * NBIN + Math.min(NBIN - 1, Math.round(all[i * W + w] / BIN))];
    return { value, top1, own, avg: avg / (F * W), F };
  }

  function pay(field, sc, W) { let s = 0; for (let w = 0; w < W; w++) s += field.value[w * NBIN + Math.min(NBIN - 1, Math.round(sc[w] / BIN))]; return s / W; }

  /* Chance each player is still there when the draft reaches pick `stop`, everyone else drafting. */
  function lasts(pool, state, stop, seed) {
    const D = 80, there = new Float64Array(pool.length), order = orderOf(pool), r = rng(seed);
    for (let d = 0; d < D; d++) {
      const { taken } = run(pool, order, state, -1, noiseFor(pool, r), stop);
      for (let i = 0; i < pool.length; i++) if (!taken[i]) there[i] += 1 / D;
    }
    return there;
  }
  const myNext = (from, me) => { let n = from; while (n <= PICKS && seatOf(n) !== me) n++; return n; };

  /* The list for seat `me`: on the clock, who to take; before that, who to hope for.
   * Rows are best first: {i, worth, back, sim}. back = chance he is there at my next pick
   * (null when there is none); before my turn, at the coming one. sim = simulated prize
   * against an average team's, on the picks that were simulated. opts: {drafts, short, rows, seed}. */
  function recommend(ctx, state, me, opts) {
    const { pool, pts, W, field } = ctx, o = Object.assign({ drafts: 24, short: 3, rows: 8, seed: 5 }, opts);
    const team = state.teams[me], counts = countOf(pool, team), coming = myNext(state.next, me);
    if (coming > PICKS) return [];
    const left = ROUNDS - Math.floor((coming - 1) / SEATS);   // by round: a pick the pool doesn't know still counts
    const ties = tiesOf(pool, team), mine = seatOf(state.next) === me;
    const next = mine ? myNext(state.next + 1, me) : coming;
    // On the clock I am about to take somebody, so the others draft from the pick after mine.
    const from = { taken: state.taken, teams: state.teams, next: mine ? state.next + 1 : state.next };
    const there = next <= PICKS ? lasts(pool, from, next, o.seed + 1) : null;
    let list = pool.map((p, i) => ({ i, worth: worth(p, counts, ties), back: there ? there[i] : null, sim: null }))
      .filter(x => !state.taken[x.i] && fits(counts, left, pool[x.i].pos)).sort((a, b) => b.worth - a.worth);
    if (!mine) return list.filter(x => x.back >= 0.1).slice(0, o.rows);
    list = list.slice(0, Math.max(o.rows, o.short));
    const top = list.slice(0, o.short);
    if (top.length < 2) return list;
    const order = orderOf(pool), sc = new Float32Array(W), r = rng(o.seed);
    const n = left === 1 ? 1 : o.drafts;            // the last pick has no later picks to average over
    for (const x of top) x.sim = 0;
    for (let d = 0; d < n; d++) {
      const noise = noiseFor(pool, r);
      for (const x of top) {
        const st = { taken: Uint8Array.from(state.taken), teams: state.teams.map(t => t.slice()), next: state.next + 1 };
        st.taken[x.i] = 1; st.teams[me].push(x.i);
        score(finish(pool, order, st, me, noise)[me], pool, pts, W, sc);
        x.sim += pay(field, sc, W) / n / field.avg;
      }
    }
    return top.sort((a, b) => b.sim - a.sim).concat(list.slice(o.short));
  }

  /* Everything a page needs for one slate. */
  function setup(players, adp, opts) {
    const o = Object.assign({ worlds: 2000, rooms: 200, seed: 11 }, opts);
    const pool = prepare(players, adp, o.limit), pts = simulate(pool, o.worlds, o.seed);
    return { pool, pts, W: o.worlds, field: buildField(pool, pts, o.worlds, o.rooms, o.seed + 1) };
  }

  return { SEATS, ROUNDS, PICKS, POS, NEED, CV, PRIZES, ENTRIES, seatOf, myNext, fits, botPick, rng, noiseFor, orderOf, fresh, finish,
    prepare, simulate, buildField, recommend, setup, score, pay, greedy, prizeByAbove, prizeAt, playChance };
});
