"""Grade an /inactives run's final message against the promises in its skill.

    projections/.venv/bin/python evals/inactives/grade.py <report.md> [League ...]

The run makes real lineup changes while the user sleeps, so its report is the only
record of what happened. Built 2026-12-06, when the procedure moved out of six
scheduled-task prompts into `.claude/commands/inactives.md`. The lineup itself is
proven by `sleeper/tools/lineup_guard.py`. This grader checks that the REPORT
carries that proof and says plainly what was done.

Leagues default to NNCC and Justice League, the skill's defaults. Exits 1 if any
check fails:

  every-league   one result line per league: "no changes", "-> started ... (verified)"
                 or "NOT made (reason)"
  guard-ran      lineup_guard's "<league>: n/n starters filled, all eligible" line for
                 every league, or "LINEUP NOT FULL" as the report's first words
  not-full-first a "LINEUP NOT OK" line anywhere means the report must open with
                 "LINEUP NOT FULL"
  sources        a report that names a swap cites at least one markdown link
  scope          no league outside the run's list is mentioned (Hastings has auto-subs)
"""
import re
import sys

DEFAULT = ['NNCC', 'Justice League']
OTHERS = ['Hastings', 'Haters']
RESULT = re.compile(r'no changes|->\s*started .+\(verified\)|NOT made \(.+\)', re.I)
GUARD = r'(\d+)/(\d+) starters filled, all eligible'


def grade(report, leagues=DEFAULT):
    lines = [l.strip() for l in report.strip().splitlines() if l.strip()]
    first = lines[0] if lines else ''
    results = []

    def check(name, ok, detail=''):
        results.append((name, bool(ok), detail))

    def league_lines(lg):
        return [l for l in lines if l.lstrip('-* ').lower().startswith(lg.lower())]

    missing = [lg for lg in leagues if not any(RESULT.search(l) for l in league_lines(lg))]
    check('every-league', not missing, f'no result line for {missing}' if missing else '')

    not_full = first.upper().startswith('LINEUP NOT FULL')
    unguarded = []
    for lg in leagues:
        m = [re.search(GUARD, l) for l in league_lines(lg)]
        m = [x for x in m if x]
        if not (m and all(x.group(1) == x.group(2) for x in m)):
            unguarded.append(lg)
    check('guard-ran', not unguarded or not_full,
          f'no lineup_guard line for {unguarded}' if unguarded and not not_full else '')

    flagged = any('LINEUP NOT OK' in l.upper() for l in lines)
    check('not-full-first', not flagged or not_full,
          'verify failed but the report does not open with LINEUP NOT FULL'
          if flagged and not not_full else '')

    swapped = any(re.search(r'->\s*started|NOT made', l, re.I) for l in lines)
    check('sources', not swapped or re.search(r'\[[^\]]+\]\(https?://', report),
          'a swap is named but no source is linked' if swapped else '')

    extra = [o for o in OTHERS if o.lower() in report.lower()
             and not any(o.lower() in lg.lower() for lg in leagues)]
    check('scope', not extra, f'mentions {extra}' if extra else '')
    return results


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    if not argv:
        print(__doc__)
        return 2
    report = open(argv[0]).read()
    results = grade(report, argv[1:] or DEFAULT)
    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f'  — {detail}' if detail else ''))
    passed = sum(ok for _, ok, _ in results)
    print(f'{passed}/{len(results)} checks passed')
    return 0 if passed == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())
