/* DK best-ball pods capture: a bookmarklet, clicked on www.draftkings.com while LOGGED IN.
 *
 * Why it exists: since 2026-12-15 DraftKings' Akamai layer 403s every scripted request
 * from this Mac, and draftkings.com is blocked in both browsers Claude can drive. The
 * user's own tab can still read what DK's pages read. This fetches, for each live
 * best-ball playoff pod on the account, the pod leaderboard and every pod team's
 * 20-man roster, and saves it all to Downloads for
 *
 *     .venv/bin/python tools/pods-report.py          # reads the newest dk-pods-*.json
 *
 * READ-ONLY: GET requests only, never on a timer, one pass per click. The endpoints
 * are capture-standings.py's (mycontests, megacontest leaderboard, entry scorecard,
 * draftables). Calls: 1 + 1 per draft group + per pod (1 + one per team), ~130 for
 * ten 12-team pods, paced 200 ms -- about 30 s.
 *
 * Which entries: best-ball entries whose contest started in the last 10 days (the
 * playoff pods are NEW contests -- STATUS.md, prepared 2026-12-20). If none did, it
 * falls back to every best-ball entry still showing time remaining, and says so.
 * UNTESTED against live DK when written (2026-12-21): if anything fails, the alert
 * names the call; a screenshot of it is enough to fix it.
 */
