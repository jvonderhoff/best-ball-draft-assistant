#!/usr/bin/env python3
"""Capture this week's best-ball standings from DraftKings and push them to /season.

    .venv/bin/python tools/capture-standings.py            # capture + archive, DRY RUN
    .venv/bin/python tools/capture-standings.py --push     # ...and send to $DRAFT_APP_URL
    tools/capture-standings.sh                             # what launchd runs, Tuesdays

It READS DraftKings, with your own Firefox session, for your own entries. It enters
nothing and changes nothing there. What it can change in production is one table,
`season_snapshots`, and nothing the recommender scores with reads that table.

── Why this runs on the Mac and not on Render ──────────────────────────────────

DK's standings are only ever as of NOW. A missed Tuesday is a week of rank history
gone for good, so the capture has to be the dependable half — and the dependable DK
session is the one in Firefox here, not the hand-synced copy on Render that expires
without telling anyone.

Every capture is archived to data/season/<season>/weekNN.json BEFORE anything is
pushed. The archive is the complete record: the page can be rebuilt from it if
production loses the table, and the reverse is not true.

── The requests, about 165 for 81 entries ───────────────────────────────────────

    1        /mycontests          every entry's rank and points, one page
    1/group  draftables           draftable id -> DK playerId, position, team
    1/entry  scores leaderboard   the 12 pod totals, which is where the line is
    1/entry  scores entries       this week's 20-player scorecard

── Exit codes ───────────────────────────────────────────────────────────────────

    0  captured (and pushed, with --push), nothing to look at
    1  failed — the message says where; a push failure still leaves the archive
    2  refused to push: no --target / DRAFT_APP_URL, or no BBA_API_KEY
    3  captured and pushed, WITH warnings worth reading
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import requests  # noqa: E402

from app import season as seasons  # noqa: E402

MYCONTESTS = 'https://www.draftkings.com/mycontests'
DRAFTABLES = 'https://api.draftkings.com/draftgroups/v1/draftgroups/{dg}/draftables?format=json'
# The MEGA contest's board, not scores/v1/leaderboards/{cid}: that one and the scorecard
# below both stopped at week 1 (seen 2026-09-22) while this one carried the season
# totals, and it agreed with /mycontests on rank and points for 81 of 81 entries.
LEADERBOARD = ('https://api.draftkings.com/scores/v2/megacontests/{mid}/leaderboard'
               '?format=json&embed=leaderboard')
# The per-contest board. Useless for the regular season (above), but the only board
# for the playoff rounds: from week 15 each survivor plays in a new "Round 2" contest
# that v2/megacontests answers with 404 SCO126 "Scored contest not found". v1 spells
# the rows `leaderBoard` and carries `lastWinningEntry`, the advance line (2026-12-21).
LEADERBOARD_V1 = 'https://api.draftkings.com/scores/v1/leaderboards/{cid}?format=json&embed=leaderboard'
SCORECARD = 'https://api.draftkings.com/scores/v2/entries/{dg}/{eid}?format=json&embed=roster'
# 145: every regular-season pod. 162: the season-long playoff rounds ("... Round 2",
# draft group 146156, seen 2026-12-21). NOT 301, DK's January NFL-playoff best ball,
# a different contest drafted in December and not scored until the postseason.
GAME_TYPES_BESTBALL = (145, 162)
PACE = 0.25
ARCHIVE = ROOT / 'data' / 'season'
# DK points per pool player per completed week, from box scores — projections/ owns
# nflverse and the scoring (pipeline/dk_score.py); this only reads its export.
SCORES = ROOT.parent / 'projections' / 'data' / 'dk_scores.json'
# DK best ball's weekly lineup, measured off week 1's scorecards: QB, 2 RB, 3 WR, TE,
# one FLEX from RB/WR/TE, twelve on the bench. Each week the top scorers fill it.
LINEUP = (('QB', 1), ('RB', 2), ('WR', 3), ('TE', 1))
FLEX_FROM = ('RB', 'WR', 'TE')
UA = ('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36')


def _int(v):
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


class CaptureError(RuntimeError):
    """Raised rather than returning partial or empty data — the two look alike."""


def dk_session() -> requests.Session:
    from app.data.api_fetcher import _get_firefox_dk_cookies_dict
    cookies = _get_firefox_dk_cookies_dict()
    if not cookies:
        raise CaptureError('no DraftKings cookies in the local Firefox profile. '
                           'Log in to draftkings.com in Firefox and re-run.')
    s = requests.Session()
    # No browser User-Agent on the session. Since 2026-09-22 api.draftkings.com answers
    # a Chrome UA from a Python TLS stack with Akamai's 403 "Access Denied", while the
    # same request with requests' own UA returns 200. The UA goes only on /mycontests.
    s.headers.update({'Accept': 'application/json, text/html, */*',
                      'Referer': 'https://www.draftkings.com/'})
    # Scoped to draftkings.com, never `cookies.update(dict)`: that makes domain-less
    # cookies requests sends to ANY host, and a DK export that redirected to S3 once
    # carried the whole login jar there with it (dfs/standings.py, 2026-09-10).
    for name, value in cookies.items():
        s.cookies.set(name, value, domain='.draftkings.com', path='/')
    return s


class _Resp:
    def __init__(self, status: int, body):
        self.status_code, self.ok = status, status == 200
        self.text = body if isinstance(body, str) else json.dumps(body)

    def json(self):
        return json.loads(self.text)


class PodsFileSession:
    """Answers capture()'s GETs from a tools/dk-pods-bookmarklet.js file.

    For while DK 403s this Mac's own requests (since 2026-12-15): the user's browser
    fetched the same endpoints, and this replays what it got. A URL the file has no
    answer for is a 404, which capture() treats exactly as it would DK's.
    """
    offline = True

    def __init__(self, path: Path):
        self.path = path
        self.data = json.loads(path.read_text())
        self.age_h = (time.time() - (self.data.get('saved_at') or 0)) / 3600
        self.pods = {p['contest_id']: p for p in self.data.get('pods') or []}

    def get(self, url, headers=None, timeout=None):
        if url == MYCONTESTS:
            rows = self.data.get('mycontests_all') or [p.get('mycontests') or {} for p in self.pods.values()]
            return _Resp(200, '<script>' + ';'.join(json.dumps(o) for o in rows) + '</script>')
        if '/draftables' in url:
            dg = url.split('/draftgroups/')[2].split('/')[0]
            rows = [dict(d, draftableId=int(did), displayName=d.get('name'), position=d.get('pos'),
                         teamAbbreviation=d.get('team'))
                    for did, d in (self.data.get('draftables') or {}).items() if str(d.get('dg')) == dg]
            return _Resp(200, {'draftables': rows})
        if '/leaderboard' in url:
            cid = url.split('/leaderboards/')[-1].split('/megacontests/')[-1].split('/')[0].split('?')[0]
            p = self.pods.get(cid)
            if not p or not p.get('leaderboard'):
                return _Resp(404, 'no board for this contest in the bookmarklet file')
            # Answer only the endpoint the browser actually got it from.
            if url.split('?')[0] != p.get('leaderboard_url'):
                return _Resp(404, 'the bookmarklet read this board from another endpoint')
            return _Resp(200, {'leaderboard': p['leaderboard'],
                               'lastWinningEntry': p.get('last_winning_entry') or {}})
        if '/scores/v2/entries/' in url:
            eid = url.split('?')[0].rstrip('/').split('/')[-1]
            for p in self.pods.values():
                if p['rosters'].get(eid):
                    return _Resp(200, {'entries': [p['rosters'][eid]]})
            return _Resp(404, 'no roster for this entry in the bookmarklet file')
        return _Resp(404, f'not in the bookmarklet file: {url}')


def latest_pods_file() -> Path | None:
    files = sorted(Path.home().glob('Downloads/dk-pods-*.json'), key=lambda p: p.stat().st_mtime)
    return files[-1] if files else None


def get_json(s, url: str, what: str, timeout: int = 30) -> dict:
    """One GET with one retry. Raises CaptureError naming what failed and how."""
    last = None
    for attempt in (1, 2):
        try:
            r = s.get(url, timeout=timeout)
            if r.ok:
                return r.json()
            last = f'HTTP {r.status_code}: {r.text[:120]!r}'
        except (requests.RequestException, ValueError) as exc:
            last = f'{type(exc).__name__}: {exc}'
        if attempt == 1:
            time.sleep(2)
    raise CaptureError(f'{what}: {last}')


def best_ball_contests(s) -> list:
    """Every best-ball entry on the account, from the JSON embedded in /mycontests."""
    try:
        html = s.get(MYCONTESTS, headers={'User-Agent': UA}, timeout=30).text
    except requests.RequestException as exc:
        raise CaptureError(f'/mycontests unreachable: {exc}') from exc
    dec, idx, found = json.JSONDecoder(), 0, {}
    while True:
        i = html.find('{"ContestId":', idx)
        if i < 0:
            break
        try:
            obj, idx = dec.raw_decode(html, i)
        except ValueError:
            idx = i + 13
            continue
        if obj.get('GameTypeId') in GAME_TYPES_BESTBALL and obj.get('UserContestId'):
            found.setdefault(str(obj['ContestId']), obj)
    if not found:
        # DK serves this page whether or not you are logged in; logged out, it simply
        # has no contests in it. "0 entries" would be a lie told with confidence.
        raise CaptureError('/mycontests lists no best-ball entries — the DK session has '
                           'almost certainly expired. Log in again in Firefox.')
    return list(found.values())


def best_lineup(roster: list, pos_of: dict) -> list:
    """[[key, slot, points]] for a whole best-ball roster, the week's best lineup
    slotted and the rest BN — what DK does automatically every week. Filling the
    fixed slots first and then FLEX from what is left is optimal for this shape:
    FLEX takes any of three positions, so it can only ever want the best leftover."""
    by_pos, out = {}, []
    for key, pts in sorted(roster, key=lambda kp: -kp[1]):
        by_pos.setdefault(pos_of.get(key), []).append([key, pts])
    for pos, n in LINEUP:
        for key, pts in by_pos.get(pos, [])[:n]:
            out.append([key, pos, pts])
        by_pos[pos] = by_pos.get(pos, [])[n:]
    rest = sorted((kp for pos in FLEX_FROM for kp in by_pos.get(pos, [])), key=lambda kp: -kp[1])
    if rest:
        out.append([rest[0][0], 'FLEX', rest[0][1]])
    used = {k for k, _, _ in out}
    out += [[key, 'BN', pts] for key, pts in roster if key not in used]
    return out


def rebuild_rosters(entries: list, week: int, draftables: dict, players: dict,
                    scores_path: Path, problems: list) -> bool:
    """Fill each entry's roster for `week` from projections' DK-points export.

    For when DK's scorecards are frozen on an old week: they still list each entry's
    20 players — a best-ball roster never changes — just not this week's points.
    Every rebuilt lineup is then held to DK's own entry totals by check_lineups(),
    and refuse_reason() stops the capture if most disagree. Measured 2026-09-22:
    81 of 81 week-2 lineups matched DK's week-2 gain to the cent.
    """
    try:
        data = json.loads(scores_path.read_text())
    except (OSError, ValueError) as exc:
        problems.append(f'no rosters: DK-points export unreadable at {scores_path} ({exc})')
        return False
    age_h = (time.time() - (data.get('generated_at') or 0)) / 3600
    if week not in (data.get('weeks') or []):
        held = (data.get('held_back') or {}).get(str(week))
        problems.append(f"no rosters: DK-points export ({age_h:.0f}h old) has weeks "
                        f"{data.get('weeks')}, not {week}" + (f' — {held}' if held else '')
                        + '. Re-run projections/tools/export_dk_scores.py, then this.')
        return False
    by_dk = data.get('players') or {}
    # DK playerId -> the crosswalk's ids, which are `dk_` + a DRAFTABLE id. One player
    # has several draftables in one group (Drake Maye had two), so this is a set.
    dk_ids = {}
    for did, d in draftables.items():
        if d.get('playerId'):
            dk_ids.setdefault(str(d['playerId']), set()).add(f'dk_{did}')
    rebuilt, unscorable = 0, {}
    for e in entries:
        roster = []
        for key, _, _ in e['roster']:
            pts = {by_dk[i]['points'].get(str(week)) for i in dk_ids.get(key, ()) if i in by_dk}
            pts.discard(None)
            if len(pts) != 1:
                unscorable[key] = players.get(key, {}).get('name') or key
                roster = None
                break
            roster.append([key, pts.pop()])
        if roster is None:
            # "Could not be scored" must never be read as 0: a wrong lineup looks
            # exactly as plausible as a right one.
            e['roster'] = []
            e.pop('lineup_points', None)
            continue
        e['roster'] = best_lineup(roster, {k: p.get('pos') for k, p in players.items()})
        e['lineup_points'] = round(sum(pts for _, slot, pts in e['roster'] if slot != 'BN'), 2)
        rebuilt += 1
    if unscorable:
        problems.append(f'{len(entries) - rebuilt} entries without a roster: '
                        f'{len(unscorable)} player(s) not in the DK-points export '
                        f'({", ".join(sorted(unscorable.values())[:5])})')
    return rebuilt > 0


def _fold(name) -> str:
    return ''.join(ch for ch in str(name or '').lower() if ch.isalnum())


def link_rounds(year: int, week: int, entries: list, players: dict, problems: list) -> None:
    """Give each playoff-round entry `origin_contest_id`: the season contest it advanced from.

    From week 15 a survivor plays in a NEW contest with a new entry id, and nothing DK
    returns names the entry it came from (no shared id, lineup id or tournament key on
    2026-12-21). What survives is the roster: twenty undroppable players. So a round
    entry is matched to the previous week's entry whose roster it shares — by DK
    playerId when both sides have one, by folded name when the bookmarklet could not
    read the draftables. Only an unambiguous match (18 of 20, one candidate) links;
    anything else is reported and left unlinked, never guessed.
    """
    cfg = seasons.season_config(year) or {}
    if week <= cfg.get('regular_weeks', 14):
        return
    prev = ARCHIVE / str(year) / f'week{week - 1:02d}.json'
    if not prev.exists():
        problems.append(f'playoff entries not linked to their season entries: no week {week - 1} archive')
        return
    before = json.loads(prev.read_text())
    pnames = before.get('players') or {}

    def sig(roster, names_of):
        ids = {k for k, *_ in roster if not str(k).startswith('draftable:')}
        nms = {_fold((names_of.get(k) or {}).get('name')) for k, *_ in roster} - {''}
        return ids, nms

    old = []
    for o in before.get('entries') or []:
        if o.get('eliminated') or not o.get('roster'):
            continue
        old.append((o.get('origin_contest_id') or o['contest_id'], *sig(o['roster'], pnames)))
    unlinked = []
    for e in entries:
        if not e['roster']:
            unlinked.append(e['contest_id'])
            continue
        ids, nms = sig(e['roster'], players)
        hits = [cid for cid, oids, onms in old
                if (ids and len(ids & oids) >= 18) or (not ids and len(nms & onms) >= 18)]
        if len(hits) == 1:
            e['origin_contest_id'] = hits[0]
        else:
            unlinked.append(e['contest_id'])
    if unlinked:
        problems.append(f"{len(unlinked)} playoff entr{'y' if len(unlinked) == 1 else 'ies'} not "
                        f"linked to a season entry ({', '.join(unlinked[:5])}): the season page "
                        f"lists them on their own")


def capture(s, pace: float = PACE, say=print, scores_path: Path = SCORES) -> dict:
    contests = best_ball_contests(s)
    year = Counter(seasons.season_of(o.get('ContestStartDate'))
                   for o in contests).most_common(1)[0][0]
    if not seasons.season_config(year):
        raise CaptureError(f'these contests belong to the {year} season, which is not '
                           f'declared in app/season.py SEASONS. Add it (one entry) and re-run.')
    say(f'contests    {len(contests)} best-ball entries on /mycontests, season {year}')

    draftables, problems_pre = {}, []
    for dg in sorted({str(o.get('DraftGroupId')) for o in contests}):
        body = get_json(s, DRAFTABLES.format(dg=dg), f'draftables for group {dg}', timeout=60)
        for d in body.get('draftables') or []:
            draftables[str(d.get('draftableId'))] = d
        time.sleep(pace)
    if not draftables and getattr(s, 'offline', False):
        # The bookmarklet's draftables read can fail on CORS. Standings still stand;
        # rosters without positions do not, so they are dropped below.
        problems_pre.append('no draftables in the bookmarklet file: standings only, no rosters')
    elif not draftables:
        raise CaptureError('draftables came back empty, so no player can be keyed by DK '
                           'playerId — refusing rather than keying on draftable ids')

    players, entries = {}, []
    problems, timing = problems_pre, []        # always worth reading / only once games are over
    games, weeks = Counter(), Counter()
    for n, o in enumerate(sorted(contests, key=lambda c: str(c['ContestId'])), 1):
        cid, eid, dg = str(o['ContestId']), str(o['UserContestId']), str(o.get('DraftGroupId'))
        e = {
            'contest_id': cid, 'entry_id': eid, 'draft_group_id': dg,
            'contest': o.get('ContestName'), 'entry_fee': o.get('BuyInAmount'),
            'rank': int(o.get('ResultsRank') or 0),
            'points': round(float(o.get('PlayerPoints') or 0), 2),
            'minutes_left': o.get('TimeRemaining'),
            # Kept for the playoff weeks, which nobody has captured yet: an entry that
            # advances may move to a new contest id, and these are the fields most
            # likely to tie the two together. Unverified until week 15.
            'round': o.get('MegaContestRoundNumber'),
            'mega_contest_id': str(o.get('MegaContestId') or ''),
            'lineup_id': str(o.get('LineupId') or ''),
            'tournament_key': o.get('TournamentKey'),
            'entrants': o.get('NumberOfEntrants'),
            # How many of this pod go on, as DK states it. Every regular-season pod
            # advanced 2 of 12, but the playoff rounds put each survivor into a NEW pod
            # with new opponents, and nothing says those rounds advance 2 as well. The
            # season page reads this first and falls back to SEASONS' `advance`.
            'advance': _int((o.get('LastWinningMegaEntry') or {}).get('Rank')),
            'pod': [], 'roster': [],
        }

        try:
            try:
                body = get_json(s, LEADERBOARD.format(mid=e['mega_contest_id'] or cid),
                                f'{cid} leaderboard')
            except CaptureError as exc:
                if 'HTTP 404' not in str(exc):
                    raise
                # A playoff round's contest (see LEADERBOARD_V1).
                body = get_json(s, LEADERBOARD_V1.format(cid=cid), f'{cid} round leaderboard')
            board = body.get('leaderboard') or body.get('leaderBoard') or []
            # Who advances = the rows paid a "Prize" (the next round's entry); the rest
            # are paid "Cash". lastWinningEntry is the last PAID row: 12 of 12 in Round 2
            # (2026-12-21), where 1 advanced in most pods and 2 in the $120K.
            # Distinct ranks: tied leaders both show a split Prize, and one spot is one spot.
            prize = len({r.get('rank') for r in board
                        if any(w.get('description') == 'Prize' for w in r.get('winnings') or [])})
            if prize and prize < len(board):
                e['advance'] = prize
            # Totals only. The other eleven usernames are not needed for a line, and
            # the page this feeds is on the public internet.
            e['pod'] = [round(float(r.get('fantasyPoints') or 0), 2) for r in board]
            mine = [r for r in board if str(r.get('megaEntryKey') or r.get('entryKey')) == eid]
            if not mine:
                problems.append(f'{cid}: this entry is not on its own leaderboard')
            else:
                lb_pts = round(float(mine[0].get('fantasyPoints') or 0), 2)
                if mine[0].get('rank') != e['rank'] or abs(lb_pts - e['points']) > 0.005:
                    timing.append(f"{cid}: /mycontests rank {e['rank']} / {e['points']:.2f}, "
                                  f"leaderboard rank {mine[0].get('rank')} / {lb_pts:.2f}")
        except CaptureError as exc:
            problems.append(f'{exc} — no advance line for this entry')
        time.sleep(pace)

        try:
            body = get_json(s, SCORECARD.format(dg=dg, eid=eid), f'{cid} scorecard')
            ent = (body.get('entries') or [{}])[0]
            if ent.get('timeRemaining') is not None:
                e['minutes_left'] = ent['timeRemaining']
            unkeyed = 0
            for c in (ent.get('roster') or {}).get('scorecards') or []:
                d = draftables.get(str(c.get('draftableId'))) or {}
                if d.get('playerId'):
                    key = str(d['playerId'])
                else:
                    unkeyed += 1
                    key = f"draftable:{c.get('draftableId')}"
                players.setdefault(key, {'name': c.get('displayName'),
                                         'pos': d.get('position'),
                                         'team': d.get('teamAbbreviation')})
                e['roster'].append([key, c.get('rosterPosition'),
                                    round(float(c.get('score') or 0), 2)])
                comp = c.get('competition') or {}
                w = seasons.week_of(year, comp.get('startTime'))
                if w is not None:
                    weeks[w] += 1
                    games[comp.get('competitionStatus') or '?'] += 1
            e['lineup_points'] = round(sum(sc for _, slot, sc in e['roster'] if slot != 'BN'), 2)
            if unkeyed and draftables:      # none at all is already one warning above
                problems.append(f'{cid}: {unkeyed} scorecard player(s) missing from the '
                                f'draftables — keyed by draftable id instead')
        except CaptureError as exc:
            problems.append(f'{exc} — no roster for this entry')
        time.sleep(pace)
        entries.append(e)
        if n % 20 == 0:
            say(f'            {n}/{len(contests)}')

    if not weeks:
        raise CaptureError('no scorecard carried a kickoff time, so there is no telling '
                           'which week this is')
    games_week = weeks.most_common(1)[0][0]
    if len(weeks) > 1:
        problems.append(f'scorecards span weeks {sorted(weeks)}; filed under week {games_week}')
    total = sum(games.values())
    frozen = False
    now_iso = time.strftime('%Y-%m-%dT%H:%M', time.gmtime())
    calendar_week = seasons.week_of(year, now_iso)
    if calendar_week and games_week < calendar_week - 1:
        # DK froze the scorecards on an old week (week 1 all through 2026 week 2): they
        # describe no week the standings do. The standings are current, so they are
        # filed under the week just finished — but only while no game of the new week
        # can have kicked off, since without scorecards live and final look alike.
        day = (datetime.strptime(now_iso, '%Y-%m-%dT%H:%M') + seasons._ET).weekday()
        if day not in (1, 2):      # Tuesday, Wednesday
            raise CaptureError(f'scorecards are frozen on week {games_week} in calendar week '
                               f'{calendar_week}, and from Thursday on there is no telling a '
                               f'live week from a finished one. Capture on Tuesday.')
        status, week, frozen = 'pre', calendar_week - 1, True
    elif games['Upcoming'] == total:
        if not any(e['points'] for e in entries):
            raise CaptureError(f'no week {games_week} game has kicked off and no entry has '
                               f'points — nothing to capture yet')
        # DK has rolled its scorecards on to next week. The standings still describe
        # the week just finished; the scorecards describe nothing that has happened.
        status, week = 'pre', games_week - 1
    # Two "over" states, both seen on the first real capture: CompetitionOver as the
    # game ends and ScoresOfficial once the stats are settled. Reading only the first
    # would call a finished week live forever.
    elif games['CompetitionOver'] + games['ScoresOfficial'] == total:
        status, week = 'final', games_week
    else:
        status, week = 'live', games_week

    has_rosters, roster_source = status != 'pre' and bool(draftables), 'dk'
    if frozen and rebuild_rosters(entries, week, draftables, players, scores_path, problems):
        # Kept visible rather than quiet: these are nflverse box scores under DK's
        # rules, checked against DK's totals — not DK's own per-player numbers.
        problems.append(f'scorecards frozen on week {games_week}; week {week} player '
                        f'scores rebuilt from nflverse, checked against DK totals below')
        has_rosters, roster_source = True, 'nflverse'
    elif frozen:
        problems.append(f'scorecards frozen on week {games_week}; week {week} filed as '
                        f'standings only, no rosters')
    # Before the rosters can be dropped: they are what ties a playoff round's entry
    # back to the season entry it came from.
    link_rounds(year, week, entries, players, problems)
    if not has_rosters:
        for e in entries:
            e['roster'] = []
            e.pop('lineup_points', None)
        players = {}
    missing_pos = sum(1 for p in players.values() if not p.get('pos'))
    if missing_pos:
        problems.append(f'{missing_pos} player(s) have no position in the draftables — '
                        f'DK may have renamed the field')

    now = time.time()
    return {
        'season': year, 'week': week, 'status': status, 'games_week': games_week,
        'games': dict(games),
        'captured_at': now, 'has_rosters': has_rosters, 'roster_source': roster_source,
        'rosters_captured_at': now if has_rosters else None,
        'players': players, 'entries': entries,
        'problems': problems, 'timing': timing,
        'counts': {'entries': len(entries),
                   'with_pod': sum(1 for e in entries if e['pod']),
                   'with_roster': sum(1 for e in entries if e['roster']),
                   'draftables': len(draftables),
                   'draft_groups': len({e['draft_group_id'] for e in entries})},
    }


def _previous(snap: dict) -> dict | None:
    """Last week's archive on this machine, or None."""
    if snap['week'] <= 1:
        return None
    p = ARCHIVE / str(snap['season']) / f"week{snap['week'] - 1:02d}.json"
    return json.loads(p.read_text()) if p.exists() else None


