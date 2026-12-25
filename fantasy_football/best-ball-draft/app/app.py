from flask import Flask, render_template, jsonify, request, redirect, url_for
from flask_cors import CORS
from app.database import init_db, save_draft, get_all_drafts, get_exposure, delete_draft, get_rankings, save_rankings, save_props, get_all_props, save_projections, get_raw_projections, projections_meta, save_yahoo_projections, get_yahoo_projections, yahoo_projections_meta
import json
import os
import re
import time
import threading
import requests as req_lib

basedir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

app = Flask(__name__,
    template_folder=os.path.join(basedir, 'templates'),
    static_folder=os.path.join(basedir, 'static')
)
app.secret_key = 'best-ball-secret-key-2024'
CORS(app, resources={r"/*": {"origins": "*"}})


@app.template_global()
def asset(filename):
    """
    Static URL with a cache-busting token derived from the file's mtime.

    Hand-maintained ?v=N query strings do not work in practice: the number gets
    bumped once and the file keeps changing, so browsers serve stale JavaScript
    while the server has the new version. That failure is silent and genuinely
    confusing — the recommender appeared not to reflect fixes that were in fact
    deployed. Deriving the token from mtime means it changes exactly when the
    file does, and never when it doesn't.
    """
    path = os.path.join(app.static_folder, filename)
    try:
        stamp = int(os.path.getmtime(path))
    except OSError:
        stamp = 0
    return f'/static/{filename}?v={stamp}'

# Make app.logger.info() visible under gunicorn on Render (default would hide INFO).
import logging
_gunicorn_logger = logging.getLogger('gunicorn.error')
if _gunicorn_logger.handlers:
    app.logger.handlers = _gunicorn_logger.handlers
app.logger.setLevel(logging.INFO)

@app.after_request
def add_pna_header(response):
    """Chrome Private Network Access — allow requests from public sites to this LAN server."""
    if request.method == 'OPTIONS':
        response.headers['Access-Control-Allow-Private-Network'] = 'true'
    return response

init_db()

# ── Player name index (built at startup) ──────────────────────────────────────
# Used by the DOM-text endpoint to match player names found on the DK page.
_PLAYERS_BY_NAME  = {}   # lowercase full name → player dict
_PLAYERS_BY_LAST  = {}   # lowercase "last pos" → [player dict, …]
_PLAYERS_BY_ABBR  = {}   # "A_lastname_POS" → player dict  (single, first-write/low-ADP wins)
_PLAYERS_BY_ABBR_MULTI = {}  # "A_lastname_POS" → [player, …]  (all candidates; for collision disambiguation)
_PLAYERS_BY_ID    = {}   # "dk_42775000" → player dict  (DK id lookup for live picks)

def _load_players_index():
    """Build the fast lookup dicts from the players table.

    Reads the DB, which is what `/api/players/refresh` and the background pool
    refresh actually WRITE. Until 2026-09-08 this parsed the Chrome extension's
    `players.js` instead — a file no refresh ever wrote — so every call that
    called itself a reload re-read a June snapshot, and on Render, where the
    extension directory was never deployed, the index was silently empty and
    `/api/dk-dom-text` matched nothing at all. Bug class 1: the reload looked the
    same whether or not it had done anything.

    `get_players()` returns rows ordered by ADP in the same shape the old file
    used, so the lowest-ADP-wins tie-break below is unchanged.
    """
    try:
        from app.database import get_players as db_get_players
        players = db_get_players()
    except Exception as e:
        print(f"[Players] Could not load index: {e}")
        return

    if not players:
        # An empty table is not an empty index — keep serving the last good one
        # rather than quietly dropping every name the draft page matches on.
        print("[Players] players table is empty; keeping the existing index "
              f"({len(_PLAYERS_BY_NAME)} players)")
        return

    # Rebuild, don't append. These are module-level dicts and two of them hold
    # LISTS, so a reload that only added would grow a duplicate candidate per
    # refresh and make abbreviation disambiguation worse every time it ran.
    _PLAYERS_BY_NAME.clear()
    _PLAYERS_BY_LAST.clear()
    _PLAYERS_BY_ABBR.clear()
    _PLAYERS_BY_ABBR_MULTI.clear()
    _PLAYERS_BY_ID.clear()

    for p in players:
        name = p.get('name', '')
        if not name:
            continue
        lname = name.lower()
        _PLAYERS_BY_NAME[lname] = p
        parts = name.split()
        pos = p.get('pos', '')
        if len(parts) >= 2:
            # "lastname_pos" index
            key = f"{parts[-1].lower()}_{pos}"
            _PLAYERS_BY_LAST.setdefault(key, []).append(p)
            # "Initial_lastname_pos" index for DK abbreviated names ("J. Gibbs RB")
            initial = parts[0][0].upper()
            # Use the LAST significant word as lastname (skip Jr./Sr./II/III/IV)
            suffixes = {'jr', 'sr', 'ii', 'iii', 'iv', 'v'}
            last = parts[-1].lower().rstrip('.')
            if last in suffixes and len(parts) >= 3:
                last = parts[-2].lower().rstrip('.')
            abbr_key = f"{initial}_{last}_{pos}"
            # Single-entry dict: first write (lowest ADP) wins for quick lookup
            _PLAYERS_BY_ABBR.setdefault(abbr_key, p)
            _PLAYERS_BY_ABBR.setdefault(f"{initial}_{last}", p)
            # Multi-entry list: ALL candidates stored for round-based disambiguation
            _PLAYERS_BY_ABBR_MULTI.setdefault(abbr_key, []).append(p)
            _PLAYERS_BY_ABBR_MULTI.setdefault(f"{initial}_{last}", []).append(p)
        # ID index — DK IDs are "dk_XXXXXXX"
        pid = p.get('id', '')
        if pid:
            _PLAYERS_BY_ID[pid] = p
    print(f"[Players] Loaded {len(_PLAYERS_BY_NAME)} players, "
          f"{len(_PLAYERS_BY_ABBR)} abbr keys, {len(_PLAYERS_BY_ID)} id keys")

_load_players_index()


@app.route('/')
def index():
    return redirect(url_for('recommend_page'))

@app.route('/history')
def history():
    return render_template('history.html')


# ── Draft history ─────────────────────────────────────────────────────────────

@app.route('/api/drafts/import', methods=['POST'])
def import_draft():
    """
    Import a completed draft directly from the extension.
    Body: { dk_draft_id, my_position, picks: [{id,name,pos,team,adp},...] }
    """
    data = request.get_json()
    picks = data.get('picks', [])
    if not picks:
        return jsonify({'error': 'No picks provided'}), 400
    try:
        draft_id, created = save_draft(
            num_teams   = 12,
            my_position = data.get('my_position', 0),
            picks       = picks,
            contest     = data.get('contest', ''),
            dk_draft_id = data.get('dk_draft_id'),
            entry_fee   = data.get('entry_fee'),
            drafted_at  = data.get('drafted_at'),
        )
        return jsonify({'success': True, 'draft_id': draft_id, 'duplicate': not created})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/drafts', methods=['GET'])
def list_drafts():
    return jsonify(get_all_drafts())


@app.route('/api/drafts/sync-from-dk', methods=['POST'])
def sync_drafts_from_dk():
    """Pull completed drafts straight from DK into history (persists to Neon).

    Body (all optional):
      { "draft_id": "191061875" }   one draft, or
      { "ids": ["...", "..."] }     several, or
      {}                            all known saved draft IDs
      { "min_picks": 18 }           completeness threshold
      { "include_incomplete": true} also pull drafts still in progress (default on)
      { "force": true }             re-pull drafts already stored complete
                                    (default off — the skip is what keeps this
                                    request inside the 120s worker timeout)
    Works for past drafts AND a freshly-finished one — same path either way.
    Requires DK cookies + a cached user GUID on this instance.
    """
    from app.dk_import import import_many, import_completed_contests, DEFAULT_MIN_PICKS
    data = request.get_json(silent=True) or {}
    min_picks = int(data.get('min_picks', DEFAULT_MIN_PICKS))

    # Explicit IDs → board path for those specific drafts.
    # Default (no ids) → discover all contests via My Contests and board-import the
    # completed ones, preserving real pick numbers and draft position.
    if data.get('draft_id') or data.get('ids'):
        ids = [str(data['draft_id'])] if data.get('draft_id') else [str(i) for i in data['ids']]
        items = [{'id': i,
                  'entry_id': (_saved_draft_ids.get(i) or {}).get('entry_id'),
                  'name': (_saved_draft_ids.get(i) or {}).get('name')} for i in ids]
        results = import_many(items, min_picks=min_picks)
    else:
        # In-progress drafts count too: the drafts you are mid-way through are exactly
        # the ones whose exposure should be steering the pick you are about to make.
        # They re-import cleanly (save_draft updates in place), so a draft pulled at
        # pick 7 is completed by the next sync.
        # force=true re-pulls drafts already stored complete. Off by default:
        # that skip is what keeps this request inside the worker timeout.
        results = import_completed_contests(
            min_picks=min_picks,
            include_incomplete=bool(data.get('include_incomplete', True)),
            force=bool(data.get('force')),
        )

    imported = sum(1 for r in results if r['status'] == 'imported')
    updated = sum(1 for r in results if r['status'] == 'updated')
    skipped = sum(1 for r in results if r['status'] == 'skipped')
    app.logger.info(f'[sync-from-dk] {imported} imported, {updated} updated, '
                    f'{skipped} skipped of {len(results)}')
    return jsonify({'ok': True, 'imported': imported, 'updated': updated,
                    'skipped': skipped, 'results': results})


@app.route('/api/drafts/exposure', methods=['GET'])
def exposure():
    return jsonify(get_exposure())


@app.route('/api/drafts/<int:draft_id>', methods=['DELETE'])
def delete_draft_route(draft_id):
    delete_draft(draft_id)
    return jsonify({'success': True})


# ── Player data ───────────────────────────────────────────────────────────────

@app.route('/api/players/refresh', methods=['POST'])
def refresh_players():
    try:
        from app.data.api_fetcher import fetch_players
        from app.database import refresh_players as db_refresh_players
        players = fetch_players(force_refresh=True)
        db_refresh_players(players)
        _load_players_index()  # reload in-memory pick-matching index
        return jsonify({'success': True, 'player_count': len(players)})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ── Player rankings ───────────────────────────────────────────────────────────

@app.route('/rankings')
def rankings_page():
    return render_template('rankings.html')


@app.route('/sandbox')
def sandbox_page():
    return render_template('sandbox.html')


@app.route('/api/rankings', methods=['GET'])
def get_rankings_route():
    return jsonify(get_rankings())


@app.route('/api/rankings/save', methods=['POST'])
def save_rankings_route():
    data = request.get_json()
    rankings = data.get('rankings', [])
    if not isinstance(rankings, list):
        return jsonify({'error': 'rankings must be a list'}), 400
    # save_rankings writes the local cache AND write-throughs to the durable
    # external store (DATABASE_URL), which is what survives spin-downs/deploys.
    from app import rankings_store
    from app.database import RankingsNotHydrated
    try:
        count = save_rankings(rankings)
    except RankingsNotHydrated as e:
        # 409 rather than 500: the request is fine, the server's state is not.
        return jsonify({'ok': False, 'error': str(e), 'not_hydrated': True}), 409
    where = 'DB + external store' if rankings_store.external_enabled() else 'local DB only (no DATABASE_URL)'
    app.logger.info(f'[rankings/save] saved {count} rankings -> {where}')
    return jsonify({'ok': True, 'saved': count})


@app.route('/api/rankings/download-seed', methods=['GET'])
def download_rankings_seed():
    """Download current ranked players as rankings_seed.json for committing to the repo."""
    players = get_rankings()
    seed = [
        {'player_id': p['player_id'], 'custom_rank': p['custom_rank'], 'notes': p.get('notes', '')}
        for p in players if p['custom_rank'] is not None
    ]
    from flask import Response
    return Response(
        json.dumps(seed, indent=2),
        mimetype='application/json',
        headers={'Content-Disposition': 'attachment; filename="rankings_seed.json"'}
    )


# ── Betting props ─────────────────────────────────────────────────────────────

@app.route('/api/props', methods=['GET'])
def get_props():
    return jsonify(get_all_props())


@app.route('/api/projections', methods=['GET'])
def get_projections():
    """
    Return { player_id: { mean, weekly_stddev, source } } keyed by DK player ID.

    Priority:
      1. FantasyPros season projections (player_projections table) — full PPR fpts
      2. DK prop lines (player_props table) — converted to PPR fpts
      (ADP-based fallback handled client-side for remaining players)

    Weekly stddev = position CV × weekly mean (WR 0.75, TE 0.65, RB 0.55, QB 0.35).
    """
    _suffixes = {'jr', 'sr', 'ii', 'iii', 'iv', 'v'}
    def normalize(name):
        n = re.sub(r'[.\']', '', name.lower()).strip()
        parts = n.split()
        if parts and parts[-1] in _suffixes:
            parts = parts[:-1]
        return ' '.join(parts)

    pos_cv = {'QB': 0.35, 'RB': 0.55, 'WR': 0.75, 'TE': 0.65}

    # Load FantasyPros projections (keyed by player_name as stored)
    fp_raw = get_raw_projections()
    fp_by_norm = {normalize(k): v for k, v in fp_raw.items()}

    # Load prop lines as fallback
    from app.database import get_db
    with get_db() as conn:
        prop_rows = conn.execute('SELECT player_name, prop_type, line FROM player_props').fetchall()
    props_by_name = {}
    for r in prop_rows:
        props_by_name.setdefault(r['player_name'].lower(), {})[r['prop_type']] = r['line']
    props_by_norm = {normalize(k): v for k, v in props_by_name.items()}

    result = {}
    for raw_name, player in _PLAYERS_BY_NAME.items():
        pid = player.get('id')
        pos = player.get('pos', 'WR')
        if not pid:
            continue

        norm = normalize(raw_name)
        mean = source = None

        # 1. FantasyPros
        fp = fp_raw.get(raw_name) or fp_by_norm.get(norm)
        if fp and fp.get('fpts'):
            mean   = fp['fpts']
            source = 'fp'

        # 2. Prop lines
        if mean is None:
            p = props_by_name.get(raw_name) or props_by_norm.get(norm)
            if p:
                mean = (
                    p.get('pass_yd', 0) * 0.04 +
                    p.get('pass_td', 0) * 4 +
                    p.get('rush_yd', 0) * 0.1 +
                    p.get('rush_td', 0) * 6 +
                    p.get('rec_yd',  0) * 0.1 +
                    p.get('rec_yd',  0) / 9 +
                    p.get('rec_td',  0) * 6
                )
                source = 'props'

        if mean and mean > 0:
            weekly_mean = mean / 17
            result[pid] = {
                'mean':          round(mean, 1),
                'weekly_stddev': round(weekly_mean * pos_cv.get(pos, 0.5), 2),
                'source':        source,
            }

    return jsonify(result)


@app.route('/api/projections/refresh', methods=['POST'])
def refresh_projections():
    """Scrape fresh FantasyPros PPR projections and store them."""
    try:
        from app.data.fantasypros_fetcher import fetch_projections
        projections = fetch_projections(verbose=True)
        if not projections:
            return jsonify({'ok': False, 'error': 'No projections returned — FantasyPros may require JS rendering or the page structure changed'}), 200
        count = save_projections(projections)
        return jsonify({'ok': True, 'players': count, 'source': 'FantasyPros'})
    except Exception as e:
        import traceback
        return jsonify({'ok': False, 'error': str(e), 'trace': traceback.format_exc()}), 500


@app.route('/api/projections/meta', methods=['GET'])
def get_projections_meta():
    """Freshness of the projections V2 actually scores with.

    This used to report the `player_projections` table alone, which is fed by the
    FantasyPros season scraper — a source §6 records as dead (paywalled to a
    10-per-position teaser). So it answered "0 projections, last updated never" while
    458 ESPN rows and a full blended cache sat behind it. Reporting nothing is worse
    than reporting nothing exists, because it looks like an outage rather than an
    unused table.

    Now leads with the blended cache — Sleeper + ESPN + ECR + props — and keeps the
    per-source counts underneath so a genuinely empty source is still visible.
    """
    from app.projections import cache_meta, read_pushed, payload_meta
    from app import projections_store
    out = cache_meta()

    # Which path V2 is actually being served, first — since the analysis split the
    # blended local cache below is the FALLBACK, not necessarily what the model
    # scored with. Reporting only the local cache's freshness would answer a
    # question nobody asked while the pushed payload silently aged.
    served = read_pushed()
    out['serving'] = 'pushed' if served else 'local'
    out['pushed'] = payload_meta(served) if served else None

    # Count the tables directly, the way /api/stores/status does.
    #
    # The obvious helpers are both wrong for this: get_raw_projections() reads
    # `player_projections`, which is the dead FantasyPros table rather than ESPN, and
    # get_all_props() returns {book: {player: ...}} so len() counts BOOKS (2), not
    # props (467). Using them reported espn=0 / props=2 against a store holding
    # 458 and 467 — the exact class of wrong-table reporting this endpoint was fixed
    # to stop doing.
    out['sources'] = {}
    with _db() as conn:
        for key, table in (('espn', 'espn_projections'),
                           ('props', 'player_props'),
                           ('fantasypros', 'player_projections')):
            try:
                out['sources'][key] = conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
            except Exception as e:
                out['sources'][key] = f'error: {e}'

    # Whether those two counts came from the durable store this boot, or are just
    # what happened to survive. Repeated here rather than left to
    # /api/stores/status because this is the endpoint you actually hit when the
    # model's numbers look off, and a bare `espn: 0` reads as "ESPN hasn't been
    # fetched yet" when it can equally mean "Postgres was asleep at boot".
    # /api/stores/status stays the only endpoint that queries Postgres — this is
    # in-process state from the boot, no connection involved.
    out['hydrated'] = projections_store.hydration_state()

    # Kept so anything already reading these keys does not break.
    fp = projections_meta() or {'count': 0, 'last_updated': None}
    out.setdefault('last_updated', fp.get('last_updated'))
    return jsonify(out)


