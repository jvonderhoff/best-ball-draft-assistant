"""DK Battle Royale (`/battle`): one week, six teams, seven rounds.

The picks are worked out in the browser (static/battle-engine.js). This module gives the
page the week's players and holds the live board the bookmark sends.

Players come from Sleeper, fetched here: its weekly stat line in DK scoring, and its
injury status. Nothing is pushed from the Mac and nothing is asked of DraftKings, so the
page works from a phone on a Sunday morning. The slate is the week's games by kickoff
(nflverse); a live draft's own player list replaces it.

A Battle Royale room sends its board to the playoff endpoint, because the bookmark is the
same one. `is_battle` is what keeps it out of the playoff store: its ADP would become the
newest playoff pool, and its team would appear under Playoff teams.
"""
from __future__ import annotations

import csv
import io
import logging
import threading
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import requests

from app.data.names import normalize_name

_log = logging.getLogger('app')

SLOTS = 42                       # 6 teams x 7 rounds; no playoff contest is this small
POSITIONS = ('QB', 'RB', 'WR', 'TE')
PLAYERS_URL = 'https://api.sleeper.app/v1/players/nfl'
PROJ_URL = 'https://api.sleeper.app/v1/projections/nfl/regular/{season}/{week}'
GAMES_URL = 'https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv'
ET = ZoneInfo('America/New_York')
FRESH_S = 30 * 60                # refetched after this, when somebody has the page open
RETRY_S = 120
DATA_SLOT, ADP_SLOT = 'battle:data', 'battle:adp'
_TEAM = {'LA': 'LAR', 'JAC': 'JAX', 'WSH': 'WAS'}     # nflverse and DK spellings -> Sleeper's

_data = {'payload': None, 'tried': 0.0}
_lock = threading.Lock()
_boards = {}                     # contest id -> the latest board, in memory only
_names = {}                      # draft group -> {'names', 'slim'}: DK's player list
_pools = {}                      # draft group -> DK's pool, raw, until its names come
_adp = {}                        # draft group -> [{name, pos, team, adp}]


def team(t) -> str:
    t = str(t or '').upper()
    return _TEAM.get(t, t)


def dk_points(line: dict) -> float:
    """DK points from Sleeper's projected stat line. The same arithmetic as ../dfs
    (dfs/scoring.py sleeper_dk); battle-backtest.js was run on that one."""
    g = lambda k: float(line.get(k) or 0)
    p = (g('pass_yd') * 0.04 + g('pass_td') * 4 - g('pass_int')
         + g('rush_yd') * 0.1 + g('rush_td') * 6
         + g('rec') + g('rec_yd') * 0.1 + g('rec_td') * 6
         - g('fum_lost') + 2 * (g('pass_2pt') + g('rush_2pt') + g('rec_2pt')))
    p += 3 * ((g('rush_yd') >= 100) + (g('rec_yd') >= 100) + (g('pass_yd') >= 300))
    return round(p, 2)


def pick_week(rows: list, now: datetime) -> list:
    """The games of the first week with a Sunday afternoon game still to kick off."""
    weeks = {}
    for g in rows:
        if g.get('game_type') != 'REG' or not g.get('gameday') or not g.get('gametime'):
            continue
        at = datetime.fromisoformat(f"{g['gameday']}T{g['gametime']}").replace(tzinfo=ET)
        if at < now - timedelta(days=7):
            continue
        main = at.weekday() == 6 and '12:00' <= g['gametime'] <= '17:00'
        weeks.setdefault((int(g['season']), int(g['week'])), []).append(
            {'id': g['game_id'], 'away': team(g['away_team']), 'home': team(g['home_team']),
             'at': at.isoformat(), 'main': main})
    for (season, week), games in sorted(weeks.items()):
        if any(g['main'] and datetime.fromisoformat(g['at']) > now for g in games):
            return [season, week, games]
    return []


