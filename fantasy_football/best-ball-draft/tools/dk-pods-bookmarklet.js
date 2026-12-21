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
 * Which entries: season-long best ball (draft group 146136) still playing or among
 * the ten that advanced after week 14; see the selection below. If My Contests gives
 * none, it falls back to those ten by id, and says so.
 * UNTESTED against live DK when written (2026-12-21): if anything fails, the alert
 * names the call; a screenshot of it is enough to fix it.
 */
(function () {
  var GT_BESTBALL = 145, PACE = 200, SEASON_DG = '146136';
  // Leaderboards, tried in order. v2/megacontests carried the season pods all year
  // (v1 stalled on week 1: capture-standings.py). A contest it does not know answers
  // 404 SCO126 "Scored contest not found" (the NFL-playoff drafts, 2026-12-21), and
  // then the per-contest boards are tried.
  var LBS = ['https://api.draftkings.com/scores/v2/megacontests/{mid}/leaderboard?format=json&embed=leaderboard',
             'https://api.draftkings.com/scores/v1/leaderboards/{cid}?format=json&embed=leaderboard',
             'https://api.draftkings.com/scores/v2/leaderboards/{cid}?format=json&embed=leaderboard'];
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
    // api.draftkings.com refused a CREDENTIALED read of draftables from the page
    // (2026-12-21, "Failed to fetch" = CORS): an endpoint that answers `*` cannot be
    // read with cookies. dfs' salaries bookmarklet reads it with credentials omitted.
    // So: try with cookies (standings may need them), then without, and say which failed.
    var modes = what.indexOf('draftables') === 0 ? ['omit', 'include'] : ['include', 'omit'], errs = [];
    for (var m = 0; m < modes.length && !r; m++) {
      try {
        r = await fetch(url, { credentials: modes[m], headers: { Accept: 'application/json' } });
      } catch (e) { errs.push(modes[m] + ': ' + (e.message || e)); }
    }
    if (!r) throw new Error(what + ': ' + errs.join(' / ') + ' (blocked by the browser) ' + url.split('?')[0]);
    if (!r.ok) {
      var body = '';
      try { body = (await r.text()).replace(/\s+/g, ' ').slice(0, 200); } catch (e) {}
      throw new Error(what + ': HTTP ' + r.status + ' from ' + url.split('?')[0] + (body ? '\n  body: ' + body : ''));
    }
    return r;
  }
  // The ten entries that finished 1st/2nd after week 14 (data/season/2026/week14.json),
  // as [contest/mega id, entry id, draft group]. Used only when /mycontests yields
  // nothing: on 2026-12-21 the first live click found no best-ball entries there.
  var KNOWN = [['190642220','5145514628'],['190887975','5152877463'],['191847767','5178921421'],
    ['193145794','5206627755'],['193309758','5209844779'],['194173554','5225691006'],
    ['194710643','5235340891'],['194873638','5238223262'],['194887094','5238181698'],
    ['194972440','5239715727']].map(function (k) {
      return { ContestId: k[0], MegaContestId: k[0], UserContestId: k[1], DraftGroupId: SEASON_DG,
               ContestName: 'known entry ' + k[1] + ' (week-14 contest ' + k[0] + ')' };
    });
  var seen = [], bad = 0;
  function diagnose(html) {
    var types = {};
    seen.forEach(function (o) { var k = o.GameTypeId + ' ' + String(o.ContestName || '').slice(0, 30); types[k] = (types[k] || 0) + 1; });
    var title = (html.match(/<title[^>]*>([^<]*)/i) || [])[1] || '?';
    return '\npage: ' + html.length + ' chars, title "' + title.trim().slice(0, 60) + '"'
      + '\n"ContestId" objects: ' + (html.split('{"ContestId":').length - 1) + ' (' + bad + ' unparsed)'
      + '\nlogged-in hints: ' + (/UserContestId|"UserName"|userKey/.test(html) ? 'yes' : 'none')
      + '\nmyContests here: ' + (location.pathname.indexOf('mycontests') >= 0 ? 'yes' : 'no')
      + '\ngame types: ' + (Object.keys(types).slice(0, 6).map(function (k) { return k + ' x' + types[k]; }).join(' | ') || 'none');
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
        seen.push(o);
        // 145 was every regular-season pod. The playoff pods were never captured
        // before 2026-12-21 and may carry another game type, so the name counts too.
        if (o.UserContestId && (o.GameTypeId === GT_BESTBALL || /best ?ball/i.test(o.ContestName || '')))
          found[o.UserContestId] = o;
      } catch (e) { idx = i + 13; bad++; }
    }
    return Object.keys(found).map(function (k) { return found[k]; });
  }
  (async function () {
    try {
      if (!/(^|\.)draftkings\.com$/.test(location.hostname)) throw new Error('open www.draftkings.com first, logged in');
      say('reading My Contests...');
      var html = '', all = [], diag = '';
      try {
        html = await (await get('https://www.draftkings.com/mycontests', '/mycontests')).text();
        all = entriesFromHtml(html);
      } catch (e) { diag = e.message; }
      if (!all.length && location.pathname.indexOf('mycontests') >= 0) {
        // The fetched copy can differ from the page in front of the user; try that too.
        html = document.documentElement.innerHTML;
        all = entriesFromHtml(html);
      }
      if (!all.length) diag = (diag || '/mycontests: no best-ball entries') + diagnose(html)
        + '\n  start: ' + html.replace(/\s+/g, ' ').slice(0, 200);
      // Which entries. NOT "started recently": on 2026-12-21 that picked the NFL-PLAYOFF
      // best-ball drafts (draft group 146156, drafted mid-December, not scored until
      // January -- every board 404'd). The season-long entries are draft group 146136;
      // of those, take the ones still playing (time remaining) or one of the ten that
      // advanced after week 14. Every season entry's My Contests row goes in the file,
      // so the week-15 pod can be found from it if this guesses wrong.
      var KNOWN_E = {}, KNOWN_C = {};
      KNOWN.forEach(function (k) { KNOWN_E[k.UserContestId] = 1; KNOWN_C[k.ContestId] = 1; });
      var season = all.filter(function (o) { return String(o.DraftGroupId) === SEASON_DG; });
      var picked = season.filter(function (o) {
        return Number(o.TimeRemaining) > 0 || KNOWN_E[String(o.UserContestId)] || KNOWN_C[String(o.ContestId)];
      });
      if (picked.length > 15) {
        // Eliminated entries may still show time remaining (the season contest runs to
        // week 17). Thirteen calls apiece across 81 is too many: keep the week-15 pods
        // (contests started this month) and the known ten.
        var dec = Date.parse('2026-12-01');
        picked = picked.filter(function (o) {
          return Date.parse(o.ContestStartDate) >= dec || KNOWN_E[String(o.UserContestId)];
        }).slice(0, 15);
      }
      var how = season.length + ' season entries on My Contests (dg ' + SEASON_DG + '), ' + picked.length
        + ' live or known; skipped ' + (all.length - season.length) + ' in other draft groups';
      if (!picked.length) {
        // Logged out, DK still serves My Contests -- with no contests in it. Or the
        // page is rendered client-side now. Either way, go by the known entries.
        picked = KNOWN;
        how += '; FALLBACK to the 10 known entries';
      }

      var draftables = {}, errors = [];
      var dgs = Array.from(new Set(picked.map(function (o) { return String(o.DraftGroupId); })));
      for (var g = 0; g < dgs.length; g++) {
        say('players for draft group ' + dgs[g] + '...');
        // Optional: positions and teams. Without them the Mac report names players
        // off the scorecards and its own crosswalk, so a failure here is a warning.
        try {
          var body = await (await get(DR.replace('{dg}', dgs[g]), 'draftables ' + dgs[g])).json();
          (body.draftables || []).forEach(function (d) {
            draftables[d.draftableId] = { playerId: d.playerId, name: d.displayName, pos: d.position,
                                          team: d.teamAbbreviation, dg: dgs[g] };
          });
        } catch (e) { errors.push(e.message + ' (continuing: players named from the lineups)'); }
        await sleep(PACE);
      }

      var pods = [], teams = 0;
      for (var n = 0; n < picked.length; n++) {
        var o = picked[n], mid = o.MegaContestId || o.ContestId, dg = String(o.DraftGroupId);
        say('pod ' + (n + 1) + '/' + picked.length + ': ' + (o.ContestName || o.ContestId));
        var pod = { contest_id: String(o.ContestId), entry_id: String(o.UserContestId), mega_contest_id: String(mid),
                    draft_group_id: dg, contest: o.ContestName, rank: o.ResultsRank, points: o.PlayerPoints,
                    time_remaining: o.TimeRemaining, entrants: o.NumberOfEntrants, round: o.MegaContestRoundNumber,
                    advance: (o.LastWinningMegaEntry || {}).Rank, mycontests: o, leaderboard: [], rosters: {} };
        var lbErrs = [];
        for (var L = 0; L < LBS.length && !pod.leaderboard.length; L++) {
          var lbUrl = LBS[L].replace('{mid}', mid).replace('{cid}', o.ContestId);
          try {
            var lb = await (await get(lbUrl, 'leaderboard ' + o.ContestId)).json();
            pod.leaderboard = lb.leaderboard || [];
            pod.leaderboard_url = lbUrl.split('?')[0];
            pod.leaderboard_raw_keys = Object.keys(lb);
            if (!pod.leaderboard.length) lbErrs.push(lbUrl.split('?')[0] + ': 0 rows, keys ' + Object.keys(lb).join(','));
          } catch (e) { lbErrs.push(e.message.slice(0, 160)); }
          await sleep(PACE);
        }
        if (!pod.leaderboard.length) errors.push('no leaderboard for ' + o.ContestId + ':\n  ' + lbErrs.join('\n  '));
        try {
          if (!pod.leaderboard.some(function (r) { return String(r.megaEntryKey || r.entryKey) === pod.entry_id; }))
            errors.push('leaderboard ' + mid + ': my entry ' + pod.entry_id + ' is not on it (' + pod.leaderboard.length + ' rows)');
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
      var out = { source: 'dk-pods-bookmarklet', saved_at: Date.now() / 1000, selection: how, diagnostics: diag,
                  best_ball_entries: all.length, season_entries: season, draftables: draftables, pods: pods, errors: errors };
      var stamp = new Date().toISOString().slice(0, 16).replace(/[-:T]/g, '');
      var a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([JSON.stringify(out)], { type: 'application/json' }));
      a.download = 'dk-pods-' + stamp + '.json';
      document.body.appendChild(a); a.click(); a.remove();
      if (!teams) { say('FAILED, but saved ' + a.download + ' for Claude.\nNo team rosters captured (' + how + ').\n'
        + errors.slice(0, 2).join('\n') + '\n\nScreenshot this for Claude. Click to close.'); return; }
      say('Saved ' + a.download + '\n' + pods.length + ' pods, ' + teams + ' team rosters\n(' + how + ')'
          + (errors.length ? '\n' + errors.length + ' error(s): ' + errors.slice(0, 3).join('; ') : '')
          + (diag && picked === KNOWN ? '\n\nMy Contests: ' + diag : '')
          + '\n\nClick this box to close.');
    } catch (err) {
      say('FAILED: ' + (err.message || err) + '\n\nScreenshot this for Claude. Click to close.');
    }
  })();
})();
