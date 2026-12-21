#!/usr/bin/env python3
"""Write and open a page with the DK pods bookmarklet, ready to drag to the bookmarks bar.

    .venv/bin/python tools/make-pods-bookmarklet.py [--no-open]

Generated, never edited, so it cannot drift from tools/dk-pods-bookmarklet.js. Lives in
gitignored data/dk-block/, beside dfs' page for the salaries and props bookmarklets.
"""
import html
import re
import subprocess
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'tools' / 'dk-pods-bookmarklet.js'
OUT = ROOT / 'data' / 'dk-block' / 'pods-bookmarklet.html'


def to_url(js: str) -> str:
    js = re.sub(r'/\*.*?\*/', '', js, flags=re.S)
    # Line comments would swallow the rest of a one-line bookmarklet.
    js = '\n'.join(l.strip() for l in js.splitlines() if l.strip() and not l.strip().startswith('//'))
    return 'javascript:' + urllib.parse.quote(js, safe='')


def main():
    url = to_url(SRC.read_text())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(
        "<!DOCTYPE html><meta charset=utf-8><title>DK pods bookmarklet</title>"
        "<body style='font:16px -apple-system,system-ui,sans-serif;max-width:720px;margin:40px auto'>"
        "<h2>DK best-ball pods capture</h2>"
        f"<p><a style='font-size:20px;padding:8px 14px;background:#53d337;color:#000;border-radius:6px;"
        f"text-decoration:none' href=\"{html.escape(url)}\">DK Pods</a></p><ol>"
        "<li>Drag the green <b>DK Pods</b> button to the bookmarks bar (View &gt; Show Bookmarks Bar if hidden).</li>"
        "<li>Open <b>draftkings.com</b> in this browser, <b>logged in</b>, any page.</li>"
        "<li>Click <b>DK Pods</b>. A black box top-right counts the pods (~30 s), then a "
        "<code>dk-pods-*.json</code> lands in Downloads.</li>"
        "<li>Tell Claude, or run <code>.venv/bin/python tools/pods-report.py</code> in best-ball-draft.</li>"
        "</ol><p>Read-only: it only reads your contests, standings and lineups. "
        "Click again any time for fresh scores.</p></body>")
    print(f'wrote {OUT} ({len(url)} chars of bookmarklet)')
    if '--no-open' not in sys.argv:
        subprocess.run(['open', str(OUT)])


if __name__ == '__main__':
    main()