def build(now: datetime | None = None) -> dict:
    """Fetch and join. Raises on any source failure: load() decides what to serve then."""
    def get(url):
        r = requests.get(url, timeout=25)
        r.raise_for_status()
        return r
    found = pick_week(list(csv.DictReader(io.StringIO(get(GAMES_URL).text))), now or datetime.now(ET))
    if not found:
        raise ValueError('no regular-season Sunday left on the schedule')
    season, week, games = found
    lines = get(PROJ_URL.format(season=season, week=week)).json()
    who = get(PLAYERS_URL).json()
    playing = {t for g in games for t in (g['away'], g['home'])}
    players = []
    for sid, line in lines.items():
        p = who.get(sid)
        # No pts_ppr is Sleeper's "no read" shape, not a zero: he is not expected to play.
        if not p or not isinstance(line, dict) or not line.get('pts_ppr'):
            continue
        pos = 'RB' if p.get('position') == 'FB' else p.get('position')
        if pos not in POSITIONS or team(p.get('team')) not in playing:
            continue
        proj = dk_points(line)
        if proj >= 1:
            players.append({'id': sid, 'name': f"{p.get('first_name', '')} {p.get('last_name', '')}".strip(),
                            'pos': pos, 'team': team(p['team']), 'proj': proj,
                            'status': p.get('injury_status') or None})
    # A source that comes back thin at one position reads as a working one (bug class 4).
    for pos, least in (('QB', 12), ('RB', 25), ('WR', 35), ('TE', 15)):
        n = sum(p['pos'] == pos for p in players)
        if n < least:
            raise ValueError(f'only {n} {pos}s came back from Sleeper')
    players.sort(key=lambda p: -p['proj'])
    return {'season': season, 'week': week, 'games': games, 'players': players, 'fetched_at': time.time()}


def _refresh() -> None:
    from app import playoff_store
    if not _lock.acquire(blocking=False):
        return
    try:
        _data['tried'] = time.time()
        payload = build()
        _data['payload'] = payload
        _data.pop('error', None)
        playoff_store.save(payload, DATA_SLOT)
    except Exception as e:                      # served stale, with its age and this reason
        _data['error'] = str(e)[:200]
        _log.warning(f'[battle] refresh failed: {e!r}')
    finally:
        _lock.release()


def load() -> dict | None:
    """The week's players. An old copy is returned at once and refreshed behind it: the
    app has one worker, and Sleeper's player list is 9 MB."""
    from app import playoff_store
    if _data['payload'] is None:
        _data['payload'] = playoff_store.load(DATA_SLOT) or None
    p, now = _data['payload'], time.time()
    if now - _data['tried'] > RETRY_S and (not p or now - p['fetched_at'] > FRESH_S):
        if p:
            threading.Thread(target=_refresh, daemon=True).start()
        else:
            _refresh()
            p = _data['payload']
    if not p:
        return None
    return {**p, 'age_min': round((now - p['fetched_at']) / 60), 'error': _data.get('error')}


# ── The live board ───────────────────────────────────────────────────────────

def is_battle(slots: int, contest) -> bool:
    return slots == SLOTS or 'battle royale' in str(contest or '').lower()


def push(draft_id: str, board: dict, pool) -> tuple:
    """Keep a board the bookmark sent. -> (pool rows, still waiting for names)."""
    old = _boards.get(draft_id) or {}
    _boards[draft_id] = {**board, 'saved': old.get('saved', False)}
    for k in sorted(_boards, key=lambda k: _boards[k]['received_at'])[:-20]:
        del _boards[k]
    dg = board['draft_group_id']
    if dg.isdigit() and isinstance(pool, dict):
        _pools[dg] = pool
        slim = (pool.get('draftables') or {}).get('draftables')
        if slim and dg not in _names:
            _names[dg] = {'names': {}, 'slim': slim}
        _join(dg)
    _save(draft_id)
    return len(_adp.get(dg) or []) or None, dg in _pools


def named(dg: str, names: dict, slim: list) -> None:
    """DK's player list arrived from /battle, for a draft group the bookmark could not name."""
    if dg in _pools or any(b['draft_group_id'] == dg for b in _boards.values()):
        _names[dg] = {'names': names, 'slim': slim}
        _join(dg)
        for did, b in list(_boards.items()):
            if b['draft_group_id'] == dg:
                _save(did)


