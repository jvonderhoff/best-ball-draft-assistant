/* Strategies ("arms") for tools/playoff-lab.js. One arm = one way of choosing my pick.
 *
 * Add a theory HERE, not in the engine. An arm is a factory `(param) => spec`:
 *   rec:   extra options for Rec.recommend (completions, candidates, room, ...).
 *   allow: (i, st) => bool, a rule on which players may be offered.
 *   rank:  (res, st) => res re-ordered; res[0] is taken. Default: the tool's order.
 *   key:   REQUIRED when rec or allow is set — names the recommend() inputs, so the
 *          lab's cache never hands one arm another arm's results. Arms that only
 *          re-rank share the control's recommend() calls, which is what makes a
 *          multi-arm run cheap: every arm makes the same picks until they diverge.
 * st = { ctx, P, adp, format, me, rosters, taken, pick, round, mine } where
 * mine[team] = how many of that team are already on my roster.
 *
 * Every arm here is HARNESS ONLY. The page ranks by P(final); nothing in this file
 * reaches it. The results ledger is docs/PLAYOFF_LAB.md — read it before adding an
 * arm, because several of these ideas have already been measured and lost.
 */
'use strict';

const byScore = (res, f) => res.slice().sort((a, b) => f(b) - f(a));

module.exports = {
  // The page's own pick: the top row by P(reach the final).
  control: () => ({}),

  // pFinal x (1 + b x teammates already mine). LOST 2026-11-27 (STATUS): bigger
  // stacks, reach-final down, win-final flat. Kept as a known-loser control.
  stack: (b = 0.1) => ({
    rank: (res, st) => byScore(res, r => r.pFinal * (1 + b * (st.mine[st.P[r.idx].team] || 0))),
  }),

  // Lean toward winning the final: pFinal^(1-a) x pWin^a. a = 1 ranks on pWin alone.
  // (Ranking by expected winnings — nearly all first place — LOST 2026-11-27.)
  win: (a = 0.25) => ({
    rank: res => byScore(res, r => Math.pow(Math.max(r.pFinal, 1e-12), 1 - a) * Math.pow(Math.max(r.pWin, 1e-12), a)),
  }),

  // From round R on, rank by P(win the final) instead of P(reach it).
  latewin: (R = 10) => ({
    rank: (res, st) => st.round >= R ? byScore(res, r => r.pWin) : res,
  }),

  // More simulated drafts per candidate (the page uses 24).
  compute: (M = 48) => ({ key: 'M' + M, rec: { completions: M } }),

  // At most N QBs on my roster.
  qbcap: (N = 1) => ({
    key: 'qbcap' + N,
    allow: (i, st) => st.P[i].pos !== 'QB' || st.rosters[st.me].filter(j => st.P[j].pos === 'QB').length < N,
  }),

  // Leverage (ledger 15): favour teams the OTHER seats have drafted least so far.
  // "Least" is against what an ADP room would hold by now — raw counts alone would
  // just favour bad teams, which pFinal already marks down. For team t:
  //   e_t = 5/6 x (t's players among the top taken.length by ADP), o_t = t's players
  //   on the other five rosters; score = pFinal x max(0, 1 + b x (e_t - o_t)).
  lev: (b = 0.1) => ({
    rank: (res, st) => {
      const exp = {}, got = {};
      const byAdp = st.P.map((p, i) => i).filter(i => st.adp[i] > 0).sort((x, y) => st.adp[x] - st.adp[y]);
      for (const i of byAdp.slice(0, st.taken.length)) exp[st.P[i].team] = (exp[st.P[i].team] || 0) + 5 / 6;
      st.rosters.forEach((r, s) => { if (s !== st.me) for (const i of r) got[st.P[i].team] = (got[st.P[i].team] || 0) + 1; });
      return byScore(res, r => { const t = st.P[r.idx].team; return r.pFinal * Math.max(0, 1 + b * ((exp[t] || 0) - (got[t] || 0))); });
    },
  }),

  // Bring-back (ledger 16): once I hold 2+ of one team (my main team, most players;
  // ties to the likelier Super Bowl team), favour the team it most often meets in
  // the Super Bowl: their players' pFinal x (1 + b).
  bring: (b = 0.15) => ({
    rank: (res, st) => {
      const { pair, pSB } = sbOdds(st.ctx);
      const main = mainTeam(st, pSB);
      if (!main || st.mine[main] < 2) return res;
      const opp = Object.entries(pair[main] || {}).sort((x, y) => y[1] - x[1])[0];
      if (!opp) return res;
      return byScore(res, r => r.pFinal * (st.P[r.idx].team === opp[0] ? 1 + b : 1));
    },
  }),

  // Commit early (ledger 17): from round 3, my main team (most players; ties to the
  // likelier Super Bowl team) is fixed, Build-around style: take its best player
  // whenever his pFinal is within a fraction m of the top row; otherwise the top row.
  commit: (m = 0.1) => {
    let fixed = null;                                             // set at my round-3 pick
    return {
      rank: (res, st) => {
        if (st.round < 3) { fixed = null; return res; }           // rounds 1-2 of every draft reset it
        if (!fixed) fixed = mainTeam(st, sbOdds(st.ctx).pSB);
        const best = res.filter(r => st.P[r.idx].team === fixed).sort((x, y) => y.pFinal - x.pFinal)[0];
        if (!best || best.pFinal < (1 - m) * res[0].pFinal) return res;
        return [best, ...res.filter(r => r !== best)];
      },
    };
  },

  // Value picks as a stacker (ledger 18): in recommend()'s simulated drafts my own
  // later picks stack (Sim.stackBonus at style s; the room's stackers use 6), so a QB
  // whose teammates are still on the board is worth what stacking him would make him.
  // Unlike `stack` (LOST), it re-ranks nothing after the fact: it changes the question.
  mestack: (s = 6) => ({ key: 'mestack' + s, rec: { meStyle: s } }),

  // QB2 not before round R (ledger 19): the first QB any time, a second only from
  // round R. The page takes QB2 in rounds 2-3 on many boards; never a 2nd QB LOST.
  qb2late: (R = 5) => ({
    key: 'qb2late' + R,
    allow: (i, st) => st.P[i].pos !== 'QB' || st.round >= R
      || st.rosters[st.me].every(j => st.P[j].pos !== 'QB'),
  }),

  // Wider candidate list (ledger 20): recommend() scores only the C players nearest
  // ADP (the page uses 20). Replaying seeds 560-569, 22 of 120 control picks came
  // from ADP ranks 14-19 of the 20, mostly in rounds 9-12: the cut binds late.
  // Bye boost (ledger 22, 2026-12-13): pFinal x (1 + b x P(his team has a bye)).
  // 2016-25 January brackets expected 10.2 Super Bowl trips from bye teams and 14
  // happened. P(bye) = share of the simulated seasons with the team as a 1 seed
  // (mid-season files), or its real seed (January files).
  byeboost: (b = 0.5) => {
    const cache = new WeakMap();
    const pBye = ctx => {
      if (cache.has(ctx)) return cache.get(ctx);
      const out = {}, ss = ctx.seasons ? ctx.seasons.map(x => x.seeds) : [ctx.seeds];
      for (const sd of ss) for (const c of ['AFC', 'NFC']) out[sd[c][0]] = (out[sd[c][0]] || 0) + 1 / ss.length;
      cache.set(ctx, out);
      return out;
    };
    return { rank: (res, st) => { const pb = pBye(st.ctx); return byScore(res, r => r.pFinal * (1 + b * (pb[st.P[r.idx].team] || 0))); } };
  },
  cands: (C = 40) => ({ key: 'cands' + C, rec: { candidates: C } }),

  // Four teams only (ledger 25, the user's theory 2026-11-29): my roster draws from
  // at most N teams, N/2 per conference, so if they all reach the conference games
  // every player is still scoring. Players of teams already mine are always allowed,
  // even past the ADP cut (recommend() sorts the allowed pool by ADP, so they become
  // candidates) — that reach is the theory's cost and is meant to be measured. If no
  // player of my teams can legally be taken (DK minimums, all gone), anyone may be:
  // an empty candidate list would crash the draft rather than test the idea.
  teams: (N = 4) => {
    const Rec = require('../static/recommender-playoff.js');
    const left = new WeakMap();                                   // per pick: any of my teams' players left?
    return {
      key: 'teams' + N,
      allow: (i, st) => {
        const mineT = Object.keys(st.mine), t = st.P[i].team, conf = st.ctx.conf;
        if (st.mine[t]) return true;
        if (mineT.length < N && mineT.filter(x => conf[x] === conf[t]).length < N / 2) return true;
        if (!left.has(st)) {
          const tk = new Set(st.taken);
          left.set(st, st.P.some((p, j) => st.mine[p.team] && !tk.has(j) && st.adp[j] > 0 && p.avail
            && Rec.canTake(st.ctx, st.format, st.rosters[st.me], j)));
        }
        return !left.get(st);
      },
    };
  },

  // Round-1 tie-break (ledger 21): among rows with pFinal >= t x the top row (an
  // order that is mostly completion noise, PLAYOFF_DESIGN §10), take the one most
  // likely to win the group round. pR1 is common enough to be measured well, and
  // across tool rosters it tracks pFinal (corr 0.56-0.74). Opposite of `win`.
  r1tie: (t = 0.9) => ({
    rank: res => {
      const best = res.filter(r => r.pFinal >= t * res[0].pFinal).sort((a, b) => b.pR[0] - a.pR[0])[0];
      return [best, ...res.filter(r => r !== best)];
    },
  }),

  // Bye tie-break (ledger 31, 2026-12-22): among rows with pFinal >= t x the top row,
  // take the one whose team is likeliest to have the bye; no bye edge keeps the tool's
  // order. Row 22's hindsight (bye teams: 14 Super Bowl trips vs 10.2 expected) lost
  // as a multiplier because it bought the final with sure round-1 losses on EVERY
  // pick; a tie-break only moves picks the tool cannot tell apart (row 21's band).
  byetie: (t = 0.95) => ({
    rank: (res, st) => {
      const pb = pByeOf(st.ctx), b = r => pb[st.P[r.idx].team] || 0;
      const best = res.filter(r => r.pFinal >= t * res[0].pFinal).reduce((x, r) => b(r) > b(x) ? r : x, res[0]);
      return [best, ...res.filter(r => r !== best)];
    },
  }),

  // Spread tie-break (ledger 34, 2026-12-23; NO EFFECT on real postseasons, every
  // number under 0.5 se, ~150 of 1,440 picks moved): among rows with pFinal >= t x the top row,
  // take the one whose team I hold FEWEST of; equal counts keep the tool's order. Row
  // 23: on real November seasons the tool turns round 2 into the final at half the
  // bots' rate (12.1% vs 23.3%), as if the model is too sure of the teams it stacks;
  // row 9's stack bonus lost on reach-final. This leans the other way, but only inside
  // the band the tool cannot tell apart (rows 21, 31), never as a multiplier.
  spreadtie: (t = 0.95) => ({
    rank: (res, st) => {
      const n = r => st.mine[st.P[r.idx].team] || 0;
      const best = res.filter(r => r.pFinal >= t * res[0].pFinal).reduce((x, r) => n(r) < n(x) ? r : x, res[0]);
      return [best, ...res.filter(r => r !== best)];
    },
  }),
};