def is_playoff_week(snap: dict) -> bool:
    cfg = seasons.season_config(snap['season']) or {}
    return snap['week'] > cfg.get('regular_weeks', cfg.get('final_week', 17))


def mark_eliminated(snap: dict) -> int:
    """In a playoff week, flag the entries that did not advance. Returns how many.

    Written 2026-12-20, before the first playoff capture (week 15) had ever run. From
    week 15 each surviving entry plays in a NEW pod against new opponents, and the
    entries that missed the cut stay on /mycontests with their old pod and a total that
    no longer moves. Two things went wrong with them before this existed:

      * the frozen-scorecard rebuild scored them a week-15 lineup they are not playing,
      * check_lineups then found "gained 0, lineup 140" on most of the portfolio (2 of
        12 advance, so most entries are out) and REFUSED the whole week — the archive
        too, and DK only ever shows standings as of now.

    The tell used is the one that needs nothing unverified: same contest id as last
    week, same points. An entry that moved to a new contest id, or whose points moved,
    is still playing.
    """
    if not is_playoff_week(snap):
        return 0
    before = _previous(snap)
    if not before or before.get('status') == 'live':
        return 0
    prev = {e['contest_id']: e['points'] for e in before.get('entries') or []}
    out = 0
    for e in snap['entries']:
        if e['contest_id'] in prev and abs(e['points'] - prev[e['contest_id']]) <= 0.005:
            e['eliminated'] = True
            e['roster'] = []
            e.pop('lineup_points', None)
            out += 1
    return out


