"""The double-layer potholder's joining round adds up, and fits its squares.

loopdreams buildDoubleLayerPotholderRows joins two identical squares with one
sc round worked through both layers: a corner, a side's row-ends, a corner,
the foundation chain, a corner, the other side, a corner, the last row, and
the stitch that closes the first corner. The round is labelled "Joining
round:", which no Finishing label here knew, so until now it was dropped
before any check ran: a wrong total, a side one short, or a run that no longer
fit the squares all came back PASS.

Every number this checks is written in the round itself or read from the
squares above it, so nothing is guessed:

  - the round's stitches add up to its stated "(N sts)";
  - each side run is the square's worked rows less 2, and says which two
    row-ends it leaves to the corners (crochet-pattern-reviewer, 2026-11-28:
    given only the count, a maker reached each corner with a row-end still
    to work);
  - each foundation and last-row run is the square's stitch count less 2;
  - the four corners are the same size;
  - the squares are the same size as each other.

Read only in the generator's exact shape. A "Joining round:" written any other
way is a warning ("cannot verify"), never an error. Where the corners sit, and
whether a maker can find the matching stitch behind, is not checked: text
alone can't settle it.
"""
import re

from ..models import Issue

_LOCATION = "Joining round"

# loopdreams SIDE_SKIP, the clause every square border uses, as written.
_SKIP = "skipping the row-ends of the first and last rows (the corners cover them), "

_RE_JOINING_ROUND = re.compile(
    r"^(?:Row\s*\d+\s*:\s*)?Joining round:\s*Work every stitch through both layers:.*?"
    r"Ch 1, do not turn, (?P<c0>\d+) sc in the last st you worked \(first corner begun\), "
    r"working down the side edge, sc in each of next (?P<s1>\d+) row-ends, (?P<k1>.*?)"
    r"(?P<c1>\d+) sc in the end chain of the foundation \(corner[^)]*\), "
    r"working into the other side of the foundation chain, sc in each of next (?P<f1>\d+) chains, "
    r"(?P<c2>\d+) sc in the last chain \(corner[^)]*\), "
    r"working up the other side edge, sc in each of next (?P<s2>\d+) row-ends, (?P<k2>.*?)"
    r"(?P<c3>\d+) sc in the first st of the last row \(corner\), "
    r"working across the last row, sc in each of next (?P<f2>\d+) sts, "
    r"sc in the same st as the first (?P<c0b>\d+) sc \(first corner completed\)\. "
    r"Join with sl st to first sc\..*?\(\s*(?P<total>\d+)\s*sts?\s*\)\.?\s*$",
    re.I,
)
_RE_JOINING_LABEL = re.compile(r"^\s*(?:Row\s*\d+\s*:\s*)?Joining round\s*:", re.I)


def _issue(severity, message):
    return Issue(category="stitch_count", severity=severity, location=_LOCATION, message=message)


def _finishing_lines(pattern):
    for section in pattern.sections:
        if section.name == "finishing":
            yield from (ln.strip() for ln in section.raw_text.split("\n"))


def _squares(pattern):
    """(worked rows, last row's count, first row's count) per piece, in order."""
    pieces = {}
    for row in pattern.rows:
        if row.row_start is None or row.row_start < 1:
            continue
        pieces.setdefault(row.component, []).append(row)
    return {
        name: (len(rows), rows[-1].declared_count, rows[0].declared_count)
        for name, rows in pieces.items()
    }


def check(pattern) -> list:
    rounds = [ln for ln in _finishing_lines(pattern) if _RE_JOINING_LABEL.match(ln)]
    if not rounds:
        return []
    issues = []
    for line in rounds:
        issues.extend(_check_round(line, pattern))
    return issues


def _check_round(line, pattern):
    m = _RE_JOINING_ROUND.match(line)
    if not m:
        return [_issue("warning", "Cannot verify the joining round: it isn't written in the shape this "
                                  "tool reads (a corner, each edge's run and the stated total).")]
    g = {k: int(v) for k, v in m.groupdict().items() if k not in ("k1", "k2") and v is not None}
    issues = []

    worked = g["c0"] + g["s1"] + g["c1"] + g["f1"] + g["c2"] + g["s2"] + g["c3"] + g["f2"] + 1
    if worked != g["total"]:
        issues.append(_issue("error", (
            f"Joining round stitch-count mismatch: its corners and runs come to {worked} sts, but it "
            f"declares {g['total']} sts.")))

    if g["c0b"] != g["c0"]:
        issues.append(_issue("error", (
            f"The joining round begins the first corner with {g['c0']} sc but closes it as "
            f"'the same st as the first {g['c0b']} sc'.")))
    corners = [g["c0"] + 1, g["c1"], g["c2"], g["c3"]]
    if len(set(corners)) != 1:
        issues.append(_issue("error", (
            f"The joining round's four corners aren't the same size: {corners} sc.")))

    squares = _squares(pattern)
    if not squares:
        issues.append(_issue("warning", "Cannot verify the joining round's runs: no squares were found to "
                                        "join."))
        return issues
    sizes = set(squares.values())
    if len(sizes) != 1:
        described = "; ".join(f"{name or 'piece'}: {r} rows, {s} sts" for name, (r, s, _) in squares.items())
        issues.append(_issue("error", f"The squares the joining round joins aren't the same size ({described})."))
        return issues
    rows, last, first = sizes.pop()
    if last is None or first is None or last != first:
        issues.append(_issue("warning", (
            "Cannot verify the joining round's runs: the squares' first and last rows don't state "
            "one constant stitch count.")))
        return issues

    for key, edge in (("s1", "first side"), ("s2", "second side")):
        if g[key] != rows - 2:
            issues.append(_issue("error", (
                f"The joining round's {edge} works {g[key]} row-ends, but each square has {rows} rows: "
                f"with the first and last rows' row-ends taken by the corners, the side is {rows - 2}.")))
    # Whatever sits between a side's run and its corner is that side's skip
    # clause. Only loopdreams' own SIDE_SKIP is read: nothing there is an
    # error, anything else is "cannot verify" (code-reviewer, 2026-11-28:
    # an optional exact group turned a reworded clause into a false error).
    for key, edge in (("k1", "first side"), ("k2", "second side")):
        clause = m.group(key)
        if clause == "":
            noun = "row-end" if g["s" + key[1]] == 1 else "row-ends"
            issues.append(_issue("error", (
                f"The joining round's {edge} gives {g['s' + key[1]]} {noun} of {rows} rows but doesn't "
                f"say which row-ends it leaves out (the first and last rows', which the corners cover). "
                f"A maker reaches the corner with a row-end still to work.")))
        elif clause != _SKIP:
            issues.append(_issue("warning", (
                f"Cannot verify the joining round's {edge} skip clause: '{clause.rstrip(', ')}' isn't "
                f"the wording this tool reads.")))
    for key, edge in (("f1", "foundation chain"), ("f2", "last row")):
        if g[key] != last - 2:
            issues.append(_issue("error", (
                f"The joining round's {edge} run is {g[key]}, but each square is {last} sts wide: with "
                f"one at each corner, the run is {last - 2}.")))
    return issues
