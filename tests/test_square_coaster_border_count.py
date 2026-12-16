"""A Square Coaster border's stitch count is checked for every edge finish (2026-12-16).

loopdreams' Square Coaster border (builders.ts buildSquareCoasterBorderRow) is
one round: corners, the top and bottom edges into the last row's sts, and the
sides into the row-ends. Shell and scallop spell their edges out as bracket
repeats worked into "next row-end", which the bracket-group evaluator could
not read, so every shell or scallop coaster's border came back "Cannot fully
verify border stitch count" (REVIEW), and a wrong stated total could not
FAIL. Plain, ribbed, crab-stitch and picot borders had no check at all: their
total was never added up.

_check_flat_corner_border reads the generator's own wording. It asserts the
total, and that each top and bottom edge works exactly the sts between its
corners. It does not assert a side's row-ends: the generator deliberately
fits one more element on some shell and scallop sides than the row-ends
strictly hold (squareCoasterSideClause's boost, from crocheted coasters).

Fixtures: real dry-run output from the deployed generator (main fa6b76ae).
"""
import json
import os
import unittest

from loopdreams_qa.cli import run_for_pattern
from loopdreams_qa.from_pattern_json import build_raw_text
from loopdreams_qa.pattern_parser import parse

_FIXTURES = json.load(open(os.path.join(os.path.dirname(__file__), "data", "square_coaster_borders.json")))


def _report(payload):
    return run_for_pattern(parse(build_raw_text(payload)), quiet=True)


def _with_border(payload, old=None, new=None, declared=None):
    p = json.loads(json.dumps(payload))
    border = p["rows"][-1]
    if old is not None:
        assert old in border["instructions"], old
        border["instructions"] = border["instructions"].replace(old, new, 1)
    if declared is not None:
        border["instructions"] = border["instructions"].replace(
            f"({border['stitch_count']} sts)", f"({declared} sts)")
        border["stitch_count"] = declared
    return p


def _border_issues(report):
    return [i for i in report["issues"].get("stitch_count", []) if i["location"] == "Border"]


class TestSquareCoasterBorderCount(unittest.TestCase):
    def test_every_edge_finish_passes_with_no_border_warning(self):
        for name, payload in _FIXTURES.items():
            with self.subTest(name):
                report = _report(payload)
                self.assertEqual(report["summary"]["status"], "PASS", report["issues"])
                self.assertEqual(_border_issues(report), [])

    def test_wrong_stated_total_fails(self):
        for name, payload in _FIXTURES.items():
            with self.subTest(name):
                declared = payload["rows"][-1]["stitch_count"] + 4
                report = _report(_with_border(payload, declared=declared))
                self.assertEqual(report["summary"]["status"], "FAIL")
                [issue] = _border_issues(report)
                self.assertEqual(issue["severity"], "error")
                self.assertIn(f"declares {declared} sts", issue["message"])

    def test_top_edge_one_st_short_fails(self):
        # Total kept consistent, so only the edge itself is wrong: the top
        # edge stops one st before its corner.
        p = _FIXTURES["shell-hdc-5in"]
        report = _report(_with_border(p, "sc in each of next 2 sts, 3 sc in corner st",
                                      "sc in next st, 3 sc in corner st", p["rows"][-1]["stitch_count"] - 1))
        self.assertEqual(report["summary"]["status"], "FAIL")
        [issue] = _border_issues(report)
        self.assertIn("Border edge 1 works into 10 sts, but the last row's 13 sts leave 11", issue["message"])

    def test_too_many_shells_on_top_edge_fails(self):
        p = _FIXTURES["shell-hdc-5in"]
        report = _report(_with_border(p, "(shell made), skip next st] 2 times", "(shell made), skip next st] 3 times",
                                      p["rows"][-1]["stitch_count"] + 8))
        self.assertEqual(report["summary"]["status"], "FAIL")
        self.assertIn("Border edge 1 works into 15 sts, but the last row's 13 sts leave 11", _border_issues(report)[0]["message"])

    def test_boosted_side_is_not_flagged(self):
        # The side opens with a bare cluster and works one element more than
        # R - 2 row-ends: deliberate, from crocheted coasters.
        for name in ("shell-dc-4in-boosted-side", "scallop-dc-4in-boosted-side"):
            with self.subTest(name):
                self.assertIn("dc in next row-end (", _FIXTURES[name]["rows"][-1]["instructions"].split("3 sc in corner st, ")[1][:30])
                self.assertEqual(_border_issues(_report(_FIXTURES[name])), [])

    def test_unrecognised_wording_falls_back_and_is_not_guessed(self):
        p = _FIXTURES["shell-hdc-5in"]
        report = _report(_with_border(p, "sc in each of next 2 sts, 3 sc in corner st",
                                      "sc in each of next 2 sts, 3 sc in the corner, 3 sc in corner st"))
        self.assertNotEqual(report["summary"]["status"], "PASS")
        for issue in _border_issues(report):
            self.assertNotIn("Border edge", issue["message"])
            self.assertNotIn("its corners and edges make", issue["message"])


class TestEndPrepRowsLengthenTheSides(unittest.TestCase):
    # A fringed scarf's two end-prep rows sit on the ends before the border,
    # so its sides run up 20 body rows + 2 prep rows: 64 sts, not 60. Same
    # fixture as test_scarf_end_prep_rows (real builder output).
    def setUp(self):
        with open(os.path.join(os.path.dirname(__file__), "data", "scarf_end_prep_rows.json")) as f:
            self.rows = json.load(f)["fringe_sc_border"]

    def _report(self, rows):
        return _report({"title": "Scarf", "abbreviations": [{"abbr": "sc", "definition": "single crochet"},
                                                            {"abbr": "ch", "definition": "chain"},
                                                            {"abbr": "sl st", "definition": "slip stitch"}],
                        "rows": rows})

    def test_border_counts_the_prep_rows(self):
        self.assertEqual(_border_issues(self._report(self.rows)), [])

    def test_wrong_total_fails(self):
        rows = json.loads(json.dumps(self.rows))
        border = next(r for r in rows if r["instructions"].startswith("Border"))
        border["instructions"] = border["instructions"].replace("(64 sts)", "(60 sts)")
        border["stitch_count"] = 60
        [issue] = _border_issues(self._report(rows))
        self.assertIn("make 64 sts, but the pattern declares 60", issue["message"])


if __name__ == "__main__":
    unittest.main()