def check_lineups(snap: dict) -> tuple[list, str]:
    """Does each lineup's scorecard total explain the points its entry gained this week?

    DK checked against itself: week 1 agreed on 12 of 12. From week 2 this also
    settles something not yet observed — whether a scorecard shows the WEEK's points
    or the season's. If the season's, every entry fails here on the first week-2
    capture, which is the loud answer wanted.
    """
    if not snap['has_rosters']:
        return [], 'not checked: no rosters in this capture'
    prev = {}
    if snap['week'] > 1:
        p = ARCHIVE / str(snap['season']) / f"week{snap['week'] - 1:02d}.json"
        if not p.exists():
            return [], f"not checked: no week {snap['week'] - 1} archive on this machine to subtract"
        before = json.loads(p.read_text())
        if before.get('status') == 'live':
            # Subtracting a mid-week total would blame every lineup for the games
            # that finished after it was taken.
            return [], f"not checked: week {snap['week'] - 1}'s last capture was taken mid-week"
        prev = {e['contest_id']: e['points'] for e in before.get('entries') or []}
    playoff = is_playoff_week(snap)
    bad, checked = [], 0
    for e in snap['entries']:
        if not e['roster'] or e.get('eliminated'):
            continue
        if snap['week'] > 1 and e['contest_id'] not in prev:
            if not playoff:
                continue
            # A survivor in a new playoff pod. Its round starts from zero there, so the
            # week's points ARE its total — unverified until the first week-15 capture,
            # which is why a disagreement here is a note, never a refusal (main()).
            gained = e['points']
        else:
            gained = round(e['points'] - prev.get(e['contest_id'], 0.0), 2)
        checked += 1
        if playoff and abs(e['points'] - e['lineup_points']) <= 0.011:
            continue        # same contest id, but DK restarted the total for the round
        if abs(gained - e['lineup_points']) > 0.011:
            bad.append(f"{e['contest_id']}: lineup scorecards {e['lineup_points']:.2f}, "
                       f"entry gained {gained:.2f} this week")
    return bad, f'{checked} lineups checked, {len(bad)} disagree'


