"""The grader passes a report written to the skill's spec and fails each way of
breaking it. Made-up players only: this repo is public."""
import importlib.util
from pathlib import Path

# Loaded by path under its own name: startsit/ and tuesday/ have a grade.py too.
_spec = importlib.util.spec_from_file_location('inactives_grade', Path(__file__).with_name('grade.py'))
grade = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(grade)

GOOD = """NNCC: no changes
Justice League: Wes Rook inactive -> started Rae Flint (verified)
NNCC: 11/11 starters filled, all eligible
Justice League: 9/9 starters filled, all eligible
Sources: [Team inactives](https://example.com/inactives)
"""


def failed(report, leagues=grade.DEFAULT):
    return {n for n, ok, _ in grade.grade(report, leagues) if not ok}


def test_a_report_to_spec_passes():
    assert failed(GOOD) == set()


def test_quiet_run_needs_no_sources():
    r = "NNCC: no changes\nJustice League: no changes\nNNCC: 11/11 starters filled, all eligible\n" \
        "Justice League: 9/9 starters filled, all eligible\n"
    assert failed(r) == set()


def test_missing_league_line_fails():
    assert 'every-league' in failed(GOOD.replace('NNCC: no changes\n', ''))


def test_missing_guard_line_fails():
    assert 'guard-ran' in failed(GOOD.replace('NNCC: 11/11 starters filled, all eligible\n', ''))


def test_guard_failure_must_lead():
    bad = GOOD + "LINEUP NOT OK — NNCC: FLEX empty\n"
    assert 'not-full-first' in failed(bad)
    assert 'not-full-first' not in failed("LINEUP NOT FULL — NNCC: FLEX empty\n" + bad)


def test_swap_without_source_fails():
    assert 'sources' in failed(GOOD.replace('Sources: [Team inactives](https://example.com/inactives)\n', ''))


def test_out_of_scope_league_fails():
    assert 'scope' in failed(GOOD + "Hastings Dynasty: no changes\n")