# ── Yahoo Fantasy OAuth ───────────────────────────────────────────────────────

def _yahoo_redirect_uri():
    """Detect whether we're on Render or localhost and return the right callback URL."""
    host = request.host
    if 'render.com' in host or 'onrender.com' in host:
        return f"https://{host}/api/yahoo/callback"
    return f"http://{host}/api/yahoo/callback"


@app.route('/api/yahoo/auth')
def yahoo_auth():
    """Redirect user to Yahoo OAuth login page."""
    from app.data.yahoo_fetcher import get_auth_url, CLIENT_ID
    if not CLIENT_ID:
        return (
            "<h2>Yahoo not configured</h2>"
            "<p>Set <code>YAHOO_CLIENT_ID</code> and <code>YAHOO_CLIENT_SECRET</code> "
            "as environment variables on Render, then redeploy.</p>", 500
        )
    redirect_uri = _yahoo_redirect_uri()
    url = get_auth_url(redirect_uri)
    print(f'[Yahoo] Auth redirect → {url}')
    print(f'[Yahoo] Redirect URI: {redirect_uri}')
    # ?debug=1 shows the URL instead of redirecting — useful for troubleshooting
    if request.args.get('debug'):
        return f"<pre>Auth URL:\n{url}\n\nRedirect URI:\n{redirect_uri}\n\nClient ID:\n{CLIENT_ID[:20]}...</pre>"
    return redirect(url)


@app.route('/api/yahoo/auth/debug')
def yahoo_auth_debug():
    """Show OAuth URL without redirecting — for troubleshooting."""
    from app.data.yahoo_fetcher import get_auth_url, CLIENT_ID
    redirect_uri = _yahoo_redirect_uri()
    url = get_auth_url(redirect_uri)
    return f"<pre>Auth URL:\n{url}\n\nRedirect URI:\n{redirect_uri}\n\nClient ID (first 20 chars):\n{CLIENT_ID[:20]}...</pre>"


@app.route('/api/yahoo/callback')
def yahoo_callback():
    """Handle Yahoo OAuth callback — exchange code for tokens."""
    # Yahoo sends error details if the user denied or something went wrong
    error = request.args.get('error')
    error_desc = request.args.get('error_description', '')
    if error:
        return (
            f"<h2>Yahoo OAuth error: {error}</h2>"
            f"<p>{error_desc}</p>"
            f"<p>Full params: {dict(request.args)}</p>"
            f"<a href='/setup'>← Back to Setup</a>", 400
        )

    code = request.args.get('code')
    if not code:
        return (
            f"<h2>No code received from Yahoo</h2>"
            f"<p>Params received: {dict(request.args)}</p>"
            f"<a href='/setup'>← Back to Setup</a>", 400
        )
    try:
        from app.data.yahoo_fetcher import exchange_code
        tokens = exchange_code(code, _yahoo_redirect_uri())
        print(f"[Yahoo] Token exchange successful, expires_in={tokens.get('expires_in')}")
        return redirect('/setup?yahoo=connected')
    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        print(f"[Yahoo] Token exchange failed: {e}\n{tb}")
        return (
            f"<h2>Yahoo token exchange failed</h2>"
            f"<pre>{e}</pre>"
            f"<a href='/setup'>← Back to Setup</a>", 500
        )


def _yahoo_token_field(raw, field):
    """One field from the stored Yahoo token payload, or None. Never a token value."""
    if not raw:
        return None
    try:
        return json.loads(raw).get(field)
    except Exception:
        return None


def _yahoo_token_keys(raw):
    """Which keys Yahoo returned with the token — values deliberately omitted."""
    if not raw:
        return []
    try:
        return sorted(json.loads(raw).keys())
    except Exception:
        return []


@app.route('/api/yahoo/status')
def yahoo_status():
    from app.data.yahoo_fetcher import is_authenticated, _load_tokens, CLIENT_ID
    from app.database import kv_get
    tokens = _load_tokens()
    expires_at = tokens.get('expires_at')
    # Check each token source independently
    db_raw = kv_get('yahoo_tokens')
    import os
    from app.data.yahoo_fetcher import _TOKEN_FILE
    disk_exists = os.path.exists(_TOKEN_FILE)
    env_set = bool(os.environ.get('YAHOO_TOKENS', ''))
    return jsonify({
        'authenticated': is_authenticated(),
        'configured': bool(CLIENT_ID),
        'redirect_uri': _yahoo_redirect_uri(),
        'expires_at': expires_at,
        'token_in_db': bool(db_raw),
        # Yahoo echoes the granted scope back with the token. A token missing
        # 'fspt' explains a 403 on /fantasy/v2/* and is otherwise invisible.
        # What Yahoo actually returned with the token. `scope` is the field that
        # decides whether /fantasy/v2/* is permitted at all — a token without fspt
        # authenticates fine and then 403s on every call, which is otherwise
        # indistinguishable from a credentials problem. Token values are never
        # included, only which keys came back and the scope string itself.
        'granted_scope': _yahoo_token_field(db_raw, 'scope'),
        'token_fields':  _yahoo_token_keys(db_raw),
        'token_on_disk': disk_exists,
        'token_in_env': env_set,
        'has_access_token': bool(tokens.get('access_token')),
    })


@app.route('/api/yahoo/raw-test')
def yahoo_raw_test():
    """Dump raw Yahoo API response for debugging."""
    from app.data.yahoo_fetcher import _get_access_token, _get_nfl_game_key, API_BASE
    import requests as req
    game_key = _get_nfl_game_key()
    path = request.args.get('path', f'/game/{game_key}/players;position=QB;sort=AR;start=0;count=3/stats;type=projected_season_stats')
    token = _get_access_token()
    if not token:
        return jsonify({'error': 'no token', 'game_key': game_key})
    try:
        r = req.get(
            f"{API_BASE}{path}",
            headers={'Authorization': f'Bearer {token}'},
            params={'format': 'json'},
            timeout=20,
        )
        return jsonify({
            'path': path,
            'game_key': game_key,
            'status_code': r.status_code,
            'response': r.json() if r.headers.get('content-type', '').startswith('application/json') else r.text[:2000],
        })
    except Exception as e:
        return jsonify({'path': path, 'game_key': game_key, 'error': str(e)})


@app.route('/api/yahoo/projections/refresh', methods=['POST'])
def refresh_yahoo_projections():
    """Fetch Yahoo Fantasy player projections and store them."""
    try:
        from app.data.yahoo_fetcher import fetch_yahoo_projections, is_authenticated, _get_nfl_game_key, _load_tokens
        tokens = _load_tokens()
        auth = bool(tokens.get('access_token'))
        if not auth:
            return jsonify({'ok': False, 'error': 'Not authenticated — connect Yahoo first', 'tokens_found': bool(tokens)}), 200
        game_key = _get_nfl_game_key()
        if not game_key:
            return jsonify({'ok': False, 'error': 'Could not determine NFL game key — check Render logs for details'}), 200
        projections = fetch_yahoo_projections(verbose=True)
        if not projections:
            return jsonify({'ok': False, 'error': f'No projections returned from Yahoo (game_key={game_key})'}), 200
        count = save_yahoo_projections(projections)
        return jsonify({'ok': True, 'players': count, 'source': 'Yahoo', 'game_key': game_key})
    except Exception as e:
        import traceback
        return jsonify({'ok': False, 'error': str(e), 'trace': traceback.format_exc()}), 500


@app.route('/api/props/refresh', methods=['POST'])
def refresh_props():
    try:
        from app.data.betting_fetcher import fetch_season_props as fetch_dk
        props = fetch_dk(verbose=True)
        if not props:
            return jsonify({'ok': False, 'error': 'No props scraped — DK Sportsbook may have changed or season props not yet posted'}), 200
        count = save_props(props, book='DraftKings')
        return jsonify({'ok': True, 'book': 'DraftKings', 'players': len(props), 'rows': count})
    except Exception as e:
        import traceback
        return jsonify({'ok': False, 'error': str(e), 'trace': traceback.format_exc()}), 500


@app.route('/api/props/refresh/underdog', methods=['POST'])
def refresh_props_underdog():
    try:
        from app.data.underdog_fetcher import fetch_season_props as fetch_ud
        props = fetch_ud(verbose=True)
        if not props:
            return jsonify({'ok': False, 'error': 'No props returned from Underdog'}), 200
        count = save_props(props, book='Underdog')
        return jsonify({'ok': True, 'book': 'Underdog', 'players': len(props), 'rows': count})
    except Exception as e:
        import traceback
        return jsonify({'ok': False, 'error': str(e), 'trace': traceback.format_exc()}), 500


# ── DK intercept store ────────────────────────────────────────────────────────
# Receives pick data intercepted by the bookmarklet running on the DK draft page.
# The bookmarklet patches window.fetch + WebSocket on the DK page and forwards
# DK's own authenticated API responses here — no cookie proxy needed.
_dk_intercept = {}      # draft_id -> { picks, raw_responses, updated_at, sources }
_dk_known_drafts = {}  # draft_id -> { label, registered_at } — found on contests page but not yet scanned

def _store_intercept(draft_id, url, data):
    """Parse and store pick data from an intercepted DK API call."""
    id_str = str(draft_id)
    if id_str not in _dk_intercept:
        _dk_intercept[id_str] = {
            'picks': [],
            'raw_responses': [],
            'updated_at': time.time(),
            'sources': [],
        }
    entry = _dk_intercept[id_str]
    entry['updated_at'] = time.time()
    # Store raw for debugging (keep last 5 responses per draft)
    entry['raw_responses'] = (entry['raw_responses'] + [{'url': url, 'keys': list(data.keys()) if isinstance(data, dict) else str(data)[:200]}])[-5:]

    picks = _parse_picks_from_response(data)
    if picks:
        entry['picks'] = picks
        entry['overall_pick'] = max((p.get('pick_number') or 0 for p in picks), default=0) + 1
        entry['sources'].append(url)
        return len(picks)
    return 0


# ── DK cookie store & proxy (legacy — used for probe/debug only) ──────────────
_DK_SESSION_FILE = os.path.join(basedir, '.dk_session.json')

_dk_session = {
    'cookie':    None,   # raw Cookie header string (from document.cookie)
    'ls_tokens': {},     # JWT tokens from localStorage keyed by their key name
    'updated_at': None,
}

# Load persisted session from disk on startup
def _load_dk_session():
    try:
        if os.path.exists(_DK_SESSION_FILE):
            with open(_DK_SESSION_FILE) as f:
                data = json.load(f)
            if data.get('cookie'):
                _dk_session['cookie']     = data['cookie']
                _dk_session['ls_tokens']  = data.get('ls_tokens', {})
                _dk_session['updated_at'] = data.get('updated_at')
                print(f"[DK] Loaded persisted session ({len(data['cookie'])} bytes)")
    except Exception as e:
        print(f"[DK] Could not load session: {e}")

def _save_dk_session():
    try:
        with open(_DK_SESSION_FILE, 'w') as f:
            json.dump({
                'cookie':     _dk_session['cookie'],
                'ls_tokens':  _dk_session['ls_tokens'],
                'updated_at': _dk_session['updated_at'],
            }, f)
    except Exception as e:
        print(f"[DK] Could not save session: {e}")

_load_dk_session()

# Cache of draft_id -> { picks, overall_pick, my_username, updated_at }
_dk_pick_cache = {}
_dk_poll_threads = {}   # draft_id -> threading.Thread


def _dk_headers(extra=None):
    h = {
        'User-Agent': (
            'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) '
            'AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148'
        ),
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'en-US,en;q=0.9',
        'Referer': 'https://www.draftkings.com/',
        'Origin': 'https://www.draftkings.com',
    }
    if _dk_session.get('cookie'):
        h['Cookie'] = _dk_session['cookie']
    # If localStorage had a JWT, try it as Authorization Bearer
    ls_tokens = _dk_session.get('ls_tokens') or {}
    if ls_tokens:
        # Use the first JWT found (common keys: 'access_token', 'id_token', etc.)
        first_jwt = next(iter(ls_tokens.values()))
        h['Authorization'] = f'Bearer {first_jwt}'
    if extra:
        h.update(extra)
    return h


def _normalize_pick(p):
    """
    Normalize a single pick object to {player_name, pos, team, pick_number, username}.
    Handles:
      - Direct: {displayName, position, teamAbbreviation, pickNumber, entryName}
      - Nested:  {player: {displayName, ...}, draftTeam: {entryName, ...}, pickNumber}
      - React fiber: same as above with varying key names
    """
    if not isinstance(p, dict):
        return None
    # Player sub-object (DK often nests it)
    po = p.get('player') or p.get('draftPlayer') or p
    # Team sub-object
    to = p.get('draftTeam') or p.get('team') or {}
    if isinstance(to, str):
        to = {'teamAbbreviation': to}

    name = (po.get('displayName') or
            ' '.join(filter(None, [po.get('firstName',''), po.get('lastName','')])).strip() or
            po.get('playerName') or po.get('name') or
            p.get('displayName') or p.get('playerName') or p.get('name') or '')

    if not name:
        return None

    pos = (po.get('position') or po.get('pos') or
           p.get('position') or p.get('pos') or '')
    team = (po.get('teamAbbreviation') or po.get('nflTeamAbbreviation') or po.get('team') or
            p.get('teamAbbreviation') or p.get('nflTeamAbbreviation') or
            (to.get('teamAbbreviation') if isinstance(to, dict) else '') or '')
    pick_num = (p.get('pickNumber') or p.get('pick_number') or p.get('overallPickNumber') or
                p.get('draftPickNumber') or None)
    username = (p.get('username') or p.get('entryName') or p.get('draftTeamName') or
                (to.get('entryName') or to.get('name') if isinstance(to, dict) else '') or
                p.get('teamName') or '')

    return {
        'player_name': name,
        'pick_number': pick_num,
        'username':    username,
        'pos':         pos,
        'team':        team,
    }


def _parse_picks_from_response(data):
    """
    Extract a flat list of normalized picks from any DK API response shape.
    Searches common field names and nested structures recursively (up to depth 4).
    """
    if not isinstance(data, dict):
        # If data itself is a list, try it directly
        if isinstance(data, list) and data:
            results = [_normalize_pick(p) for p in data]
            results = [r for r in results if r and r['player_name']]
            if results:
                return results
        return None

    # Field names that typically contain the picks array
    pick_fields = ['picks', 'draftPicks', 'selections', 'draftSelections',
                   'roster', 'entries', 'draftSelections', 'board', 'participants',
                   'draftBoard', 'lineups', 'players']

    def search(obj, depth):
        if depth > 4 or not isinstance(obj, dict):
            return None
        for field in pick_fields:
            lst = obj.get(field)
            if isinstance(lst, list) and lst and isinstance(lst[0], dict):
                # Check if items look like picks (have a name somewhere)
                sample = lst[0]
                po = sample.get('player') or sample.get('draftPlayer') or sample
                if any(k in po for k in ('displayName', 'firstName', 'playerName', 'name')):
                    results = [_normalize_pick(p) for p in lst]
                    results = [r for r in results if r and r['player_name']]
                    if results:
                        return results
        # Recurse into nested dicts
        for v in obj.values():
            if isinstance(v, dict):
                r = search(v, depth + 1)
                if r:
                    return r
        return None

    return search(data, 0)


def _fetch_dk_draft(draft_id):
    """
    Try multiple DK endpoints and return raw picks list, or None on failure.
    Stores result in _dk_pick_cache[draft_id].
    """
    id_str = str(draft_id)
    # Best-ball / snake draft endpoints (ordered most-likely first)
    endpoints = [
        # Snake draft board — most direct
        f'https://api.draftkings.com/lineups/v1/draftselections?draftGroupId={id_str}',
        f'https://api.draftkings.com/draft/v1/draftgroups/{id_str}/draftboard',
        f'https://api.draftkings.com/draft/v1/draftgroups/{id_str}/selections',
        f'https://api.draftkings.com/draft/v2/draftgroups/{id_str}/selections',
        # Generic contest/lineup endpoints
        f'https://api.draftkings.com/lineups/v1/lineups?draftGroupId={id_str}',
        f'https://api.draftkings.com/lineups/v2/lineups?draftGroupId={id_str}',
        f'https://api.draftkings.com/draftgroups/v1/draftgroups/{id_str}',
        f'https://api.draftkings.com/draftgroups/v2/draftgroups/{id_str}',
        # www endpoints
        f'https://www.draftkings.com/lineup/getdraftboard?draftGroupId={id_str}',
        f'https://www.draftkings.com/api/lineup/getpicks?draftGroupId={id_str}',
    ]
    h = _dk_headers()
    last_status = None
    for url in endpoints:
        try:
            r = req_lib.get(url, headers=h, timeout=10)
            last_status = r.status_code
            if r.status_code not in (200, 201):
                continue
            try:
                data = r.json()
            except Exception:
                continue

            # Try to extract picks
            picks = _parse_picks_from_response(data)
            if picks is not None:
                _dk_pick_cache[id_str] = {
                    'picks': picks,
                    'overall_pick': max((p.get('pick_number') or 0 for p in picks), default=0) + 1,
                    'updated_at': time.time(),
                    'source': url,
                    'raw': data,   # keep raw for debugging
                    'error': None,
                }
                return picks

            # 200 but no picks yet — store raw for probe inspection
            _dk_pick_cache[id_str] = _dk_pick_cache.get(id_str) or {}
            _dk_pick_cache[id_str].update({'updated_at': time.time(), 'source': url, 'raw_keys': list(data.keys()) if isinstance(data, dict) else str(data)[:200]})

        except Exception as e:
            last_status = f'err:{e}'
            continue

    # No successful endpoint found
    if id_str not in _dk_pick_cache:
        _dk_pick_cache[id_str] = {}
    _dk_pick_cache[id_str]['error'] = f'All endpoints failed (last status: {last_status})'
    _dk_pick_cache[id_str]['updated_at'] = time.time()
    return None