def refuse_reason(snap: dict, mismatches: list) -> str | None:
    """Why a capture must not be archived or pushed, or None.

    Written 2026-09-22, when DK's scorecard AND leaderboard endpoints stayed frozen on
    week 1 while /mycontests moved on to the season total. Nothing raised: the week was
    read off week-1 kickoffs, so a "week 1 final" of season points over week-1 pods and
    lineups went to disk over the real week 1 (archive() runs before anything else),
    and only an unrelated 403 kept it off /season. Warnings were not enough — rc 3 still
    archives and pushes. A finished week whose parts disagree is refused whole.
    """
    if snap['status'] == 'live':
        # Mid-week the endpoints update independently; disagreement then is timing.
        return None
    with_pod = [e for e in snap['entries'] if e['pod']]
    # An entry's own total must be one of its pod's totals. Both come from DK, from
    # different endpoints, so this needs no archive and cannot be skipped.
    off = [e for e in with_pod
           if not any(abs(e['points'] - p) <= 0.011 for p in e['pod'])]
    if with_pod and len(off) * 2 > len(with_pod):
        e = off[0]
        return (f"{len(off)} of {len(with_pod)} entries have a total that is not in their own "
                f"pod (e.g. {e['contest_id']}: {e['points']:.2f} vs pod top {max(e['pod']):.2f}) — "
                f"/mycontests and the leaderboard describe different weeks")
    checked = sum(1 for e in snap['entries'] if e['roster'])
    if checked and len(mismatches) * 2 > checked:
        return (f"{len(mismatches)} of {checked} lineups do not explain their entry's points — "
                f"the scorecards are not this week's")
    return None


