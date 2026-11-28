import argparse
import sys

from .extraction import extract_text
from .pattern_parser import parse
from .checks import stitch_count, terminology, completeness, known_constructions, colourwork_orientation, joining_round
from .report import build_report, to_text, to_json


def run(path: str, json_output: bool = False, quiet: bool = False) -> dict:
    raw_text = extract_text(path)
    pattern = parse(raw_text)
    return run_for_pattern(pattern, json_output=json_output, quiet=quiet)


def run_for_pattern(pattern, json_output: bool = False, quiet: bool = False) -> dict:
    """Same report-building/printing as run(), but for a Pattern the caller
    already extracted and parsed. Real motivation (scarf/sweater, Jul 12-15
    batches): those patterns need OCR, which is slow (~15-20s/page) --
    batch.py used to call run() (extract+parse) and then separately parse
    extract_text(path) again for cross_variant.check(), silently OCR'ing
    every OCR-needing file TWICE. Splitting run() lets batch.py extract and
    parse each file exactly once and reuse the same Pattern for both."""
    issues = []
    issues.extend(stitch_count.check(pattern))
    issues.extend(terminology.check(pattern))
    issues.extend(completeness.check(pattern))
    issues.extend(known_constructions.check(pattern))
    issues.extend(colourwork_orientation.check(pattern))
    issues.extend(joining_round.check(pattern))

    report = build_report(pattern, issues)
    if not quiet:
        if json_output:
            print(to_json(report))
        else:
            print(to_text(report))
    return report


def main():
    parser = argparse.ArgumentParser(prog="python -m loopdreams_qa.cli")
    parser.add_argument("path", help="Path to a .pdf or .docx pattern file")
    parser.add_argument("--json", action="store_true", help="Output JSON instead of human-readable text")
    args = parser.parse_args()
    report = run(args.path, json_output=args.json)
    sys.exit(1 if report["summary"]["errors"] else 0)


if __name__ == "__main__":
    main()
