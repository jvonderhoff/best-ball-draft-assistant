"""Who may change things.

Until 2026-12-26 nearly every write endpoint was open: one POST could blank the rankings
board, one DELETE could drop a saved draft. Now every request that is not a read is
refused unless it is signed in, carries the key, or is on one of the two short lists
below. The check is here, in front of every route, so a new write endpoint is locked
until somebody decides otherwise.

Signing in means entering BBA_API_KEY once per browser at /login. There is no second
password, because that key is long and random and already guards the uploads. The browser
then holds a signed cookie (HttpOnly, SameSite=Lax), never the key. Changing the key
signs every browser out.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from datetime import timedelta

from flask import jsonify, redirect, render_template, request, session

# The live playoff draft. The bookmark runs on draftkings.com and /playoff polls every
# few seconds, neither signed in.
OPEN = ('/api/playoff/push/', '/api/playoff/queue/', '/api/playoff/board/',
        '/api/playoff/draftables/')

# Pushed from the Mac. Each route compares the key itself; this module only makes sure
# there is a key to compare with, because the older ones accept anyone without one.
KEYED = ('/api/props/upload', '/api/projections/upload', '/api/news/upload',
         '/api/sync-cookies', '/api/season/upload', '/api/playoff/upload',
         '/api/playoff/drafts/import')
KEYED_READS = ('/api/db/download',)


def _key() -> str:
    return os.environ.get('BBA_API_KEY', '')


def _deployed() -> bool:
    return bool(os.environ.get('RENDER'))      # Render sets this on every service


def _matches(given: str) -> bool:
    return bool(_key()) and hmac.compare_digest(given.encode(), _key().encode())


def _signed_in() -> bool:
    # Local dev with no key set has nothing to sign in with; the deployed app never
    # gets that pass.
    return bool(session.get('ok')) or (not _key() and not _deployed())


def _local_path(target: str) -> str:
    """Only a path on this site, so /login?next= cannot send anyone elsewhere."""
    ok = target.startswith('/') and not target.startswith('//') and '\\' not in target \
        and target.isprintable()
    return target if ok else '/setup'


def _guard():
    path = request.path
    write = request.method not in ('GET', 'HEAD', 'OPTIONS')
    if path in KEYED or path in KEYED_READS:
        if not _key() and _deployed():
            return jsonify({'error': 'BBA_API_KEY is not set on this server, so it refuses this '
                                     'rather than accept anyone'}), 503
        return None
    if not write or path == '/login' or path.startswith(OPEN):
        return None
    if _signed_in() or _matches(request.headers.get('X-Api-Key', '')):
        return None
    return jsonify({'ok': False, 'error': 'Sign in to make changes', 'login': '/login'}), 401


def init_auth(app) -> None:
    # Signed with a value derived from the key: this repo is public, so a secret written
    # here would let anyone forge a cookie. Without a key it is random per process.
    app.secret_key = (hmac.new(_key().encode(), b'bba-session', hashlib.sha256).digest()
                      if _key() else secrets.token_bytes(32))
    app.config.update(
        SESSION_COOKIE_NAME='bba_session',
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Lax',
        SESSION_COOKIE_SECURE=_deployed(),
        PERMANENT_SESSION_LIFETIME=timedelta(days=365),
        SESSION_REFRESH_EACH_REQUEST=False,
    )
    app.before_request(_guard)

    @app.route('/login', methods=['GET', 'POST'])
    def login():
        target = _local_path(request.values.get('next', '/setup'))
        if request.method == 'GET':
            return render_template('login.html', next=target, signed_in=_signed_in(), error=None)
        if not _matches(request.form.get('key', '').strip()):
            session.clear()
            return render_template('login.html', next=target, signed_in=False,
                                   error='That key does not match.'), 401
        session.permanent = True
        session['ok'] = True
        return redirect(target)

    @app.route('/logout', methods=['POST'])
    def logout():
        session.clear()
        return redirect('/login')

    @app.route('/api/login/status')
    def login_status():
        return jsonify({'signed_in': _signed_in()})
