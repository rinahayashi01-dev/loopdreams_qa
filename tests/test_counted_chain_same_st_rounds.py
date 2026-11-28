"""A circle's increase rounds with a labelled chain: "Ch 3 (counts as first
dc), dc in same st, ...". Read as the bare "Ch 3, dc in same st" (the same
total), and a wrong total still fails. loopdreams Placemat review,
2026-11-28: the generator kept these rounds bare because the labelled form
read one over."""
import unittest

from loopdreams_qa.cli import run_for_pattern
from loopdreams_qa.from_pattern_json import build_raw_text
from loopdreams_qa.pattern_parser import parse


def _circle(label: bool, r3_count: int = 36) -> dict:
    ch = "Ch 3 (counts as first dc)" if label else "Ch 3"
    rows = [
        "Magic ring. Ch 3 (counts as first dc), 11 dc in ring (then pull the tail to close the ring), sl st to top of ch 3 to join. (12 dc)",
        f"{ch}, dc in same st, 2 dc in each remaining st around, sl st to top of ch 3 to join. (24 dc)",
        f"{ch}, dc in same st, *dc in next st, 2 dc in next st; rep from * to last st, dc in last st, sl st to top of ch 3 to join. ({r3_count} dc)",
        f"{ch}, dc in same st, *dc in each of next 2 sts, 2 dc in next st; rep from * to last 2 sts, dc in each of last 2 sts, sl st to top of ch 3 to join. (48 dc)",
        "Ch 3 (counts as first dc), skip first st, dc in each st around, sl st to top of ch 3 to join. Fasten off, weave in ends. (48 dc)",
    ]
    counts = [12, 24, r3_count, 48, 48]
    return {
        "title": "Round Placemat", "yarn_weight_name": "Medium (Worsted)", "hook_label": "5.0 mm (H-8)",
        "gauge_sts_per_in": 4.0, "gauge_rows_per_in": 2.0,
        "abbreviations": [{"abbr": "ch", "definition": "chain"}, {"abbr": "dc", "definition": "double crochet"},
                          {"abbr": "sl st", "definition": "slip stitch"}, {"abbr": "st", "definition": "stitch"},
                          {"abbr": "sts", "definition": "stitches"}, {"abbr": "rep", "definition": "repeat"}],
        "rows": [{"row_number": i + 1, "stitch_count": c, "instructions": t, "section": None}
                 for i, (t, c) in enumerate(zip(rows, counts))],
    }


def _status(p: dict) -> str:
    return run_for_pattern(parse(build_raw_text(p)), quiet=True)["summary"]["status"]


class TestCountedChainSameStRounds(unittest.TestCase):
    def test_labelled_increase_rounds_pass(self):
        self.assertEqual(_status(_circle(label=True)), "PASS")

    def test_bare_increase_rounds_still_pass(self):
        self.assertEqual(_status(_circle(label=False)), "PASS")

    def test_wrong_total_on_a_labelled_round_still_fails(self):
        self.assertEqual(_status(_circle(label=True, r3_count=37)), "FAIL")
        self.assertEqual(_status(_circle(label=True, r3_count=35)), "FAIL")


if __name__ == "__main__":
    unittest.main()
