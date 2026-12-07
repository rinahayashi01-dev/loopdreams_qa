import unittest

from loopdreams_qa.stitch_parser import tokenize_round


POINTER = "(Check your length now: see Pattern Notes.)"


class TestLengthCheckPointer(unittest.TestCase):
    # loopdreams puts this pointer on the row before a flat body's last row
    # (Dishcloth, Blanket, Placemat, Scarf; 2026-12-07), after the turning
    # chain. It sends the maker to the Pattern Note on length and names no
    # stitch. Before, it was an unrecognized clause and every such row went
    # from PASS to REVIEW.
    def test_pointer_alone_is_a_note(self):
        self.assertEqual([c.clause_type for c in tokenize_round(POINTER)], ["note"])

    def test_row_with_pointer_counts_like_the_row_without_it(self):
        for row in (
            "Sc in each st across, ch 1, turn.",
            "Skip first st (the chain already ‘fills’ that slot), dc in each st across to the ch-3 at the end of the row, dc in top of the ch-3. Ch 3 (counts as first dc), turn.",
            "Sc in first st, *ch 1, sc in next ch-1 sp, skip next st; rep from * 15 more times. Ch 1, turn.",
        ):
            plain = tokenize_round(row)
            pointed = tokenize_round(f"{row} {POINTER}")
            self.assertNotIn("unrecognized", [c.clause_type for c in pointed], row)
            self.assertEqual(pointed[-1].clause_type, "note", row)
            self.assertEqual(sum(c.consumes or 0 for c in pointed), sum(c.consumes or 0 for c in plain), row)
            self.assertEqual(sum(c.produces or 0 for c in pointed), sum(c.produces or 0 for c in plain), row)

    def test_other_wording_is_not_swallowed(self):
        # Anchored to the exact wording: anything else is still a finding.
        for text in (
            "(Check your length now.)",
            "(Check your length now: see notes.)",
            "(Check your length now: see Pattern Notes, then sc 2.)",
            "Check your length now: see Pattern Notes.",
        ):
            self.assertNotEqual([c.clause_type for c in tokenize_round(text)], ["note"], text)


if __name__ == "__main__":
    unittest.main()
