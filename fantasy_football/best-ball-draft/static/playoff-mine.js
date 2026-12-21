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
  root.PlayoffMine = { SEATS, load, presetFor, rosters, exposure };
})(typeof self !== 'undefined' ? self : this);
