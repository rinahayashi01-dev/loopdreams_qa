"""A colourwork linen tote's extra row sits at the fold (2026-12-02).

A linen tote's body is an odd number of rows: its row 3 converts the setup row
into the pattern. The generator used to stretch the pair of faces to that row
count, which put the second face one row out of line with the first. It now
puts the extra row at the fold, as it does for bobble (loopdreams #909), so the
faces mirror. Saved patterns keep their rows, so a linen tote saved before the
change is still a correct pattern as saved, and qa accepts both layouts.

Fixtures: real builder output (buildToteBagColourRows, linen, 6 x 5 in, a 3-row
stripe design): the fold-row layout, the old stretched one, and the extra row
at the rim instead, which is neither and must still FAIL.
"""
import json
import os
import unittest

from loopdreams_qa.cli import run_for_pattern
from loopdreams_qa.from_pattern_json import build_raw_text
from loopdreams_qa.pattern_parser import parse

_FIXTURES = json.load(open(os.path.join(os.path.dirname(__file__), "data", "tote_linen_fold_row.json")))


def _report(payload):
    # The attachments from_pattern_json.main() makes: without them the
    # colourwork check never runs.
    p = parse(build_raw_text(payload))
    p.design_grid = payload["design_grid"]
    p.design_palette = payload["palette"]
    p.design_rows = payload["rows"]
    return run_for_pattern(p, quiet=True)


class TestToteLinenFoldRow(unittest.TestCase):
    def test_fold_row_layout_passes(self):
        report = _report(_FIXTURES["linen-stripes-fold-row"])
        self.assertEqual(report["summary"]["status"], "PASS", report["issues"])

    def test_saved_stretched_layout_still_passes(self):
        report = _report(_FIXTURES["linen-stripes-stretched-saved"])
        self.assertEqual(report["summary"]["status"], "PASS", report["issues"])

    def test_extra_row_at_the_rim_fails(self):
        report = _report(_FIXTURES["linen-stripes-extra-row-at-rim"])
        self.assertEqual(report["summary"]["status"], "FAIL")
        self.assertTrue([i for i in report["issues"].get("colourwork_orientation", []) if i["severity"] == "error"])


if __name__ == "__main__":
    unittest.main()
