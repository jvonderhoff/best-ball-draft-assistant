/* Playoff best ball: which pick is worth the most prize money (PLAYOFF_LAB row 51).
 *
 * The table ranks by P(reach the final), which cannot see what happens in the Super
 * Bowl week. Ranking by winnings lost twice (rows 8, 41) because first place is too
 * rare to rank on. Three things make it work here:
 *   1. the Super Bowl of every simulated postseason is replayed SB_DRAWS times, so a
 *      roster that gets there is paid on its average, not on one lucky game;
 *   2. it steers by a FLAT prize table (the Nickel's or the Fair Catch's) even in the
 *      big contests, whose own tables put the money on a few giant prizes;
 *   3. the opponents stack the way real ones do (room() below).
 * Everything about the field is worked out once and kept as lookup tables, so a pick
 * costs less than the P(final) table does.
 *
 * Runs in the workers (playoff-worker.js) and in node (tools/playoff-money-check.js).
 */
(function (root) {
  'use strict';
  const node = typeof module !== 'undefined' && module.exports;
  const Sim = node ? require('./playoff-sim.js') : root.PlayoffSim;
  const Rec = node ? require('./recommender-playoff.js') : root.PlayoffRec;

  /* Postseasons behind the table. Four times as many won 19-20% more Nickel money in two
   * sets of 64 simulated drafts (3.4 and 3.5 se, PLAYOFF_LAB row 54): with 1,000 a lucky set
   * lifts late players. They take 4x the time and memory, so a phone keeps WORLDS. */
  const WORLDS_BIG = 4000;
  const WORLDS = 1000, SB_DRAWS = 8, BOARDS = 4000, BINS = 230, SEATS = 6, ROUNDS = 12;
  /* Rows within 5% of the best are "about as good": on 48 more simulated drafts they beat
   * the top row 25-50% of the time, rows at 88-95% about 11% (96 picks, 2026-12-27). */
  const TIE = 0.95;
  /* DK's own prize tables, read from its tournament data 2026-12-26 (DK Prizes
   * bookmark). r2, r3: cash for going out in that round. */
  const PRIZES = {
    nickel: { r2: 8, r3: 25, final: 110, ladder: '1:10000, 2:7500, 3:5000, 4:4000, 5:3000, 6:2000, 7-8:1050, 9-10:750, 11-15:500, 16-20:400, 21-30:300, 31-55:250, 56-110:200' },
    'fair-catch': { r2: 20, r3: 60, final: 22, ladder: '1:10000, 2:6250, 3:3000, 4:2000, 5:1500, 6:1000, 7-8:750, 9-10:500, 11-12:400, 13-15:350, 16-22:300' },
  };
  // Which table steers which contest. The big ones' own tables steered worse.
  const STEER = { 'play-action': 'nickel', 'dk-12': 'nickel', nickel: 'nickel', 'fair-catch': 'fair-catch' };

  // ── a real room ────────────────────────────────────────────────────────────
  /* Fitted 2026-12-27 to 100 opponents on 20 finished DK boards: they hold 4.05 from
   * their main team, 2.60 from the smaller of their two conference stacks, and 6.0 teams
   * in all. ADP bots hold 2.6, 1.7 and 8.6. noise: sd of a pick around ADP, by round. */
  const ROOM = { noise: [2, 4.5, 7.5, 9, 9, 9, 9, 9, 9, 9, 5, 3.5].map(x => x * 0.84),
    bonus: 6.6, held: [0, 1, 1.25, 1.45, 1.65], other: 4, plain: 0.1, rb3: 0.8 };
  const ME = { bonus: 0, other: 0, cap: { QB: 2, RB: 4, WR: 5, TE: 2 } };
  const MY_NOISE = 6;
  function styles(rng) {
    return Array.from({ length: SEATS }, () => {
      const u = rng(), v = rng(), r = rng(), q = rng(), plain = u < ROOM.plain;
      return { bonus: plain ? 0 : ROOM.bonus * (0.5 + v), other: plain ? 0 : ROOM.other,
        cap: { QB: q < 0.08 ? 3 : 2, RB: r < ROOM.rb3 ? 3 : 4, WR: 6, TE: q > 0.85 ? 3 : 2 } };
    });
  }
  const NEED = { QB: 1, RB: 1, WR: 2, TE: 1 };
  /* One pick by a room drafter. noise(i): his fixed random number for player i. */
  function roomPick(M, roster, st, round, taken, noise) {
    const { P, pool, adp, conf } = M, n = { QB: 0, RB: 0, WR: 0, TE: 0 }, held = {}, big = { AFC: 0, NFC: 0 };
    for (const j of roster) { n[P[j].pos]++; held[P[j].team] = (held[P[j].team] || 0) + 1; }
    for (const t in held) if (held[t] > big[conf[t]]) big[conf[t]] = held[t];
    const low = big.AFC < big.NFC ? 'AFC' : big.NFC < big.AFC ? 'NFC' : null;
    let short = 0;
    for (const p in NEED) short += Math.max(0, NEED[p] - n[p]);
    const must = short >= ROUNDS - roster.length, sd = ROOM.noise[round - 1];
    const reach = st.bonus * ROOM.held[4] + st.other;
    let best = -1, key = Infinity;
    for (const i of pool) {
      if (adp[i] - 4 * sd - reach > key) break;          // ADP order: nobody later can win
      const p = P[i];
      if (taken.has(i) || n[p.pos] >= st.cap[p.pos] || (must && n[p.pos] >= NEED[p.pos])) continue;
      const h = held[p.team] || 0;
      let k = adp[i] + noise(i) * sd;
      if (st.bonus) {
        k -= st.bonus * ROOM.held[Math.min(4, h)];
        if (h && low === conf[p.team] && h === big[low]) k -= st.other;
      }
      if (k < key) { key = k; best = i; }
    }
    return best;
  }
  /* My own later picks: ADP, as in the page's table. */
  function myPick(M, roster, taken, noise) {
    const { P, pool, adp } = M, n = { QB: 0, RB: 0, WR: 0, TE: 0 };
    for (const j of roster) n[P[j].pos]++;
    let best = -1, key = Infinity;
    for (const i of pool) {
      if (adp[i] - 4 * MY_NOISE > key) break;
      if (taken.has(i) || n[P[i].pos] >= ME.cap[P[i].pos]) continue;
      const k = adp[i] + MY_NOISE * noise(i);
      if (k < key) { key = k; best = i; }
    }
    return best;
  }

  // ── scoring ────────────────────────────────────────────────────────────────
  /* Best lineup (QB, RB, 2 WR, TE, FLEX) at one offset; the page's rosterScores does
   * whole runs of worlds, this does one game at a time so most can be skipped. */
  function lineup(code, roster, sc, off) {
    const N = -Infinity;
    let q = N, r1 = N, r2 = N, w1 = N, w2 = N, w3 = N, t1 = N, t2 = N;
    for (let k = 0; k < roster.length; k++) {
      const i = roster[k], x = sc[off + i];
      switch (code[i]) {
        case 0: if (x > q) q = x; break;
        case 1: if (x > r1) { r2 = r1; r1 = x; } else if (x > r2) r2 = x; break;
        case 2: if (x > w1) { w3 = w2; w2 = w1; w1 = x; } else if (x > w2) { w3 = w2; w2 = x; } else if (x > w3) w3 = x; break;
        default: if (x > t1) { t2 = t1; t1 = x; } else if (x > t2) t2 = x;
      }
    }
    const v = x => (x === N ? 0 : x);
    return v(q) + v(r1) + v(w1) + v(w2) + v(t1) + v(Math.max(r2, w3, t2));
  }
  const bin = x => (x <= 0 ? 0 : x >= BINS - 1 ? BINS - 1 : x | 0);

  /* Expected prize for a finalist when a share between lo and hi of the field is above
   * him: the place is binomial, averaged over the share. Returns pay(lo, hi). */
  function payer({ ladder, final: N }) {
    const G = 4000, C = 20000, steps = Rec.parsePayouts(ladder), prize = [];
    for (const [a, b, amt] of steps) for (let k = a; k <= b; k++) prize[k] = amt;
    const lf = [0];
    for (let i = 1; i <= N; i++) lf[i] = lf[i - 1] + Math.log(i);
    const at = new Float64Array(G + 1);                    // by sqrt(share): fine near the top
    for (let g = 0; g <= G; g++) {
      const q = Math.min(1 - 1e-9, Math.max(1e-9, (g / G) ** 2)), lq = Math.log(q), lp = Math.log(1 - q);
      for (let j = 0; j < N; j++) {
        const l = lf[N - 1] - lf[j] - lf[N - 1 - j] + j * lq + (N - 1 - j) * lp;
        if (l > -40) at[g] += Math.exp(l) * (prize[j + 1] || 0);
      }
    }
    const read = (t, n, q) => { const x = Math.sqrt(Math.max(0, q)) * n, i = Math.min(n - 1, x | 0), f = x - i; return t[i] * (1 - f) + t[i + 1] * f; };
    const cum = new Float64Array(C + 1);
    for (let i = 0; i < C; i++) { const a = (i / C) ** 2, b = ((i + 1) / C) ** 2; cum[i + 1] = cum[i] + read(at, G, (a + b) / 2) * (b - a); }
    return (lo, hi) => (hi - lo > 1e-7 ? (read(cum, C, hi) - read(cum, C, lo)) / (hi - lo) : read(at, G, lo));
  }

  /* The Super Bowl of world w, played `SB_DRAWS` times over. */
  function superBowls(ctx, worlds, w, out, at) {
    const P = worlds.P, br = worlds.brackets[w], [home, away] = br.SB[0], rng = Sim.mulberry32(500000 + w);
    const ph = Sim.pHome(ctx, home, away, true, br.drift);
    for (let k = 0; k < SB_DRAWS; k++) {
      const homeWon = rng() < ph, g = Sim.gauss(rng);
      for (const [team, opp] of [[home, away], [away, home]]) {
        const ps = ctx.byTeam[team] || [], L = ctx.teamChol[team], e = ps.map(() => Sim.gauss(rng));
        const imp = Sim.gameImplied(ctx, team, opp);
        const lift = ((team === home) === homeWon ? 1 : 0) - (team === home ? ph : 1 - ph);
        ps.forEach((p, i) => {
          if (!Sim.available(p, 'SB', ctx) || !worlds.playing[w * P + p.idx]) return;
          let z = ctx.params.game_load[p.pos] * g;
          for (let j = 0; j <= i; j++) z += L[i][j] * e[j];
          z = Sim.skewZ(z + Sim.WIN_LIFT[p.pos] * lift);
          const m = Sim.weekMean(ctx, p, imp);
          out[at + k * P + p.idx] = Math.max(ctx.params.floor, m + Sim.weekSd(ctx, p.pos, m) * z);
        });
      }
    }
  }

  // ── set-up, once per ADP ─────────────────────────────────────────────────────
  /* The postseasons and the lists every pick needs. Same in every worker (fixed seeds). */
  function prepare(ctx0, adp, W = WORLDS) {
    const ctx = { ...ctx0, win: 1, skew: 1 }, P = ctx.players, code = Uint8Array.from(P, p => ({ QB: 0, RB: 1, WR: 2, TE: 3 })[p.pos]);
    const pool = P.map((p, i) => i).filter(i => adp[i] > 0).sort((a, b) => adp[a] - adp[b]);
    const worlds = Sim.simulateWorlds(ctx, W, 1), sb = new Float32Array(W * SB_DRAWS * P.length);
    for (let w = 0; w < W; w++) superBowls(ctx, worlds, w, sb, w * SB_DRAWS * P.length);
    return { W, ctx, P, code, pool, adp, conf: ctx.conf, worlds, sb, tables: null, noise: new Map() };
  }
  /* Lookup tables for worlds [from, to): beat[r] = P(win a round r+2 group | my score),
   * prize[contest] = expected prize | my score in one replay of the Super Bowl. */
  function buildPart(M, from, to) {
    const { code, worlds, sb } = M, n = M.P.length, rng = Sim.mulberry32(31), field = [];
    for (let b = 0; b < BOARDS; b++) {
      const st = styles(rng), ros = Array.from({ length: SEATS }, () => []), taken = new Set(), noise = () => Sim.gauss(rng);
      for (let pk = 1; pk <= SEATS * ROUNDS; pk++) {
        const s = Rec.seatOfPick(pk, SEATS), i = roomPick(M, ros[s], st[s], Math.ceil(pk / SEATS), taken, noise);
        if (i >= 0) { ros[s].push(i); taken.add(i); }
      }
      field.push(...ros);
    }
    const W = to - from, beat = [new Float32Array(W * BINS), new Float32Array(W * BINS)], prize = {}, pays = {};
    for (const c in PRIZES) { prize[c] = new Float32Array(W * SB_DRAWS * BINS); pays[c] = payer(PRIZES[c]); }
    const id = new Int32Array(field.length), wt = new Float64Array(field.length), at = new Uint8Array(field.length), h = new Float64Array(BINS);
    let reach = 0;
    for (let w = from; w < to; w++) {
      const off = w * worlds.R * n;
      let m = 0;
      for (let b = 0; b < field.length; b += SEATS) {
        const s = []; let top = -Infinity, ties = 0;
        for (let k = 0; k < SEATS; k++) { const x = lineup(code, field[b + k], worlds.scores, off); s.push(x); if (x > top) { top = x; ties = 1; } else if (x === top) ties++; }
        for (let k = 0; k < SEATS; k++) if (s[k] === top) { id[m] = b + k; wt[m++] = 1 / ties; }
      }
      for (let r = 0; r < 2; r++) {
        h.fill(0);
        for (let q = 0; q < m; q++) { at[q] = bin(lineup(code, field[id[q]], worlds.scores, off + (r + 1) * n)); h[at[q]] += wt[q]; }
        const tot = h.reduce((a, x) => a + x, 0), o = (w - from) * BINS;
        for (let i = 0, a = 0; i < BINS; i++) {            // P(I win | a below me, t level with me), ties split
          const t = h[i] / tot;
          beat[r][o + i] = t > 1e-9 ? ((a + t) ** SEATS - a ** SEATS) / (SEATS * t) : a ** (SEATS - 1);
          a += t;
        }
        for (let q = 0; q < m; q++) wt[q] *= beat[r][o + at[q]];
      }
      for (let q = 0; q < m; q++) reach += wt[q];
      for (let k = 0; k < SB_DRAWS; k++) {
        h.fill(0);
        let tot = 0;
        for (let q = 0; q < m; q++) if (wt[q] > 1e-7) { h[bin(lineup(code, field[id[q]], sb, (w * SB_DRAWS + k) * n))] += wt[q]; tot += wt[q]; }
        const o = ((w - from) * SB_DRAWS + k) * BINS;
        for (let i = BINS - 1, above = 0; i >= 0; i--) {
          for (const c in PRIZES) prize[c][o + i] = pays[c](above / tot, Math.min(1, (above + h[i]) / tot));
          above += h[i];
        }
      }
    }
    return { from, to, beat, prize, reach: reach / field.length / W };   // reach must be 1/216
  }
  function join(M, parts) {
    M.tables = parts.slice().sort((a, b) => a.from - b.from);
    M.part = new Uint8Array(M.W);
    M.tables.forEach((t, k) => M.part.fill(k, t.from, t.to));
  }

  // ── a pick ───────────────────────────────────────────────────────────────────
  function value(M, mine, pod, contest) {
    const { code, worlds, sb, W } = M, n = M.P.length, sc = worlds.scores, { r2, r3 } = PRIZES[contest];
    let ev = 0;
    const pR = [0, 0, 0];
    for (let w = 0; w < W; w++) {
      const off = w * worlds.R * n, x = lineup(code, mine, sc, off);
      let ties = 1, lost = false;
      for (const r of pod) { const y = lineup(code, r, sc, off); if (y > x) { lost = true; break; } if (y === x) ties++; }
      if (lost) continue;
      const T = M.tables[M.part[w]], j = w - T.from, p1 = 1 / ties;
      const p2 = p1 * T.beat[0][j * BINS + bin(lineup(code, mine, sc, off + n))];
      const p3 = p2 < 1e-8 ? 0 : p2 * T.beat[1][j * BINS + bin(lineup(code, mine, sc, off + 2 * n))];
      ev += (p1 - p2) * r2 + (p2 - p3) * r3;
      pR[0] += p1; pR[1] += p2; pR[2] += p3;
      if (p3 < 1e-7) continue;
      let pay = 0;
      for (let k = 0; k < SB_DRAWS; k++) pay += T.prize[contest][(j * SB_DRAWS + k) * BINS + bin(lineup(code, mine, sb, (w * SB_DRAWS + k) * n))];
      ev += p3 * pay / SB_DRAWS;
    }
    return { pR: pR.map(x => x / W), pFinal: pR[2] / W, pWin: 0, ev: ev / W };
  }
  /* Every candidate's prize money in simulated draft number `draft` (0, 1, ...). The rest
   * of the draft reacts to each candidate with the same random numbers, so candidates are
   * compared in the same room. board, opts.allow, opts.include, opts.only: as in
   * PlayoffRec.recommend. Returns what recommend() does for one completion, so
   * PlayoffRec.mergeRuns(runs, TIE) averages drafts 0..23 into the table. */
  function run(M, format, board, contest, draft, opts = {}) {
    if (!M.tables) throw new Error('money tables not built');
    const { P, pool } = M, n = P.length, me = board.mySeat, total = SEATS * ROUNDS;
    let z = M.noise.get(draft);
    if (!z) {
      const g = Sim.mulberry32(31000 + draft);
      z = new Float32Array((total + 1) * n);
      for (let q = 0; q < z.length; q++) z[q] = Sim.gauss(g);
      M.noise.set(draft, z);
    }
    const st = styles(Sim.mulberry32(7000 + draft)), gone = new Set(board.taken);
    const ok = pool.filter(i => !gone.has(i) && P[i].avail && Rec.canTake(M.ctx, format, board.rosters[me], i) && (!opts.allow || opts.allow(i)));
    const cands = opts.only ? ok.filter(i => opts.only.has(i)) : ok.slice(0, 20);
    if (opts.include) for (const i of opts.include) if (ok.includes(i) && !cands.includes(i)) cands.push(i);
    const results = cands.map(c => {
      const ros = board.rosters.map(r => r.slice()), taken = new Set(gone);
      ros[me].push(c); taken.add(c);
      for (let pk = board.nextPick + 1; pk <= total; pk++) {
        const s = Rec.seatOfPick(pk, SEATS), noise = i => z[pk * n + i];
        const i = s === me ? myPick(M, ros[s], taken, noise) : roomPick(M, ros[s], st[s], Math.ceil(pk / SEATS), taken, noise);
        if (i >= 0) { ros[s].push(i); taken.add(i); }
      }
      return { idx: c, ...value(M, ros[me], ros.filter((_, s) => s !== me), contest) };
    });
    return { key: 'ev', m: 1, results };
  }
  const api = { WORLDS, WORLDS_BIG, BOARDS, SB_DRAWS, PRIZES, STEER, prepare, buildPart, join, run, TIE, payer, styles, roomPick };
  if (node) module.exports = api; else root.PlayoffMoney = api;
})(typeof window !== 'undefined' ? window : globalThis);
