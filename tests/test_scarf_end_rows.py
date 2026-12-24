"""A scarf's two short ends (loopdreams builders.ts scarfEndScPass and
foundationEdgeClause, 2026-12-23). tests/data/scarf_ends_2026_12.json is the
builder's own output, whole."""
import copy
import json
import os
import unittest

from loopdreams_qa.from_pattern_json import build_raw_text
from loopdreams_qa.pattern_parser import parse
from loopdreams_qa.checks import stitch_count

with open(os.path.join(os.path.dirname(__file__), "data", "scarf_ends_2026_12.json"), encoding="utf-8") as f:
    PAYLOADS = json.load(f)


def _issues(payload, severity=None):
    issues = stitch_count.check(parse(build_raw_text(payload)))
    return [i for i in issues if severity is None or i.severity == severity]


class TestScarfEnds(unittest.TestCase):
    def _mutated(self, name, starts, old, new, count=None):
        p = copy.deepcopy(PAYLOADS[name])
        row = next(r for r in p["rows"] if r["instructions"].startswith(starts))
        self.assertIn(old, row["instructions"])
        row["instructions"] = row["instructions"].replace(old, new, 1)
        if count:
            row["stitch_count"] += count
        return p

    def test_real_output_verifies_with_nothing_left_unread(self):
        for name, payload in PAYLOADS.items():
            with self.subTest(name):
                self.assertEqual([i.message for i in _issues(payload)], [])

    def test_a_panel_pass_that_disagrees_with_its_own_badge_fails(self):
        for start, inline in (("Ribbing (Panel 1)", "(33 sc;"), ("Ribbing (Panel 2)", "(33 sc)")):
            p = self._mutated("sedge_ribbing_slip-stitch_sc_square", start, inline, inline.replace("33", "32"))
            self.assertTrue(_issues(p, "error"), start)

    def test_a_panel_pass_that_disagrees_with_the_end_it_works_fails(self):
        # Both statements agree with each other, and not with the scarf.
        for start, inline in (("Ribbing (Panel 1)", "(33 sc;"), ("Ribbing (Panel 2)", "(33 sc)")):
            p = self._mutated("sedge_ribbing_slip-stitch_sc_square", start, inline, inline.replace("33", "32"), -1)
            self.assertTrue(any("scarf's" in i.message for i in _issues(p, "error")), start)

    def test_a_panel_naming_the_wrong_end_is_not_read(self):
        p = self._mutated("dc_ribbing_1x1_sc_square_2col", "Ribbing (Panel 1)", "(Panel 1)", "(Panel 2)")
        self.assertTrue(_issues(p))

    def test_a_wrong_strip_chain_is_still_caught_on_a_coloured_scarf(self):
        p = self._mutated("dc_ribbing_1x1_sc_square_2col", "Ribbing (Panel 1)", "Ch 12, turn.", "Ch 13, turn.")
        self.assertTrue(_issues(p, "error"))

    def test_a_wrong_prep_row_count_fails(self):
        p = self._mutated("sedge_fringe_sc_square_2col", "Fringe: Prepare the first", "(33 sc;", "(32 sc;", -1)
        self.assertTrue(_issues(p, "error"))

    def test_two_in_the_last_chain_fails_off_sedge(self):
        # dc has 2 more chains than stitches, moss 1 more: "each ch, 2 in the
        # last" overshoots both.
        for name, start in (("dc_ribbing_1x1_sc_square_2col", "Ribbing (Panel 1)"),
                            ("moss_tassels_none_square", "Tassels: Prepare the first")):
            p = self._mutated(name, start, "at the base of the corner st and at the base of each st across",
                              "in the same ch and in each ch across, with 2 sc in the last ch")
            self.assertTrue(_issues(p, "error"), name)

    def test_near_miss_wording_is_not_swallowed(self):
        p = self._mutated("moss_tassels_none_square", "Tassels: Prepare the second",
                          "in each ch-1 sp and in each sc across", "in each ch-1 sp across")
        self.assertTrue(_issues(p))

    def test_border_total_and_foundation_edge_are_added_up(self):
        for name in ("sc_straight_sc_square", "moss_straight_sc_square"):
            p = copy.deepcopy(PAYLOADS[name])
            p["rows"][-1]["stitch_count"] += 1
            p["rows"][-1]["instructions"] = p["rows"][-1]["instructions"].replace(
                f"({p['rows'][-1]['stitch_count'] - 1} sts)", f"({p['rows'][-1]['stitch_count']} sts)")
            self.assertTrue(_issues(p, "error"), name)
        # Read as sedge's chains, the foundation edge has one fewer.
        p = self._mutated("sc_straight_sc_square", "Border:", "at the base of each st", "of each chain")
        self.assertTrue(_issues(p, "error"))


if __name__ == "__main__":
    unittest.main()
