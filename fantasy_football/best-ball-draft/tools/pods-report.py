#!/usr/bin/env python3
"""Who can still catch me? Reads a dk-pods-*.json from tools/dk-pods-bookmarklet.js.

    .venv/bin/python tools/pods-report.py                  # newest ~/Downloads/dk-pods-*.json
    .venv/bin/python tools/pods-report.py FILE [--advance 2] [--sleeper]

For each of my live playoff pods: my rank, the advance line, and for every team that
can still cross it (either way), which of its players are still to play and how many
DK points each would need, ALONE, to close the gap — in best-ball maths, where a
player adds only what he scores above the counted starter he would push out.

── Where the player points come from ────────────────────────────────────────────

DK's own scorecard, IF it reconciles: the best lineup off its player scores must
equal the leaderboard total for most teams. In 2026 the scorecard sat frozen on
week 1 for weeks (STATUS 2026-09-22) and would then describe a different week with
total confidence. If it does not reconcile, the week's points come from Sleeper's
live box scores scored by DK's rules (checked on week 14: 378 of 379 players matched
DK to the cent), and the report says which source it used.

Read-only: it reads the file, store.db, games.csv and (only with Sleeper as the
source) one public Sleeper request. It writes nothing.
"""
from __future__ import annotations

import argparse
import csv
import glob
import json
import os
import sqlite3
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FF = ROOT.parent
sys.path.insert(0, str(ROOT / 'app' / 'data'))
import names  # noqa: E402

STORE = FF / 'projections' / 'data' / 'store.db'
GAMES = FF / 'projections' / 'data' / 'nflverse' / 'games.csv'
SLEEPER = 'https://api.sleeper.app/v1/stats/nfl/regular/{season}/{week}'
LINEUP = (('QB', 1), ('RB', 2), ('WR', 3), ('TE', 1))
FLEX_FROM = ('RB', 'WR', 'TE')
OVER = ('CompetitionOver', 'ScoresOfficial', 'Final')
# What a player must score alone to close a gap is searched up to here; above it the
# answer is "not with one player".
MAX_ALONE = 60.0


def best_total(roster):
    """roster: [(pos, pts)] -> best-ball total: QB, 2 RB, 3 WR, TE, FLEX from RB/WR/TE."""
    by = {}
    for pos, pts in roster:
        by.setdefault(pos, []).append(pts)
    tot, left = 0.0, []
    for pos, n in LINEUP:
        xs = sorted(by.get(pos, []), reverse=True)
        tot += sum(xs[:n])
        if pos in FLEX_FROM:
            left += xs[n:]
    return tot + (max(left) if left else 0.0)


def needed_alone(roster, i, gap):
    """Smallest score for player i (others fixed) that adds >= gap. None if > MAX_ALONE."""
    base = best_total(roster)
    if gap <= 0:
        return 0.0
    pos, cur = roster[i]
    s = cur
    while s <= MAX_ALONE:
        r = list(roster)
        r[i] = (pos, s)
        if best_total(r) - base >= gap - 1e-9:
            return round(s - cur, 1)   # more points from here
        s += 0.1
    return None


def dk_points(s):
    g = lambda k: float(s.get(k) or 0)
    p = g('pass_yd') * .04 + g('pass_td') * 4 - g('pass_int') + (3 if g('pass_yd') >= 300 else 0)
    p += g('rush_yd') * .1 + g('rush_td') * 6 + (3 if g('rush_yd') >= 100 else 0)
    p += g('rec') + g('rec_yd') * .1 + g('rec_td') * 6 + (3 if g('rec_yd') >= 100 else 0)
    p += 2 * (g('pass_2pt') + g('rush_2pt') + g('rec_2pt')) - g('fum_lost')
    p += 6 * (g('kr_td') + g('pr_td') + g('fum_rec_td'))
    return round(p, 2)


def week_games(now_iso):
    """{team: final?} for the NFL week containing now, from nflverse games.csv."""
    rows = list(csv.DictReader(open(GAMES)))
    today = now_iso[:10]
    # The week is the one whose games straddle today: the latest week with a game on
    # or before today.
    past = [r for r in rows if r['gameday'] <= today and r['game_type'] == 'REG']
    if not past:
        return None, None, {}
    season, week = past[-1]['season'], past[-1]['week']
    teams = {}
    for r in rows:
        if r['season'] == season and r['week'] == week:
            done = r['home_score'] != ''
            teams[r['away_team']] = teams[r['home_team']] = done
    return int(season), int(week), teams


