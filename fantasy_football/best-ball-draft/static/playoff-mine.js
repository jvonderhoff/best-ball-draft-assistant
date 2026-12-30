/* My real DK playoff drafts, shared by /playoff (exposure chips, Build around,
 * the tie-break) and /playoff/teams (the rosters and their scores). One copy, so
 * the two pages cannot disagree about which seat a pick belongs to or which
 * preset a contest uses. Needs PlayoffRec (recommender-playoff.js) loaded first. */
(function (root) {
  'use strict';
  const SEATS = 6;
  async function load() {
    const r = await fetch('/api/playoff/drafts');
    const d = await r.json();
    if (!r.ok) throw new Error(d.error || ('HTTP ' + r.status));
    return d;
  }
  // The contest's preset from its DK name ("$400K Play-Action" -> play-action);
  // null when none matches, and the row then says it used the page's preset.
  function presetFor(d) {
    const c = String(d.contest || '').toLowerCase();
    if (!c) return null;
    for (const [k, f] of Object.entries(root.PlayoffRec.PRESETS)) {
      const word = f.label.split('·')[0].replace(/^\$[\d.]+[KM]?\s*/i, '').trim().toLowerCase();
      if (word && c.includes(word)) return k;
    }
    return null;
  }
  // Seat rosters as player indexes. A pick the export does not know is dropped,
  // and counted when it is mine, so the row can say so.
  function rosters(ctx, d) {
    const byGsis = new Map(ctx.players.map((p, i) => [p.gsis_id, i]));
    const rs = Array.from({ length: SEATS }, () => []);
    const me = d.my_position - 1;
    let missing = 0;
    for (const p of d.picks) {
      const i = p.gsis_id ? byGsis.get(p.gsis_id) : undefined;
      const seat = root.PlayoffRec.seatOfPick(p.pick_number, SEATS);
      if (i === undefined) { if (seat === me) missing++; continue; }
      rs[seat].push(i);
    }
    return { rs, me, missing };
  }
  // Across my drafts: {team: drafts with any of his players}, {player: drafts}.
  function exposure(ctx, drafts) {
    const P = ctx.players, teams = {}, players = {};
    for (const d of drafts) {
      const { rs, me } = rosters(ctx, d);
      const mine = rs[me] || [];
      for (const t of new Set(mine.map(i => P[i].team))) teams[t] = (teams[t] || 0) + 1;
      for (const i of mine) players[P[i].name] = (players[P[i].name] || 0) + 1;
    }
    return { teams, players };
  }
  /* Teams my drafts are light on (the user, 2026-12-30: "help me add where I'm lightest"):
   * at least LIGHT_SB to play in the Super Bowl, and under LIGHT_SHARE of the players per
   * roster that the opponents in the same rooms hold. [{team, mine, room}], likeliest first.
   * reach: the bracket's {team: {SB}}. Both limits are judgements. */
  const LIGHT_SB = 0.10, LIGHT_SHARE = 0.75, LIGHT_MIN = 5;
  function perTeam(ctx, drafts) {
    const mine = {}, room = {}, n = drafts.length;
    for (const d of drafts) {
      const { rs, me } = rosters(ctx, d);
      rs.forEach((r, s) => { const c = s === me ? mine : room; for (const i of r) { const t = ctx.players[i].team; c[t] = (c[t] || 0) + 1; } });
    }
    return Object.keys({ ...mine, ...room })
      .map(t => ({ team: t, mine: (mine[t] || 0) / n, room: (room[t] || 0) / n / (SEATS - 1) }));
  }
  const isLight = (x, reach) => (reach[x.team] || {}).SB >= LIGHT_SB && x.mine < LIGHT_SHARE * x.room;
  const bySB = reach => (a, b) => ((reach[b.team] || {}).SB || 0) - ((reach[a.team] || {}).SB || 0);
  function lightTeams(ctx, drafts, reach) {
    if (drafts.length < LIGHT_MIN) return [];
    return perTeam(ctx, drafts).filter(x => isLight(x, reach)).sort(bySB(reach));
  }
  /* Every team as too much, not enough or about right, for /playoff/teams (the user,
   * 2026-12-30: "easy way for me to see which teams I've drafted to much and which teams not
   * enough"). Not enough is exactly the ◇ light team rule. Too much is HEAVY_SHARE times the
   * opponents' players and at least HEAVY_MORE more per draft. few: also under the
   * opponents, but unlikely to reach the Super Bowl. The limits are judgements. */
  const HEAVY_SHARE = 1 / LIGHT_SHARE, HEAVY_MORE = 0.3;
  function balance(ctx, drafts, reach) {
    if (drafts.length < LIGHT_MIN) return null;
    const out = { heavy: [], light: [], even: [], few: [] };
    for (const x of perTeam(ctx, drafts)) {
      const k = isLight(x, reach) ? 'light'
        : x.mine >= HEAVY_SHARE * x.room && x.mine - x.room >= HEAVY_MORE ? 'heavy'
        : x.mine < LIGHT_SHARE * x.room ? 'few' : 'even';
      out[k].push(x);
    }
    out.heavy.sort((a, b) => (b.mine - b.room) - (a.mine - a.room));
    for (const k of ['light', 'even', 'few']) out[k].sort(bySB(reach));
    return out;
  }
  root.PlayoffMine = { SEATS, load, presetFor, rosters, exposure, lightTeams, balance };
})(typeof self !== 'undefined' ? self : this);