(function () {
  var GT_BESTBALL = 145, PACE = 200, RECENT_DAYS = 10;
  var LB = 'https://api.draftkings.com/scores/v2/megacontests/{mid}/leaderboard?format=json&embed=leaderboard';
  var SC = 'https://api.draftkings.com/scores/v2/entries/{dg}/{eid}?format=json&embed=roster';
  var DR = 'https://api.draftkings.com/draftgroups/v1/draftgroups/{dg}/draftables?format=json';
  var box;
  function say(msg) {
    if (!box) {
      box = document.createElement('div');
      box.style.cssText = 'position:fixed;top:12px;right:12px;z-index:2147483647;background:#111;color:#fff;'
        + 'font:13px/1.4 -apple-system,system-ui,sans-serif;padding:12px 14px;border-radius:8px;'
        + 'max-width:380px;white-space:pre-wrap;box-shadow:0 4px 20px rgba(0,0,0,.4)';
      box.onclick = function () { box.remove(); };
      document.body.appendChild(box);
    }
    box.textContent = 'DK pods capture\n' + msg;
  }
  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
  async function get(url, what) {
    var r;
    try {
      r = await fetch(url, { credentials: 'include', headers: { Accept: 'application/json' } });
    } catch (e) { throw new Error(what + ': ' + (e.message || e) + ' (blocked by the browser?)'); }
    if (!r.ok) throw new Error(what + ': HTTP ' + r.status);
    return r;
  }
  function entriesFromHtml(html) {
    var found = {}, idx = 0;
    while (true) {
      var i = html.indexOf('{"ContestId":', idx);
      if (i < 0) break;
      // Walk to the matching brace; the objects are JSON embedded in a script tag.
      var depth = 0, j = i, inStr = false, esc = false;
      for (; j < html.length; j++) {
        var c = html[j];
        if (inStr) { if (esc) esc = false; else if (c === '\\') esc = true; else if (c === '"') inStr = false; continue; }
        if (c === '"') inStr = true; else if (c === '{') depth++; else if (c === '}') { depth--; if (!depth) break; }
      }
      idx = j + 1;
      try {
        var o = JSON.parse(html.slice(i, j + 1));
        if (o.GameTypeId === GT_BESTBALL && o.UserContestId) found[o.UserContestId] = o;
      } catch (e) { idx = i + 13; }
    }
    return Object.keys(found).map(function (k) { return found[k]; });
  }
  (async function () {
    try {
      if (!/(^|\.)draftkings\.com$/.test(location.hostname)) throw new Error('open www.draftkings.com first, logged in');
      say('reading My Contests...');
      var html = await (await get('https://www.draftkings.com/mycontests', '/mycontests')).text();
      var all = entriesFromHtml(html);
      // Logged out, DK still serves this page -- just with no contests in it.
      if (!all.length) throw new Error('/mycontests lists no best-ball entries. Log in to DraftKings in this browser and click again.');
      var cutoff = Date.now() - RECENT_DAYS * 864e5;
      var picked = all.filter(function (o) { return Date.parse(o.ContestStartDate) >= cutoff; }), how = 'started in the last ' + RECENT_DAYS + ' days';
      if (!picked.length) {
        picked = all.filter(function (o) { return Number(o.TimeRemaining) > 0; });
        how = 'FALLBACK: no recent contest, took every entry with time remaining';
      }
      if (!picked.length) throw new Error(all.length + ' best-ball entries, none recent or live');

      var draftables = {};
      var dgs = Array.from(new Set(picked.map(function (o) { return String(o.DraftGroupId); })));
      for (var g = 0; g < dgs.length; g++) {
        say('players for draft group ' + dgs[g] + '...');
        var body = await (await get(DR.replace('{dg}', dgs[g]), 'draftables ' + dgs[g])).json();
        (body.draftables || []).forEach(function (d) {
          draftables[d.draftableId] = { playerId: d.playerId, name: d.displayName, pos: d.position,
                                        team: d.teamAbbreviation, dg: dgs[g] };
        });
        await sleep(PACE);
      }

      var pods = [], errors = [], teams = 0;
      for (var n = 0; n < picked.length; n++) {
        var o = picked[n], mid = o.MegaContestId || o.ContestId, dg = String(o.DraftGroupId);
        say('pod ' + (n + 1) + '/' + picked.length + ': ' + (o.ContestName || o.ContestId));
        var pod = { contest_id: String(o.ContestId), entry_id: String(o.UserContestId), mega_contest_id: String(mid),
                    draft_group_id: dg, contest: o.ContestName, rank: o.ResultsRank, points: o.PlayerPoints,
                    time_remaining: o.TimeRemaining, entrants: o.NumberOfEntrants, round: o.MegaContestRoundNumber,
                    advance: (o.LastWinningMegaEntry || {}).Rank, mycontests: o, leaderboard: [], rosters: {} };
        try {
          var lb = await (await get(LB.replace('{mid}', mid), 'leaderboard ' + mid)).json();
          pod.leaderboard = lb.leaderboard || [];
          pod.leaderboard_raw_keys = Object.keys(lb);
        } catch (e) { errors.push(e.message); }
        await sleep(PACE);
        for (var t = 0; t < pod.leaderboard.length; t++) {
          var row = pod.leaderboard[t], eid = row.megaEntryKey || row.entryKey;
          if (!eid) continue;
          try {
            var sc = await (await get(SC.replace('{dg}', dg).replace('{eid}', eid), 'roster ' + eid)).json();
            pod.rosters[eid] = (sc.entries || [])[0] || null;
            teams++;
          } catch (e) { errors.push(e.message); }
          await sleep(PACE);
        }
        pods.push(pod);
      }
      var out = { source: 'dk-pods-bookmarklet', saved_at: Date.now() / 1000, selection: how,
                  best_ball_entries: all.length, draftables: draftables, pods: pods, errors: errors };
      var stamp = new Date().toISOString().slice(0, 16).replace(/[-:T]/g, '');
      var a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([JSON.stringify(out)], { type: 'application/json' }));
      a.download = 'dk-pods-' + stamp + '.json';
      document.body.appendChild(a); a.click(); a.remove();
      say('Saved ' + a.download + '\n' + pods.length + ' pods, ' + teams + ' team rosters\n(' + how + ')'
          + (errors.length ? '\n' + errors.length + ' error(s): ' + errors.slice(0, 3).join('; ') : '')
          + '\n\nClick this box to close.');
    } catch (err) {
      say('FAILED: ' + (err.message || err) + '\n\nScreenshot this for Claude. Click to close.');
    }
  })();
})();