// P(team is a 1 seed): share of the simulated seasons (mid-season files) or the real
// seed (January files). Same reading as byeboost.
const BYE = new WeakMap();
function pByeOf(ctx) {
  if (BYE.has(ctx)) return BYE.get(ctx);
  const out = {}, ss = ctx.seasons ? ctx.seasons.map(x => x.seeds) : [ctx.seeds];
  for (const sd of ss) for (const c of ['AFC', 'NFC']) out[sd[c][0]] = (out[sd[c][0]] || 0) + 1 / ss.length;
  BYE.set(ctx, out);
  return out;
}

// Super Bowl odds from 4,000 simulated brackets (own stream; only team odds are read).
const SB = new WeakMap();
function sbOdds(ctx) {
  if (SB.has(ctx)) return SB.get(ctx);
  const Sim = require('../static/playoff-sim.js');
  const n = 4000, rng = Sim.mulberry32(4242), pair = {}, pSB = {};
  for (let w = 0; w < n; w++) {
    const [a, b] = Sim.simulateBracket(ctx, rng, w).SB[0];
    for (const [x, y] of [[a, b], [b, a]]) {
      pSB[x] = (pSB[x] || 0) + 1 / n;
      (pair[x] = pair[x] || {})[y] = (pair[x][y] || 0) + 1 / n;
    }
  }
  const out = { pair, pSB };
  SB.set(ctx, out);
  return out;
}

// My main team: most players on my roster, ties to the likelier Super Bowl team.
function mainTeam(st, pSB) {
  const t = Object.keys(st.mine).sort((x, y) => st.mine[y] - st.mine[x] || (pSB[y] || 0) - (pSB[x] || 0))[0];
  return t || null;
}
