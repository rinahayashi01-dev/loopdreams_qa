"""The double-layer potholder's joining round is checked, not dropped.

loopdreams buildDoubleLayerPotholderRows joins its two squares with one sc
round labelled "Joining round:". No Finishing label here knew it, so the round
was dropped before any check ran. checks/joining_round.py now reads it in the
generator's exact shape: the total, each edge's run against the squares, the
four corners, and the skip clause on each side.

Fixture: buildDoubleLayerPotholderRows output on loopdreams
fix/potholder-joining-round (2026-11-28), 8 in, worsted at Auto gauge, copied
verbatim: sc in two colours, wc st in two colours, sc in one colour.
"""
import copy
import json
import os
import unittest

from loopdreams_qa.cli import run_for_pattern
from loopdreams_qa.from_pattern_json import build_raw_text
from loopdreams_qa.pattern_parser import parse

with open(os.path.join(os.path.dirname(__file__), "data", "potholder_joining_round.json")) as fh:
    _FIXTURES = json.load(fh)

_SKIP = "skipping the row-ends of the first and last rows (the corners cover them), "


def _report(case):
    payload = {"title": "Test Potholder", "gauge_sts_per_in": 3.68, "gauge_rows_per_in": 4.4,
               "yarn_weight_name": "Medium (Worsted)", "hook_label": "5.0 mm (H-8)", **case}
    return run_for_pattern(parse(build_raw_text(payload)), quiet=True)


def _issues(report, severity=None):
    return [i for issues in report["issues"].values() for i in issues
            if i["severity"] != "info" and (severity is None or i["severity"] == severity)]


def _joining(report):
    return [i for i in _issues(report) if i["location"] == "Joining round"]


def _with_join(case, old, new, count=1):
    case = copy.deepcopy(case)
    row = next(r for r in case["rows"] if r["instructions"].startswith("Joining round:"))
    assert row["instructions"].count(old) >= count, old
    row["instructions"] = row["instructions"].replace(old, new, count)
    return case


def _join_text(case):
    return next(r["instructions"] for r in case["rows"] if r["instructions"].startswith("Joining round:"))


class GeneratorOutputPasses(unittest.TestCase):
    def test_every_fixture_is_clean(self):
        for name, case in _FIXTURES.items():
            with self.subTest(name):
                report = _report(case)
                self.assertEqual(_issues(report), [], name)
                self.assertEqual(report["summary"]["status"], "PASS")


class Mutations(unittest.TestCase):
    """Each wrong round the generator could write is caught (wording mutation
    testing: the same round, one number or clause changed)."""

    def setUp(self):
        self.case = _FIXTURES["sc_2col"]
        self.text = _join_text(self.case)

    def _errors(self, case):
        return [i["message"] for i in _joining(_report(case)) if i["severity"] == "error"]

    def test_stated_total_off_by_one(self):
        errs = self._errors(_with_join(self.case, "(126 sts)", "(127 sts)"))
        self.assertTrue(any("come to 126 sts, but it declares 127" in e for e in errs), errs)

    def test_side_one_short(self):
        errs = self._errors(_with_join(self.case, "next 31 row-ends", "next 30 row-ends"))
        self.assertTrue(any("first side works 30 row-ends" in e for e in errs), errs)
        self.assertTrue(any("come to 125 sts" in e for e in errs), errs)

    def test_side_counted_as_every_row(self):
        case = _with_join(self.case, "next 31 row-ends, " + _SKIP, "next 33 row-ends, ", 2)
        case = _with_join(case, "(126 sts)", "(130 sts)")
        errs = self._errors(case)
        self.assertTrue(any("first side works 33 row-ends" in e for e in errs), errs)
        self.assertTrue(any("second side works 33 row-ends" in e for e in errs), errs)

    def test_skip_clause_missing(self):
        # The wording shipped before 2026-11-28: the count, but not which
        # row-ends the corners take.
        errs = self._errors(_with_join(self.case, _SKIP, "", 2))
        self.assertEqual(sum("doesn't say which row-ends it leaves out" in e for e in errs), 2, errs)

    def test_skip_clause_missing_wc_st(self):
        # wc st squares have one more row (the plain sc setup row): 32 of 34.
        case = _FIXTURES["wcst_2col"]
        errs = self._errors(_with_join(case, _SKIP, "", 2))
        self.assertEqual(sum("gives 32 row-ends of 34 rows but doesn't say" in e for e in errs), 2, errs)

    def test_reworded_skip_clause_is_a_warning(self):
        # SIDE_SKIP is shared with every square border; rewording it there
        # must read "cannot verify", not "doesn't say" (code-reviewer, 2026-11-28).
        report = _report(_with_join(self.case, _SKIP, "skipping the first and last rows' row-ends, ", 2))
        joining = _joining(report)
        self.assertEqual([i["severity"] for i in joining], ["warning", "warning"], joining)
        self.assertTrue(all("skip clause" in i["message"] for i in joining), joining)

    def test_foundation_run_off(self):
        errs = self._errors(_with_join(self.case, "next 26 chains", "next 27 chains"))
        self.assertTrue(any("foundation chain run is 27" in e for e in errs), errs)

    def test_last_row_run_off(self):
        errs = self._errors(_with_join(self.case, "next 26 sts", "next 25 sts"))
        self.assertTrue(any("last row run is 25" in e for e in errs), errs)

    def test_uneven_corner(self):
        errs = self._errors(_with_join(self.case, "3 sc in the last chain", "2 sc in the last chain"))
        self.assertTrue(any("corners aren't the same size" in e for e in errs), errs)

    def test_first_corner_closed_wrong(self):
        errs = self._errors(_with_join(self.case, "the first 2 sc", "the first 3 sc"))
        self.assertTrue(any("closes it as 'the same st as the first 3 sc'" in e for e in errs), errs)

    def test_squares_differ(self):
        case = copy.deepcopy(self.case)
        sq2 = [i for i, r in enumerate(case["rows"]) if r["section"] == "Square 2"]
        del case["rows"][sq2[1]]  # Square 2 one row short
        errs = self._errors(case)
        self.assertTrue(any("aren't the same size" in e for e in errs), errs)

    def test_squares_differ_in_width(self):
        case = copy.deepcopy(self.case)
        for r in case["rows"]:
            if r["section"] == "Square 2" and not r["instructions"].startswith("Foundation"):
                r["stitch_count"] += 1
        errs = self._errors(case)
        self.assertTrue(any("aren't the same size" in e for e in errs), errs)

    def test_square_not_one_constant_width(self):
        case = copy.deepcopy(self.case)
        for section in ("Square 1", "Square 2"):
            last = [r for r in case["rows"] if r["section"] == section][-1]
            last["stitch_count"] += 1
        joining = _joining(_report(case))
        self.assertTrue(any(i["severity"] == "warning" and "one constant stitch count" in i["message"]
                            for i in joining), joining)

    def test_other_wording_is_a_warning_not_an_error(self):
        report = _report(_with_join(self.case, "working down the side edge", "working along the left edge"))
        joining = _joining(report)
        self.assertEqual([i["severity"] for i in joining], ["warning"], joining)


class OtherPatternsUntouched(unittest.TestCase):
    def test_no_joining_round_no_issue(self):
        case = copy.deepcopy(_FIXTURES["sc_1col"])
        case["rows"] = [r for r in case["rows"] if not r["instructions"].startswith("Joining round:")]
        self.assertEqual(_joining(_report(case)), [])


if __name__ == "__main__":
    unittest.main()