def _fetch_my_dk_drafts():
    """Try to fetch the user's active/upcoming snake drafts from DK."""
    h = _dk_headers()
    results = {}

    # Endpoints the extension was known to hit successfully (ordered most likely first)
    for url in [
        'https://www.draftkings.com/api/lineups/getentries?sport=1',
        'https://www.draftkings.com/api/lineups/getentries',
        'https://www.draftkings.com/api/contests/getentries',
        'https://api.draftkings.com/lineups/v1/lineups?sport=1&statuses=live',
        'https://api.draftkings.com/entries/v1/entries?sport=1',
        'https://api.draftkings.com/entries/v1/entries?statuses=InProgress,Upcoming&sport=1',
    ]:
        try:
            r = req_lib.get(url, headers=h, timeout=8, allow_redirects=False)
            if r.status_code == 200:
                try:
                    data = r.json()
                    results[url] = {'status': 200, 'keys': list(data.keys()) if isinstance(data, dict) else str(data)[:300]}
                    # DK wraps response: {data: {entries: [...]}} or flat {entries: [...]}
                    inner = data.get('data') or data
                    entries = (inner.get('entries') or inner.get('lineups') or
                               inner.get('contests') or inner.get('results') or [])
                    if isinstance(entries, list) and entries:
                        drafts = []
                        for e in entries:
                            dg_id = (e.get('draftGroupId') or e.get('draftGroup', {}).get('draftGroupId')
                                     or e.get('contestId') or e.get('id'))
                            name  = (e.get('contestName') or e.get('draftGroupTag')
                                     or e.get('name') or e.get('gameType') or '')
                            if dg_id:
                                drafts.append({'id': str(dg_id), 'name': name})
                        if drafts:
                            return {'source': url, 'drafts': drafts, 'raw': results}
                except Exception:
                    results[url] = {'status': 200, 'body': r.text[:300]}
            else:
                results[url] = {'status': r.status_code}
        except Exception as e:
            results[url] = {'error': str(e)}

    return {'source': None, 'drafts': [], 'raw': results}


@app.route('/api/dk-intercept', methods=['POST'])
def dk_intercept():
    """
    Receive an intercepted DK API response from the bookmarklet.
    The bookmarklet patches window.fetch on the DK draft page and forwards
    any draft-related API response here. Browser handles all auth transparently.
    """
    body = request.get_json(silent=True) or {}
    url      = body.get('url', '')
    draft_id = str(body.get('draft_id', '') or '').strip()
    data     = body.get('data', {})

    if not draft_id or not isinstance(data, dict):
        return jsonify({'ok': False, 'error': 'missing draft_id or data'})

    n = _store_intercept(draft_id, url, data)

    # Also store in the old pick cache so dk_draft_state_proxy can see it
    if n > 0:
        _dk_pick_cache[draft_id] = {
            'picks':       _dk_intercept[draft_id]['picks'],
            'overall_pick': _dk_intercept[draft_id].get('overall_pick', 1),
            'updated_at':  time.time(),
            'source':      url,
            'error':       None,
        }
        print(f"[DK intercept] draft={draft_id} url=…{url[-50:]} picks={n}")
    else:
        print(f"[DK intercept] draft={draft_id} url=…{url[-50:]} no picks — raw keys: {list(data.keys())[:10]}")

    return jsonify({'ok': True, 'picks_found': n, 'draft_id': draft_id})


@app.route('/api/dk-picks-direct', methods=['POST'])
def dk_picks_direct():
    """
    Receive a raw list of pick objects scraped directly from React state.
    The bookmarklet walks the React fiber tree and sends whatever it finds.
    We normalize and store it exactly like an intercepted API response.
    """
    body = request.get_json(silent=True) or {}
    draft_id = str(body.get('draft_id', '') or '').strip()
    raw_picks = body.get('picks', [])
    source    = body.get('source', 'react-fiber')

    if not draft_id or not isinstance(raw_picks, list):
        return jsonify({'ok': False, 'error': 'missing draft_id or picks'})

    # Normalize each pick
    normalized = [_normalize_pick(p) for p in raw_picks]
    normalized = [p for p in normalized if p and p['player_name']]

    if normalized:
        id_str = draft_id
        if id_str not in _dk_intercept:
            _dk_intercept[id_str] = {'picks': [], 'raw_responses': [], 'updated_at': time.time(), 'sources': []}
        entry = _dk_intercept[id_str]
        entry['picks']      = normalized
        entry['overall_pick'] = max((p.get('pick_number') or 0 for p in normalized), default=0) + 1
        entry['updated_at'] = time.time()
        entry['sources'].append(source)
        entry['raw_responses'] = (entry['raw_responses'] + [{'url': source, 'count': len(normalized)}])[-5:]

        # Mirror to pick cache
        _dk_pick_cache[id_str] = {
            'picks': normalized, 'overall_pick': entry['overall_pick'],
            'updated_at': time.time(), 'source': source, 'error': None,
        }
        print(f"[DK direct] draft={draft_id} source={source} picks={len(normalized)}")

    return jsonify({'ok': True, 'picks_stored': len(normalized), 'draft_id': draft_id})


@app.route('/api/dk-ws-message', methods=['POST'])
def dk_ws_message():
    """Receive an intercepted DK WebSocket message from the bookmarklet."""
    body = request.get_json(silent=True) or {}
    draft_id = str(body.get('draft_id', '') or '').strip()
    url      = body.get('url', '')
    data     = body.get('data', {})

    if not draft_id:
        return jsonify({'ok': False, 'error': 'missing draft_id'})

    n = _store_intercept(draft_id, f'ws:{url}', data)
    print(f"[DK WS] draft={draft_id} url=…{url[-40:]} picks={n}")
    return jsonify({'ok': True, 'picks_found': n})