def archive(snap: dict) -> Path:
    d = ARCHIVE / str(snap['season'])
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"week{snap['week']:02d}.json"
    old = json.loads(p.read_text()) if p.exists() else None
    merged = seasons.merge(old, snap)
    tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps(merged))
    tmp.replace(p)
    return p


def push(snap: dict, target: str, key: str) -> dict:
    base = target.rstrip('/')
    # Wake it first. Render's free tier spins down and a cold start takes 30-60s,
    # which inside the POST's own timeout reads as a failed push.
    try:
        requests.get(f'{base}/api/season', timeout=90)
    except requests.RequestException:
        pass
    try:
        r = requests.post(f'{base}/api/season/upload', json=snap,
                          headers={'X-Api-Key': key}, timeout=120)
    except requests.RequestException as exc:
        raise CaptureError(f'POST {base}/api/season/upload failed: {exc}') from exc
    if not r.ok:
        # Status before body, and never r.json() before r.ok: a proxy answers in HTML,
        # and parsing it first hides the one thing it said.
        raise CaptureError(f'{base}/api/season/upload returned HTTP {r.status_code}: '
                           f'{r.text[:300]}')
    body = r.json()
    # A 200 is not proof it landed. Read it back.
    try:
        back = requests.get(f"{base}/api/season?season={snap['season']}",
                            timeout=60).json().get('meta') or {}
    except (requests.RequestException, ValueError) as exc:
        raise CaptureError(f'pushed, but reading /api/season back failed: {exc}') from exc
    shown = back.get('week') or 0
    if shown < snap['week'] or (shown == snap['week']
                                and abs((back.get('captured_at') or 0) - snap['captured_at']) > 1):
        raise CaptureError(f"push answered 200 but /api/season shows week {back.get('week')} "
                           f"captured_at {back.get('captured_at')} — not this capture")
    return body


