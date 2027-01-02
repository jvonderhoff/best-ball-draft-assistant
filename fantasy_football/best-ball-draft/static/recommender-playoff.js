/* Playoff best ball recommender — docs/PLAYOFF_DESIGN.md step 3.
 *
 * For each candidate pick: put him on my roster, let ADP bots finish the board
 * (every seat, mine included), score every roster in every simulated
 * postseason (static/playoff-sim.js), and measure what the contest pays for:
 *
 *   P(win my round-1 pod) -> P(win a round-2 pod) -> P(win a round-3 pod) = P(final)
 *   -> E[payout | my Super Bowl-week score, that world's finalists]
 *
 * The objective is EV under the format's payout ladder when one is entered,
 * else P(reach the final). Without a ladder, reaching the final is the target
 * every ladder agrees on; ranking by P(1st) instead would rest on a tail the
 * simulator cannot resolve at 2,000 worlds.
 *
 * Every candidate is scored on the SAME worlds and the SAME bot completions
 * (common random numbers), so differences between candidates are paired, the
 * way the regular-season harness compares models.
 *
 * Later rounds are computed, not sampled: given my score in a world, P(beat
 * podSize-1 random survivors) = F(my score)^(podSize-1), with F that world's
 * empirical distribution of survivor scores. Sampling opponents (as
 * PlayoffSim.contestPath does, and the check script compares the two) adds
 * noise that, at 1/216 events, swamped the differences between picks.
 */
