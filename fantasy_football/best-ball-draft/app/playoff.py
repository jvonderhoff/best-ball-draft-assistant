"""Playoff best ball, server side: validate the pushed inputs, join DK's playoff
pool and live picks to the projections export. docs/PLAYOFF_DESIGN.md step 3.

The simulator and recommender run in the browser (static/playoff-sim.js,
static/recommender-playoff.js). This module exists so that the two joins that
need NAME MATCHING happen here, through app/data/names.py, the one matcher this
repo is allowed (../CLAUDE.md, checked by tools/check_rules.py) -- not in a
third copy in JavaScript.

Join order, both joins: dk_player_id, then normalize_name + team, then
normalize_name alone if that is unique. Anything else is UNMATCHED and returned
as such: a DK player the export does not know cannot be valued, and saying so
beats scoring him as a generic body (the failure V2 had, CLAUDE.md "Name
matching").
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from app.data.names import normalize_name

MIRROR = Path(__file__).resolve().parent / 'data' / 'pushed_playoff.json'
REQUIRED_BRACKET = ('season', 'seeds', 'ratings', 'hfa', 'sigma', 'reach')
REQUIRED_PLAYERS = ('meta', 'params', 'team_implied', 'players')


def validate(payload: dict) -> str | None:
    """A reason to refuse, or None. Refused rather than stored, because a bad
    payload produces plausible recommendations rather than an error."""
    if not isinstance(payload, dict):
        return 'body must be a JSON object'
    br, pl = payload.get('bracket'), payload.get('players')
    if not isinstance(br, dict) or not isinstance(pl, dict):
        return 'body needs {"bracket": ..., "players": ...}'
    for k in REQUIRED_BRACKET:
        if k not in br:
            return f'bracket missing {k!r}'
    for k in REQUIRED_PLAYERS:
        if k not in pl:
            return f'players missing {k!r}'
    if br['season'] != pl['meta'].get('season'):
        return f"bracket is season {br['season']}, players are {pl['meta'].get('season')}"
    if br.get('mode') == 'season_sim':
        # Mid-season (projections pipeline/season_sim.py): every team can still
        # get in, so all 32 are exported, and the seeds that matter are the
        # sampled ones -- each of which must itself be a whole bracket.
        teams = set(br.get('conf') or {})
        if len(teams) != 32:
            return f'season-sim bracket lists {len(teams)} teams, not 32'
        seasons = br.get('seasons') or []
        if not seasons:
            return 'season-sim bracket has no simulated seasons'
        if any(len(s.get('t', [])) not in (12, 14) or len(set(s['t'])) != len(s['t'])
               or len(s.get('d', [])) != len(s['t']) for s in seasons):
            return 'a simulated season is not a whole bracket'
    else:
        teams = {t for c in br['seeds'].values() for t in c}
        if len(teams) not in (12, 14):
            return f'bracket has {len(teams)} distinct seeded teams'
    if set(pl['meta'].get('teams') or []) != teams:
        return 'players were exported for a different bracket (team sets differ)'
    if not pl['players']:
        return 'no players'
    starters = {}
    for p in pl['players']:
        if p.get('role') == 'starter':
            starters[p['team']] = starters.get(p['team'], 0) + 1
    bad = sorted(t for t in teams if starters.get(t) != 1)
    if bad:
        # A team with no starting QB passes nobody; with two, both are simulated
        # starting every game. Either is silent downstream.
        return f'not exactly one starting QB: {bad}'
    return None


# The payload, kept in memory (2026-12-20). Until then every request read the
# whole ~0.9 MB row from Postgres, and /playoff polls /api/playoff/board every
# 3-6 s through a live draft: ~1 GB an hour, which used up Neon's 5 GB monthly
# transfer on 2026-12-19 and leaves the app unable to reach its database. Now a
# request asks Postgres only when the row was written (a few bytes), at most once
# per _CACHE_CHECK_S, and pulls the payload only when that changed -- so a publish
# that reached another instance (a deploy overlap) still shows up here within a
# minute. Callers only read the payload; nothing may mutate it.
_cache = {'payload': None, 'stamp': None, 'checked': 0.0}
_CACHE_CHECK_S = 60


def store(payload: dict) -> dict:
    from app import playoff_store
    payload = {**payload, 'uploaded_at': time.time()}
    durable = playoff_store.save(payload)
    MIRROR.write_text(json.dumps(payload))
    # Postgres stamps its own uploaded_at; re-read it on the next check rather than
    # guess, so the cache keeps this payload but compares against the stored stamp.
    _cache.update(payload=payload if durable else None, stamp=None, checked=0.0)
    if durable:
        _cache['stamp'] = playoff_store.uploaded_at()
        _cache['checked'] = time.time()
    return {'durable': durable, 'uploaded_at': payload['uploaded_at']}


def load() -> tuple[dict | None, str]:
    """(payload, source). Postgres when reachable -- the mirror may be another
    instance's leftover -- else the disk mirror, else nothing. Postgres is read
    through the in-memory copy above."""
    from app import playoff_store
    now = time.time()
    if _cache['payload'] is not None and now - _cache['checked'] < _CACHE_CHECK_S:
        return _cache['payload'], 'postgres'
    if _cache['payload'] is not None:
        stamp = playoff_store.uploaded_at()
        if stamp is None:                       # unreachable: the copy we have beats the disk
            _cache['checked'] = now
            return _cache['payload'], 'postgres (cached; store unreachable)'
        if stamp == _cache['stamp']:
            _cache['checked'] = now
            return _cache['payload'], 'postgres'
    stamp = playoff_store.uploaded_at()
    stored = playoff_store.load()
    if stored:
        MIRROR.write_text(json.dumps(stored))
        _cache.update(payload=stored, stamp=stamp, checked=now)
        return stored, 'postgres'
    _cache.update(payload=None, stamp=None, checked=0.0)
    if MIRROR.exists():
        try:
            return json.loads(MIRROR.read_text()), 'disk' if stored is None else 'disk (postgres empty)'
        except ValueError:
            pass
    return None, 'none'


def _index(players: list):
    by_dk, by_name_team, by_name = {}, {}, {}
    for p in players:
        if p.get('dk_player_id'):
            by_dk[str(p['dk_player_id'])] = p
        k = normalize_name(p['name'])
        by_name_team[(k, p['team'])] = p
        by_name.setdefault(k, []).append(p)
    return by_dk, by_name_team, by_name


def _match(idx, dk_id, name, team):
    by_dk, by_name_team, by_name = idx
    if dk_id and str(dk_id) in by_dk:
        return by_dk[str(dk_id)], 'id'
    k = normalize_name(name)
    if (k, team) in by_name_team:
        return by_name_team[(k, team)], 'name+team'
    cands = by_name.get(k, [])
    if len(cands) == 1:
        return cands[0], 'name'
    return None, None


def join_pool(pool: list, players: list) -> dict:
    """DK pool rows {name, pos, team, adp, dk_id} -> each with the export's gsis_id.

    Only QB/RB/WR/TE are joined; DK may list others and the simulator has no model
    for them. Unmatched skill players are returned by name, not dropped.
    """
    idx = _index(players)
    rows, unmatched, how = [], [], {}
    for r in pool:
        if r.get('pos') not in ('QB', 'RB', 'WR', 'TE'):
            continue
        p, via = _match(idx, r.get('dk_id'), r.get('name'), r.get('team'))
        if not p:
            unmatched.append({'name': r.get('name'), 'team': r.get('team'),
                              'pos': r.get('pos'), 'adp': r.get('adp')})
            continue
        how[via] = how.get(via, 0) + 1
        rows.append({'gsis_id': p['gsis_id'], 'dk_id': r.get('dk_id'), 'name': r.get('name'),
                     'pos': r.get('pos'), 'team': r.get('team'), 'adp': r.get('adp')})
    return {'players': rows, 'unmatched': unmatched, 'matched_by': how}


def map_picks(picks: list, players: list) -> dict:
    """Live DK picks -> each with gsis_id (None if unmatched, and listed)."""
    idx = _index(players)
    out, unmatched = [], []
    for pk in picks:
        p, via = _match(idx, None, pk.get('player_name'), pk.get('team'))
        out.append({**pk, 'gsis_id': p['gsis_id'] if p else None, 'matched_by': via})
        if not p:
            unmatched.append(pk.get('player_name'))
    return {'picks': out, 'unmatched': unmatched}


POOL_MIRROR = Path(__file__).resolve().parent / 'data' / 'pushed_playoff_pools.json'


def _pool_mirror() -> dict:
    try:
        return json.loads(POOL_MIRROR.read_text()) if POOL_MIRROR.exists() else {}
    except ValueError:
        return {}


def save_pool(draft_group: str, joined: dict) -> bool:
    """DK's pool for a draft group, kept past a restart (playoff_store.save_pool
    says why). Postgres when it is there; the disk mirror always, which is all
    local dev has. Returns whether the durable write happened."""
    from app import playoff_store
    durable = playoff_store.save_pool(draft_group, joined)
    m = _pool_mirror()
    day = time.strftime('%Y-%m-%d', time.gmtime())
    m[f'{draft_group}|{day}'] = {'joined': joined, 'fetched_at': time.time()}
    if _pools_cache['rows'] is not None:
        _pools_cache['rows'][(str(draft_group), day)] = (time.time(), joined)
    try:
        POOL_MIRROR.write_text(json.dumps(m))
    except OSError:
        pass
    return durable


# The saved pools and drafts, kept in memory like the payload (2026-12-20, Neon's
# 5 GB transfer used up on 2026-12-19). Every write in this process updates the
# copy, so it is never behind its own saves; it re-reads Postgres every
# _LISTS_TTL_S to pick up a write that reached another instance. Nothing in the
# app writes these tables except save_pool / save_draft below. Callers only read.
_LISTS_TTL_S = 600
_pools_cache = {'rows': None, 'at': 0.0}    # (draft_group, day) -> (fetched_at, joined)
_drafts_cache = {'data': None, 'at': 0.0}   # draft_id -> rec


def _pools() -> tuple:
    """({(draft_group, day): (fetched_at, joined)}, source), or (None, None) when
    Postgres has never answered this process."""
    from app import playoff_store
    now = time.time()
    if _pools_cache['rows'] is not None and now - _pools_cache['at'] < _LISTS_TTL_S:
        return _pools_cache['rows'], 'postgres'
    got = playoff_store.load_pools()
    if got is not None:
        _pools_cache.update(rows={(dg, d): (at, j) for dg, d, at, j in got}, at=now)
        return _pools_cache['rows'], 'postgres'
    if _pools_cache['rows'] is not None:
        _pools_cache['at'] = now          # store down: keep serving the copy, retry later
        return _pools_cache['rows'], 'postgres (cached; store unreachable)'
    return None, None


def load_pool(draft_group: str | None = None, day: str | None = None):
    """(joined, fetched_at, draft_group, day, source) for the newest saved pool
    matching, or None. Postgres first (through the copy above): the mirror may be
    another instance's."""
    rows, source = _pools()
    if rows:
        hit = max(((at, j, dg, d) for (dg, d), (at, j) in rows.items()
                   if not (draft_group and dg != str(draft_group)) and not (day and d != day)),
                  key=lambda r: r[0], default=None)
        if hit:
            return hit[1], hit[0], hit[2], hit[3], source
    best = None
    for k, v in _pool_mirror().items():
        dg, d = k.split('|', 1)
        if (draft_group and dg != str(draft_group)) or (day and d != day):
            continue
        if not best or v['fetched_at'] > best[1]:
            best = (v['joined'], v['fetched_at'], dg, d, 'disk')
    return best


