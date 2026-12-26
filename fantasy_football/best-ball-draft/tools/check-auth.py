#!/usr/bin/env python3
"""Does the app still refuse changes from someone who is not signed in? (app/auth.py)

    .venv/bin/python tools/check-auth.py                      # every write route, this code
    .venv/bin/python tools/check-auth.py --target https://best-ball-draft-assistant.onrender.com

A lock that stopped working looks exactly like one that works, hence a script. The first
form goes through the route table, so a new write route is covered the day it is added.
The second sends one save that is invalid on purpose: a locked server answers 401, an
open one 400, and neither changes anything.
"""
import argparse
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path


def live(target: str) -> int:
    req = urllib.request.Request(target.rstrip('/') + '/api/rankings/save', method='POST',
                                 data=b'{"rankings": "not a list"}',
                                 headers={'Content-Type': 'application/json'})
    try:
        code = urllib.request.urlopen(req, timeout=90).status
    except urllib.error.HTTPError as e:
        code = e.code
    print(f'{"PASS" if code == 401 else "FAIL"}  {target}: unsigned save answered {code} (want 401)')
    return code != 401


def local() -> int:
    os.environ['BBA_API_KEY'] = 'check-auth-key'
    os.environ.pop('DATABASE_URL', None)            # never the real store
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from app.app import app
    from app.auth import KEYED_READS, OPEN
    client, bad, n = app.test_client(), 0, 0
    for rule in app.url_map.iter_rules():
        path = re.sub(r'<[^>]+>', '1', rule.rule)
        for method in sorted(rule.methods - {'GET', 'HEAD', 'OPTIONS'}):
            if path == '/login' or path.startswith(OPEN):
                continue
            n += 1
            code = client.open(path, method=method, json={}).status_code
            if code != 401:
                bad += 1
                print(f'FAIL  {method} {rule.rule} answered {code} to a stranger')
    for path in KEYED_READS:
        n += 1
        if client.get(path).status_code != 401:
            bad += 1
            print(f'FAIL  GET {path} is open')
    print(f'{"PASS" if not bad else "FAIL"}  {n - bad} of {n} locked routes refuse a stranger; '
          f'left open on purpose: {", ".join(OPEN)}')
    return bool(bad)


ap = argparse.ArgumentParser()
ap.add_argument('--target')
a = ap.parse_args()
sys.exit(live(a.target) if a.target else local())
