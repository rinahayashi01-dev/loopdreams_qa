"""A colourwork bobble tote's extra row sits at the fold (loopdreams #909).

Every bobble tote now ends its body on a closing plain sc row, so its body is
an odd number of rows, like linen's. The generator puts the design's extra row
AT THE FOLD, repeating the second face's bottom design row, so both faces stay
mirror images. qa stretched any odd panel instead, linen's way, and so FAILed
a correct bobble tote ("Tote Bag -- colourwork, bobble", batch run after #909).

Fixtures: real builder output (buildToteBagColourRows, 6 x 5 in, a 3-row stripe
design). The second is the layout #909 rejected: the pair stretched a row,
which leaves the second face one row out of line with the first.
"""
import json
import os
import unittest

from loopdreams_qa.cli import run_for_pattern
from loopdreams_qa.from_pattern_json import build_raw_text
from loopdreams_qa.pattern_parser import parse

_FIXTURES = json.load(open(os.path.join(os.path.dirname(__file__), "data", "tote_bobble_fold_row.json")))


def _report(payload):
    # The attachments from_pattern_json.main() makes: without them the
    # colourwork check never runs.
    p = parse(build_raw_text(payload))
    p.design_grid = payload["design_grid"]
    p.design_palette = payload["palette"]
    p.design_rows = payload["rows"]
    return run_for_pattern(p, quiet=True)


def _orientation(report):
    return [i for i in report["issues"].get("colourwork_orientation", []) if i["severity"] == "error"]


class TestToteBobbleFoldRow(unittest.TestCase):
    def test_body_is_odd_and_ends_on_plain_sc(self):
        rows = [r for r in _FIXTURES["bobble-stripes"]["rows"] if not r["section"]]
        body = rows[1:rows.index(next(r for r in rows if r["instructions"].startswith("Assembly")))]
        self.assertEqual(len(body) % 2, 1)
        self.assertNotIn("bobble", body[-1]["instructions"].lower())

    def test_fold_row_layout_passes(self):
        report = _report(_FIXTURES["bobble-stripes"])
        self.assertEqual(report["summary"]["status"], "PASS", report["issues"])

    def test_second_face_out_of_line_fails(self):
        report = _report(_FIXTURES["bobble-stripes-second-face-stretched"])
        self.assertEqual(report["summary"]["status"], "FAIL")
        self.assertTrue(_orientation(report), report["issues"])

    def test_linen_still_expects_the_stretch(self):
        # Only a bobble panel gets the fold row; any other odd folded panel
        # (linen) is still stretched, as its generator does.
        from loopdreams_qa.checks import colourwork_orientation as co
        design = [["A"] * 2, ["B"] * 2]
        stretched = dict(co._candidate_expectations(design, 2, 5, True))["the design"]
        fold = dict(co._candidate_expectations(design, 2, 5, True, fold_row=True))["the design"]
        self.assertNotEqual(stretched, fold)


if __name__ == "__main__":
    unittest.main()
