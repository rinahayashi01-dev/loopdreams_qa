"""Runs every test, and fails if any goes missing or is skipped unannounced.

`python -m unittest discover` passes when tests are skipped, and reports a
class skipped in setUpClass as one skip however many tests it holds.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Exact, so a test can't disappear unnoticed. Change it when tests are added or
# removed on purpose.
EXPECTED_TESTS = 631

# Skips that are known, by class, with the number of tests each one hides.
# test_pipeline reads a PDF that has never been in this repository.
KNOWN_SKIPS = {"setUpClass (loopdreams_qa.tests.test_pipeline.TestScarfPattern)": 5}


def problems(found, result):
    """Why this run can't be trusted, beyond ordinary failures. Empty if it can."""
    out = []
    if found != EXPECTED_TESTS:
        out.append(f"found {found} tests, expected {EXPECTED_TESTS}. If that's intended, update EXPECTED_TESTS in .github/run_tests.py")
    hidden = 0
    for test, reason in result.skipped:
        if test.id() in KNOWN_SKIPS:
            hidden += KNOWN_SKIPS[test.id()]
        else:
            out.append(f"unexpected skip: {test.id()} ({reason})")
    for test, _ in result.expectedFailures:
        out.append(f"marked as an expected failure: {test.id()}")
    if result.testsRun + hidden != found:
        out.append(f"{found} tests found, but {result.testsRun} ran and {hidden} are known skips")
    return out


def main():
    sys.path.insert(0, os.path.dirname(ROOT))
    suite = unittest.defaultTestLoader.discover(os.path.join(ROOT, "tests"), top_level_dir=os.path.dirname(ROOT))
    found = suite.countTestCases()
    result = unittest.TextTestRunner(stream=sys.stdout).run(suite)
    bad = problems(found, result)

    failed = len(result.failures) + len(result.errors) + len(result.unexpectedSuccesses)
    print(f"\nFound {found}, ran {result.testsRun}, failed {failed}, not run {found - result.testsRun}")
    for test, reason in result.skipped:
        print(f"Skipped: {test.id()} ({reason})")
    for line in bad:
        print(f"PROBLEM: {line}")
    return 0 if result.wasSuccessful() and not bad else 1


if __name__ == "__main__":
    sys.exit(main())