def _join(dg: str) -> None:
    from app import playoff_store
    from app.data.api_fetcher import _parse_dk_api_responses
    if dg not in _pools or dg not in _names:
        return
    rows = _parse_dk_api_responses({**_pools[dg], 'draftables': {'draftables': _names[dg]['slim']}})
    if not rows:
        return
    del _pools[dg]
    _adp[dg] = [{'name': r['name'], 'pos': r['pos'], 'team': team(r['team']), 'adp': r['adp']} for r in rows]
    playoff_store.save({'draft_group_id': dg, 'at': time.time(), 'rows': _adp[dg]}, ADP_SLOT)


def _save(draft_id: str) -> None:
    """A finished, fully named room is kept, every seat, with DK's ADP: how real rooms draft
    is what the computer drafters in battle-engine.js still have to guess."""
    from app import playoff_store
    b = _boards[draft_id]
    picks = _picks(b)
    if b['saved'] or len(picks) < SLOTS or any(p['player_name'].startswith('Player #') for p in picks):
        return
    b['saved'] = playoff_store.save({
        'draft_id': draft_id, 'contest': b.get('contest'), 'entry_fee': b.get('entry_fee'),
        'my_position': b['my_position'], 'picks': picks, 'at': time.time(),
        'adp': _adp.get(b['draft_group_id'])}, f'battle:draft:{draft_id}')


def _picks(b: dict) -> list:
    names, out = (_names.get(b['draft_group_id']) or {}).get('names') or {}, []
    for p in b['picks']:
        n = names.get(p['draftable_id']) if p['player_name'].startswith('Player #') else None
        out.append({**p, **({'player_name': n['name'], 'pos': n['pos'].upper(), 'team': n['team'].upper()} if n else {})})
    return out


def _finder(players: list):
    """name -> Sleeper id, through names.py. Two players it cannot tell apart match nobody."""
    exact, loose = {}, {}
    for p in players:
        k = normalize_name(p['name'])
        exact[(k, p['team'])] = p['id']
        loose.setdefault((k, p['pos']), []).append(p['id'])

    def find(name, tm, pos):
        k = normalize_name(name)
        got = exact.get((k, team(tm)))
        if got:
            return got
        c = loose.get((k, pos)) or []
        return c[0] if len(c) == 1 else None
    return find


def _adp_ids(rows, find) -> dict:
    return {i: r['adp'] for r in rows or [] if r.get('adp')
            for i in [find(r['name'], r['team'], r['pos'])] if i}


def last_adp(players: list) -> dict:
    """The newest Battle Royale ADP any room sent, for practice drafts."""
    from app import playoff_store
    if 'last' not in _adp:
        _adp['last'] = playoff_store.load(ADP_SLOT) or None
    d = _adp['last'] or {}
    if time.time() - d.get('at', 0) > 4 * 86400:      # last week's slate, other matchups
        return {}
    return _adp_ids(d.get('rows'), _finder(players))


def live(players: list) -> dict | None:
    """The board sent most recently, each pick with its Sleeper id (None if unmatched)."""
    if not _boards:
        return None
    did = max(_boards, key=lambda k: _boards[k]['received_at'])
    b = _boards[did]
    dg, find = b['draft_group_id'], _finder(players)
    picks = [{'n': p['pick_number'], 'id': find(p['player_name'], p['team'], p['pos']),
              'name': p['player_name'], 'pos': p['pos'], 'team': p['team']} for p in _picks(b)]
    rows = _adp.get(dg)
    return {'draft_id': did, 'contest': b.get('contest'), 'my_position': b['my_position'], 'picks': picks,
            'age_s': round(time.time() - b['received_at'], 1), 'draft_group_id': dg,
            'names_needed': bool(dg) and not (_names.get(dg) or {}).get('names')
            and (dg in _pools or any(p['name'].startswith('Player #') for p in picks)),
            'teams': sorted({r['team'] for r in rows if r['team'] != 'FA'}) if rows else None,
            'adp': _adp_ids(rows, find) if rows else None}