def list_pools() -> list:
    rows, _ = _pools()
    if rows:
        return sorted(({'draft_group': dg, 'day': d, 'fetched_at': at, 'players': len(j.get('players', []))}
                       for (dg, d), (at, j) in rows.items()), key=lambda r: -r['fetched_at'])
    rows = [{'draft_group': k.split('|')[0], 'day': k.split('|')[1], 'fetched_at': v['fetched_at'],
             'players': len(v['joined'].get('players', []))} for k, v in _pool_mirror().items()]
    return sorted(rows, key=lambda r: -r['fetched_at'])


DRAFTS_MIRROR = Path(__file__).resolve().parent / 'data' / 'pushed_playoff_drafts.json'


def _drafts_mirror() -> dict:
    try:
        return json.loads(DRAFTS_MIRROR.read_text()) if DRAFTS_MIRROR.exists() else {}
    except ValueError:
        return {}


def save_draft(draft_id: str, rec: dict) -> bool:
    """One of my playoff drafts, kept past a restart (playoff_store.save_draft says
    why). Postgres when it is there; the disk mirror always, which is all local dev
    has. Returns whether the durable write happened."""
    from app import playoff_store
    durable = playoff_store.save_draft(draft_id, rec)
    m = _drafts_mirror()
    m[str(draft_id)] = rec
    if _drafts_cache['data'] is not None:
        _drafts_cache['data'][str(draft_id)] = rec
    try:
        DRAFTS_MIRROR.write_text(json.dumps(m))
    except OSError:
        pass
    return durable


def load_drafts() -> tuple:
    """({draft_id: rec}, source). Postgres first: the mirror may be another
    instance's, or a dev machine's."""
    from app import playoff_store
    now = time.time()
    if _drafts_cache['data'] is not None and now - _drafts_cache['at'] < _LISTS_TTL_S:
        return dict(_drafts_cache['data']), 'postgres'
    got = playoff_store.load_drafts()
    if got is not None:
        _drafts_cache.update(data=got, at=now)
        return dict(got), 'postgres'
    if _drafts_cache['data'] is not None:
        _drafts_cache['at'] = now
        return dict(_drafts_cache['data']), 'postgres (cached; store unreachable)'
    return _drafts_mirror(), 'disk'
