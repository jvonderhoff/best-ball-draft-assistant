#!/usr/bin/env python3
"""Pre-draft check: is the deployed app serving current, real data?

Every check here corresponds to something that has ACTUALLY gone wrong in this
project, each one silent at the time — plausible numbers, no error, nothing logged.
That is the pattern worth defending against, and the reason this is a script you run
rather than a paragraph in CLAUDE.md you are supposed to remember:

  * 2026-08-20  A deploy wiped the players table, it reseeded from the committed
                player_cache.json, and /recommend showed a receiver at ADP 78 against
                DK's live 113 mid-draft. /api/freshness called it `ok` because it
                dated the pool by file mtime, which the deploy had just reset.
  * 2026-08-20  The published payload arrived with no sources_meta, so nothing could
                say how old ESPN or props were behind the numbers V2 was scoring.
  * 2026-08-19  Publishing stopped and prod silently reverted to the frozen local
                fallback build. `source` on /api/projections-v2 is the only tell.
  * earlier     A boot that could not reach Postgres left rankings_seed.json — a
                COMMITTED bootstrap file — serving as the live board at 0.55 of every
                valuation, for two months.
  * earlier     projections_hydrated false drops 356 players from two projection
                sources to one and doubles the ECR blend. Every score shifts,
                nothing errors.

Usage:

    python3 tools/preflight.py                       # checks prod
    python3 tools/preflight.py --target http://localhost:8000

Exits non-zero if anything is FAIL, so it can gate a pre-draft routine. WARN is for
states that are legitimate but worth seeing — most often a recent deploy, where prod
correctly serves the committed seed until the 6h TTL trips.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime

PROD = 'https://best-ball-draft-assistant.onrender.com'
SEED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    'app', 'data', 'player_cache.json')

OK, WARN, FAIL, SKIP = 'OK  ', 'WARN', 'FAIL', 'SKIP'
_results: list[tuple[str, str, str]] = []

# DK's regular-season best-ball drafts run from late winter until week-1 kickoff.
# Outside that window DK closes the draft group and its pool endpoint answers 403
# (measured 2026-12-14: draft group 146136, pool last fetched 2026-09-08), so the pool
# CANNOT refresh and neither can the committed seed. The two checks that FAIL on that
# would then fail every day until next season, and a check that is red for three
# months trains everyone to ignore the whole report — including the playoff lines,
# which are live in December. Outside the window they print SKIP instead.
# `--draft-season` forces them back on, e.g. if DK opens drafts early.
DRAFT_SEASON = ((2, 1), (9, 14))   # (month, day), inclusive


def in_draft_season(today: date | None = None) -> bool:
    d = today or date.today()
    return DRAFT_SEASON[0] <= (d.month, d.day) <= DRAFT_SEASON[1]


def _offseason_note() -> str:
    (m1, d1), (m2, d2) = DRAFT_SEASON
    return (f'offseason — DK best-ball drafts run {m1}/{d1}-{m2}/{d2}, so this cannot '
            'refresh until then (--draft-season to check anyway)')


def check(level: str, name: str, detail: str) -> None:
    _results.append((level, name, detail))


def get(target: str, path: str):
    with urllib.request.urlopen(target.rstrip('/') + path, timeout=45) as r:
        return json.load(r)


def check_freshness(target: str, offseason: bool = False) -> dict:
    """Every row of /api/freshness, with the pool called out separately.

    The pool gets its own line because it is the only source that refreshes on its
    own, so a stale pool means something is wrong rather than something is unrun.
    """
    d = get(target, '/api/freshness')
    items = {i['label'].strip(): i for i in d['items']}

    pool = items.get('DK pool / ADP')
    if pool and offseason and pool['state'] != 'ok':
        check(SKIP, 'DK pool / ADP', f"{pool['age_hours']}h old, {pool['rows']} players — "
                                     + _offseason_note())
    elif pool:
        lvl = {'ok': OK, 'stale': FAIL}.get(pool['state'], WARN)
        # Note the self-healing, because otherwise it reads as a flaky check: the seed
        # comparison below calls /api/players, which trips the 6h TTL and kicks off the
        # background refresh. A genuine FAIL therefore clears on a re-run with nobody
        # having done anything. Saying so beats letting someone conclude the tool
        # is unreliable — and it was a real staleness either way.
        check(lvl, 'DK pool / ADP',
              f"{pool['age_hours']}h old, {pool['rows']} players"
              + ('' if lvl == OK else ' — stale. Running this check triggers a refresh,'
                                      ' so re-run in ~30s and it should clear; if it'
                                      ' does not, the DK fetch itself is failing'))

    if d.get('serving') != 'pushed':
        check(FAIL, 'V2 inputs',
              'serving the LOCAL FALLBACK build — publishing has stopped, and nothing'
              ' else says so. Re-publish from the projections app.')
    else:
        check(OK, 'V2 inputs', 'serving the published payload')

    stale = [k for k, i in items.items() if i['state'] == 'stale' and k != 'DK pool / ADP']
    unknown = [k for k, i in items.items() if i['state'] == 'unknown']
    if stale:
        check(WARN, 'source ages', 'stale: ' + ', '.join(stale))
    if unknown:
        check(WARN, 'source ages', 'age unknown: ' + ', '.join(unknown))
    if not stale and not unknown:
        n = sum(1 for i in items.values() if i['label'].strip().startswith('└'))
        check(OK, 'source ages', f'{n} sources reported, none stale')

    # Handed to check_serving_seed so it can tell "prod IS the seed" from "the seed
    # happens to be current". Returned rather than re-fetched: a second /api/freshness
    # would race the refresh this run's own /api/players call kicks off.
    return items


def check_stores(target: str) -> None:
    """Hydration, which is the difference between a real board and a seed file.

    Counts alone are NOT enough and that is exactly how a two-month-old board went
    unnoticed: by the time anyone calls this endpoint the database has woken up and
    reports a healthy count either way.
    """
    d = get(target, '/api/stores/status')

    if d.get('rankings_hydrated') is True:
        check(OK, 'rankings hydrated', f"{d['external'].get('player_rankings')} ranks from Postgres")
    else:
        check(FAIL, 'rankings hydrated',
              'FALSE — the live board is the committed rankings_seed.json, at 0.55 of'
              ' every valuation. Saving is blocked (409) to protect the real board.')

    ph = d.get('projections_hydrated') or {}
    bad = [k for k, v in ph.items() if v is not True]
    if ph and not bad:
        check(OK, 'projections hydrated', ', '.join(sorted(ph)))
    elif bad:
        check(FAIL, 'projections hydrated',
              f"FALSE for {', '.join(bad)} — V2 may be running on Sleeper alone, with"
              ' the ECR blend doubled. Every score shifts and nothing errors.')

    for key in ('rankings_warning', 'projections_warning'):
        if d.get(key):
            check(WARN, key, str(d[key]))

    if 'UNREACHABLE' in json.dumps(d.get('external', {})):
        check(FAIL, 'Postgres', 'a durable store is UNREACHABLE — writes will not survive a deploy')


def check_serving_seed(target: str, pool_ts: float | None = None) -> None:
    """Is prod serving the committed bootstrap cache rather than a live pool?

    Diagnostic rather than pass/fail: immediately after a deploy this is the CORRECT
    state, because the filesystem is ephemeral and the table reseeds from this file.
    It earns its place by explaining a stale pool instead of leaving it a mystery —
    which is precisely what cost an afternoon on 2026-08-20.
    """
    try:
        with open(SEED) as f:
            seed = json.load(f)
    except Exception as e:
        check(WARN, 'seed comparison', f'could not read the committed cache: {e}')
        return

    seed_players = seed.get('players') or []
    seed_adp = {p['id']: p.get('adp') for p in seed_players if p.get('id')}

    live = get(target, '/api/players')
    live_players = live.get('players') if isinstance(live, dict) else live
    live_adp = {p.get('player_id') or p.get('id'): p.get('adp') for p in live_players}

    shared = [k for k in seed_adp if k in live_adp and seed_adp[k] is not None]
    if not shared:
        check(WARN, 'seed comparison', 'no overlapping ids — cannot compare')
        return
    identical = sum(1 for k in shared if seed_adp[k] == live_adp[k])
    pct = identical / len(shared) * 100

    # **Matching ADPs are NOT enough to conclude prod is serving the seed**, and
    # assuming they were produced a wrong warning the day this was written: a freshly
    # committed seed and a fresh pull agree almost perfectly, because ADP barely moves
    # in a few hours. Identical values have two very different causes and only the
    # TIMESTAMP separates them — if prod's pool was fetched at the same moment the seed
    # was, it IS the seed. Same lesson as rankings_hydrated: check that the thing
    # happened, do not infer it from a signal that looks the same either way.
    seed_ts = seed.get('fetched_at')
    same_fetch = (seed_ts and pool_ts and abs(pool_ts - seed_ts) < 60)

    if same_fetch:
        check(WARN, 'seed comparison',
              f'prod is serving the COMMITTED SEED — its pool has the seed\'s own '
              f'fetch time ({pct:.0f}% of ADPs identical). Normal right after a deploy;'
              ' it clears on the next /api/players call once the 6h TTL trips.')
    elif pct > 95:
        check(OK, 'seed comparison',
              f'{pct:.0f}% of ADPs match the seed, but prod fetched its own pool — the'
              ' seed is simply current too')
    else:
        check(OK, 'seed comparison',
              f'{pct:.0f}% match the committed seed — prod has pulled a live pool')


def check_seed_age() -> None:
    """How old is the file the NEXT cold start will serve?

    Every other check here asks what prod is serving right now. This one asks what it
    will serve the moment it spins down, which on Render's free tier is routine rather
    than exceptional — the filesystem is wiped, `_seed_players_if_empty` repopulates
    the players table from the committed player_cache.json, and that snapshot is the
    board until the 6h TTL trips.

    It is the only check that reads the LOCAL working tree, and deliberately so: by
    the time a stale seed is visible in prod it has already been served into a draft.
    Twice now, and neither was noticed from the server side, because from the server
    side nothing is wrong.

      * 2026-08-20  seed 92.6h old  -> a receiver at ADP 78 against DK's live 113.
      * 2026-08-29  seed 109.7h old -> Gadsden II at 178 against DK's 184.4, mid-draft.

    FAIL rather than WARN past three days, because the remediation is one command and
    a check you are allowed to keep ignoring is not a check.
    """
    try:
        with open(SEED) as f:
            ts = json.load(f).get('fetched_at')
    except Exception as e:
        check(FAIL, 'seed age', f'could not read the committed cache: {e}')
        return
    if not ts:
        check(FAIL, 'seed age', 'no fetched_at in player_cache.json — a cold start '
                                'would serve a pool of unknowable age')
        return

    age = (time.time() - ts) / 3600
    when = datetime.fromtimestamp(ts).strftime('%Y-%m-%d %H:%M')
    fix = 'python3 tools/refresh-seed.py, then commit it'
    if age > 72:
        check(FAIL, 'seed age', f'committed seed is {age / 24:.1f} DAYS old ({when}) — '
                                f'this is what the next cold start serves. {fix}')
    elif age > 24:
        check(WARN, 'seed age', f'committed seed is {age:.0f}h old ({when}) — the next '
                                f'cold start serves it until the 6h TTL trips. {fix}')
    else:
        check(OK, 'seed age', f'committed seed is {age:.0f}h old ({when})')


def check_playoff(target: str) -> None:
    """Playoff best ball inputs (`--playoff`): pushed, final, fresh.

    Every one of these reads as a normal page when it is wrong. Provisional seeds
    simulate a bracket that will not happen; a day-old push misses the wild-card
    lines; an injury file from before Friday's reports values a player who is out.
    """
    try:
        d = get(target, '/api/playoff/data')
    except urllib.error.HTTPError as e:
        check(FAIL, 'playoff inputs', f'{e.code}: nothing pushed — cli.py playoff-publish '
                                      'in ../projections')
        return
    b, m = d['bracket'], d['players']['meta']
    season_sim = b.get('mode') == 'season_sim'
    if season_sim:
        # Mid-season drafting (DK opens these in November): the seeds are
        # simulated on purpose, from the results and lines at build time.
        check(OK, 'playoff seeds', f"simulated: {b.get('remaining_games')} regular-season games "
                                   f"left at build, {b.get('sims')} finishes, {m.get('players')} players "
                                   f"on {len(m.get('teams') or [])} teams")
    elif not b.get('seeds_final'):
        check(FAIL, 'playoff seeds', 'PROVISIONAL — the regular season was unfinished '
                                     'when the bracket was built; rebuild and republish')
    else:
        check(OK, 'playoff seeds', f"final, season {b['season']}")
    age = d.get('age_hours')
    # Mid-season the inputs move once a week (results, then next week's lines);
    # in draft week, wild-card lines and Friday injury reports move them daily.
    warn_h, fail_h = (72, 192) if season_sim else (12, 48)
    lvl = FAIL if age is None or age > fail_h else WARN if age > warn_h else OK
    # Mid-season `fixed` (priced playoff games) is always empty; the priced games
    # that matter are the regular-season ones still to play.
    priced = (f"{b.get('remaining_priced', 0)} of {b.get('remaining_games', 0)} remaining games at moneylines"
              if season_sim else f"{len(b.get('fixed', []))} playoff games priced")
    check(lvl, 'playoff push age', f"{age}h old, source {d.get('source')}, lines through "
                                   f"week {b.get('lines_through_week')}, {priced}")
    if d.get('source') != 'postgres':
        check(WARN, 'playoff durability', f"served from {d.get('source')} — the next cold "
                                          'start may lose it')
    inj = m.get('sleeper_players_age_h')
    check(WARN if inj is None or inj > 24 else OK, 'playoff injuries',
          f'injury file was {inj}h old at export')


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--target', default=os.environ.get('DRAFT_APP_URL', PROD))
    ap.add_argument('--playoff', action='store_true',
                    help='also check the playoff best-ball inputs (before a /playoff draft)')
    ap.add_argument('--draft-season', action='store_true',
                    help='run the DK pool and seed-age checks even outside DRAFT_SEASON')
    args = ap.parse_args()
    offseason = not (args.draft_season or in_draft_season())

    print(f'preflight: {args.target}\n')
    # check_freshness runs first and hands over the pool timestamp: the seed check
    # needs it, and re-fetching would race the refresh its own /api/players call starts.
    items = {}
    for fn in (check_freshness, check_stores, check_serving_seed, check_seed_age):
        try:
            if fn is check_seed_age and offseason:
                check(SKIP, 'seed age', _offseason_note())
            elif fn is check_seed_age:
                fn()          # local working tree, not the deployed target
            elif fn is check_freshness:
                items = fn(args.target, offseason) or {}
            elif fn is check_serving_seed:
                pool = (items or {}).get('DK pool / ADP') or {}
                fn(args.target, pool.get('updated_at'))
            else:
                got = fn(args.target)
                if isinstance(got, dict):
                    items = got
        except Exception as e:
            check(FAIL, fn.__name__.replace('check_', ''), f'check itself failed: {e}')

    if args.playoff:
        try:
            check_playoff(args.target)
        except Exception as e:
            check(FAIL, 'playoff', f'check itself failed: {e}')

    for level, name, detail in _results:
        print(f'  [{level}] {name:<24} {detail}')

    fails = sum(1 for l, _, _ in _results if l == FAIL)
    warns = sum(1 for l, _, _ in _results if l == WARN)
    skips = sum(1 for l, _, _ in _results if l == SKIP)
    print(f'\n{"FAIL" if fails else "PASS"} — {fails} failing, {warns} worth a look'
          + (f', {skips} skipped (offseason)' if skips else ''))
    if fails:
        print('Do not draft against this until it is resolved.')
    return 1 if fails else 0


if __name__ == '__main__':
    raise SystemExit(main())