(function (root) {
  'use strict';
  const Sim = (typeof module !== 'undefined' && module.exports) ? require('./playoff-sim.js') : root.PlayoffSim;

  /* DK's playoff format, from DK's own rules page (help/rules/nfl/playoff-best-ball,
   * read 2026-11-19): 12 players, QB RB WR WR TE FLEX + 6 bench, 30-second fast
   * drafts. A 'dk-20' preset (20 rounds, 8 starters, final 81) was here until
   * 2026-11-19; it came from one write-up (Stokastic, Aug 2026), DK's lobby lists
   * Playoff Best Ball as "a 12-player team", and it never beat ADP drafters from
   * mid-season, so it went. Final sizes are
   * inferred from the lobby (below): confirm them, and the payouts, in the lobby. Payouts beyond what a source
   * printed are left out, not invented: EV is then over the known prizes only. */
  // The 2026-27 lobby (user's screenshot, 2026-11-19). Final size = entries / 216,
  // i.e. 1 of 6 advancing in each of rounds 1-3; it comes out whole for these four,
  // which is the evidence they use that format. Field General ($444) and Spy ($100)
  // do not divide by 216, so they advance differently and are left out until their
  // rounds tab is read. Confirm each contest's rounds tab in the lobby.
  const BASE = {
    rounds: 12, lineup: { QB: 1, RB: 1, WR: 2, TE: 1, FLEX: 1 }, podSize: 6, payouts: [],
    source: 'DK rules page (roster); DK lobby 2026-11-19 (fee, field; final = field / 216)',
    measured: 'real postseasons 2016-25, synthetic-ADP bots blind to byes. Drafting from mid-November, 180 drafts: round 1 won 29% vs 14% for ADP drafters. P(final) 3.1x (60 drafts) and 4.4x (120; 2.8x without the best season), but better in only 4 of 10 seasons each time: treat the final as a lottery',
  };
  const PRESETS = {
    'dk-12': { ...BASE, label: '$5M Playoff Millionaire · $25 · final 1,089', finalSize: 1089, bothConf: true },
    'fair-catch': { ...BASE, label: '$50K Fair Catch · $12 single entry · final 22', finalSize: 22 },
    // Named without its numeral, so II, III and later ones all match. Size from II's prize data.
    'chain-mover': { ...BASE, label: '$50K Chain-Mover · $10 · final 27', finalSize: 27 },
    'play-action': { ...BASE, label: '$400K Play-Action · $3 · final 733', finalSize: 733, bothConf: true },
    'nickel': { ...BASE, label: '$100K Nickel · $5 · final 110', finalSize: 110 },
  };
  // Roster caps for the bots, so a bot does not take a fifth QB. Judgement, not
  // measured: there is no real playoff board to measure against yet.
  // DK's own auto-draft stops at 2 QB, 3 RB, 5 WR, 2 TE (rules page), but only for
  // drafters who never touched their rankings; RB 4 is kept for the rest.
  const CAPS = { 12: { QB: 2, RB: 4, WR: 5, TE: 2 } };

  /* DK's own roster rules (help/rules/nfl/playoff-best-ball, read 2026-11-19): a
   * lineup without at least 1 QB, 1 RB, 2 WR and 1 TE is INVALID and scores
   * nothing all postseason, and a lineup may hold at most 3 QBs and 3 TEs. The
   * minimums are the lineup's fixed slots, FLEX excluded. */
  const MAX_POS = { QB: 3, TE: 3 };
  function canTake(ctx, format, myRoster, i) {
    const pos = ctx.players[i].pos;
    const counts = {};
    for (const j of myRoster) counts[ctx.players[j].pos] = (counts[ctx.players[j].pos] || 0) + 1;
    counts[pos] = (counts[pos] || 0) + 1;
    if (counts[pos] > (MAX_POS[pos] ?? 99)) return false;
    const left = format.rounds - myRoster.length - 1;   // picks after this one
    let short = 0;
    for (const [p, k] of Object.entries(format.lineup)) if (p !== 'FLEX') short += Math.max(0, k - (counts[p] || 0));
    return short <= left;
  }

  /* "1:100000, 2:31000, 3-5:5000" -> [[1,1,100000],[2,2,31000],[3,5,5000]] */
  function parsePayouts(text) {
    const out = [];
    for (const part of String(text || '').split(',')) {
      const m = part.trim().match(/^(\d+)(?:\s*-\s*(\d+))?\s*:\s*\$?([\d.]+)\s*$/);
      if (m) out.push([+m[1], +(m[2] || m[1]), +m[3]]);
    }
    return out.sort((a, b) => a[0] - b[0]);
  }
  function payoutAt(payouts, place) {
    for (const [a, b, amt] of payouts) if (place >= a && place <= b) return amt;
    return 0;
  }

  // ── the field, once per draft ───────────────────────────────────────────────
  /* Bot boards for the opponents I meet after round 1, and per-world survivor
   * score distributions for each later round. Built once per (format, ADP); it
   * does not depend on my picks. */
  function buildField(ctx, worlds, adp, format, opts = {}) {
    // 120 boards, measured: at 40, every world has at most 40 distinct round-1
    // winners, later pods drawn from them repeat a roster and are weaker, and an
    // average roster's round-3 survival read 0.0054-0.0058 against the 1/216 =
    // 0.0046 it must be. At 120 it reads 0.0048-0.0051, and 240 is no better.
    // Costs ~6 s on the Mac, once per draft.
    const B = opts.boards || 120, S = opts.survivors || 300;
    const rng = Sim.mulberry32(opts.seed || 21);
    const caps = format.caps || CAPS[format.rounds] || CAPS[12];
    // opts.room: share of stackers in the other pods (Sim.roomStyles). Off by default.
    const share = (opts.room && opts.room.share) || 0;
    const boards = [];
    for (let b = 0; b < B; b++) {
      const styles = share ? Sim.roomStyles(format.podSize, share, rng) : null;
      const rs = Sim.botDraft(ctx, adp, { seats: format.podSize, rounds: format.rounds, caps, styles, noise: opts.noise }, rng);
      boards.push(rs.map(r => Sim.rosterScores(ctx, r, worlds, format.lineup)));
    }
    const pools = Sim.survivorPools(boards, worlds, S, format.podSize, (opts.seed || 21) + 1);
    const n = worlds.n;
    const sorted = [null];
    for (let r = 1; r < pools.length; r++) {
      const arr = new Float32Array(n * S);
      for (let w = 0; w < n; w++) {
        const slice = pools[r].slice(w * S, (w + 1) * S).sort();
        arr.set(slice, w * S);
      }
      sorted.push(arr);
    }
    // Final-round tail: normal fit per world, because first place in an 816-team
    // final is a 1-in-816 event and 300 samples cannot resolve it.
    const last = pools.length - 1;
    const mu = new Float32Array(n), sd = new Float32Array(n);
    for (let w = 0; w < n; w++) {
      let s1 = 0, s2 = 0;
      for (let s = 0; s < S; s++) { const x = pools[last][w * S + s]; s1 += x; s2 += x * x; }
      mu[w] = s1 / S; sd[w] = Math.sqrt(Math.max(1e-6, s2 / S - (s1 / S) ** 2));
    }
    return { S, sorted, mu, sd, boards: B, caps };
  }

  // Mid-rank CDF: ties count half, so two empty rosters split a tie rather than
  // one winning it (the round-3 inflation contestPath also had to fix).
  function cdf(sortedArr, off, S, x) {
    let lo = 0, hi = S;
    while (lo < hi) { const m = (lo + hi) >> 1; if (sortedArr[off + m] < x) lo = m + 1; else hi = m; }
    const below = lo;
    let hi2 = below;
    while (hi2 < S && sortedArr[off + hi2] === x) hi2++;
    return (below + 0.5 * (hi2 - below)) / S;
  }

  /* One roster's value against a known round-1 pod and the field. */
  function contestValue(myScores, podScores, field, worlds, format) {
    const R = worlds.R, n = worlds.n, S = field.S, k = format.podSize - 1;
    const surv = [0, 0, 0];
    let ev = 0, pWin = 0;
    const N = format.finalSize;
    const maxPlace = format.payouts.length ? format.payouts[format.payouts.length - 1][1] : 0;
    for (let w = 0; w < n; w++) {
      const me1 = myScores[w * R];
      let above = 0, ties = 0;
      for (const ps of podScores) { const o = ps[w * R]; if (o > me1) above++; else if (o === me1) ties++; }
      if (above) continue;
      let p = 1 / (ties + 1);
      surv[0] += p;
      for (let r = 1; r < R - 1; r++) {
        p *= Math.pow(cdf(field.sorted[r], w * S, S, myScores[w * R + r]), k);
        surv[r] += p;
      }
      // The final: N-1 finalists, each beating my SB-week score with prob q.
      const z = (myScores[w * R + R - 1] - field.mu[w]) / field.sd[w];
      const q = Math.min(1 - 1e-12, Math.max(1e-12, 1 - Sim.normCdf(z)));
      pWin += p * Math.pow(1 - q, N - 1);
      if (maxPlace) {
        // P(exactly j finalists beat me), j = 0..maxPlace-1, by the binomial recurrence.
        let pmf = Math.pow(1 - q, N - 1), e = 0;
        for (let j = 0; j < maxPlace && j < N; j++) {
          e += pmf * payoutAt(format.payouts, j + 1);
          pmf *= ((N - 1 - j) / (j + 1)) * (q / (1 - q));
        }
        ev += p * e;
      }
    }
    return { pR: surv.map(x => x / n), pFinal: surv[R - 2] / n, pWin: pWin / n, ev: ev / n };
  }

  // ── the board ───────────────────────────────────────────────────────────────
  function seatOfPick(pick, seats) {          // 1-based pick -> 0-based seat, snake
    const rd = Math.floor((pick - 1) / seats), i = (pick - 1) % seats;
    return rd % 2 === 0 ? i : seats - 1 - i;
  }

  /* Finish a board from `rosters` (index arrays per seat) starting at pick
   * `fromPick`, every seat drafting as an ADP bot. Deterministic for a seed.
   * toPick: stop after this pick (default: the end of the draft).
   * styles: per seat, 0 = ADP bot, else a stacker (Sim.roomStyles); default all ADP. */
  function completeBoard(ctx, adp, rosters, taken, fromPick, format, rng, noise, toPick, styles) {
    const seats = format.podSize, total = Math.min(seats * format.rounds, toPick || Infinity);
    const caps = format.caps || CAPS[format.rounds] || CAPS[12];
    const out = rosters.map(r => r.slice());
    const tk = new Set(taken);
    const pool = ctx.players.map((p, i) => i).filter(i => adp[i] > 0 && !tk.has(i))
      .sort((a, b) => adp[a] - adp[b]);
    for (let pick = fromPick; pick <= total; pick++) {
      const s = seatOfPick(pick, seats);
      const nz = Sim.noiseAt(noise, Math.ceil(pick / seats));
      const counts = {};
      for (const i of out[s]) counts[ctx.players[i].pos] = (counts[ctx.players[i].pos] || 0) + 1;
      let best = -1, bestKey = Infinity;
      const st = styles ? styles[s] : 0;
      const reach = st * Sim.STACK_MAX;                  // the most a stacker's bonus can move a key
      // ADP-sorted, so beyond ~4 noise sds (plus any stack bonus) past the best key nothing can win.
      for (const i of pool) {
        if (tk.has(i)) continue;
        if (adp[i] - 4 * nz - reach > bestKey) break;
        const pos = ctx.players[i].pos;
        if ((counts[pos] || 0) >= (caps[pos] ?? 99)) continue;
        const key = adp[i] + nz * Sim.gauss(rng) - (st ? Sim.stackBonus(ctx, out[s], i, st) : 0);
        if (key < bestKey) { bestKey = key; best = i; }
      }
      if (best < 0) continue;
      tk.add(best);
      out[s].push(best);
    }
    return out;
  }

  /* board = { mySeat (0-based), rosters: [[idx...] per seat], taken: [idx...],
   *           nextPick (1-based overall pick about to be made) }
   * Returns candidates sorted best first. */
  /* Two ways to value a candidate against the rest of the draft:
   *
   *  'swap' (tested 2026-11-19, NOT the default): finish the board ONCE per completion with bots in every
   *   seat, mine included, then for each candidate swap him in for the player
   *   my seat took at this pick, and hand that displaced player to whichever
   *   seat had the candidate later. Every candidate then faces the same board,
   *   so the difference between two candidates is the difference between two
   *   players and nothing else.
   *
   *  'redraft' (the default): re-run the bots after each candidate. Taking a
   *   different player changes every later bot pick, so each candidate gets
   *   its own board. Measured 2026-11-19 (tools/playoff-backtest.js, scratch
   *   stability check): two completion seeds on the same board ranked the
   *   candidates with rank correlation -0.2 to 0.5 in 20 rounds and changed
   *   the top pick about half the time, because one player's value is smaller
   *   than the spread of 19 re-drafted picks. That noise made the 20-round
   *   recommender reach down the ADP list at random, worse than ADP drafters.
   *
   * Swap is far steadier (rank correlation 0.5-0.85 between seeds) and still
   * lost on real postseasons, 12 rounds, drafting from mid-November
   * (tools/playoff-backtest.sh, 180 drafts in two batches, same seeds for both):
   * round 1 won 25.9% vs redraft 28.9% (ADP seats ~14.5%), P(final) 1.76x vs
   * 4.44x on the 120-draft batch. Paired by draft the round-1 gap is -5.8 points,
   * se 5.8: not significant, but no sign swap helps. Redraft stays. A guess at
   * why: swap's later picks cannot react to this one, and redraft's re-run
   * does price, roughly, what a pick does to the rest of my draft. Do not retry
   * swap as a noise fix without beating redraft on this backtest. A swap can put
   * an opponent one over a cap; that roster is not scored as mine. */
  function recommend(ctx, worlds, adp, field, format, board, opts = {}) {
    const method = opts.method || 'redraft';
    // 40 candidates once the field is set (January), 20 before (2026-12-13, the
    // user's call): on real postseasons 40 led at every stage on January files
    // (round 1 +3.3 se 2.8, round 2 +2.0 se 1.1, final +0.38 se 0.36, 120 drafts)
    // and was flat mid-season; under 2 se, so not proven. 40 costs ~2x per pick,
    // which is why it waits for January. docs/PLAYOFF_LAB.md #20.
    const C = opts.candidates || (ctx.seedsFinal ? 40 : 20), noise = opts.noise ?? 6;
    // Swap scores each candidate with 2 rosters, not 6, so it affords more completions.
    const M = opts.completions || (method === 'swap' ? 8 : 3);
    const taken = new Set(board.taken);
    const mineNow = board.rosters[board.mySeat];
    // Never offer a pick that leaves the roster unable to meet DK's minimums with
    // the picks left (an invalid entry scores zero) or breaks the QB/TE maximum.
    // opts.allow(i): an extra rule on which players may be offered (rosterRule below).
    const avail = ctx.players.map((p, i) => i).filter(i => !taken.has(i) && adp[i] > 0 && ctx.players[i].avail
      && canTake(ctx, format, mineNow, i) && (!opts.allow || opts.allow(i)));
    avail.sort((a, b) => adp[a] - adp[b]);
    // opts.only: score just these (recommendFocused's second stage), not the ADP cut.
    const cands = opts.only ? avail.filter(i => opts.only.has(i)) : avail.slice(0, C);
    // opts.include: players to score even below the ADP cut (the page's "build
    // around" teams), so a stack player shows his value and cost, not a blank.
    if (opts.include) {
      const ok = new Set(avail);
      for (const i of opts.include) if (ok.has(i) && !cands.includes(i)) cands.push(i);
    }
    const me = board.mySeat, slot = board.rosters[me].length;
    const lu = format.lineup;
    const acc = new Map(cands.map(c => [c, { pR: [0, 0, 0], pFinal: 0, pWin: 0, ev: 0 }]));
    const add = (c, v) => {
      const a = acc.get(c);
      a.pR = a.pR.map((x, r) => x + v.pR[r] / M);
      a.pFinal += v.pFinal / M; a.pWin += v.pWin / M; a.ev += v.ev / M;
    };
    for (let m = 0; m < M; m++) {
      const rngSeed = (opts.seed ?? 1000) + m;          // same completions for every candidate
      // opts.room: the room I expect (share of stackers among the other seats; my own
      // later picks stay ADP). Drawn per completion on its own stream, so a share of 0
      // or no room leaves every completion exactly as before.
      let styles = opts.room && opts.room.share ? Sim.roomStyles(format.podSize, opts.room.share, Sim.mulberry32(rngSeed + 7919), me) : null;
      // opts.meStyle (HARNESS ONLY, PLAYOFF_LAB row 18; the page never sets it): my own
      // later picks in each completion are drafted as a stacker of that style, so a
      // candidate is valued as if I will stack around him rather than as if the rest of
      // my draft follows ADP. The question (the user, 2026-11-29): a QB's value should
      // include the teammates I could still add. Unset leaves every completion as before.
      if (opts.meStyle) { styles = styles ? styles.slice() : new Array(format.podSize).fill(0); styles[me] = opts.meStyle; }
      if (method === 'redraft') {
        for (const c of cands) {
          const rosters = board.rosters.map(r => r.slice());
          rosters[me].push(c);
          const done = completeBoard(ctx, adp, rosters, [...taken, c], board.nextPick + 1, format, Sim.mulberry32(rngSeed), noise, undefined, styles);
          const mine = Sim.rosterScores(ctx, done[me], worlds, lu);
          const pod = done.filter((_, s) => s !== me).map(r => Sim.rosterScores(ctx, r, worlds, lu));
          add(c, contestValue(mine, pod, field, worlds, format));
        }
        continue;
      }
      const base = completeBoard(ctx, adp, board.rosters, board.taken, board.nextPick, format, Sim.mulberry32(rngSeed), noise, undefined, styles);
      const b0 = base[me][slot];
      const holder = new Map();                         // player -> seat that drafts him in `base`
      base.forEach((r, s) => r.forEach(i => holder.set(i, s)));
      const baseScores = base.map(r => Sim.rosterScores(ctx, r, worlds, lu));
      const others = (s, swapped) => baseScores.filter((_, k) => k !== me).map((sc, j) => {
        const k = j < me ? j : j + 1;
        return k === s ? swapped : sc;
      });
      for (const c of cands) {
        const h = holder.get(c);
        // c is my pick here anyway, or I take him later in `base`: then taking him
        // now and b0 at that later slot leaves the same roster.
        if (c === b0 || h === me || b0 === undefined) {
          add(c, contestValue(baseScores[me], others(-1), field, worlds, format));
          continue;
        }
        const mineIdx = base[me].slice(); mineIdx[slot] = c;
        const mine = Sim.rosterScores(ctx, mineIdx, worlds, lu);
        let pod;
        if (h === undefined) pod = others(-1);          // nobody drafts c; b0 goes undrafted
        else {
          const theirs = base[h].map(i => (i === c ? b0 : i));
          pod = others(h, Sim.rosterScores(ctx, theirs, worlds, lu));
        }
        add(c, contestValue(mine, pod, field, worlds, format));
      }
    }
    const results = cands.map(c => ({ idx: c, ...acc.get(c) }));
    const key = format.payouts.length ? 'ev' : 'pFinal';
    results.sort((a, b) => b[key] - a[key]);
    markTies(results, key, opts.tieRatio ?? TIE_RATIO);
    return { key, results, m: M };
  }

  /* Average recommend() runs made on the same board with different completion
   * seeds, weighted by each run's completions. The page runs one completion at
   * a time (seed 1000, 1001, ...) and merges, so the table can show after 3 and
   * keep getting steadier while the user decides: 3 completions per run is what
   * the backtest measured, and the top six's order at 3 is mostly noise
   * (markTies). Measured 2026-11-24 on an empty board, dk-12, synthetic ADP:
   * the page's 3-completion run put Parker Washington first; 48 completions put
   * him 11th (0.39% vs Allen 0.55%, Walker 0.54%, Burrow 0.52%, se ~0.03). */
  /* Screen, then focus (2026-12-13, PLAYOFF_LAB #27): score every candidate on
   * the first `screen` completions, keep the best `keep`, and spend the rest of
   * the M completions on those alone. The completions are the same seeds as one
   * full run, so a kept player's numbers are exactly what the full run gives him;
   * only who gets the later completions changes. Dropped players are left out of
   * the result: their one-completion numbers are noisier than the kept ones'. */
  function recommendFocused(ctx, worlds, adp, field, format, board, opts = {}, screen = 1, keep = 20) {
    const M = opts.completions || 3, seed = opts.seed ?? 1000;
    const first = recommend(ctx, worlds, adp, field, format, board, { ...opts, completions: screen, seed });
    if (M <= screen || first.results.length <= keep) {
      return M <= screen ? first : mergeRuns([first, recommend(ctx, worlds, adp, field, format, board,
        { ...opts, only: new Set(first.results.map(r => r.idx)), completions: M - screen, seed: seed + screen })]);
    }
    const only = new Set(first.results.slice(0, keep).map(r => r.idx));
    const rest = recommend(ctx, worlds, adp, field, format, board, { ...opts, only, completions: M - screen, seed: seed + screen });
    return mergeRuns([{ ...first, results: first.results.filter(r => only.has(r.idx)) }, rest]);
  }

  function mergeRuns(runs, tieRatio) {
    const acc = new Map();
    let m = 0;
    for (const run of runs) {
      m += run.m;
      for (const r of run.results) {
        const a = acc.get(r.idx) || { idx: r.idx, pR: [0, 0, 0], pFinal: 0, pWin: 0, ev: 0, w: 0 };
        a.pR = a.pR.map((x, k) => x + r.pR[k] * run.m);
        a.pFinal += r.pFinal * run.m; a.pWin += r.pWin * run.m; a.ev += r.ev * run.m; a.w += run.m;
        acc.set(r.idx, a);
      }
    }
    const results = [...acc.values()].map(a => ({ idx: a.idx, pR: a.pR.map(x => x / a.w),
      pFinal: a.pFinal / a.w, pWin: a.pWin / a.w, ev: a.ev / a.w }));
    const key = runs.length ? runs[0].key : 'pFinal';
    results.sort((a, b) => b[key] - a[key]);
    markTies(results, key, tieRatio ?? TIE_RATIO);
    return { key, results, m };
  }

  /* P(each player is still on the board at my next pick), if I take `takeNow`
   * now and ADP bots (noise sd `noise`, as everywhere here) make the picks in
   * between. The question behind a reach: "if I wait, do I get him?" Null when
   * this is my last pick. Bots follow ADP, so this is as good as the ADP: with
   * the synthetic ADP it is a room that drafts by expected points. */
  function survival(ctx, adp, board, format, takeNow, opts = {}) {
    const seats = format.podSize, total = seats * format.rounds;
    let next = null;
    for (let p = board.nextPick + 1; p <= total; p++) if (seatOfPick(p, seats) === board.mySeat) { next = p; break; }
    if (next === null) return null;
    const n = opts.n || 200, noise = opts.noise ?? 6;
    const rng = Sim.mulberry32(opts.seed ?? 4242);
    const left = new Float32Array(ctx.players.length);
    const rosters = board.rosters.map(r => r.slice());
    if (takeNow != null) rosters[board.mySeat].push(takeNow);
    const taken = takeNow != null ? [...board.taken, takeNow] : board.taken.slice();
    const before = new Set(taken);
    for (let k = 0; k < n; k++) {
      const styles = opts.room && opts.room.share ? Sim.roomStyles(seats, opts.room.share, rng, board.mySeat) : null;
      const done = completeBoard(ctx, adp, rosters, taken, board.nextPick + 1, format, rng, noise, next - 1, styles);
      const gone = new Set();
      for (const r of done) for (const i of r) gone.add(i);
      for (let i = 0; i < left.length; i++) if (!gone.has(i)) left[i] += 1;
    }
    for (let i = 0; i < left.length; i++) left[i] = before.has(i) ? 0 : left[i] / n;
    return { next, left };
  }

  /* Which candidates the model cannot tell from its top pick: r.tie when r's
   * value is at least TIE_RATIO of the top's (the top is always a tie).
   *
   * Measured 2026-11-23 (scratch tiecal.js / tiecal2.js; 8 boards from bot mock
   * drafts, picks 1-58, play-action preset, synthetic ADP, 4 seeds each = 32 runs
   * at M = 3 as the page runs, against one M = 12 run per board on other seeds):
   *   the M = 3 top pick WAS the reference's top in 5 of 32 runs (16%), and the
   *   reference's own #1 led its #2 by under 2 se on 7 of 8 boards.
   *   Ratio >= 0.9 / 0.75 / 0.6 / 0.5: the reference's top inside the set 25 /
   *   59 / 75 / 94% of runs, mean set size 2.0 / 5.8 / 10.4 / 13.3 of 20.
   *   A paired standard-error band did worse at every size (z 1: 50%, 4.9 rows;
   *   z 2: 69%, 11.0) -- three completions make a poor se -- and called a 0.20%
   *   P(final) a tie with 1.73% on the page. The reference is noisy too, so
   *   every coverage figure here is a floor.
   * So the order of the first ~6 rows is mostly completion noise. That does not
   * undo the backtest (round 1 30% vs 14% for ADP seats): the value is in which
   * players make the table and in later picks that follow up on earlier ones,
   * not in the order of the top few. 0.75 keeps the set small enough to act on.
   * Use: show which rows are interchangeable, and let the page rotate among
   * them across entries (the user wants entries not to look alike; the
   * 2026-11-20 Legendary Upside stream says a fixed 1.01 is wrong in this
   * format). Nothing measured says a rotated pick does better or worse, only
   * that the model cannot tell them apart. */
  const TIE_RATIO = 0.75;
  function markTies(results, key, ratio) {
    const top = results[0];
    if (!top) return;
    for (const r of results) r.tie = r === top || (top[key] > 0 && r[key] >= ratio * top[key]);
  }

  /* P(player i scores in wild-card week) in the simulated worlds: his team is in
   * the bracket, not on a bye, and he is playing. What a drafter knows, not what
   * happened. Float32Array by player index. */
  function wcPlay(ctx, worlds) {
    const P = ctx.players.length, out = new Float32Array(P);
    const byTeam = ctx.byTeam;
    worlds.brackets.forEach((br, w) => {
      for (const [h, a] of br.WC) for (const t of [h, a]) for (const p of (byTeam[t] || [])) {
        if (!worlds.playing || worlds.playing[w * P + p.idx]) out[p.idx] += 1;
      }
    });
    for (let i = 0; i < P; i++) out[i] /= worlds.n;
    return out;
  }

  /* The roster check (the user, 2026-11-29: "how many are likely dead in week 1, and
   * how many have a chance to have players for every position in the Super Bowl ...
   * stacks on both AFC and NFC"). Display only, like wk1Lineup: none of it may
   * re-rank -- every forced-shape rule has measured worse (PLAYOFF_LAB.md).
   * Returns { dead1: E[players who do not play wild-card week], sbAny: P(any of mine
   * plays the Super Bowl), sbFull: P(the whole lineup can be filled from the two
   * Super Bowl teams), afc/nfc: { team, n } my biggest stack in each conference }.
   * Measured on 2,000 fresh worlds, 2026-11-29: the tool's rosters 1.5% sbFull and
   * 2+ in both conferences 88% of the time; ADP bots 0.04% and 57%. */
  function rosterCheck(ctx, worlds, lineup, mine) {
    const P = ctx.players, NP = worlds.P;
    const fills = c => {
      let spare = 0;
      for (const pos of ['QB', 'RB', 'WR', 'TE']) {
        const need = lineup[pos] || 0;
        if ((c[pos] || 0) < need) return false;
        if (pos !== 'QB') spare += c[pos] - need;
      }
      return spare >= (lineup.FLEX || 0);
    };
    let dead1 = 0, sbAny = 0, sbFull = 0;
    worlds.brackets.forEach((br, w) => {
      const inGame = rnd => new Set(br[rnd].flat());
      const wc = inGame('WC'), sb = inGame('SB');
      const plays = (i, rnd, teams) => teams.has(P[i].team) && Sim.available(P[i], rnd, ctx)
        && (!worlds.playing || worlds.playing[w * NP + i]);
      const c = {};
      let k = 0;
      for (const i of mine) {
        if (!plays(i, 'WC', wc)) dead1++;
        if (plays(i, 'SB', sb)) { c[P[i].pos] = (c[P[i].pos] || 0) + 1; k++; }
      }
      if (k) sbAny++;
      if (fills(c)) sbFull++;
    });
    const top = conf => {
      const n = {};
      for (const i of mine) if (ctx.conf[P[i].team] === conf) n[P[i].team] = (n[P[i].team] || 0) + 1;
      const [team, k] = Object.entries(n).sort((a, b) => b[1] - a[1])[0] || [null, 0];
      return { team, n: k };
    };
    return { dead1: dead1 / worlds.n, sbAny: sbAny / worlds.n, sbFull: sbFull / worlds.n, afc: top('AFC'), nfc: top('NFC') };
  }

  /* Wild-card week, slot by slot: in how many postseasons my roster leaves each
   * lineup slot empty in round 1 (bye teams score nothing that week, nor do teams
   * that miss the playoffs or players who are out). A count of wild-card players
   * (wcPlay summed) misses the real failure -- 7 expected scorers with no QB among
   * them is an empty QB slot. Display only: forcing coverage as a pick rule cost
   * P(final) heavily when measured (rosterRule below); this is for the drafter's
   * own read. Returns { short: {QB,RB,WR,TE,FLEX: P(slot not filled)},
   * filled: E[slots filled], slots, pFull: P(every slot filled) }. */
  function wk1Lineup(ctx, worlds, lineup, mine) {
    const P = ctx.players, NP = worlds.P;
    const slots = Object.values(lineup).reduce((s, k) => s + k, 0);
    const short = { QB: 0, RB: 0, WR: 0, TE: 0, FLEX: 0 };
    const byTeam = {};
    for (const i of mine) (byTeam[P[i].team] = byTeam[P[i].team] || []).push(i);
    let filled = 0, full = 0;
    worlds.brackets.forEach((br, w) => {
      const c = { QB: 0, RB: 0, WR: 0, TE: 0 };
      for (const [h, a] of br.WC) for (const t of [h, a]) for (const i of (byTeam[t] || [])) {
        if (!worlds.playing || worlds.playing[w * NP + i]) c[P[i].pos]++;
      }
      let f = 0, spare = 0;
      for (const pos of ['QB', 'RB', 'WR', 'TE']) {
        const need = lineup[pos] || 0, got = Math.min(need, c[pos]);
        f += got;
        if (got < need) short[pos]++;
        if (pos !== 'QB') spare += c[pos] - got;      // FLEX takes any non-QB left over (bestLineup)
      }
      const flex = Math.min(lineup.FLEX || 0, spare);
      f += flex;
      if (flex < (lineup.FLEX || 0)) short.FLEX++;
      filled += f;
      if (f === slots) full++;
    });
    for (const k of Object.keys(short)) short[k] /= worlds.n;
    return { short, filled: filled / worlds.n, slots, pFull: full / worlds.n };
  }

  /* The user's roster rules (2026-11-19), as filters on the candidates, for the
   * backtest to test before anything ships:
   *   conf: at most CONF_MAX players from one conference (stack across them: two
   *         teams in one conference cannot both reach the Super Bowl);
   *   wc:   keep the roster on course for at least WC_MIN expected wild-card-week
   *         scorers (a bye stack must be paired with players who play that week).
   *         Course = expected scorers so far + WC_PER_PICK for each pick left;
   *         0.7 is about the best a single pick can add (a near-certain playoff
   *         team, small bye chance). WC_MIN 7 is where an ADP roster sits (7.1 in
   *         the 2026-11-19 mock draft).
   *
   * MEASURED 2026-11-19, and neither ships as a default: tools/playoff-backtest.sh
   * --rule, 12 rounds from mid-November, the same 120 drafts as the unruled run:
   *   none: round 1 30.0%, P(final) 4.44x ADP (2.77x without the best season)
   *   conf: round 1 28.3% (paired -1.7 pts, se 4.4), P(final) 1.44x (0.60x)
   *   wc:   round 1 25.0% (paired -5.0 pts, se 4.7), P(final) 0.37x (0.13x)
   *   both: round 1 25.0%, P(final) 0.49x
   * wc found no legal candidate among the top 14 on 262 of 1,440 picks and fell
   * back to the unruled pick. The recommender already prices conferences and byes
   * world by world; forcing them on top cost here, as forcing roster shape did
   * three times in V2_DESIGN §4. The page shows the numbers instead (In/Bye/G,
   * conferences, wild-card coverage) for the drafter's own judgement. */
  const CONF_MAX = 7, WC_MIN = 7, WC_PER_PICK = 0.7;
  function rosterRule(name, ctx, format, wc, mine) {
    if (!name || name === 'none') return null;
    const conf = {};
    let exp = 0;
    for (const j of mine) { const c = ctx.conf[ctx.players[j].team]; conf[c] = (conf[c] || 0) + 1; exp += wc[j]; }
    const left = format.rounds - mine.length - 1;
    const okConf = i => (conf[ctx.conf[ctx.players[i].team]] || 0) + 1 <= CONF_MAX;
    const okWc = i => exp + wc[i] + WC_PER_PICK * left >= WC_MIN;
    if (name === 'conf') return okConf;
    if (name === 'wc') return okWc;
    if (name === 'both') return i => okConf(i) && okWc(i);
    // QB count (the user, 2026-11-25: "if my team won't have a week-1 bye, I don't
    // need a 2nd QB"). qb1: never a second QB. qb2: always finish with two.
    // MEASURED 2026-11-25, neither ships: same 120 drafts (seeds 6-17, redraft,
    // completions 2, pfinal), paired against no rule.
    //   mid-Nov  none: rd1 26.7%, 1/2/3 QBs 13/68/20%
    //            qb1:  rd1 -3.3 pts (se 3.9), rd2 +0.24 (se 1.28)
    //            qb2:  rd1 +0.8 (se 0.8), rd2 -0.07
    //   January  none: rd1 25.8%, 1/2/3 QBs 24/73/3%
    //            qb1:  rd1 +0.8 (se 3.0), rd2 -2.18 pts (se 1.39), P(final) 2.27x
    //                  ADP vs 4.77x (1.03x vs 2.16x without the best season)
    //            qb2:  identical to none on every draft (8 fallbacks)
    // The backup QB is not only week-1 bye cover: once QB1's team is eliminated
    // he is the only QB left, which is where qb1 lost (round 2 and on). The
    // unruled tool already goes one-QB when the worlds say the backup adds
    // nothing (24% of rosters once byes are known), so neither rule adds to it.
    const isQB = i => ctx.players[i].pos === 'QB';
    const nQB = mine.filter(isQB).length;
    if (name === 'qb1') return i => !isQB(i) || nQB === 0;
    if (name === 'qb2') return i => nQB + (isQB(i) ? 1 : 0) + left >= 2;
    // qbmax2: never a 3rd QB (the user, 2026-12-22, after the page put Darnold top as
    // QB3 at pick 67). DK allows 3; the unruled tool takes 3 on ~20% of mid-November
    // rosters and ~3% of January ones, so mid-November is where it can bind.
    // MEASURED 2026-12-22, does not ship: same 120 drafts, paired against qb-none.
    //   mid-Nov  rd1 +0.0 (se 2.1), rd2 +1.3 (se 0.9), final +0.52 (se 0.47; 2017 alone
    //            0.00 -> 4.68)
    //   January  rd1 -0.8 (se 0.8), rd2 +0.3 (se 0.4), final -0.05 (se 0.05)
    // Under 2 se everywhere and opposite signs on the final: no effect. PLAYOFF_LAB row 32.
    if (name === 'qbmax2') return i => !isQB(i) || nQB < 2;
    throw new Error(`unknown rule ${name}`);
  }

  /* Teams on my roster that must meet before the Super Bowl, with how likely
   * that is: two teams in one conference cannot both reach the final. */
  function conflicts(ctx, worlds, rosterIdx) {
    const teams = [...new Set(rosterIdx.map(i => ctx.players[i].team))];
    const conf = ctx.conf;
    const out = [];
    for (let a = 0; a < teams.length; a++) for (let b = a + 1; b < teams.length; b++) {
      if (conf[teams[a]] !== conf[teams[b]]) continue;
      let meet = 0;
      for (const br of worlds.brackets) {
        for (const r of ['WC', 'DIV', 'CON']) for (const [h, aw] of br[r]) {
          if ((h === teams[a] && aw === teams[b]) || (h === teams[b] && aw === teams[a])) meet++;
        }
      }
      out.push({ a: teams[a], b: teams[b], pMeet: meet / worlds.n });
    }
    return out.sort((x, y) => y.pMeet - x.pMeet);
  }

  /* The stacking lean (PLAYOFF_LAB row 40; the user, 2026-12-24: "add it as a marker").
   * The row with the best value x (1 + STACK_LEAN x teammates already mine), or null when
   * that is the top row anyway. It re-ranks nothing itself: the page shows this row first
   * (stackFirst; the user, 2026-12-27), ahead of the rows by P(final). 0.05 since
   * 2026-12-26 (row 48), was 0.10: the "no cost in P(final)" claim behind 0.10 came from
   * 3-4 completions a pick, an unsettled table. At 16, on DK's 2026-12-23 ADP, taking it
   * every pick against the top row (300 drafts, assumed prize tables, 733-team final):
   * 0.05 winnings +12% (2.2 se), P(final) flat, round 1 -1.2 points; 0.10 +15%,
   * P(final) 2.52% -> 2.31%, round 1 -3.6. Real postseasons cannot settle it.
   *
   * A stack in EACH conference (the user, 2026-12-27; PLAYOFF_LAB row 50). P(final) stops
   * at reaching the last week, so it cannot see that two stacks in one conference never
   * both play in the Super Bowl. With conf set, a row also earns BOTH_LEAN for each player
   * it adds to the smaller of my two biggest stacks, one per conference. Against the lean
   * alone (284 rooms, 160 of them a fresh confirm; DK's real prizes, full field):
   * Play-Action winnings +13% (2.5 se), Millionaire +22% (2.8 se), for round 1 -2.8 points
   * and P(final) 2.54% -> 2.35%. Nickel +2% (0.8 se) and Fair Catch -3% (-1.6 se), so only
   * presets with bothConf use it. 0.25 was worse in small finals.
   * results: recommend()'s rows, best first. mine: {team: players I hold}.
   * conf: {team: 'AFC' | 'NFC'} to use the both-conferences lean, else leave out. */
  const STACK_LEAN = 0.05, BOTH_LEAN = 0.10;
  function stackLean(results, key, players, mine, conf) {
    const top = results[0];
    if (!top || !(top[key] > 0)) return null;
    const held = r => mine[players[r.idx].team] || 0;
    const big = { AFC: 0, NFC: 0 };                      // my biggest stack in each conference
    if (conf) for (const t in mine) big[conf[t]] = Math.max(big[conf[t]] || 0, mine[t]);
    // Does taking r grow the smaller of the two? (0 or 1 player)
    const both = r => {
      if (!conf) return 0;
      const c = conf[players[r.idx].team], after = { ...big, [c]: Math.max(big[c] || 0, held(r) + 1) };
      return Math.min(after.AFC, after.NFC) - Math.min(big.AFC, big.NFC);
    };
    const worth = r => r[key] * (1 + STACK_LEAN * held(r) + BOTH_LEAN * both(r));
    let best = top, bv = worth(top);
    for (const r of results) {
      const v = worth(r);
      if (v > bv) { best = r; bv = v; }
    }
    return best === top ? null : { r: best, held: held(best), both: both(best) > 0 };
  }

  /* The order the page shows and queues: the ▲ row first, the rest as they were. A new
   * array; results stays in recommend()'s order. lean: stackLean's answer, or null. */
  function stackFirst(results, lean) {
    return lean ? [lean.r, ...results.filter(r => r !== lean.r)] : results;
  }

  /* The best row that is not a reach: at most REACH_MAX picks ahead of his ADP. Null when
   * that is the top row anyway, or when every row is a reach (the user, 2026-12-26, after
   * draft 199228933: "it kept suggesting reaches"). A MARKER only: nothing re-ranks,
   * because drafting this way was no better. PLAYOFF_LAB row 49: on 44 new rooms P(final)
   * 3.23% against 3.28% for the top row, round 1 45.9% against 49.0%. REACH_MAX is one
   * round of a 6-seat room, a judgement. results: the rows in the order shown (stackFirst). */
  const REACH_MAX = 6;
  function noReach(results, adp, pick) {
    const r = results.find(x => adp[x.idx] > 0 && adp[x.idx] - pick <= REACH_MAX);
    return r && r !== results[0] ? r : null;
  }

  /* The best row from a team my entries are light on. A MARKER only: nothing re-ranks and
   * nothing is queued, because taking him costs winnings. PLAYOFF_LAB row 52, 96 simulated
   * Nickel drafts, up to two each from BUF and CHI: always taking a row worth 95%+ of the
   * best -4% (1.6 se), 85%+ -19% (3.6 se), 75%+ -28% (4.5 se). Null when the row shown first
   * is already from one, when I hold LIGHT_HELD from them, or below LIGHT_FLOOR.
   * results: the rows in the order shown. light: PlayoffMine.lightTeams. mine: {team: held}.
   * bye: {team: chance of the round 1 bye}. Likely bye teams share one limit of LIGHT_HELD:
   * draft 199332927 held five 49ers and won round 1 in about 8% of simulations, so Bills on
   * top of 49ers would empty that week further. */
  const LIGHT_FLOOR = 0.85, LIGHT_HELD = 2;
  /* The light teams I can still add to in this draft. Every row from one is labelled. */
  function lightOpen(light, mine, bye = {}) {
    const rests = t => (bye[t] || 0) >= 0.5;
    const resting = Object.keys(mine).filter(rests).reduce((a, t) => a + mine[t], 0);
    return new Set(light.map(x => x.team).filter(t => (rests(t) ? resting : mine[t] || 0) < LIGHT_HELD));
  }
  function lightPick(results, key, players, light, mine, bye = {}) {
    const want = lightOpen(light, mine, bye);
    if (!want.size || !results.length || want.has(players[results[0].idx].team)) return null;
    const top = Math.max(...results.map(r => r[key]));
    if (!(top > 0)) return null;
    return results.filter(r => want.has(players[r.idx].team) && r[key] >= LIGHT_FLOOR * top)
      .sort((a, b) => b[key] - a[key])[0] || null;
  }

  /* The "no healthy QB yet" warning (the user, 2026-12-30: "I followed the tool entire time and
   * now I don't have a QB except Drake maye"). A reliable QB is likely to play in January on a
   * team likely to be there. Null once I hold one, or while QB_FEW or more should still be
   * there at my next pick. A warning, never a rule: forcing one from round 7 cost 5% of Nickel
   * winnings (1.5 se) in 64 simulated drafts, PLAYOFF_LAB row 53.
   * make: team -> P(makes the playoffs). left: idx -> P(there at my next pick), or null. */
  const QB_PLAYS = 0.7, QB_IN = 0.7, QB_PPG = 12, QB_FEW = 3;
  function qbWatch(players, adp, roster, taken, make, left) {
    const ok = i => { const p = players[i]; return p.pos === 'QB' && p.avail >= QB_PLAYS && p.dk_ppg >= QB_PPG && make(p.team) >= QB_IN; };
    if (roster.some(ok)) return null;
    const gone = new Set(taken);
    const open = players.map((_, i) => i).filter(i => !gone.has(i) && adp[i] > 0 && ok(i)).sort((a, b) => adp[a] - adp[b]);
    const expect = left ? open.reduce((a, i) => a + left[i], 0) : 0;
    return expect >= QB_FEW ? null : { open, expect, held: roster.filter(i => players[i].pos === 'QB') };
  }

  /* The one row to take, by prize money (the user, 2026-12-30: "the top recommendation should
   * be the top one"). The best row, unless a row within NEAR of it does one of two things:
   * COVER, from round COVER_FROM: all I hold at a position are from one team (or I hold none
   * there), and he plays there for another likely playoff team.
   * LONG SHOT: the best row's team is under LONG_IN to make the playoffs, and he is likely to
   * play for one that will. Such a row can be first on a few lucky postseasons: Jayden Daniels,
   * WAS, led at pick 69 and was 8th to 10th of 10 in eight fresh sets of 4,000.
   * PLAYOFF_LAB rows 55-57. Choosing the near row that reaches the final most often was
   * tested too and is NOT used: it lost on the second set of drafts.
   * results: by prize money. roster: my indexes. make: team -> P(makes the playoffs).
   * Returns { results (the pick first, the rest as they were), cover: {pos, team, n} | null }. */
  const NEAR = 0.9, COVER_FROM = 9, LIKELY = 0.7, LONG_IN = 0.5;
  function pickFirst(results, players, roster, make) {
    if (!results.length) return { results, cover: null };
    const team = x => players[x.idx].team, top = results[0], held = {};
    const near = results.filter(x => x.ev >= NEAR * top.ev && players[x.idx].avail >= LIKELY && make(team(x)) >= LIKELY);
    for (const i of roster) (held[players[i].pos] = held[players[i].pos] || []).push(players[i].team);
    const covers = x => { const h = held[players[x.idx].pos] || []; return new Set(h).size <= 1 && h[0] !== team(x); };
    const fill = roster.length + 1 >= COVER_FROM ? near.find(covers) : null;
    const pick = fill || (make(team(top)) < LONG_IN && near[0]) || top;
    const pos = players[pick.idx].pos, h = held[pos] || [];
    return { results: [pick, ...results.filter(x => x !== pick)], cover: fill ? { pos, team: h[0] || null, n: h.length } : null };
  }

  const api = { pickFirst, qbWatch, lightPick, lightOpen, LIGHT_FLOOR, LIGHT_HELD, noReach, REACH_MAX, stackLean, stackFirst, STACK_LEAN, BOTH_LEAN, PRESETS, CAPS, MAX_POS, canTake, wcPlay, wk1Lineup, rosterCheck, rosterRule, TIE_RATIO, markTies, mergeRuns, survival, CONF_MAX, WC_MIN, parsePayouts, buildField, contestValue, completeBoard, recommend, recommendFocused, seatOfPick, conflicts };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.PlayoffRec = api;
})(typeof window !== 'undefined' ? window : globalThis);