@app.route('/api/dk-dom-text', methods=['POST'])
def dk_dom_text():
    """
    Receive raw DOM text from the DK draft page.
    The bookmarklet sends document.body.innerText; we match known player names
    from our PLAYERS index and store the result as picks.
    """
    body     = request.get_json(silent=True) or {}
    draft_id = str(body.get('draft_id', '') or '').strip()
    text     = body.get('text', '')

    if not draft_id or not text:
        return jsonify({'ok': False, 'error': 'missing draft_id or text'})

    if not _PLAYERS_BY_NAME:
        return jsonify({'ok': False, 'error': 'player index not loaded'})

    board_only  = body.get('board_only', False)
    board_text  = body.get('board_text', False)   # True = DK board textContent (abbreviated names)
    my_picks    = body.get('my_picks', False)     # True = text is only the user's own column
    column_idx  = body.get('column_idx')          # int or None — 0-based draft-board column index

    found = {}  # player_name → {'player': player dict, 'round': int}

    # ── Strategy 1: Abbreviated name regex (DK board format: "J. Gibbs RB DET") ──
    # DK's draft board shows picks as: {round}.{pick_in_round}{overall?}{Name}{Pos}{Team}
    # e.g. "1.11J. GibbsRBDET" or "2.1224N. CollinsWRHOU"
    # Require the round.pick prefix to distinguish DRAFTED picks from the player pool.
    if board_text or _PLAYERS_BY_ABBR:
        # Anchored pattern: captures round, team, and name for full disambiguation.
        pick_pat = re.compile(
            r'(\d{1,2})\.\d{1,2}'                        # group(1): round number
            r'\d{0,3}'                                    # optional overall pick digits
            r'([A-Z]\. [A-Za-z][A-Za-z\'\-\.\s]{0,30}?)' # group(2): abbreviated name
            r'(QB|RB|WR|TE|K|DEF|DST)'                   # group(3): position
            r'([A-Z]{2,4})?'                              # group(4): optional team abbr
        )
        for m in pick_pat.finditer(text):
            round_num = int(m.group(1))
            abbr_name = m.group(2).strip()
            pos       = m.group(3)
            team_abbr = (m.group(4) or '').upper()
            nm = re.match(r'([A-Z])\. (.+)', abbr_name)
            if not nm:
                continue
            initial    = nm.group(1)
            name_parts = nm.group(2).strip().split()
            suffixes   = {'jr', 'sr', 'ii', 'iii', 'iv', 'v', 'jr.', 'sr.'}
            last = ''
            for part in reversed(name_parts):
                if part.lower().rstrip('.') not in suffixes:
                    last = part.lower().rstrip('.')
                    break
            if not last:
                continue

            # ── Candidate resolution with round-based disambiguation ──────────
            abbr_key = f"{initial}_{last}_{pos}"
            candidates = list(_PLAYERS_BY_ABBR_MULTI.get(abbr_key) or
                               _PLAYERS_BY_ABBR_MULTI.get(f"{initial}_{last}") or [])

            # Filter by team if we have it and it narrows the field
            if team_abbr and candidates:
                team_filtered = [c for c in candidates if c.get('team', '').upper() == team_abbr]
                if team_filtered:
                    candidates = team_filtered

            if not candidates:
                continue

            if len(candidates) == 1:
                player = candidates[0]
            else:
                # Multiple players share initial+last+pos (e.g. Bijan & Brian Robinson RB ATL).
                # Pick whichever player's expected draft round is closest to the actual round.
                num_teams = 12
                def expected_round(c):
                    adp = c.get('adp', 999)
                    return max(1, (adp - 1) // num_teams + 1)
                player = min(candidates, key=lambda c: abs(expected_round(c) - round_num))

            if player and player['name'] not in found:
                found[player['name']] = {'player': player, 'round': round_num}

        print(f"[DK DOM abbr] draft={draft_id} pick-anchored matched={len(found)}")

    # ── Strategy 2: Full-name substring scan (fallback / supplement) ──
    if not board_text:
        # Only apply cutoff for non-board scans (board text has no player pool section)
        cutoff_markers = [
            'available players', 'player pool', 'search players',
            'add to watchlist', 'player rankings', 'all players',
        ]
        text_lower_full = text.lower()
        cutoff_idx = len(text)
        for marker in cutoff_markers:
            idx = text_lower_full.find(marker)
            if 0 < idx < cutoff_idx:
                cutoff_idx = idx
        if cutoff_idx < len(text):
            text = text[:cutoff_idx]

        text_lower = text.lower()
        matches = []
        for lname, player in _PLAYERS_BY_NAME.items():
            idx = text_lower.find(lname)
            if idx >= 0:
                matches.append((idx, player))
        matches.sort(key=lambda x: x[0])

        max_picks = 250
        pm = re.search(r'overall\s+pick\s+(\d+)', text_lower)
        if pm:
            max_picks = min(int(pm.group(1)) + 24, 250)

        for _, player in matches:
            name = player['name']
            if name not in found:
                found[name] = {'player': player, 'round': None}
            if len(found) >= max_picks:
                break

    if not found:
        print(f"[DK DOM] draft={draft_id} — no player names matched in {len(text)} chars")
        return jsonify({'ok': True, 'picks_found': 0, 'text_length': len(text)})

    # Build normalized picks (no pick_number since DOM order isn't reliable)
    picks = []
    for entry in found.values():
        player = entry['player']
        pick = {
            'player_name': player['name'],
            'player_id':   player.get('id', ''),   # direct ID so mobile skips name lookup
            'pick_number': None,
            'round':       entry['round'],           # parsed from pick cell (e.g. "1.99" → 1)
            'username':    'jvonderhoff' if my_picks else '',  # tag as user's pick if my_picks column
            'pos':         player.get('pos', ''),
            'team':        player.get('team', ''),
        }
        if column_idx is not None:
            pick['column_idx'] = int(column_idx)
        picks.append(pick)

    # Store in intercept cache
    id_str = draft_id
    if id_str not in _dk_intercept:
        _dk_intercept[id_str] = {'picks': [], 'raw_responses': [], 'updated_at': time.time(), 'sources': []}
    entry = _dk_intercept[id_str]

    if my_picks:
        # my_picks = only user's column — update username on any already-stored picks
        my_names = {p['player_name'].lower() for p in picks}
        for ep in entry['picks']:
            if ep['player_name'].lower() in my_names and not ep.get('username'):
                ep['username'] = 'jvonderhoff'
        # Add any not yet in the list
        existing_names = {p['player_name'].lower() for p in entry['picks']}
        new_picks = [p for p in picks if p['player_name'].lower() not in existing_names]
    else:
        # Per-column scan — update column_idx on existing picks, add new picks
        if column_idx is not None:
            col_names = {p['player_name'].lower() for p in picks}
            for ep in entry['picks']:
                if ep['player_name'].lower() in col_names and ep.get('column_idx') is None:
                    ep['column_idx'] = int(column_idx)
        existing_names = {p['player_name'].lower() for p in entry['picks']}
        new_picks = [p for p in picks if p['player_name'].lower() not in existing_names]
    entry['picks'] = entry['picks'] + new_picks
    entry['updated_at'] = time.time()
    entry['sources'].append('dom-text')
    entry['raw_responses'] = (entry['raw_responses'] + [{'url': 'dom-text', 'count': len(picks)}])[-5:]

    # Compute overall_pick: use max pick_number if available, else estimate from count
    numbered = [p.get('pick_number') or 0 for p in entry['picks'] if p.get('pick_number')]
    overall_pick = (max(numbered) + 1) if numbered else (len(entry['picks']) + 1)
    entry['overall_pick'] = overall_pick

    # Mirror to pick cache
    _dk_pick_cache[id_str] = {
        'picks': entry['picks'],
        'overall_pick': overall_pick,
        'updated_at': time.time(),
        'source': 'dom-text',
        'error': None,
    }

    print(f"[DK DOM] draft={draft_id} matched={len(picks)} new={len(new_picks)} total={len(entry['picks'])}")
    return jsonify({'ok': True, 'picks_found': len(picks), 'new_picks': len(new_picks), 'total': len(entry['picks'])})


@app.route('/api/dk-known-drafts', methods=['POST'])
def dk_known_drafts():
    """Register draft IDs found on the DK contests page (before the draft room is opened)."""
    body     = request.get_json(silent=True) or {}
    raw_ids  = body.get('draft_ids', [])
    added = []
    for raw_id in raw_ids:
        did = str(raw_id).strip()
        if not did:
            continue
        if did not in _dk_intercept and did not in _dk_known_drafts:
            _dk_known_drafts[did] = {'label': body.get('label', ''), 'registered_at': time.time()}
            added.append(did)
        elif did in _dk_known_drafts and body.get('label'):
            _dk_known_drafts[did]['label'] = body['label']
    print(f"[DK KNOWN] registered {len(added)} new draft IDs: {added}")
    return jsonify({'ok': True, 'added': added, 'total_known': len(_dk_known_drafts)})


@app.route('/api/drafts/list', methods=['GET'])
def drafts_list():
    """Return all draft IDs the server knows about, with their pick counts and recency."""
    drafts = []
    # Drafts with pick data
    for draft_id, entry in _dk_intercept.items():
        picks = entry.get('picks', [])
        updated = entry.get('updated_at', 0)
        age = round(time.time() - updated) if updated else None
        pos_counts = {}
        for p in picks:
            pos = p.get('pos', '?')
            pos_counts[pos] = pos_counts.get(pos, 0) + 1
        my_col = entry.get('my_column_idx')
        drafts.append({
            'draft_id':    draft_id,
            'pick_count':  len(picks),
            'overall_pick': entry.get('overall_pick', len(picks) + 1),
            'updated_at':  updated,
            'age_seconds': age,
            'pos_counts':  pos_counts,
            'label':       _dk_known_drafts.get(draft_id, {}).get('label', ''),
            'scanned':     True,
            'my_position': (my_col + 1) if my_col is not None else None,
            'num_teams':   12,
        })
    # Known drafts not yet scanned
    for draft_id, info in _dk_known_drafts.items():
        if draft_id not in _dk_intercept:
            drafts.append({
                'draft_id': draft_id,
                'pick_count': 0,
                'overall_pick': 1,
                'updated_at': info.get('registered_at'),
                'age_seconds': None,
                'pos_counts': {},
                'label': info.get('label', ''),
                'scanned': False,
            })
    # Sort by most recently updated
    drafts.sort(key=lambda d: d.get('updated_at') or 0, reverse=True)
    return jsonify({'drafts': drafts, 'total': len(drafts)})


@app.route('/api/dk-my-column', methods=['POST'])
def dk_my_column():
    """Store the 0-based column index of the user's own team (detected by DK CSS class)."""
    body     = request.get_json(silent=True) or {}
    draft_id = str(body.get('draft_id', '') or '').strip()
    col_idx  = body.get('my_column_idx')
    if not draft_id or col_idx is None:
        return jsonify({'ok': False, 'error': 'missing draft_id or my_column_idx'})
    col_idx = int(col_idx)
    if draft_id not in _dk_intercept:
        _dk_intercept[draft_id] = {'picks': [], 'raw_responses': [], 'updated_at': time.time(), 'sources': []}
    _dk_intercept[draft_id]['my_column_idx'] = col_idx
    # Backfill username on any picks already stored with this column_idx
    for pk in _dk_intercept[draft_id]['picks']:
        if pk.get('column_idx') == col_idx and not pk.get('username'):
            pk['username'] = 'jvonderhoff'
    print(f"[DK MY-COL] draft={draft_id} my_column_idx={col_idx} (position {col_idx + 1})")
    return jsonify({'ok': True, 'my_column_idx': col_idx, 'my_position': col_idx + 1})


@app.route('/api/dk-reset', methods=['POST'])
def dk_reset():
    """Clear all stored picks for a draft so a fresh scan can rebuild the list.

    POST only. It answered GET as well until 2026-08-29, which made a destructive
    action reachable by URL alone — and the risk there is not an attacker, it is an
    accident. A GET that mutates fires on a link preview, a Slack or iMessage unfurl,
    a browser prefetch, a crawler, or simply the address bar autocompleting a URL you
    used once. Any of those silently empties the live pick cache for that draft.

    That failure would also be invisible in the way this codebase keeps getting bitten
    by: /api/dk-draft-state returns HTTP 200 with zero picks when its cache is cold, so
    /recommend would score an EMPTY BOARD and produce a confident, completely wrong
    answer rather than an error. Mid-draft that costs a pick.

    Nothing calls this — not the bookmarklet, the extension, or any template (checked
    across the repo). It is run by hand for recovery, so the only thing GET bought was
    being able to paste it into a browser. That convenience is precisely the hazard.

        curl -X POST "$HOST/api/dk-reset?draft_id=194290989"
    """
    draft_id = str(request.args.get('draft_id') or (request.get_json(silent=True) or {}).get('draft_id', '') or '').strip()
    if not draft_id:
        return jsonify({'ok': False, 'error': 'missing draft_id'})
    prev = len((_dk_intercept.get(draft_id) or {}).get('picks', []))
    _dk_intercept.pop(draft_id, None)
    _dk_pick_cache.pop(draft_id, None)
    print(f"[DK RESET] draft={draft_id} cleared {prev} picks")
    return jsonify({'ok': True, 'draft_id': draft_id, 'cleared': prev})


@app.route('/api/dk-ws-url', methods=['POST'])
def dk_ws_url():
    """Record a WebSocket URL captured when DK establishes a new WS connection."""
    body = request.get_json(silent=True) or {}
    url  = body.get('url', '')
    draft_id = str(body.get('draft_id', '') or '').strip()
    print(f"[DK WS URL] draft={draft_id} url={url}")
    return jsonify({'ok': True, 'ws_url': url})


@app.route('/api/dk-globals', methods=['POST'])
def dk_globals():
    """Receive window globals (React/__NEXT_DATA__/etc) captured from the DK draft page."""
    body = request.get_json(silent=True) or {}
    draft_id = str(body.get('draft_id', '') or '').strip()
    globals_ = body.get('globals', {})
    print(f"[DK globals] draft={draft_id} keys={list(globals_.keys())}")
    # Try to parse each global for pick data
    n_total = 0
    for k, v in globals_.items():
        try:
            data = json.loads(v) if isinstance(v, str) else v
            if isinstance(data, dict):
                n = _store_intercept(draft_id, f'global:{k}', data)
                n_total += n
        except Exception:
            pass
    return jsonify({'ok': True, 'picks_found': n_total})


@app.route('/api/dk-intercept/status', methods=['GET'])
def dk_intercept_status():
    """Return a summary of all drafts we have intercepted pick data for."""
    drafts = []
    for draft_id, entry in _dk_intercept.items():
        drafts.append({
            'draft_id':    draft_id,
            'pick_count':  len(entry.get('picks', [])),
            'updated_at':  entry.get('updated_at', 0),
            'sources':     entry.get('sources', [])[-3:],
            'raw_responses': entry.get('raw_responses', []),
        })
    drafts.sort(key=lambda x: x['updated_at'], reverse=True)
    return jsonify({'drafts': drafts})


@app.route('/api/dk-auth', methods=['POST'])
def dk_auth():
    """Receive DK cookie string + localStorage from the user's browser (bookmarklet/snippet)."""
    data = request.get_json(silent=True) or {}
    cookie = data.get('cookie', '').strip()
    ls_raw = data.get('ls') or data.get('storage') or '{}'

    if not cookie:
        return jsonify({'error': 'No cookie provided'}), 400

    # Parse localStorage for any JWT / auth tokens DK stores there
    try:
        ls = json.loads(ls_raw) if isinstance(ls_raw, str) else (ls_raw or {})
    except Exception:
        ls = {}

    # Build an augmented cookie string: start with document.cookie, then append
    # any JWT-like values found in localStorage as synthetic cookies so our
    # API calls can try them as Bearer tokens or extra cookie values.
    jwt_keys = [k for k, v in ls.items()
                if isinstance(v, str) and v.startswith('eyJ')]

    _dk_session['cookie'] = cookie
    _dk_session['ls_tokens'] = {k: ls[k] for k in jwt_keys}
    _dk_session['updated_at'] = time.time()
    _save_dk_session()

    cookie_keys = [p.split('=')[0].strip() for p in cookie.split(';') if '=' in p]
    return jsonify({
        'ok': True,
        'cookie_keys': cookie_keys,
        'ls_jwt_keys': jwt_keys,
    })


@app.route('/api/dk-auth/status', methods=['GET'])
def dk_auth_status():
    """Check whether we have DK cookies available (synced or local session)."""
    from app.data.api_fetcher import _synced_cookies
    if _synced_cookies:
        age = round(time.time() - (os.path.getmtime(_COOKIES_FILE) if os.path.exists(_COOKIES_FILE) else 0))
        return jsonify({'authenticated': True, 'age_seconds': age,
                        'cookie_keys': list(_synced_cookies.keys())[:5]})
    if _dk_session.get('cookie'):
        age = round(time.time() - (_dk_session['updated_at'] or 0))
        keys = [p.split('=')[0].strip() for p in _dk_session['cookie'].split(';') if '=' in p]
        return jsonify({'authenticated': True, 'age_seconds': age, 'cookie_keys': keys})
    return jsonify({'authenticated': False})


@app.route('/api/my-dk-drafts', methods=['GET'])
def my_dk_drafts():
    """Return the user's active/upcoming DK drafts.
    Priority: 1) user-saved draft IDs  2) direct API auto-discover via drafts/live
    """
    # Always include user-saved drafts (most reliable, persisted)
    saved = []
    for did, info in _saved_draft_ids.items():
        entry = {'id': did, 'name': info.get('name', f'Draft #{did}'), 'saved_at': info.get('saved_at')}
        # Enrich with cached pick data if available
        cache = _dk_pick_cache.get(str(did), {})
        if cache.get('overall_pick'):
            entry['overall_pick'] = cache['overall_pick']
            entry['pick_count'] = len(cache.get('picks', []))
            entry['updated_at'] = cache.get('updated_at')
            # Derive user's draft position from their round-1 pick number
            my_rd1 = next((p for p in (cache.get('picks') or [])
                           if p.get('round') == 1 and p.get('username') == 'jvonderhoff'), None)
            if my_rd1:
                entry['my_position'] = my_rd1.get('pick_number')
        saved.append(entry)
    saved.sort(key=lambda d: d.get('saved_at') or 0, reverse=True)
    if saved:
        return jsonify({'drafts': saved, 'source': 'saved'})

    # Auto-discover via direct API call
    from app.data.api_fetcher import fetch_my_dk_drafts
    drafts = fetch_my_dk_drafts()
    if drafts:
        # Auto-save discovered drafts so next call is instant
        for d in drafts:
            did = d['id']
            _saved_draft_ids[did] = {
                'name': d.get('name', f'Draft #{did}'),
                'entry_id': d.get('entry_id'),
                'saved_at': time.time(),
            }
        _persist_saved_drafts()
        return jsonify({'drafts': drafts, 'source': 'direct_api'})

    return jsonify({'drafts': [], 'source': 'none',
                    'message': 'No drafts found. Go to Setup and paste your DK draft URL.'})


def _resolve_entry_id(draft_id):
    """entry_id for one of the user's drafts — saved list first, then drafts/live.
    Returns None when it cannot be found; every caller must say so out loud rather
    than carrying on with a half-addressed request."""
    entry_id = (_saved_draft_ids.get(str(draft_id)) or {}).get('entry_id')
    if entry_id:
        return entry_id

    from app.data.api_fetcher import _dk_session, _load_user_guid
    guid = _load_user_guid()
    if not guid:
        return None
    session = _dk_session(referer=f'https://www.draftkings.com/draft/snake/{draft_id}')
    if not session:
        return None
    try:
        r = session.get(
            f'https://api.draftkings.com/drafts/v1/users/{guid}/drafts/live?format=json',
            timeout=10)
        if not r.ok:
            return None
        for ud in r.json().get('userDrafts', []):
            if str(ud.get('contestId')) == str(draft_id):
                entry_id = str(ud.get('entryId', ''))
                # setdefault, not [] — a draft discovered here need not be saved yet,
                # and the older form raised KeyError on exactly that case.
                _saved_draft_ids.setdefault(str(draft_id), {})['entry_id'] = entry_id
                _persist_saved_drafts()
                return entry_id
    except Exception as e:
        print(f'[DK] entry_id lookup failed for draft {draft_id}: {e}')
    return None


def _queue_payload(draft_id, entry_id, player_ids, players):
    """The queue as the UI wants it: ids in DK's order, with names attached."""
    return {
        'draft_id': str(draft_id),
        'entry_id': str(entry_id),
        'queue': [
            {'player_id': pid,
             'name': (players.get(pid) or {}).get('name', f'Player #{pid}'),
             'available': (players.get(pid) or {}).get('available')}
            for pid in player_ids
        ],
        'player_ids': player_ids,
    }


@app.route('/api/dk-draft/queue/<draft_id>', methods=['GET'])
def dk_draft_queue_read(draft_id):
    """Read the DK draft queue back.

    This exists because there was no read path at all, which is the only reason a
    write that DK answered 200 and ignored could sit inert from 2026-06-01 to
    2026-09-07 without anyone noticing."""
    from app.data.api_fetcher import fetch_dk_draft_status, dk_player_index, read_dk_queue

    entry_id = _resolve_entry_id(draft_id)
    if not entry_id:
        return jsonify({'error': 'Could not find entry_id for this draft'}), 400

    status = fetch_dk_draft_status(draft_id, entry_id)
    if status is None:
        return jsonify({'error': 'Could not read draftStatus from DK'}), 502
    _, players = dk_player_index(status)
    return jsonify(_queue_payload(draft_id, entry_id, read_dk_queue(
        draft_id, entry_id, status=status), players))


@app.route('/api/dk-draft/queue/<draft_id>', methods=['POST'])
def dk_draft_queue(draft_id):
    """Add or remove one player in the DK draft queue.

    Takes `player_id`, or `draftable_id` and translates it — DK's queue is keyed on
    playerId, and the pool this app carries knows players by draftableId only.
    `action` is 'add' (default) or 'remove'.

    DK has no per-player append: the whole queue is posted every time, so this
    reads the current queue first. And it never reports success from the HTTP
    status — the queue DK returns after the write is checked for the player that
    was asked for, because a 200 here has meant nothing at all before."""
    from app.data.api_fetcher import (fetch_dk_draft_status, dk_player_index,
                                      read_dk_queue, write_dk_queue)

    data = request.get_json(silent=True) or {}
    player_id    = data.get('player_id')
    draftable_id = data.get('draftable_id')
    action       = (data.get('action') or 'add').lower()
    if not player_id and not draftable_id:
        return jsonify({'error': 'player_id or draftable_id required'}), 400
    if action not in ('add', 'remove'):
        return jsonify({'error': f'action must be add or remove, got {action!r}'}), 400

    entry_id = _resolve_entry_id(draft_id)
    if not entry_id:
        return jsonify({'error': 'Could not find entry_id for this draft'}), 400

    # One draftStatus call carries the current queue AND the draftableId → playerId
    # map, so the translation costs nothing extra.
    status = fetch_dk_draft_status(draft_id, entry_id)
    if status is None:
        return jsonify({'error': 'Could not read draftStatus from DK'}), 502
    did_to_pid, players = dk_player_index(status)

    if not player_id:
        # Strip the `dk_` the pool prefixes ids with; live DK ids are bare.
        raw = str(draftable_id)
        raw = raw[3:] if raw.startswith('dk_') else raw
        try:
            player_id = did_to_pid.get(int(raw))
        except ValueError:
            return jsonify({'error': f'draftable_id {draftable_id!r} is not a number'}), 400
        if not player_id:
            return jsonify({'error': f'draftable_id {draftable_id} is not in this draft\'s pool'}), 400
    player_id = int(player_id)

    name = (players.get(player_id) or {}).get('name', f'Player #{player_id}')
    if action == 'add' and players.get(player_id) and not players[player_id]['available']:
        return jsonify({'error': f'{name} is already drafted'}), 409

    before = read_dk_queue(draft_id, entry_id, status=status)
    if action == 'add':
        if player_id in before:
            return jsonify(dict(_queue_payload(draft_id, entry_id, before, players),
                                ok=True, unchanged=True, player_id=player_id, name=name))
        wanted = before + [player_id]
    else:
        if player_id not in before:
            return jsonify(dict(_queue_payload(draft_id, entry_id, before, players),
                                ok=True, unchanged=True, player_id=player_id, name=name))
        wanted = [p for p in before if p != player_id]

    after, error = write_dk_queue(draft_id, entry_id, wanted)
    if error:
        return jsonify({'error': error}), 502

    # The read-back. DK answers 200 to a write it ignored, so this is the only
    # thing that distinguishes "queued" from "said it queued".
    if (action == 'add') != (player_id in after):
        return jsonify({'error': f'DK accepted the write but the queue did not change: '
                                 f'asked to {action} {name} ({player_id}), '
                                 f'queue is still {after}',
                        'before': before, 'after': after}), 502

    return jsonify(dict(_queue_payload(draft_id, entry_id, after, players),
                        ok=True, unchanged=False, player_id=player_id, name=name))


@app.route('/api/dk-draft/pull/<draft_id>', methods=['POST'])
def dk_draft_pull(draft_id):
    """Fetch current picks via direct DK API calls."""
    from app.data.api_fetcher import fetch_dk_draft_picks

    # entry_id stored when draft was saved/discovered
    entry_id = (_saved_draft_ids.get(str(draft_id)) or {}).get('entry_id')

    result = fetch_dk_draft_picks(draft_id, entry_id=entry_id)
    if result:
        picks       = result.get('picks', [])
        my_position = result.get('my_position')
        _dk_pick_cache[str(draft_id)] = {
            'picks': picks,
            'overall_pick': max((p.get('pick_number') or 0 for p in picks), default=0) + 1,
            'updated_at': time.time(),
            'source': 'direct_api',
            'my_position': my_position,
            'error': None,
        }
        resp = {
            'draft_id':    draft_id,
            'picks':       picks,
            'pick_count':  len(picks),
            'overall_pick': _dk_pick_cache[str(draft_id)]['overall_pick'],
            'source':      'direct_api',
            'error':       None,
            'updated_at':  _dk_pick_cache[str(draft_id)]['updated_at'],
        }
        if my_position:
            resp['my_position'] = my_position
        return jsonify(resp)

    # Strategy 2 — requests with stored cookies (may fail on HttpOnly-gated endpoints)
    if _dk_session.get('cookie'):
        _fetch_dk_draft(draft_id)
        cached = _dk_pick_cache.get(str(draft_id), {})
        picks = cached.get('picks', [])
        if picks:
            return jsonify({
                'draft_id':    draft_id,
                'picks':       picks,
                'pick_count':  len(picks),
                'overall_pick': cached.get('overall_pick', 1),
                'source':      cached.get('source'),
                'error':       None,
                'updated_at':  cached.get('updated_at'),
            })

    return jsonify({
        'draft_id':  draft_id,
        'picks':     [],
        'pick_count': 0,
        'error':     'Could not fetch picks — make sure Firefox is open and logged in to DraftKings',
        'needs_auth': True,
    }), 200


@app.route('/setup')
def setup_page():
    return render_template('setup.html')


@app.route('/api/dk-draft/refresh-from-dk', methods=['POST'])
def refresh_drafts_from_dk():
    """Auto-discover all current live drafts from DK and add any new ones."""
    from app.data.api_fetcher import fetch_my_dk_drafts
    drafts = fetch_my_dk_drafts()
    if not drafts:
        return jsonify({'ok': False, 'error': 'Could not reach DraftKings — check auth'}), 400
    added = []
    for d in drafts:
        did = str(d['id'])
        if did not in _saved_draft_ids:
            _saved_draft_ids[did] = {
                'name': d.get('name', f'Draft #{did}'),
                'entry_id': d.get('entry_id'),
                'saved_at': time.time(),
            }
            added.append(did)
        else:
            # Update entry_id if we now have it
            if d.get('entry_id'):
                _saved_draft_ids[did]['entry_id'] = d['entry_id']
    _persist_saved_drafts()
    return jsonify({'ok': True, 'total': len(drafts), 'added': added})


# ── Saved draft IDs (user-entered, persisted to disk) ─────────────────────────
_SAVED_DRAFTS_FILE = os.path.join(basedir, '.saved_drafts.json')
_saved_draft_ids = {}   # draft_id -> {name, saved_at}

def _load_saved_drafts():
    # 1 — disk file
    try:
        if os.path.exists(_SAVED_DRAFTS_FILE):
            with open(_SAVED_DRAFTS_FILE) as f:
                data = json.load(f)
            _saved_draft_ids.update(data)
            print(f'[Drafts] Loaded {len(_saved_draft_ids)} saved draft IDs from disk')
            return
    except Exception as e:
        print(f'[Drafts] Disk load error: {e}')
    # 2 — environment variable
    env_drafts = os.environ.get('DK_SAVED_DRAFTS', '')
    if env_drafts:
        try:
            data = json.loads(env_drafts)
            _saved_draft_ids.update(data)
            print(f'[Drafts] Loaded {len(_saved_draft_ids)} saved draft IDs from env var')
        except Exception as e:
            print(f'[Drafts] Env var parse error: {e}')

def _persist_saved_drafts():
    try:
        with open(_SAVED_DRAFTS_FILE, 'w') as f:
            json.dump(_saved_draft_ids, f)
    except Exception as e:
        print(f'[Drafts] Could not save drafts: {e}')

_load_saved_drafts()

def _bg_discover_drafts():
    """On startup, auto-discover live DK drafts and merge into saved list.
    Runs in a background thread so it doesn't block the first request.
    Compensates for DK_SAVED_DRAFTS env var being stale after a deploy or restart."""
    import time as _time
    _time.sleep(3)  # let gunicorn finish starting before hitting external APIs
    try:
        from app.data.api_fetcher import fetch_my_dk_drafts
        drafts = fetch_my_dk_drafts()
        added = []
        for d in drafts:
            did = str(d['id'])
            if did not in _saved_draft_ids:
                _saved_draft_ids[did] = {
                    'name': d.get('name', f'Draft #{did}'),
                    'entry_id': d.get('entry_id'),
                    'saved_at': _time.time(),
                }
                added.append(did)
            elif d.get('entry_id'):
                _saved_draft_ids[did]['entry_id'] = d['entry_id']
        if added:
            _persist_saved_drafts()
            print(f'[Drafts] Auto-discovered {len(added)} new draft(s) on startup: {added}')
        else:
            print(f'[Drafts] Startup discovery: {len(drafts)} live draft(s), none new')
    except Exception as e:
        print(f'[Drafts] Startup discovery error: {e}')

import threading as _threading
_threading.Thread(target=_bg_discover_drafts, daemon=True).start()


@app.route('/api/dk-draft/save-id', methods=['POST'])
def save_draft_id():
    """Save a user-supplied draft ID (from DK notification URL) persistently."""
    data = request.get_json(silent=True) or {}
    raw = str(data.get('draft_id') or data.get('url') or '').strip()
    if not raw:
        return jsonify({'error': 'draft_id required'}), 400
    # Accept a full URL like https://www.draftkings.com/draft/snake/12345678
    import re as _re
    m = _re.search(r'(\d{6,})', raw)
    if not m:
        return jsonify({'error': 'Could not find a draft ID (6+ digit number) in the input'}), 400
    draft_id = m.group(1)
    name = data.get('name') or f'Draft #{draft_id}'
    _saved_draft_ids[draft_id] = {'name': name, 'saved_at': time.time()}
    _persist_saved_drafts()
    print(f'[Drafts] Saved draft ID {draft_id} — {name}')
    return jsonify({'ok': True, 'draft_id': draft_id, 'name': name})


@app.route('/api/dk-draft/saved-ids', methods=['GET'])
def get_saved_draft_ids():
    """Return all user-saved draft IDs."""
    drafts = [
        {'id': did, 'name': info.get('name', f'Draft #{did}'), 'saved_at': info.get('saved_at')}
        for did, info in _saved_draft_ids.items()
    ]
    drafts.sort(key=lambda d: d.get('saved_at') or 0, reverse=True)
    return jsonify({'drafts': drafts})


@app.route('/api/dk-draft/delete-id/<draft_id>', methods=['DELETE'])
def delete_saved_draft_id(draft_id):
    """Remove a user-saved draft ID."""
    _saved_draft_ids.pop(str(draft_id), None)
    _persist_saved_drafts()
    return jsonify({'ok': True})


@app.route('/api/dk-draft-state/<draft_id>', methods=['GET'])
def dk_draft_state_proxy(draft_id):
    """
    Return current pick state for a DK draft.
    Priority: 1) bookmarklet intercept cache  2) cookie-proxy cache  3) fresh proxy fetch
    """
    id_str = str(draft_id)

    def _num_teams_from_picks(picks):
        """Infer draft size from the highest pick_number in round 1."""
        rd1 = [p.get('pick_number') or 0 for p in picks if (p.get('round') or 0) == 1]
        return max(rd1) if len(rd1) >= 4 else None

    # 1. Check intercept cache (bookmarklet running on DK page) — preferred
    intercepted = _dk_intercept.get(id_str)
    if intercepted and intercepted.get('picks'):
        age = time.time() - intercepted.get('updated_at', 0)
        picks = intercepted['picks']
        resp = {
            'draft_id':    draft_id,
            'picks':       picks,
            'overall_pick': intercepted.get('overall_pick', 1),
            'updated_at':  intercepted.get('updated_at'),
            'source':      'bookmarklet_intercept',
            'age_seconds': round(age),
            'error':       None,
            'pick_count':  len(picks),
            'num_teams':   intercepted.get('num_teams') or _num_teams_from_picks(picks),
        }
        if intercepted.get('my_column_idx') is not None:
            resp['my_column_idx'] = intercepted['my_column_idx']
            resp['my_position']   = intercepted['my_column_idx'] + 1
        return jsonify(resp)

    # 2. Check cookie-proxy cache (old approach, fallback)
    cached = _dk_pick_cache.get(id_str, {})
    if cached.get('picks'):
        picks = cached['picks']
        resp = {
            'draft_id':    draft_id,
            'picks':       picks,
            'overall_pick': cached.get('overall_pick', 1),
            'updated_at':  cached.get('updated_at'),
            'source':      cached.get('source', 'cookie_proxy'),
            'error':       None,
            'pick_count':  len(picks),
            'num_teams':   _num_teams_from_picks(picks),
        }
        if cached.get('my_position'):
            resp['my_position'] = cached['my_position']
        return jsonify(resp)

    # 3. No data yet — tell client to run bookmarklet
    debug = {
        'intercept_raw': (intercepted or {}).get('raw_responses', []),
        'cache_raw_keys': cached.get('raw_keys'),
    }
    return jsonify({
        'draft_id':    draft_id,
        'picks':       [],
        'overall_pick': 1,
        'updated_at':  None,
        'source':      None,
        'error':       'No pick data yet — tap BBA Live bookmarklet on your DK draft page.',
        'needs_bookmarklet': True,
        'pick_count':  0,
        'debug':       debug,
    })


# ── Live draft state (pushed from desktop extension) ─────────────────────────
# Holds the latest push per draft_id.  Keyed by dk draft ID string.
_live_drafts = {}  # { draft_id: { overall_pick, my_position, num_teams, my_team, taken_ids, updated_at } }


@app.route('/api/live-draft/push', methods=['POST'])
def live_draft_push():
    """Receive a state snapshot from the desktop extension content script."""
    data = request.get_json(silent=True) or {}
    draft_id = str(data.get('draft_id', '')).strip()
    if not draft_id:
        return jsonify({'error': 'draft_id required'}), 400
    import time
    raw_taken = data.get('taken_ids', [])
    _live_drafts[draft_id] = {
        'draft_id':    draft_id,
        'overall_pick': int(data.get('overall_pick', 1)),
        'my_position':  data.get('my_position'),
        'num_teams':    int(data.get('num_teams', 12)),
        'my_team':      data.get('my_team', []),
        'taken_ids':    raw_taken,
        'updated_at':   time.time(),
    }

    # ── Merge extension taken_ids into _dk_intercept ───────────────────────────
    # The extension sends DK-internal player IDs (e.g. 42775000).
    # Our player index uses "dk_42775000" format — just prepend "dk_" to match.
    # This supplements the DOM scan for picks it may have missed (name format issues).
    if raw_taken and _PLAYERS_BY_ID:
        id_str = draft_id
        if id_str not in _dk_intercept:
            _dk_intercept[id_str] = {'picks': [], 'raw_responses': [], 'updated_at': time.time(), 'sources': []}
        entry = _dk_intercept[id_str]
        existing_ids = {p.get('player_id', '') for p in entry['picks']}
        new_picks = []
        for raw_id in raw_taken:
            dk_id = f"dk_{raw_id}" if not str(raw_id).startswith('dk_') else str(raw_id)
            if dk_id in existing_ids:
                continue
            player = _PLAYERS_BY_ID.get(dk_id)
            if player:
                new_picks.append({
                    'player_name': player['name'],
                    'player_id':   dk_id,
                    'pick_number': None,
                    'username':    '',
                    'pos':         player.get('pos', ''),
                    'team':        player.get('team', ''),
                })
        if new_picks:
            entry['picks'].extend(new_picks)
            entry['updated_at'] = time.time()
            entry['sources'].append('extension')
            numbered = [p.get('pick_number') or 0 for p in entry['picks'] if p.get('pick_number')]
            entry['overall_pick'] = (max(numbered) + 1) if numbered else (len(entry['picks']) + 1)
            print(f"[EXT MERGE] draft={draft_id} added {len(new_picks)} missing picks, total={len(entry['picks'])}")

    return jsonify({'ok': True})


@app.route('/api/live-draft/state', methods=['GET'])
def live_draft_state():
    """Return latest state for a given draft_id (polled by mobile /recommend page)."""
    import time
    draft_id = request.args.get('draft_id', '').strip()
    if draft_id:
        entry = _live_drafts.get(draft_id)
    else:
        # No specific ID requested — return the most recently updated draft
        entry = max(_live_drafts.values(), key=lambda x: x['updated_at'], default=None)

    if not entry:
        return jsonify({'connected': False})

    age = time.time() - entry['updated_at']
    return jsonify({
        'connected':    age < 60,   # stale after 60 s of no pushes
        'age_seconds':  round(age),
        **entry,
    })


@app.route('/api/live-draft/list', methods=['GET'])
def live_draft_list():
    """List all active (recently updated) draft IDs."""
    import time
    now = time.time()
    active = [
        {'draft_id': v['draft_id'], 'age_seconds': round(now - v['updated_at'])}
        for v in _live_drafts.values()
        if now - v['updated_at'] < 300
    ]
    active.sort(key=lambda x: x['age_seconds'])
    return jsonify(active)


# ── Mobile recommender ────────────────────────────────────────────────────────

@app.route('/recommend')
def recommend_page():
    return render_template('recommend.html')


_players_refresh_running = False
_players_refresh_lock = threading.Lock()


def _maybe_refresh_players_async():
    """Kick off a DK player/ADP refresh if the cache has gone stale. Never blocks."""
    global _players_refresh_running
    try:
        from app.data.api_fetcher import cache_is_stale
        if not cache_is_stale():
            return
    except Exception:
        return

    with _players_refresh_lock:
        if _players_refresh_running:
            return
        _players_refresh_running = True

    def _work():
        global _players_refresh_running
        try:
            from app.data.api_fetcher import fetch_players
            from app.database import refresh_players as db_refresh_players
            players = fetch_players(force_refresh=True)
            if players:
                db_refresh_players(players)
                _load_players_index()
                app.logger.info(f'[players] auto-refreshed {len(players)} from DK')
        except Exception as e:
            app.logger.warning(f'[players] auto-refresh failed, serving cache: {e!r}')
        finally:
            with _players_refresh_lock:
                _players_refresh_running = False

    threading.Thread(target=_work, daemon=True).start()


@app.route('/api/players', methods=['GET'])
def get_players():
    """Return all players — from player_cache.json, then DB, then legacy players.js."""
    import re
    # ADP goes stale and nothing was refreshing it. There is no TTL on fetch_players,
    # this handler never called it anyway, and player_cache.json is committed — so a
    # deploy restores the snapshot in git and silently reverts any manual refresh.
    # Measured: prod served ADP 13 spots stale on one player and 12 players short,
    # through four deploys in a day.
    #
    # Refreshed in a daemon thread rather than inline: the cache exists precisely so a
    # cold process does not block the draft page on a slow upstream fetch, and blocking
    # here would undo that at the worst moment. Serve what we have, refresh behind it,
    # next load is current.
    _maybe_refresh_players_async()

    # **The pool's own fetch time rides along on a header, and the client needs it.**
    #
    # Added 2026-08-29 after /recommend showed Oronde Gadsden II at ADP 178 against
    # DK's live 184.4 during a draft. Nothing was broken server-side: prod had cold
    # started, reseeded the wiped table from the committed player_cache.json, served
    # that seed on the load that tripped the 6h TTL, and refreshed behind it exactly
    # as designed. The browser then pinned those seed values in sessionStorage for ten
    # minutes. So the page was stale while /api/freshness truthfully answered `ok` —
    # the two were describing different copies of the pool, and the one on screen had
    # no timestamp attached to it at all.
    #
    # A response HEADER rather than wrapping the body in an object, because this
    # endpoint's bare-array shape is a contract: the projections app's spine.py reads
    # the DK pool from here, and a dict would break it silently in the direction that
    # matters (it falls back to a committed cache and swallows the exception).
    #
    # Only the cache path can answer honestly. The DB and legacy fallbacks carry no
    # fetch time, so they send no header, and the client treats its absence as
    # "unknown" rather than "current" — the whole failure was a missing signal being
    # read as a good one.
    def _with_pool_age(players, fetched_at=None):
        resp = jsonify(players)
        if fetched_at:
            resp.headers['X-Pool-Fetched-At'] = f'{fetched_at:.0f}'
        return resp

    # Primary: player_cache.json (written by fetch_players, fast)
    from app.data.api_fetcher import CACHE_PATH as cache_path
    try:
        with open(cache_path) as f:
            data = json.load(f)
        players = data if isinstance(data, list) else data.get('players', [])
        if players:
            ts = data.get('fetched_at') if isinstance(data, dict) else None
            return _with_pool_age(players, ts)
    except Exception:
        pass
    # Secondary: DB — survives redeploys even when ephemeral cache is wiped
    try:
        from app.database import get_players as db_get_players
        players = db_get_players()
        if players:
            return _with_pool_age(players)
    except Exception:
        pass
    # There was a third fallback here — the Chrome extension's players.js. It was
    # removed with the extension on 2026-09-08, and it had never once fired on
    # Render: `rootDir` is this directory, so the path it read did not exist there.
    return jsonify({'error': 'No player data found'}), 404


# ── Analysis ──────────────────────────────────────────────────────────────────

@app.route('/draft-mapper')
def draft_mapper_page():
    return render_template('draft-mapper.html')


@app.route('/analysis')
def analysis_page():
    """Moved out on 2026-08-16 — see docs/PROJECTIONS_SPLIT.md.

    A pointer rather than a 404 because bookmarks and muscle memory both survive a
    refactor, and "this page moved, here is where" is a two-second answer where a
    404 is a five-minute investigation.
    """
    return jsonify({
        'moved': True,
        'to': 'the projections app (fantasy_football/projections)',
        'run': '.venv/bin/python cli.py analysis-serve   # then http://localhost:8100',
        'why': ('Analysis owns every data source and derived metric now, so this app '
                'stays lite. The recommender still gets its six fields — the '
                'projections app publishes them to /api/projections/upload and they '
                'are served from /api/projections-v2 as before.'),
    }), 410


@app.route('/api/analysis', methods=['GET'])
def get_analysis():
    try:
        from app.analysis import get_analysis_data
        force = request.args.get('refresh', '').lower() in ('1', 'true', 'yes')
        players = get_analysis_data(force_refresh=force)
        return jsonify({'ok': True, 'players': players, 'count': len(players)})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/refresh-espn-projections', methods=['POST'])
def refresh_espn_projections():
    """Pull ESPN full-PPR season projections and persist them."""
    try:
        from app.data.espn_fetcher import fetch_espn_projections
        from app.database import save_espn_projections
        projections = fetch_espn_projections()
        if not projections:
            return jsonify({'error': 'ESPN returned no projections'}), 502
        count = save_espn_projections(projections)
        return jsonify({'ok': True, 'count': count})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/props/upload', methods=['POST'])
def upload_props():
    """Accept prop lines fetched elsewhere and store them.

    DraftKings' sportsbook API refuses datacenter traffic: the identical fetch that
    returns 131 players from a residential connection returns 403 Forbidden from
    Render, so /api/props/refresh can never work in production for that book. No
    amount of retrying or header-tweaking fixes an IP-based block.

    This lets the fetch run where it is allowed to and push the result here.
    Protected by BBA_API_KEY, since it writes to the shared store.
    """
    api_key = request.headers.get('X-Api-Key') or (request.json or {}).get('api_key', '')
    expected = os.environ.get('BBA_API_KEY', '')
    if expected and api_key != expected:
        return jsonify({'error': 'Unauthorized'}), 401

    payload = request.get_json(silent=True) or {}
    book  = (payload.get('book') or 'DraftKings').strip()
    props = payload.get('props') or {}
    if not isinstance(props, dict) or not props:
        return jsonify({'error': 'props must be a non-empty object'}), 400

    # save_props write-throughs to the durable external store, so an uploaded book
    # survives the next deploy and spin-down like any locally-fetched one.
    count = save_props(props, book=book)
    app.logger.info(f'[props/upload] stored {count} rows for {book} ({len(props)} players)')
    return jsonify({'ok': True, 'book': book, 'players': len(props), 'rows': count})


@app.route('/api/projections/upload', methods=['POST'])
def upload_projections():
    """Accept the six-field payload computed by the projections app.

    The receiving half of docs/PROJECTIONS_SPLIT.md §3. Same shape and same auth as
    /api/props/upload above, for the same underlying reason: the work has to happen
    where the data is reachable, and the result gets pushed here.

    Two things are refused rather than stored, both because a bad payload here does
    not produce an error anywhere downstream — it produces slightly different, still
    entirely plausible, recommendations:

      * an unknown schema MAJOR. A field that changed meaning is invisible to V2,
        which reads what it is given. §4, second failure mode.
      * players without a DK player_id. The payload is keyed on id specifically so
        that name matching never becomes a cross-app failure surface (§3); a
        name-keyed payload would silently score unmatched players as generic
        bodies rather than erroring.
    """
    api_key = request.headers.get('X-Api-Key') or (request.json or {}).get('api_key', '')
    expected = os.environ.get('BBA_API_KEY', '')
    if expected and api_key != expected:
        return jsonify({'error': 'Unauthorized'}), 401

    from app import projections_store as ps
    from app.projections import write_pushed, payload_meta

    body    = request.get_json(silent=True) or {}
    players = body.get('players')
    version = str(body.get('schema_version') or '')

    if not isinstance(players, list) or not players:
        return jsonify({'error': 'players must be a non-empty list'}), 400

    major = version.split('.')[0] if version else ''
    if not major.isdigit() or int(major) != ps.PAYLOAD_SCHEMA_MAJOR:
        return jsonify({
            'error': f'unsupported schema_version {version!r}; this app speaks '
                     f'major {ps.PAYLOAD_SCHEMA_MAJOR}. Refusing rather than storing '
                     f'a payload whose fields may have changed meaning.'
        }), 409

    missing_id = sum(1 for p in players if not p.get('id'))
    if missing_id:
        return jsonify({
            'error': f'{missing_id} of {len(players)} players have no DK id. The '
                     f'payload must be keyed on player_id — see PROJECTIONS_SPLIT §3.'
        }), 400

    payload = {
        'players':        players,
        'schema_version': version,
        'generated_at':   body.get('generated_at') or time.time(),
        'source':         body.get('source') or 'projections-app',
        # Per-source ages from the publisher. This app cannot see the projections
        # app's stores, so without carrying them across there is no way to answer
        # "how old is the ESPN data behind these numbers" — which is how an
        # 18-day-old props table went unnoticed while every number looked normal.
        'sources_meta':   body.get('sources_meta') or {},
        # Which code published this: git SHA, branch, dirty flag. Recorded because
        # inferring it cost an afternoon on 2026-08-20 — a payload arrived with no
        # sources_meta while the publisher on the Mac built eleven keys for the same
        # cache, and nothing said which code had run. `analysis-serve` uses
        # use_reloader=False, so a process started before a feature existed keeps
        # publishing without it indefinitely and looks identical from here.
        'publisher':      body.get('publisher') or {},
    }

    # Durable first, mirror second. If Postgres refuses the write we still serve
    # the payload from the mirror on this instance, but the next deploy would lose
    # it — so that gets REPORTED rather than smoothed over.
    durable = ps.save_payload(players, payload['schema_version'],
                              payload['generated_at'], payload['source'],
                              sources_meta=payload['sources_meta'],
                              publisher=payload['publisher'])
    try:
        write_pushed(payload)
    except Exception as e:
        app.logger.error(f'[projections/upload] mirror write failed: {e!r}')
        return jsonify({'error': f'stored={durable} but local mirror failed: {e}'}), 500

    ps.mark_hydrated('payload', True)
    app.logger.info(f'[projections/upload] accepted {len(players)} players '
                    f'schema={version} durable={durable}')
    return jsonify({
        'ok': True,
        'players': len(players),
        'durable': durable,
        'warning': None if durable else (
            'DATABASE_URL unset or Postgres unreachable — payload is on this '
            'instance only and will NOT survive a deploy or spin-down.'
        ),
        'meta': payload_meta(payload),
    })


@app.route('/api/news/upload', methods=['POST'])
def upload_news():
    """Accept a news bundle pushed by the projections app.

    News is captured on the Mac and cannot be captured here — see app/news_store.py.
    This is the same local-compute-then-push path the six-field payload uses, and it
    is guarded the same way, because it writes to the shared store.

    Validation is deliberately thin compared to the projections upload. That endpoint
    refuses on schema major and missing player ids because a bad payload silently
    changes what the recommender SCORES with. This bundle is display-only: nothing
    here feeds `avail`, the payload, or any score, so the failure mode of a malformed
    push is a wrong-looking page, not a wrong recommendation. Refuse the shapes that
    would break rendering and store the rest.
    """
    api_key = request.headers.get('X-Api-Key') or (request.json or {}).get('api_key', '')
    expected = os.environ.get('BBA_API_KEY', '')
    if expected and api_key != expected:
        return jsonify({'error': 'Unauthorized'}), 401

    from app import news_store
    from app.news import write_mirror, bundle_meta

    body  = request.get_json(silent=True) or {}
    items = body.get('items')
    if not isinstance(items, list):
        return jsonify({'error': 'items must be a list'}), 400
    # An empty push would blank the page. A feed returning nothing is a FAILED fetch
    # far more often than a quiet news day — the same reason refresh-sources.sh
    # refuses to save empty props rather than wiping good rows.
    if not items:
        return jsonify({'error': 'refusing an empty bundle; keeping what is stored'}), 400

    bundle = {
        'items':        items,
        # Not news, and on the page for exactly that reason: it answers why a price
        # moved when nothing was reported. Optional — an older publisher omits it and
        # the page simply has no Trending tab.
        'trending':     body.get('trending') or [],
        'trending_at':  body.get('trending_at'),
        'items_stored': body.get('items_stored'),
        # Two clocks, carried across because this app cannot see either one. See
        # app/news.bundle_meta for why they are separate.
        'last_poll_at':       body.get('last_poll_at'),
        'watch_generated_at': body.get('watch_generated_at'),
        'generated_at': body.get('generated_at') or time.time(),
        'publisher':    body.get('publisher') or {},
    }

    durable = news_store.save_bundle(bundle, publisher=bundle['publisher'])
    try:
        write_mirror(bundle)
    except Exception as e:
        app.logger.error(f'[news/upload] mirror write failed: {e!r}')
        return jsonify({'error': f'stored={durable} but local mirror failed: {e}'}), 500

    app.logger.info(f'[news/upload] accepted {len(items)} items durable={durable}')
    return jsonify({
        'ok': True,
        'items': len(items),
        'durable': durable,
        'warning': None if durable else (
            'DATABASE_URL unset or Postgres unreachable — the bundle is on this '
            'instance only and will NOT survive a deploy or spin-down.'
        ),
        'meta': bundle_meta(bundle),
    })


@app.route('/api/news', methods=['GET'])
def api_news():
    """The pushed news bundle, with its ages computed here rather than in the page."""
    from app.news import read_mirror, bundle_meta
    bundle = read_mirror()
    return jsonify({
        'ok': bool(bundle.get('items')),
        'items': bundle.get('items') or [],
        'trending': bundle.get('trending') or [],
        'meta':  bundle_meta(bundle),
    })


@app.route('/news')
def news_page():
    return render_template('news.html')


# ── Playoff best ball (docs/PLAYOFF_DESIGN.md) ───────────────────────────────

@app.route('/playoff')
def playoff_page():
    return render_template('playoff.html')


@app.route('/playoff/teams')
def playoff_teams_page():
    """My real playoff drafts, their rosters and scores (moved off /playoff 2026-12-21)."""
    return render_template('playoff-teams.html')


@app.route('/api/playoff/upload', methods=['POST'])
def upload_playoff():
    """Accept {bracket, players} from the projections app (`cli.py playoff-publish`).

    Fails CLOSED on a missing BBA_API_KEY, like /api/season/upload: a new write path
    has no reason to inherit the older endpoints' accept-anyone fallback.
    """
    import hmac
    from app import playoff
    expected = os.environ.get('BBA_API_KEY', '')
    if not expected:
        return jsonify({'error': 'BBA_API_KEY is not set on this server — refusing every '
                                 'write rather than accepting unauthenticated ones'}), 503
    if not hmac.compare_digest(request.headers.get('X-Api-Key', ''), expected):
        return jsonify({'error': 'Unauthorized'}), 401
    body = request.get_json(silent=True)
    problem = playoff.validate(body)
    if problem:
        return jsonify({'error': problem}), 400
    res = playoff.store(body)
    return jsonify({'ok': True, **res, 'players': len(body['players']['players']),
                    'season': body['bracket']['season'],
                    'seeds_final': body['bracket'].get('seeds_final')})


@app.route('/api/playoff/data', methods=['GET'])
def playoff_data():
    """The pushed inputs, with how old they are and where they came from.

    `source` is 'postgres', 'disk' or 'none' -- read it before trusting a number,
    as with /api/projections-v2.
    """
    from app import playoff
    payload, source = playoff.load()
    if not payload:
        return jsonify({'error': 'no playoff inputs pushed yet — run cli.py playoff-publish '
                                 'in ../projections', 'source': source}), 404
    up = payload.get('uploaded_at')
    return jsonify({**payload, 'source': source,
                    'age_hours': round((time.time() - up) / 3600, 2) if up else None})


_playoff_pool_cache = {}   # draft group id -> (fetched_at, joined)


@app.route('/api/playoff/pool', methods=['GET'])
def playoff_pool():
    """DK's player pool and ADP for one playoff draft group, joined to the export.

    Kept apart from /api/players on purpose: that endpoint's pool, cache file and
    TTL are the regular-season contest's, and formats never share a pool or
    rankings (../CLAUDE.md). Cached here per draft group for 30 minutes -- ADP
    moves through the window. Since DK refuses the server, the live copy comes
    from the bookmarklet; a copy it saved (playoff_store.save_pool) answers when
    nothing fresher exists, marked `saved` with its day, and with no ?dg= the
    newest saved pool answers, so a mock draft is not stuck on synthetic ADP.
    """
    from app import playoff
    from app.data.api_fetcher import _fetch_dk_rankings_direct
    dg = (request.args.get('dg') or '').strip()
    if not dg:
        # No draft group: the newest pool any bookmarklet run saved, so a mock
        # draft drafts against real ADP instead of synthetic (playoff_store).
        saved = playoff.load_pool()
        if not saved:
            return jsonify({'error': 'no DK pool saved yet: click the BBA bookmark in a DK playoff draft room once'}), 404
        joined, at, sdg, day, src = saved
        return jsonify({**joined, 'fetched_at': at, 'cached': True, 'saved': True,
                        'saved_day': day, 'saved_source': src, 'draft_group_id': sdg})
    if not dg.isdigit():
        return jsonify({'error': 'pass ?dg=<DK draft group id>'}), 400
    hit = _playoff_pool_cache.get(dg)
    if hit and time.time() - hit[0] < 30 * 60 and not request.args.get('refresh'):
        return jsonify({**hit[1], 'fetched_at': hit[0], 'cached': True})
    payload, _ = playoff.load()
    if not payload:
        return jsonify({'error': 'no playoff inputs pushed yet'}), 404
    pool = _fetch_dk_rankings_direct(dg)
    if not pool:
        # DK refuses the server (Akamai 403, see playoff_push). A copy the
        # bookmarklet sent beats nothing; its age goes back with it.
        if hit:
            return jsonify({**hit[1], 'fetched_at': hit[0], 'cached': True, 'stale': True})
        saved = playoff.load_pool(dg)
        if saved:                       # an earlier bookmarklet run, kept past a restart
            joined, at, _, day, src = saved
            _playoff_pool_cache[dg] = (at, joined)
            return jsonify({**joined, 'fetched_at': at, 'cached': True, 'stale': True, 'saved': True,
                            'saved_day': day, 'saved_source': src})
        return jsonify({'error': f'no DK pool for draft group {dg}: DK refuses the server\'s '
                                 'own requests, so click the BBA bookmark on your DK draft tab '
                                 '(it sends the pool too), or check the id'}), 502
    joined = playoff.join_pool(pool, payload['players']['players'])
    joined['dk_count'] = len(pool)
    joined['draft_group_id'] = dg
    now = time.time()
    _playoff_pool_cache[dg] = (now, joined)
    return jsonify({**joined, 'fetched_at': now, 'cached': False})


_playoff_entries = {}
# Boards sent by the bookmarklet (static/dk-playoff-bookmarklet.js), per DK
# contest id. Since 2026-09-22 api.draftkings.com answers the server's own
# requests with Akamai's 403 "Access Denied" whatever the cookies, and every
# caller turned that into `None`: /playoff then said "sign in at /setup" to a
# signed-in user (found 2026-11-18). The user's own browser, on DK's own draft
# page, is not refused, so it reads the board there and sends it here.
# In memory only: a board is worth seconds, and render.yaml runs one worker.
_playoff_pushed = {}
_playoff_direct_fail = {}    # draft id -> when the server's own DK pull last failed
_playoff_pool_saved = {}     # draft group -> when its pool was last saved durably
# DK's player list (draftables) for a draft group, sent by /playoff from the user's
# browser. The bookmarklet reads it on DK's own page, and there it failed on every
# request of live draft 198275001 (2026-11-26: "NO NAMES (Failed to fetch)", even
# with cookies omitted), so every pick arrived as "Player #<id>" and DK's ADP was
# never sent either. DK serves draftables to any origin without a login, so
# /playoff fetches it and posts it here; picks are named from it, and a pool that
# arrived without it waits in _playoff_pool_pending until it comes.
_playoff_draftables = {}     # draft group -> {'names': {draftable id: {...}}, 'slim': [...], 'at': t}
_playoff_pool_pending = {}   # draft group -> a pool that came without draftables
_DIRECT_RETRY_S = 60         # one sync worker: a failing 2 s DK call must not run every poll


@app.route('/api/playoff/push/<draft_id>', methods=['POST'])
def playoff_push(draft_id):
    """A DK draft board, read in the user's browser by the bookmarklet.

    Open like /api/dk-intercept: the bookmarklet runs on draftkings.com and has
    no key to send. What it can write is one in-memory board per contest id,
    capped in size, gone on restart -- nothing durable and nothing shared.
    """
    from app import playoff
    from app.data.api_fetcher import _load_user_guid
    body = request.get_json(silent=True) or {}
    board = body.get('board')
    if not str(draft_id).isdigit() or not isinstance(board, list) or len(board) > 600:
        return jsonify({'ok': False, 'error': 'need a numeric draft id and a board list'}), 400
    guid = _load_user_guid()
    picks, my_position = [], None
    for e in board:
        if not isinstance(e, dict):
            continue
        mine = bool(guid) and e.get('user_key') == guid
        if mine and e.get('round') == 1 and e.get('pick_number'):
            my_position = e['pick_number']
        if not e.get('draftable_id'):
            continue                    # a slot not picked yet
        picks.append({'player_name': str(e.get('player_name') or f"Player #{e['draftable_id']}"),
                      'pick_number': e.get('pick_number'), 'round': e.get('round'),
                      'pos': str(e.get('pos') or '').upper(), 'team': str(e.get('team') or '').upper(),
                      'username': 'jvonderhoff' if mine else '',
                      'draftable_id': str(e['draftable_id'])})
    dg = str(body.get('draft_group_id') or '')
    _playoff_pushed[str(draft_id)] = {
        'picks': picks, 'my_position': my_position, 'slots': len(board),
        'draft_group_id': dg, 'entry_id': str(body.get('entry_id') or ''),
        'contest': str(body.get('contest') or '')[:200] or None,
        'entry_fee': body.get('entry_fee') if isinstance(body.get('entry_fee'), (int, float)) else None,
        'received_at': time.time()}
    _record_playoff_draft(str(draft_id))
    pool_n, pool_saved = None, None
    pool = body.get('pool')
    if dg.isdigit() and isinstance(pool, dict):
        pool_n, pool_saved = _ingest_playoff_pool(dg, pool)
    return jsonify({'ok': True, 'picks': len(picks), 'my_position': my_position,
                    'seat_known': bool(guid), 'pool_players': pool_n, 'pool_saved': pool_saved,
                    'pool_pending': dg in _playoff_pool_pending})


_playoff_queue = {}          # contest id -> {'pick', 'players', 'at'}: the top rows /playoff wants queued
_PLAYOFF_QUEUE_TTL = 600


@app.route('/api/playoff/queue/<draft_id>', methods=['POST', 'GET'])
def playoff_queue(draft_id):
    """Auto-queue: /playoff POSTs its top rows for the pick on my clock, and the
    bookmark on the DK tab GETs them every 3 s and writes them to the front of
    the DK queue, so DK's autopick takes the tool's pick if I am away (draft
    199127460, 2026-12-23, half on autopick).

    Open like /api/playoff/push, and as small: one list of at most 10 players per
    contest, in memory, gone on restart. The GET answers only while the list is
    for the board's NEXT pick (as the bookmark last pushed it): a list made for
    my last turn must never be queued for this one."""
    did = str(draft_id)
    if not did.isdigit():
        return jsonify({'ok': False, 'error': 'need a numeric draft id'}), 400
    if request.method == 'POST':
        body = request.get_json(silent=True) or {}
        pick = body.get('pick')
        players = body.get('players')
        if not isinstance(pick, int) or not isinstance(players, list):
            return jsonify({'ok': False, 'error': 'need pick (int) and players (list)'}), 400
        keep = []
        for p in players[:10]:
            if not isinstance(p, dict):
                continue
            dk = str(p.get('dk_id') or '')
            dk = dk[3:] if dk.startswith('dk_') else dk
            keep.append({'draftable_id': dk if dk.isdigit() else None,
                         'name': str(p.get('name') or '')[:80], 'team': str(p.get('team') or '').upper()[:4]})
        _playoff_queue[did] = {'pick': pick, 'players': keep, 'at': time.time()}
        return jsonify({'ok': True, 'pick': pick, 'players': len(keep)})
    q = _playoff_queue.get(did)
    b = _playoff_pushed.get(did)
    nxt = len(b['picks']) + 1 if b else None
    if not q or time.time() - q['at'] > _PLAYOFF_QUEUE_TTL or q['pick'] != nxt:
        return jsonify({'ok': True, 'queue': None, 'next_pick': nxt})
    return jsonify({'ok': True, 'queue': q, 'next_pick': nxt})


_playoff_draft_saved = {}    # draft id -> (picks saved, when, nameless) for the throttle
_PLAYOFF_DRAFT_SAVE_S = 20   # a fast draft pushes every 3 s; one Postgres write per 20 s is plenty
_playoff_draft_first = {}    # draft id -> when it was first saved (kept across rewrites)


def _record_playoff_draft(did, force=False):
    """Keep one of MY playoff drafts past a restart (playoff_store.save_draft says
    why). Only a board with my seat on it: the relay of 2026-11-26 pushed the same
    room under a made-up id, and a board nobody in it is me is not my entry.
    Picks are named from the posted draftables where the bookmarklet could not."""
    from app import playoff
    b = _playoff_pushed.get(did)
    if not b or not b.get('my_position') or not b['picks']:
        return
    dmap = (_playoff_draftables.get(b['draft_group_id']) or {}).get('names') or {}
    picks, nameless = [], 0
    for p in b['picks']:
        if p['player_name'].startswith('Player #'):
            n = dmap.get(p['draftable_id'])
            if n:
                p = {**p, 'player_name': n['name'], 'pos': n['pos'].upper(), 'team': n['team'].upper()}
            else:
                nameless += 1
        picks.append({k: p.get(k) for k in ('player_name', 'pick_number', 'round', 'pos', 'team',
                                             'username', 'draftable_id')})
    complete = len(picks) >= b['slots']
    last = _playoff_draft_saved.get(did)
    now = time.time()
    # Save when something changed: a new pick, a name that arrived, the last pick.
    # Throttled, except for the last pick and for names, which must not wait.
    if not force and last and last[0] == len(picks) and last[2] == nameless:
        return
    if not force and last and not complete and last[2] == nameless and now - last[1] < _PLAYOFF_DRAFT_SAVE_S:
        return
    old = (playoff.load_drafts()[0] or {}).get(did) if not last else None
    rec = {'draft_id': did, 'draft_group_id': b['draft_group_id'], 'my_position': b['my_position'],
           'slots': b['slots'], 'picks': picks, 'complete': complete, 'nameless': nameless,
           'contest': b.get('contest') or (old or {}).get('contest'),
           'entry_fee': b.get('entry_fee') if b.get('entry_fee') is not None else (old or {}).get('entry_fee'),
           'first_seen': (old or {}).get('first_seen') or _playoff_draft_first.get(did) or now,
           'updated_at': now}
    _playoff_draft_first[did] = rec['first_seen']
    playoff.save_draft(did, rec)
    _playoff_draft_saved[did] = (len(picks), now, nameless)


def _ingest_playoff_pool(dg, pool):
    """DK's pool (playerpool, + draftables when the bookmarklet got them) -> the
    joined pool /playoff drafts with. Without draftables the join has no position
    or team, so it borrows the copy /playoff posted, or waits for it."""
    from app import playoff
    from app.data.api_fetcher import _parse_dk_api_responses
    if not (pool.get('draftables') or {}).get('draftables'):
        cached = _playoff_draftables.get(dg)
        if not cached:
            _playoff_pool_pending[dg] = pool
            return None, None
        pool = {**pool, 'draftables': {'draftables': cached['slim']}}
    payload, _ = playoff.load()
    rows = _parse_dk_api_responses(pool)
    if not (payload and rows):
        return None, None
    _playoff_pool_pending.pop(dg, None)
    joined = playoff.join_pool(rows, payload['players']['players'])
    joined['dk_count'] = len(rows)
    joined['draft_group_id'] = dg
    joined['source'] = 'bookmarklet'
    _playoff_pool_cache[dg] = (time.time(), joined)
    pool_saved = None
    # Kept past a restart, for mocks and the tools (playoff_store.save_pool).
    # The bookmarklet sends the pool once per tab; the guard is for reloads.
    if time.time() - _playoff_pool_saved.get(dg, 0) > 600:
        pool_saved = playoff.save_pool(dg, joined)
        _playoff_pool_saved[dg] = time.time()
    return len(rows), pool_saved


@app.route('/api/playoff/draftables/<draft_group>', methods=['POST'])
def playoff_draftables(draft_group):
    """DK's player list for a draft group, fetched by /playoff in the user's
    browser (see _playoff_draftables). Open like /api/playoff/push: it writes one
    in-memory name map per draft group, capped, gone on restart."""
    dg = str(draft_group)
    rows = (request.get_json(silent=True) or {}).get('draftables')
    if not dg.isdigit() or not isinstance(rows, list) or not rows or len(rows) > 20000:
        return jsonify({'ok': False, 'error': 'need a numeric draft group and a draftables list'}), 400
    names, slim = {}, []
    for d in rows:
        if not isinstance(d, dict) or not d.get('draftableId'):
            continue
        did = str(d['draftableId'])
        team = str(d.get('teamAbbreviation') or d.get('teamAbbrev') or '')
        names[did] = {'name': str(d.get('displayName') or f"{d.get('firstName', '')} {d.get('lastName', '')}".strip()),
                      'pos': str(d.get('position') or ''), 'team': team}
        slim.append({'draftableId': d['draftableId'], 'playerId': d.get('playerId'),
                     'position': d.get('position'), 'teamAbbreviation': team})
    _playoff_draftables[dg] = {'names': names, 'slim': slim, 'at': time.time()}
    pool_n = pool_saved = None
    if dg in _playoff_pool_pending:
        pool_n, pool_saved = _ingest_playoff_pool(dg, _playoff_pool_pending[dg])
    # A board saved before the names came is saved again, named (198275001 was
    # nameless for its first 33 picks).
    for did, b in list(_playoff_pushed.items()):
        if b.get('draft_group_id') == dg:
            _record_playoff_draft(did)
    return jsonify({'ok': True, 'names': len(names), 'pool_players': pool_n, 'pool_saved': pool_saved})


@app.route('/api/playoff/drafts', methods=['GET'])
def playoff_drafts():
    """My saved playoff drafts (see _record_playoff_draft), newest first, each pick
    mapped to the export's gsis_id like /api/playoff/board. Read-only, and open like
    /api/drafts: the page shows them without a key."""
    from app import playoff
    saved, source = playoff.load_drafts()
    payload, _ = playoff.load()
    players = (payload or {}).get('players', {}).get('players') or []
    out = []
    for did, rec in (saved or {}).items():
        mapped = playoff.map_picks(rec.get('picks') or [], players) if players else {'picks': rec.get('picks') or [], 'unmatched': []}
        out.append({**rec, 'picks': mapped['picks'], 'unmatched': mapped['unmatched']})
    out.sort(key=lambda r: -(r.get('first_seen') or 0))
    return jsonify({'drafts': out, 'source': source, 'count': len(out)})


@app.route('/api/playoff/drafts/import', methods=['POST'])
def playoff_drafts_import():
    """One finished board from the Mac (a draft that ended before saving existed).
    Keyed and fail-closed, like /api/playoff/upload: unlike the bookmarklet's push it
    writes durable history directly. Body: {draft_id, draft_group_id, my_position,
    slots, picks:[{player_name, pick_number, round, pos, team, username}], contest?,
    entry_fee?, first_seen?}."""
    import hmac
    from app import playoff
    expected = os.environ.get('BBA_API_KEY', '')
    if not expected:
        return jsonify({'error': 'BBA_API_KEY is not set on this server — refusing every '
                                 'write rather than accepting unauthenticated ones'}), 503
    if not hmac.compare_digest(request.headers.get('X-Api-Key', ''), expected):
        return jsonify({'error': 'Unauthorized'}), 401
    b = request.get_json(silent=True) or {}
    did, picks = str(b.get('draft_id') or ''), b.get('picks')
    if not did.isdigit() or not isinstance(picks, list) or not picks or len(picks) > 600 \
            or not isinstance(b.get('my_position'), int):
        return jsonify({'error': 'need draft_id, my_position and a picks list'}), 400
    keep = ('player_name', 'pick_number', 'round', 'pos', 'team', 'username', 'draftable_id')
    picks = [{k: p.get(k) for k in keep} for p in picks if isinstance(p, dict) and p.get('player_name')]
    slots = int(b.get('slots') or len(picks))
    now = time.time()
    rec = {'draft_id': did, 'draft_group_id': str(b.get('draft_group_id') or ''),
           'my_position': b['my_position'], 'slots': slots, 'picks': picks,
           'complete': len(picks) >= slots,
           'nameless': sum(1 for p in picks if str(p['player_name']).startswith('Player #')),
           'contest': b.get('contest'), 'entry_fee': b.get('entry_fee'),
           'first_seen': b.get('first_seen') or now, 'updated_at': now, 'imported': True}
    durable = playoff.save_draft(did, rec)
    return jsonify({'ok': True, 'picks': len(picks), 'durable': durable})


@app.route('/api/playoff/pools', methods=['GET'])
def playoff_pools():
    """Saved DK playoff pools: the list, or one with ?dg= and/or ?day=.

    Open like /api/playoff/data: DK's ADP is public, and this is read-only.
    tools/playoff-adp.js pulls from here so mocks and checks on the Mac can draft
    against the real room instead of synthetic ADP.
    """
    from app import playoff
    dg, day = request.args.get('dg'), request.args.get('day')
    if not dg and not day:
        return jsonify({'pools': playoff.list_pools()})
    saved = playoff.load_pool(dg, day)
    if not saved:
        return jsonify({'error': 'no saved pool matches'}), 404
    joined, at, sdg, sday, src = saved
    return jsonify({**joined, 'fetched_at': at, 'draft_group_id': sdg, 'saved_day': sday,
                    'saved_source': src})


@app.route('/api/playoff/pushed', methods=['GET'])
def playoff_pushed():
    """Drafts the bookmarklet is sending, newest first: lets the page follow one
    without the contest id being typed against a 30-second clock."""
    now = time.time()
    rows = [{'draft_id': k, 'age_s': round(now - v['received_at'], 1), 'picks': len(v['picks']),
             'slots': v['slots'], 'contest': v.get('contest')} for k, v in _playoff_pushed.items()]
    # When the inputs were published, from the in-memory copy alone: open pages ask
    # this every few seconds, and playoff.load() may go to Postgres (the Dec 2026
    # data-transfer outage came from polling it). None just after a restart.
    from app import playoff
    inputs_at = (playoff._cache['payload'] or {}).get('uploaded_at')
    return jsonify({'drafts': sorted(rows, key=lambda r: r['age_s']), 'inputs_at': inputs_at})


@app.route('/api/playoff/board/<draft_id>', methods=['POST'])
def playoff_board(draft_id):
    """Live picks for one DK draft, each mapped to the export's gsis_id.

    From the bookmarklet's push when there is one; otherwise the server's own
    pull (the one /recommend uses), which DK has refused since 2026-09-22 and is
    kept for the day it stops. Unmatched picks are returned by name -- a pick
    the page cannot place still removes a player from the room, and the page
    must say it could not.
    """
    from app import playoff
    from app.data.api_fetcher import fetch_dk_draft_picks
    payload, _ = playoff.load()
    if not payload:
        return jsonify({'error': 'no playoff inputs pushed yet'}), 404
    did = str(draft_id)
    pushed = _playoff_pushed.get(did)
    result, source, age = None, None, None
    if pushed:
        result, source, age = pushed, 'bookmarklet', time.time() - pushed['received_at']
    elif time.time() - _playoff_direct_fail.get(did, 0) > _DIRECT_RETRY_S:
        # Fast drafts are polled every few seconds. Without the entry id every poll
        # would also pay for DK's drafts/live lookup, a second request per pick, so
        # the first answer's ids are kept for the life of the process.
        known = _playoff_entries.get(did) or {}
        entry_id = (_saved_draft_ids.get(did) or {}).get('entry_id') or known.get('entry_id')
        result = fetch_dk_draft_picks(draft_id, entry_id=entry_id,
                                      draft_group_id=known.get('draft_group_id'))
        if result and result.get('entry_id'):
            _playoff_entries[did] = {'entry_id': result['entry_id'],
                                     'draft_group_id': result.get('draft_group_id')}
        if result:
            source, age = 'server', 0.0
        else:
            _playoff_direct_fail[did] = time.time()
    if not result:
        return jsonify({'error': 'no picks yet: click the BBA bookmark on your DK draft tab '
                                 '(DK refuses the server\'s own requests)',
                        'picks': [], 'needs_bookmarklet': True})
    # Picks the bookmarklet could not name ("Player #<id>") are named from the
    # draftables /playoff posted; names_needed asks the page to post them.
    dg0 = str(result.get('draft_group_id') or '')
    dmap = (_playoff_draftables.get(dg0) or {}).get('names') or {}
    picks_in, nameless = [], False
    for p in result.get('picks', []):
        n = dmap.get(str(p.get('draftable_id'))) if str(p.get('player_name') or '').startswith('Player #') else None
        if n:
            p = {**p, 'player_name': n['name'], 'pos': n['pos'].upper(), 'team': n['team'].upper()}
        elif str(p.get('player_name') or '').startswith('Player #'):
            nameless = True
        picks_in.append(p)
    mapped = playoff.map_picks(picks_in, payload['players']['players'])
    # Every pick DK has made, matched or not: the page counts the clock from
    # this, because an unmatched pick still used a turn.
    made = max((p.get('pick_number') or 0 for p in result.get('picks', [])), default=0)
    dg = result.get('draft_group_id')
    return jsonify({**mapped, 'my_position': result.get('my_position'), 'picks_made': made,
                    'draft_group_id': dg, 'source': source, 'age_s': round(age, 1),
                    'pool_ready': bool(dg) and dg in _playoff_pool_cache,
                    'names_needed': nameless and not dmap,
                    'pool_pending': bool(dg) and str(dg) in _playoff_pool_pending,
                    'updated_at': time.time()})


# ── Season standings ──────────────────────────────────────────────────────────

@app.route('/api/season/upload', methods=['POST'])
def upload_season():
    """Accept a weekly standings snapshot from tools/capture-standings.py on the Mac.

    Same push shape as /api/news/upload, with one deliberate difference: the key
    check FAILS CLOSED. The older endpoints read `if expected and api_key !=
    expected`, which accepts anyone at all the moment BBA_API_KEY goes missing
    (STATUS open thread 11). A new write path has no reason to inherit that.

    Display-only, like news: nothing the recommender scores with reads this, so a bad
    push is a wrong-looking page, never a wrong recommendation.
    """
    import hmac
    expected = os.environ.get('BBA_API_KEY', '')
    if not expected:
        return jsonify({'error': 'BBA_API_KEY is not set on this server — refusing every '
                                 'write rather than accepting unauthenticated ones'}), 503
    if not hmac.compare_digest(request.headers.get('X-Api-Key', ''), expected):
        return jsonify({'error': 'Unauthorized'}), 401

    from app import season, season_store
    snap = request.get_json(silent=True)
    if not isinstance(snap, dict):
        return jsonify({'error': 'body must be a JSON object'}), 400
    problem = season.validate(snap)
    if problem:
        return jsonify({'error': problem}), 400

    # Postgres first: this instance's mirror is empty after any boot that could not
    # reach it, and merging against nothing would drop a week's rosters.
    old = season_store.load_week(snap['season'], snap['week'])
    if old is None:
        old = season.read_week(snap['season'], snap['week'])
    snap = season.merge(old, snap)

    durable = season_store.save_week(snap)
    try:
        season.write_week(snap)
    except Exception as e:
        app.logger.error(f'[season/upload] mirror write failed: {e!r}')
        return jsonify({'error': f'stored={durable} but local mirror failed: {e}'}), 500

    app.logger.info(f"[season/upload] {snap['season']} week {snap['week']} {snap['status']}: "
                    f"{len(snap['entries'])} entries durable={durable}")
    return jsonify({
        'ok': True,
        'season': snap['season'],
        'week': snap['week'],
        'status': snap['status'],
        'entries': len(snap['entries']),
        'has_rosters': bool(snap.get('has_rosters')),
        'durable': durable,
        'warning': None if durable else (
            'DATABASE_URL unset or Postgres unreachable — this week is on this instance '
            'only and will NOT survive a deploy or spin-down.'
        ),
    })


@app.route('/api/season', methods=['GET'])
def api_season():
    """Standings for /season, with every rule applied here rather than in the page."""
    from app import season
    raw = request.args.get('season')
    if raw is not None and not raw.isdigit():
        return jsonify({'error': 'season must be a year'}), 400
    return jsonify(season.view(int(raw) if raw else None))


@app.route('/season')
def season_page():
    return render_template('season.html')


@app.route('/api/freshness', methods=['GET'])
def data_freshness():
    """How old every piece of data behind a recommendation is. One place.

    Written 2026-08-18 after a session where three separate confusions were all the
    same question — ADP looked stale, rankings looked stale, and nobody could say how
    old the projections were. Each was answerable, but only by knowing which of four
    endpoints to hit and which cache to distrust.

    Ages are computed here against server time and returned in hours, with a `state`
    per row, so the UI does not re-implement the thresholds and drift from them.
    """
    from app.projections import read_pushed, payload_meta, PUSHED_STALE_AFTER
    now = time.time()

    def row(label, ts, stale_h, note=None, rows=None, force_state=None):
        age = (now - ts) / 3600 if ts else None
        # `unused` is its own state, and it matters. FantasyPros' season table and
        # Yahoo are permanently empty BY DESIGN — one is paywalled, the other has
        # never produced a row — so reporting them as `unknown` would leave the
        # rollup permanently unresolved, which is the same failure as a check that
        # is always red: it stops being read. They are shown, and excluded from the
        # rollup below.
        if force_state:
            # For rows whose problem IS the absence of a timestamp, where the
            # inferred state would be exactly wrong. See the sources_meta branch.
            state = force_state
        elif not rows and age is None:
            state = 'unused'
        elif age is None:
            state = 'unknown'
        else:
            state = 'stale' if age > stale_h else 'ok'
        return {
            'label': label, 'updated_at': ts, 'age_hours': round(age, 1) if age is not None else None,
            'rows': rows, 'note': note, 'state': state,
        }

    out = {'now': now, 'items': []}

    # DK pool / ADP — the only thing that refreshes on its own.
    #
    # **Age comes from the embedded `fetched_at`, NOT the file mtime, and this cost a
    # real afternoon on 2026-08-20.** `player_cache.json` is committed on purpose —
    # `_seed_players_if_empty` needs it to populate a cold database — and Render's
    # filesystem is ephemeral, so every deploy checks the file out fresh and
    # repopulates the wiped players table from it. mtime then reports the pool as
    # seconds old while the ADP inside is as stale as the last commit. Measured that
    # day: a receiver read ADP 78 on /recommend against DK's live 113, because the
    # deploy had reseeded from a file whose `fetched_at` was 92.6 hours old — and this
    # panel called it `ok` at "age 0.2h" the whole time.
    #
    # `cache_age_seconds()` in the fetcher already does this correctly and its
    # docstring names this exact failure. It was three files away and simply not
    # called here, which is the whole bug: the endpoint written to answer "how old is
    # any of this" was answering it with the one timestamp a deploy resets.
    #
    # A cache with no `fetched_at` yields None, which `row()` renders as `unknown`
    # rather than `unused` (the table is not empty) — the right answer for a pool
    # whose age cannot be established.
    pool_ts = None
    try:
        from app.data.api_fetcher import cache_age_seconds as _pool_age
        _age = _pool_age()
        pool_ts = (now - _age) if _age is not None else None
    except Exception:
        pass
    n_pool = None
    try:
        with _db() as conn:
            n_pool = conn.execute('SELECT COUNT(*) FROM players').fetchone()[0]
    except Exception:
        pass
    out['items'].append(row('DK pool / ADP', pool_ts, 12,
                            'age of the ADP itself, not of the file — a deploy reseeds '
                            'this table from the committed cache. Auto-refreshes on a 6h '
                            'TTL; the NEXT page load serves it', n_pool))

    # The board.
    try:
        with _db() as conn:
            r = conn.execute('SELECT COUNT(*) n, MAX(updated_at) mx FROM player_rankings').fetchone()
        ts = None
        if r['mx']:
            import datetime as _dt
            ts = _dt.datetime.strptime(str(r['mx']), '%Y-%m-%d %H:%M:%S').replace(
                tzinfo=_dt.timezone.utc).timestamp()
        out['items'].append(row('Custom rankings board', ts, 24 * 30,
                                'manual — you edit it', r['n']))
    except Exception as e:
        out['items'].append(row('Custom rankings board', None, 1, str(e)))

    # What V2 is actually scoring with.
    pushed = read_pushed()
    if pushed:
        m = payload_meta(pushed)
        # The note names the CODE that published, not just the app. "pushed by
        # projections-app" was true of every payload ever sent and therefore said
        # nothing; a SHA distinguishes a current publisher from a process that has
        # been running since before the feature you are looking for existed.
        pub  = m.get('publisher') or {}
        who  = m.get('source')
        if pub.get('sha'):
            who += f" @ {pub['sha']}"
            if pub.get('branch') and pub['branch'] != 'main':
                who += f" ({pub['branch']})"
            if pub.get('dirty'):
                who += ', dirty tree'
            elif pub.get('dirty') is None:
                who += ', tree state unknown'
        else:
            who += ' — version unknown, published before provenance was recorded'
        out['items'].append(row('V2 payload (published)', m['generated_at'],
                                PUSHED_STALE_AFTER / 3600,
                                f"pushed by {who}", m['count']))
        # And every source behind it, as reported by the publisher.
        #
        # **An absent sources_meta must not render as silence, and until 2026-08-19
        # it did.** The loop simply produced no rows, so a payload that arrived
        # without its per-source ages looked identical to one whose sources were all
        # fresh: three green rows and `worst_state: ok`. That is precisely the
        # failure this endpoint was written to remove, reproduced inside the endpoint
        # itself — and it is the silent-plausible-number pattern the deployment notes
        # in CLAUDE.md keep warning about.
        #
        # Observed on prod: a payload published 2026-08-19 carried none, while the
        # publisher on the Mac builds eleven keys for the same cache. The likely
        # cause is a long-running `analysis-serve` — it runs with use_reloader=False,
        # so a process started before sources_meta existed keeps publishing without
        # it indefinitely, and nothing anywhere says so. Whatever the cause, the
        # endpoint's job is to report that it does not know, not to imply health.
        meta_map = pushed.get('sources_meta') or {}
        err      = meta_map.get('_error')
        usable   = {k: v for k, v in meta_map.items() if not k.startswith('_')}
        if usable:
            # Age each source against the clock that fits what it FEEDS. One threshold
            # for everything cried wolf: `sleeper` went "stale" at 7 days and raised
            # the bar mid-draft, when the Sleeper data behind the projections is
            # refetched on every build and those rows are the identity crosswalk.
            # A warning that is wrong once is a warning that gets ignored twice.
            #
            # Roles arrive on the payload (analysis/payload.py SOURCE_ROLES). A
            # payload published before they existed has none, so the old 7-day rule
            # stands for it — an older payload should not silently look healthier.
            ROLE_STALE_H = {'projection': 24 * 7, 'market': 24 * 4,
                            'identity': 24 * 30, 'display': 24 * 30}
            ROLE_NOTE = {
                'projection': 'projection source — inside the consensus average',
                'market':     'betting lines — only refreshable from the Mac',
                'identity':   'player-id crosswalk, not a projection input',
                'display':    'Analysis page columns only, no model field',
            }
            for key, meta in sorted(usable.items()):
                role = meta.get('role')
                stale_h = ROLE_STALE_H.get(role, 24 * 7)
                note = ROLE_NOTE.get(role, 'via the projections app')
                # Refetched on every build, so the stored snapshot age describes the
                # store and not the numbers. Reporting it would be a figure that looks
                # like an answer; the payload's own age is the real one.
                if meta.get('live'):
                    out['items'].append(row(
                        f'  └ {key}', None, 1,
                        'refetched live on every build — age is the payload\'s',
                        meta.get('rows'), force_state='ok'))
                    continue
                label = f'  └ {key}' + (f' ({role})' if role and role != 'projection' else '')
                out['items'].append(row(label, meta.get('updated_at'), stale_h,
                                        note, meta.get('rows')))
        else:
            # force_state because the inferred state would be 'unused' — no rows and
            # no timestamp — which is the one word that would be actively misleading
            # here. These sources are not unused; their age is unknown.
            out['items'].append(row(
                '  └ per-source ages', None, 1,
                (f'publisher reported an error building them: {err}' if err else
                 'MISSING — this payload arrived with no sources_meta, so how old '
                 'ESPN / props / Sleeper / FFToday are behind it is UNKNOWN. '
                 'Re-publish from a current projections app to restore them.'),
                force_state='unknown'))
    else:
        out['items'].append(row('V2 payload (published)', None, 1,
                                'NOTHING PUBLISHED — serving the local fallback build'))

    out['serving'] = 'pushed' if pushed else 'local'
    live = [i for i in out['items'] if i['state'] != 'unused']
    out['worst_state'] = ('stale' if any(i['state'] == 'stale' for i in live)
                          else 'unknown' if any(i['state'] == 'unknown' for i in live)
                          else 'ok')
    return jsonify(out)


def _db():
    from app.database import get_db
    return get_db()


@app.route('/api/stores/status', methods=['GET'])
def stores_status():
    """Row counts in the DURABLE external store, read straight from Postgres.

    Distinct from every other endpoint, which reports the local SQLite. That
    distinction is the whole point: SQLite on Render is populated right up until
    the instance spins down, so it cannot tell you whether the write-through
    actually reached Postgres. Only these numbers survive a restart.

    Counts and timestamps only — kv_store holds OAuth tokens, so no values.
    """
    from app import projections_store, kv_store_external, rankings_store
    out = {
        'external_configured': projections_store.external_enabled(),
        'local': {},
        'external': {},
    }
    with _db() as conn:
        for t in ('espn_projections', 'player_props', 'player_rankings', 'kv_store'):
            try:
                out['local'][t] = conn.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]
            except Exception as e:
                out['local'][t] = f'error: {e}'

    if not out['external_configured']:
        out['note'] = 'DATABASE_URL unset — external store disabled, nothing survives a restart'
        return jsonify(out)

    espn = projections_store.load_espn()
    props = projections_store.load_props()
    kv = kv_store_external.load_all()
    ranks = rankings_store.load_rankings()
    payload = projections_store.load_payload()
    # None means unreachable, which is a different failure from empty.
    out['external'] = {
        'espn_projections': 'UNREACHABLE' if espn is None else len(espn),
        'player_props':     'UNREACHABLE' if props is None else len(props),
        'kv_store':         'UNREACHABLE' if kv is None else len(kv),
        'player_rankings':  'UNREACHABLE' if ranks is None else len(ranks),
        # {} is a real state here — a database nobody has published to yet — and
        # reads very differently from an outage, so it gets its own word.
        'projections_payload': ('UNREACHABLE' if payload is None
                                else 'NONE PUBLISHED' if not payload
                                else payload.get('player_count')),
    }

    # Whether the LIVE board actually came from the durable store this boot.
    #
    # The counts above are not enough, and that is exactly how this hid: a boot
    # that failed to hydrate leaves the June seed serving as the live board, but
    # by the time anyone calls this endpoint the external store has woken up and
    # reports a healthy 422. Both columns look fine while every V2 valuation is
    # blending a months-old board at 55% weight.
    state = rankings_store.hydration_state()
    out['rankings_hydrated'] = state
    local_ranks = out['local'].get('player_rankings')
    if state is False:
        out['rankings_warning'] = (
            'LOCAL RANKINGS ARE THE rankings_seed.json BOOTSTRAP, NOT YOUR BOARD. '
            'Saving rankings is blocked. Restart while the external store is reachable.'
        )
    elif state is True and isinstance(local_ranks, int) and isinstance(out['external'].get('player_rankings'), int) \
            and local_ranks != out['external']['player_rankings']:
        out['rankings_warning'] = (
            f'hydrated this boot but local ({local_ranks}) != external '
            f'({out["external"]["player_rankings"]}) — cache drifted since boot'
        )

    # Same question for V2's projection inputs, and it hides the same way.
    #
    # There is no seed file behind espn_projections/player_props, so a boot that
    # fails to reach Postgres leaves them EMPTY on Render and V2 quietly runs on
    # Sleeper alone — 356 players drop to one projection source and the ECR blend
    # doubles. The counts above cannot tell you this happened: by the time anyone
    # asks, the external compute is awake and reports healthy numbers, exactly as
    # it did while the June rankings seed was serving as the live board.
    proj_state = projections_store.hydration_state()
    out['projections_hydrated'] = proj_state
    proj_warnings = []
    for dataset, table in (('espn', 'espn_projections'), ('props', 'player_props')):
        state = proj_state.get(dataset)
        local_n, ext_n = out['local'].get(table), out['external'].get(table)
        if state is False:
            proj_warnings.append(
                f'{table} DID NOT HYDRATE this boot — local holds {local_n}, not the '
                f'durable copy. V2 is scoring on a degraded input set. Restart while '
                f'the external store is reachable.'
            )
        elif state is True and isinstance(local_n, int) and isinstance(ext_n, int) and local_n != ext_n:
            proj_warnings.append(
                f'{table} hydrated this boot but local ({local_n}) != external '
                f'({ext_n}) — cache drifted since boot'
            )
    # And the same question for the payload the projections app publishes, which
    # since the analysis split is what V2 actually scores with. The tell here is
    # not a count — it is WHICH path is serving. A missing or ancient push does
    # not break anything; it quietly reverts the model to the fallback build,
    # which is exactly the substitution PROJECTIONS_SPLIT §4 was written about.
    from app.projections import read_pushed, payload_meta
    served = read_pushed()
    out['projections_payload'] = (
        {'serving': 'local fallback build — nothing has been pushed'}
        if not served else {'serving': 'pushed', **payload_meta(served)}
    )
    if served and payload_meta(served)['stale']:
        proj_warnings.append(
            f"pushed payload is {payload_meta(served)['age_hours']}h old — the "
            f"projections app has probably stopped publishing. V2 is scoring on it "
            f"regardless, deliberately, so that this is visible rather than silently "
            f"swapped for the fallback."
        )
    elif not served and proj_state.get('payload') is False:
        proj_warnings.append(
            'projections_payload DID NOT HYDRATE this boot and no local mirror '
            'exists — V2 has fallen back to the local build. Restart while the '
            'external store is reachable, or re-run the projections app publish.'
        )
    if proj_warnings:
        out['projections_warning'] = proj_warnings
    return jsonify(out)


