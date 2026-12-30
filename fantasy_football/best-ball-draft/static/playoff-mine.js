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
  function lightTeams(ctx, drafts, reach) {
    if (drafts.length < LIGHT_MIN) return [];
    const mine = {}, room = {};
    for (const d of drafts) {
      const { rs, me } = rosters(ctx, d);
      rs.forEach((r, s) => { const n = s === me ? mine : room; for (const i of r) { const t = ctx.players[i].team; n[t] = (n[t] || 0) + 1; } });
    }
    const n = drafts.length;
    return Object.keys(reach).filter(t => reach[t].SB >= LIGHT_SB)
      .map(t => ({ team: t, mine: (mine[t] || 0) / n, room: (room[t] || 0) / n / (SEATS - 1) }))
      .filter(x => x.mine < LIGHT_SHARE * x.room)
      .sort((a, b) => reach[b.team].SB - reach[a.team].SB);
  }
  root.PlayoffMine = { SEATS, load, presetFor, rosters, exposure, lightTeams };
})(typeof self !== 'undefined' ? self : this);
