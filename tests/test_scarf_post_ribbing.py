"""Post-stitch ribbing worked straight up from a scarf's ends (loopdreams
buildPostRibbingPanel, 2026-12-24). tests/data/scarf_post_ribbing_2026_12.json
is the builder's own output, whole."""
import copy
import json
import os
import unittest

from loopdreams_qa.from_pattern_json import build_raw_text
from loopdreams_qa.pattern_parser import parse
from loopdreams_qa.checks import stitch_count

with open(os.path.join(os.path.dirname(__file__), "data", "scarf_post_ribbing_2026_12.json"), encoding="utf-8") as f:
    PAYLOADS = json.load(f)


def _issues(payload, severity=None):
    issues = stitch_count.check(parse(build_raw_text(payload)))
    return [i for i in issues if severity is None or i.severity == severity]


class TestScarfPostRibbing(unittest.TestCase):
    def _mutated(self, name, has, old, new, count=0):
        p = copy.deepcopy(PAYLOADS[name])
        row = next(r for r in p["rows"] if has in r["instructions"])
        self.assertIn(old, row["instructions"])
        row["instructions"] = row["instructions"].replace(old, new, 1)
        row["stitch_count"] += count
        return p

    def test_real_output_verifies_with_nothing_left_unread(self):
        for name, payload in PAYLOADS.items():
            with self.subTest(name):
                self.assertEqual([i.message for i in _issues(payload)], [])

    def test_a_pass_that_disagrees_with_its_end_fails(self):
        for panel in ("Ribbing (Panel 1)", "Ribbing (Panel 2)"):
            p = self._mutated("dc_ribbing_2x2_sc_square", panel, "(32 sc", "(31 sc", -1)
            self.assertTrue(_issues(p, "error"), panel)

    def test_a_rib_row_that_misses_a_stitch_fails(self):
        p = self._mutated("dc_ribbing_2x2_sc_square", "rep from * to last 3 sts, fphdc",
                          "fphdc around each of next 2 sts, hdc in top", "fphdc around next st, hdc in top")
        self.assertTrue(_issues(p, "error"))

    def test_a_border_total_off_by_one_fails(self):
        for name in ("dc_ribbing_2x2_sc_square", "sedge_ribbing_2x2_sc_square", "sc_ribbing_2x2_sc_square",
                     "moss_ribbing_2x2_sc_square"):
            with self.subTest(name):
                p = copy.deepcopy(PAYLOADS[name])
                b = p["rows"][-1]
                total = b["stitch_count"]
                self.assertIn(f"({total} sts)", b["instructions"])
                b["instructions"] = b["instructions"].replace(f"({total} sts)", f"({total + 1} sts)")
                b["stitch_count"] += 1
                self.assertTrue(_issues(p, "error"))

    def test_only_the_exact_note_is_ignored(self):
        p = self._mutated("dc_ribbing_2x2_sc_square", "(To keep the ribs lined up", "each st that sits back", "every other st")
        self.assertTrue(_issues(p))


if __name__ == "__main__":
    unittest.main()