def _publisher() -> dict:
    def git(*a):
        try:
            return subprocess.run(['git', '-C', str(ROOT), *a], capture_output=True,
                                  text=True, timeout=5).stdout.strip()
        except Exception:
            return ''
    return {'sha': git('rev-parse', '--short', 'HEAD'),
            'dirty': bool(git('status', '--porcelain', '--', '.'))}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description='Capture best-ball standings from DK and push them to /season.')
    ap.add_argument('--push', action='store_true', help='send to the draft app (default: dry run)')
    ap.add_argument('--target', default=os.environ.get('DRAFT_APP_URL', ''),
                    help='draft app base URL (default: $DRAFT_APP_URL)')
    ap.add_argument('--scores', type=Path, default=SCORES,
                    help='projections DK-points export, for weeks DK has no scorecards for')
    ap.add_argument('--pace', type=float, default=PACE,
                    help=f'seconds between DK requests (default {PACE})')
    ap.add_argument('--quiet', action='store_true', help='one summary line — what launchd logs')
    ap.add_argument('--from-pods', metavar='FILE|latest',
                    help='replay a dk-pods-*.json from tools/dk-pods-bookmarklet.js instead of '
                         'fetching DK (while DK blocks this Mac); "latest" = newest in ~/Downloads')
    args = ap.parse_args(argv)
    say = (lambda *a, **k: None) if args.quiet else print
    stamp = time.strftime('%Y-%m-%d %H:%M:%S %Z')

    if args.push and not args.target:
        print(f'capture-standings {stamp}: --push needs --target or DRAFT_APP_URL. '
              f'Refusing rather than guessing a host.')
        return 2
    try:
        if args.from_pods:
            src = latest_pods_file() if args.from_pods == 'latest' else Path(args.from_pods)
            if not src or not src.exists():
                raise CaptureError(f'no bookmarklet file at {args.from_pods}: click DK Pods on '
                                   f'draftkings.com first (tools/make-pods-bookmarklet.py)')
            sess = PodsFileSession(src)
            # Keep every raw file beside the archive: it alone holds the other teams'
            # lineups and DK's full boards, which nothing pushed carries (the page is
            # public). Downloads gets cleaned out; data/season does not.
            raw = ARCHIVE / 'raw'
            raw.mkdir(parents=True, exist_ok=True)
            if not (raw / src.name).exists():
                (raw / src.name).write_bytes(src.read_bytes())
            # Standings are as of the CLICK. Say how old that is, every time.
            say(f'source      {src} ({sess.age_h:.1f}h old)')
            snap = capture(sess, pace=0, say=say, scores_path=args.scores)
            snap['problems'].insert(0, f'replayed from {src.name}, {sess.age_h:.1f}h old')
        else:
            snap = capture(dk_session(), pace=args.pace, say=say, scores_path=args.scores)
    except CaptureError as exc:
        print(f'capture-standings {stamp}: FAILED — {exc}')
        return 1

    eliminated = mark_eliminated(snap)
    mismatches, lineup_note = check_lineups(snap)
    refused = refuse_reason(snap, mismatches)
    if refused and is_playoff_week(snap):
        # The playoff weeks are new ground: new pods, maybe new contest ids, maybe
        # totals that restart. A check written for the regular season disagreeing
        # there is more likely the check than the data, and DK will not show this
        # week's standings again. So archive it, flagged, and push nothing.
        snap['warnings'] = snap.pop('problems') + [f'REFUSED for push: {refused}']
        snap['notes'] = snap.pop('timing') + mismatches
        snap['publisher'] = _publisher()
        path = archive(snap)
        print(f"capture-standings {stamp}: REFUSED week {snap['week']} {snap['status']} for "
              f"push, archived to {path.relative_to(ROOT)} to look at — {refused}")
        return 1
    if refused:
        print(f"capture-standings {stamp}: REFUSED week {snap['week']} {snap['status']}, "
              f"nothing archived or pushed — {refused}")
        return 1
    problems, timing = snap.pop('problems'), snap.pop('timing') + mismatches
    # Mid-week, DK's endpoints update independently and a play can land between two
    # requests, so disagreement then is timing rather than a fault. Warning on it every
    # Sunday would train everyone to skip the line that matters.
    if snap['status'] == 'live':
        snap['warnings'], snap['notes'] = problems, timing
    else:
        snap['warnings'], snap['notes'] = problems + timing, []
    snap['publisher'] = _publisher()
    path = archive(snap)

    entries, c = snap['entries'], snap['counts']
    adv = seasons.season_config(snap['season'])['advance']
    advancing = sum(1 for e in entries
                    if not e.get('eliminated') and 0 < e['rank'] <= (e.get('advance') or adv))
    say(f"standings   {snap['season']} week {snap['week']} {snap['status']}   games {snap['games']}")
    say(f"entries     {c['entries']} · {c['with_pod']} with pod · {c['with_roster']} with roster"
        f" · {c['draftables']} draftables in {c['draft_groups']} group(s)")
    say(f'advancing   {advancing} of {len(entries)} (top {adv} unless DK says otherwise)'
        + (f' · {eliminated} out of the playoffs' if eliminated else ''))
    say(f'lineups     {lineup_note}')
    say(f'archive     {path.relative_to(ROOT)}')
    for w in snap['warnings']:
        say(f'WARN        {w}')
    for note in snap['notes'][:10]:
        say(f'note        {note}')
    if len(snap['notes']) > 10:
        say(f"            … and {len(snap['notes']) - 10} more notes")

    summary = (f"{snap['season']} week {snap['week']} {snap['status']} — {len(entries)} entries, "
               f"{advancing} advancing, {len(snap['warnings'])} warnings")
    rc = 3 if snap['warnings'] else 0

    if not args.push:
        say('DRY RUN    archived locally, not pushed. Add --push to send it.')
        if args.quiet:
            print(f'capture-standings {stamp}: {summary}, dry run')
        return rc
    key = os.environ.get('BBA_API_KEY', '')
    if not key:
        print(f'capture-standings {stamp}: {summary}, archived — NOT pushed: BBA_API_KEY is '
              f'absent. ~/.zshrc is read by interactive shells only; run under zsh -ic.')
        return 2
    try:
        body = push(snap, args.target, key)
    except CaptureError as exc:
        print(f'capture-standings {stamp}: {summary}, archived — PUSH FAILED: {exc}')
        return 1
    print(f"capture-standings {stamp}: {summary}, pushed to {args.target} "
          f"durable={body.get('durable')}")
    return rc


if __name__ == '__main__':
    sys.exit(main())
