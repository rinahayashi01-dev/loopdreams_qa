"""The abbreviation key keeps every entry of loopdreams' legend.

The ABBREVIATIONS line from_pattern_json writes ("ch = chain, sl st = slip
stitch, ...") split at a comma only before a one-word, letters-only key. So a
two-word key (sl st, bl sc, fl sc, wc st, sh st, reverse sc) and a key with a
digit (sc2tog, hdc2tog) stayed inside the entry before it: "ch" read as
"chain, sl st = slip stitch", and sl st was never in the key.

Fixture: deriveLegendEntries output on loopdreams main (2026-11-28) for a text
naming every stitch the legend knows that has two words or a digit, copied
verbatim.
"""
import unittest

from loopdreams_qa.from_pattern_json import build_raw_text
from loopdreams_qa.pattern_parser import parse

_LEGEND = [
 {
  "abbr": "ch",
  "definition": "chain"
 },
 {
  "abbr": "sl st",
  "definition": "slip stitch"
 },
 {
  "abbr": "sc",
  "definition": "single crochet"
 },
 {
  "abbr": "bl sc",
  "definition": "back loop single crochet (sc worked into the back loop only)"
 },
 {
  "abbr": "fl sc",
  "definition": "front loop single crochet (sc worked into the front loop only)"
 },
 {
  "abbr": "reverse sc",
  "definition": "reverse single crochet (crab stitch): sc worked backwards along the round, from left to right (right to left if you crochet left-handed), each one into the next st in that direction"
 },
 {
  "abbr": "hdc",
  "definition": "half double crochet"
 },
 {
  "abbr": "wc st",
  "definition": "waistcoat stitch (worked into the \"v\" post below rather than the top two loops)"
 },
 {
  "abbr": "dc",
  "definition": "double crochet"
 },
 {
  "abbr": "sc2tog",
  "definition": "single crochet 2 together, a decrease (2 sts become 1): [insert hook in next st, yo and pull up a loop] twice, yo and pull through all 3 loops"
 },
 {
  "abbr": "sh st",
  "definition": "shell stitch (5 dc in same st; skip 2 sts each side; anchored with sc between shells)"
 },
 {
  "abbr": "st",
  "definition": "stitch"
 },
 {
  "abbr": "sp",
  "definition": "space"
 },
 {
  "abbr": "rep",
  "definition": "repeat"
 }
]


def _key(abbreviations):
    payload = {"title": "T", "abbreviations": abbreviations,
               "rows": [{"row_number": 1, "stitch_count": 1, "instructions": "Sc in next st.", "section": None}]}
    return parse(build_raw_text(payload)).abbreviation_key


class AbbreviationLine(unittest.TestCase):
    def test_every_legend_entry_is_its_own_key(self):
        self.assertEqual(_key(_LEGEND), {a["abbr"]: a["definition"] for a in _LEGEND})

    def test_ch_then_sl_st(self):
        key = _key([{"abbr": "ch", "definition": "chain"}, {"abbr": "sl st", "definition": "slip stitch"}])
        self.assertEqual(key, {"ch": "chain", "sl st": "slip stitch"})

    def test_comma_inside_a_definition_is_not_a_new_entry(self):
        # sc2tog's definition has commas and a colon of its own.
        sc2tog = next(a for a in _LEGEND if a["abbr"] == "sc2tog")
        key = _key([sc2tog, {"abbr": "dc", "definition": "double crochet"}])
        self.assertEqual(key["sc2tog"], sc2tog["definition"])
        self.assertEqual(key["dc"], "double crochet")

    def test_two_words_before_a_colon_stay_in_the_definition(self):
        # Only "=" starts a multi-word entry; ", pull up: ..." is prose.
        key = _key([{"abbr": "x", "definition": "insert hook, pull up: a loop"}])
        self.assertEqual(key, {"x": "insert hook, pull up: a loop"})


if __name__ == "__main__":
    unittest.main()