def sleeper_ids(draftables):
    """draftable id -> sleeper_id via the crosswalk (dk_<draftableId>), name only as fallback."""
    db = sqlite3.connect(f'file:{STORE}?mode=ro', uri=True)
    by_dk, by_name = {}, {}
    for dkid, sid, nk, pos, team in db.execute(
            'select dk_player_id, sleeper_id, name_key, pos, team from players'):
        if sid:
            by_dk[dkid] = sid
            by_name.setdefault((nk, pos, team), set()).add(sid)
    out, by_fallback, miss = {}, 0, []
    for did, d in draftables.items():
        sid = by_dk.get(f'dk_{did}')
        if not sid:
            cands = by_name.get((names.normalize_name(d.get('name') or ''), d.get('pos'), d.get('team')), set())
            sid = next(iter(cands)) if len(cands) == 1 else None
            by_fallback += bool(sid)
        if sid:
            out[did] = sid
        else:
            miss.append(d.get('name'))
    return out, by_fallback, miss


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('file', nargs='?')
    ap.add_argument('--advance', type=int, help='spots that advance, if DK did not say')
    ap.add_argument('--sleeper', action='store_true', help='use Sleeper box scores even if DK reconciles')
    a = ap.parse_args()
    path = a.file or max(glob.glob(os.path.expanduser('~/Downloads/dk-pods-*.json')),
                         key=os.path.getmtime, default=None)
    if not path:
        sys.exit('no ~/Downloads/dk-pods-*.json: click the DK pods bookmarklet on draftkings.com first')
    cap = json.load(open(path))
    age_min = (time.time() - cap['saved_at']) / 60
    print(f"file   {path}  ({age_min:.0f} min old, {len(cap['pods'])} pods, selection: {cap['selection']})")
    if cap.get('errors'):
        print(f"WARN   {len(cap['errors'])} capture error(s): {'; '.join(cap['errors'][:5])}")
    if age_min > 30:
        print('WARN   capture is over 30 minutes old: scores have moved since. Click the bookmarklet again.')

    draftables = cap['draftables']
    # The bookmarklet's draftables call is optional (it failed on CORS on 2026-12-21's
    # first live run). Any scorecard player it did not describe is named off the
    # scorecard and placed by the crosswalk -- by name, the fallback, and only when
    # exactly one player answers to it; the rest are listed, never guessed.
    db = sqlite3.connect(f'file:{STORE}?mode=ro', uri=True)
    by_name = {}
    for nk, pos, team in db.execute('select name_key, pos, team from players'):
        by_name.setdefault(nk, set()).add((pos, team))
    named, unplaced = 0, set()
    for pod in cap['pods']:
        for ent in pod['rosters'].values():
            for c in ((ent or {}).get('roster') or {}).get('scorecards') or []:
                did = str(c.get('draftableId'))
                if did in draftables:
                    continue
                nm = c.get('displayName') or ''
                hits = by_name.get(names.normalize_name(nm), set())
                if len(hits) == 1:
                    pos, team = next(iter(hits))
                    draftables[did] = {'name': nm, 'pos': pos, 'team': team}
                    named += 1
                else:
                    unplaced.add(nm)
    if named or unplaced:
        print(f"WARN   {named} players placed off scorecard names (no draftables)"
              + (f"; {len(unplaced)} could not be: {', '.join(sorted(unplaced)[:8])}" if unplaced else ''))
    now_iso = time.strftime('%Y-%m-%dT%H:%M', time.localtime())
    season, week, final_by_team = week_games(now_iso)

    # Rosters: [(draftableId, slot, dk_score, competitionStatus)] per entry.
    def roster_of(entry):
        out = []
        for c in ((entry or {}).get('roster') or {}).get('scorecards') or []:
            comp = c.get('competition') or {}
            out.append((str(c.get('draftableId')), c.get('rosterPosition'),
                        float(c.get('score') or 0), comp.get('competitionStatus')))
        return out

    # Does DK's scorecard reconcile with its leaderboard?
    ok = tried = 0
    for pod in cap['pods']:
        for row in pod['leaderboard']:
            r = roster_of(pod['rosters'].get(str(row.get('megaEntryKey') or row.get('entryKey'))))
            if not r:
                continue
            tried += 1
            t = best_total([((draftables.get(d) or {}).get('pos'), s) for d, _, s, _ in r])
            ok += abs(t - float(row.get('fantasyPoints') or 0)) < 0.05
    use_dk = not a.sleeper and tried and ok >= 0.8 * tried
    print(f"points DK scorecards reconcile with the leaderboard on {ok}/{tried} teams -> "
          f"{'using DK scorecards' if use_dk else f'using Sleeper week {week} box scores'}")
    stats, sid_of = {}, {}
    if not use_dk:
        sid_of, fb, miss = sleeper_ids(draftables)
        with urllib.request.urlopen(SLEEPER.format(season=season, week=week), timeout=30) as resp:
            stats = json.load(resp)
        print(f"       crosswalk: {len(sid_of)} players ({fb} by name fallback), "
              f"{len(miss)} unmatched{': ' + ', '.join(sorted(m for m in miss if m)[:8]) if miss else ''}")

    def team_view(entry):
        roster, live = [], []
        for did, slot, dk_s, status in roster_of(entry):
            d = draftables.get(did) or {}
            pos = d.get('pos')
            pts = dk_s if use_dk else (dk_points(stats.get(sid_of.get(did), {})) if did in sid_of else 0.0)
            if status:
                to_play = status not in OVER
            else:
                to_play = not final_by_team.get(d.get('team'), True)
            roster.append((pos, pts))
            if to_play and pos in ('QB', 'RB', 'WR', 'TE'):
                live.append((len(roster) - 1, d.get('name'), pos, d.get('team'), pts))
        return roster, live

    for pod in sorted(cap['pods'], key=lambda p: p.get('contest') or ''):
        me = str(pod['entry_id'])
        teams = []
        for row in pod['leaderboard']:
            eid = str(row.get('megaEntryKey') or row.get('entryKey'))
            roster, live = team_view(pod['rosters'].get(eid))
            total = best_total(roster) if roster else float(row.get('fantasyPoints') or 0)
            teams.append({'eid': eid, 'mine': eid == me, 'total': total,
                          'dk_total': float(row.get('fantasyPoints') or 0), 'roster': roster, 'live': live})
        teams.sort(key=lambda t: -t['total'])
        # Who advances = the rows DK pays a "Prize" (an entry into the next round); the
        # rest get "Cash". NOT lastWinningEntry: in Round 2 that is the last PAID row,
        # 12 of 12 (2026-12-21). Round 2 advanced 1 in most pods, 2 in the $120K.
        # Distinct ranks: tied leaders both show a split Prize, and one spot is one spot.
        prize = len({r.get('rank') for r in pod['leaderboard']
                    if any(w.get('description') == 'Prize' for w in r.get('winnings') or [])})
        k = a.advance or prize or pod.get('advance')
        if k and k >= len(teams or pod['leaderboard']):
            k = None
        print(f"\n== {pod.get('contest')}  (contest {pod['contest_id']}, {len(teams)} teams, "
              f"advance {k if k else '?'}{'' if pod.get('advance') or not a.advance else ' (from --advance)'})")
        if not teams:
            print('   no leaderboard captured'); continue
        mine = next((t for t in teams if t['mine']), None)
        if not mine:
            print('   my entry is not on this leaderboard'); continue
        my_rank = teams.index(mine) + 1
        for i, t in enumerate(teams, 1):
            tag = ' <- me' if t['mine'] else ''
            line = ' ---- advance line ----' if k and i == k else ''
            lv = ', '.join(f"{n} {p}" for _, n, p, _, _ in t['live']) or '-'
            dk = '' if use_dk else f"  (DK board {t['dk_total']:.2f})"
            print(f"   {i:>2}. {t['total']:7.2f}{dk}  live: {lv}{tag}{line}")
        if not k:
            print('   advance count unknown: re-run with --advance N'); continue

        def chase(chaser, target):
            gap = target['total'] - chaser['total'] + 0.01
            out = []
            for i, n, p, team, _ in chaser['live']:
                need = needed_alone(chaser['roster'], i, gap)
                out.append(f"{n} ({p} {team}) needs {need:.1f} more DK pts" if need is not None
                           else f"{n} can't alone")
            return gap, out

        if my_rank <= k:
            threats = [t for t in teams[k:] if t['live']]
            print(f"   ME: rank {my_rank}, IN by {mine['total'] - teams[k]['total']:.2f} over #{k + 1}"
                  + (f"; my live: {', '.join(n for _, n, *_ in mine['live'])}" if mine['live'] else ''))
            if not threats:
                print('   SAFE: no team below the line has anyone left to play')
            for t in threats:
                # They must pass me unless someone above the line is caught instead;
                # passing ME specifically is what matters when I hold the last spot.
                gap, out = chase(t, mine)
                print(f"   #{teams.index(t) + 1} ({t['total']:.2f}) passes me with {gap:.2f}: {'; '.join(out)}")
        else:
            line = teams[k - 1]
            gap, out = chase(mine, line)
            print(f"   ME: rank {my_rank}, OUT by {gap - 0.01:.2f} behind #{k}"
                  + (f"; I need: {'; '.join(out)}" if out else '; I have no one left: ELIMINATED unless DK corrects scores'))
            if line['live']:
                print(f"   #{k} still has: {', '.join(f'{n} {p}' for _, n, p, _, _ in line['live'])} (each point they add raises the bar)")


if __name__ == '__main__':
    main()