@app.route('/api/projections-v2', methods=['GET'])
def get_projections_v2():
    """
    Lean per-player projection payload for the V2 recommender: DK-adjusted season
    points, per-game mean, weekly SD and ceiling.

    Since the analysis split this prefers the payload PUSHED by the projections app
    and falls back to the local build, which is still present and still works. The
    response says which one it served and how old it is — read `source` before
    concluding anything about why a valuation looks wrong.

    `?source=local` forces the fallback path. That is how the two are compared;
    see tools/compare-projection-paths.py.
    """
    try:
        from app.projections import resolve
        force  = request.args.get('refresh', '').lower() in ('1', 'true', 'yes')
        prefer = 'local' if request.args.get('source') == 'local' else 'auto'
        data   = resolve(force_refresh=force, prefer=prefer)
        return jsonify({
            'ok': True,
            'players': data['players'],
            'count': len(data['players']),
            'generated_at': data.get('generated_at'),
            'stale': data.get('stale', False),
            # Which code computed these numbers, and whether that was the intended
            # path. Both halves matter: 'local' when a push was expected means the
            # projections app has gone quiet, and nothing else would say so.
            'source': data.get('source'),
            'age_hours': data.get('age_hours'),
            'schema_version': data.get('schema_version'),
            'published_by': data.get('published_by'),
            'warning': data.get('warning'),
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ── Cookie sync (Mac → Render) ─────────────────────────────────────────────────
_COOKIES_FILE = os.path.join(basedir, '.synced_cookies.json')

def _load_synced_cookies():
    """
    Load DK cookies into api_fetcher on startup.
    Priority: 1) disk file (written by /api/sync-cookies)
              2) DK_COOKIES environment variable (persists across Render deploys)
    """
    from app.data.api_fetcher import set_synced_cookies, _save_user_guid

    # 1 — disk file
    try:
        if os.path.exists(_COOKIES_FILE):
            with open(_COOKIES_FILE) as f:
                cookies = json.load(f)
            if cookies:
                set_synced_cookies(cookies)
                print(f'[Cookies] Loaded {len(cookies)} DK cookies from disk')
                return
    except Exception as e:
        print(f'[Cookies] Disk load error: {e}')

    # 2 — environment variable (survives Render redeploys)
    env_cookies = os.environ.get('DK_COOKIES', '')
    if env_cookies:
        try:
            cookies = json.loads(env_cookies)
            if cookies:
                set_synced_cookies(cookies)
                print(f'[Cookies] Loaded {len(cookies)} DK cookies from DK_COOKIES env var')
        except Exception as e:
            print(f'[Cookies] Env var parse error: {e}')

    # Also restore GUID from env var
    env_guid = os.environ.get('DK_USER_GUID', '')
    if env_guid:
        _save_user_guid(env_guid)
        print(f'[Cookies] Restored GUID from DK_USER_GUID env var')

_load_synced_cookies()


@app.route('/api/sync-cookies', methods=['POST'])
def sync_cookies():
    """
    Accept DK cookies pushed from the Mac (via sync_cookies.py).
    Protected by BBA_API_KEY env var — set this in Render's environment.
    """
    api_key = request.headers.get('X-Api-Key') or (request.json or {}).get('api_key', '')
    expected = os.environ.get('BBA_API_KEY', '')
    if expected and api_key != expected:
        return jsonify({'error': 'Unauthorized'}), 401

    body = request.json or {}
    cookies = body.get('cookies', {})
    if not cookies:
        return jsonify({'error': 'No cookies provided'}), 400

    # Push cookies into api_fetcher and persist to disk
    from app.data.api_fetcher import set_synced_cookies
    set_synced_cookies(cookies)
    try:
        with open(_COOKIES_FILE, 'w') as f:
            json.dump(cookies, f)
    except Exception as e:
        print(f'[Cookies] Could not persist cookies: {e}')
    print(f'[Cookies] Synced {len(cookies)} DK cookies')

    # Sync GUID if provided
    guid = body.get('guid', '')
    if guid:
        from app.data.api_fetcher import _save_user_guid
        _save_user_guid(guid)
        print(f'[Cookies] Synced user GUID: {guid[:8]}…')

    # Sync saved draft IDs if provided
    synced_drafts = body.get('saved_drafts', {})
    if synced_drafts:
        for did, info in synced_drafts.items():
            if did not in _saved_draft_ids:
                _saved_draft_ids[did] = info
        _persist_saved_drafts()
        print(f'[Cookies] Synced {len(synced_drafts)} saved draft ID(s)')

    return jsonify({'ok': True, 'count': len(cookies)})


@app.route('/api/db/download', methods=['GET'])
def download_db():
    """Download the live drafts.db — protected by BBA_API_KEY."""
    from flask import send_file
    api_key = request.headers.get('X-Api-Key') or request.args.get('api_key', '')
    expected = os.environ.get('BBA_API_KEY', '')
    if expected and api_key != expected:
        return jsonify({'error': 'Unauthorized'}), 401
    db_path = os.path.join(basedir, 'drafts.db')
    return send_file(db_path, as_attachment=True, download_name='drafts.db',
                     mimetype='application/x-sqlite3')


@app.route('/api/sync-cookies/status', methods=['GET'])
def sync_cookies_status():
    """Check whether cookies have been synced and how many."""
    from app.data.api_fetcher import _synced_cookies
    return jsonify({
        'synced': bool(_synced_cookies),
        'count': len(_synced_cookies),
    })


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8000))
    app.run(host='0.0.0.0', port=port)


@app.route('/api/dk-probe/<draft_id>')
def dk_probe(draft_id):
    """Debug: try many DK endpoints and return raw status + first 500 chars of each."""
    if not _dk_session.get('cookie'):
        return jsonify({'error': 'not authenticated — run bookmarklet first'}), 401
    h = _dk_headers()
    results = []
    endpoints = [
        # ── Snake draft specific (www.draftkings.com) ──
        f'https://www.draftkings.com/draft/snake/{draft_id}/picks',
        f'https://www.draftkings.com/draft/snake/{draft_id}/state',
        f'https://www.draftkings.com/api/draft/snake/{draft_id}',
        f'https://www.draftkings.com/api/snake/{draft_id}/picks',
        f'https://www.draftkings.com/api/snake/draft/{draft_id}/board',
        f'https://www.draftkings.com/api/lineup/getpicks?draftGroupId={draft_id}',
        f'https://www.draftkings.com/lineup/getpicks?draftGroupId={draft_id}',
        # ── api.draftkings.com endpoints ──
        f'https://api.draftkings.com/lineups/v1/draftselections?draftGroupId={draft_id}',
        f'https://api.draftkings.com/draft/v1/draftgroups/{draft_id}/draftboard',
        f'https://api.draftkings.com/draft/v1/draftgroups/{draft_id}/selections',
        f'https://api.draftkings.com/draftgroups/v2/draftgroups/{draft_id}',
        f'https://api.draftkings.com/lineups/v1/lineups?draftGroupId={draft_id}',
        f'https://api.draftkings.com/entries/v1/entries?draftGroupId={draft_id}',
        # ── User context (no draft_id) ──
        'https://api.draftkings.com/entries/v1/entries?sport=1',
        'https://www.draftkings.com/mycontests',
    ]
    for url in endpoints:
        try:
            r = req_lib.get(url, headers=h, timeout=8, allow_redirects=False)
            path = url.split('draftkings.com')[1] if 'draftkings.com' in url else url
            if r.status_code == 200:
                try:
                    j = r.json()
                    body = json.dumps(j)[:600]
                except Exception:
                    body = r.text[:300]
            else:
                body = r.text[:150]
            results.append({'url': path, 'status': r.status_code, 'body': body})
        except Exception as e:
            results.append({'url': url, 'status': 'err', 'body': str(e)})
    return jsonify(results)
