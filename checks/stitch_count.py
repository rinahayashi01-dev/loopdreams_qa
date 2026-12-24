"""
Round-by-round stitch-count math.

Per ARCHITECTURE.md:
- Unstated repeat counts are solved algebraically where possible; if it
  doesn't come out to a clean non-negative integer, or two equations
  disagree, that's a real error -- not silently passed or guessed.
- A row is marked unverifiable (warning, not error) when the math genuinely
  can't be checked -- e.g. a compound stitch with no defined construction,
  or an unrecognized clause -- rather than assuming a value.
- A repeat group is solved by partitioning a row's clauses into PRE (before
  the '*'), UNIT (the repeated block itself), and POST (after 'rep from *'),
  then solving the repeat count algebraically from the previous row's count
  and cross-checking against the declared count.
- Working straight into the foundation CHAIN (not a previous row of real
  stitches) is a special case: "<stitch> in each st across" applied
  directly to a foundation chain is ambiguous unless the row also states
  which numbered chain to start in (e.g. "in 2nd ch from hook") -- skipping
  some number of chains as a turning-chain equivalent is standard
  convention, but the *exact* number depends on stitch height and isn't
  knowable from "in each st across" alone. Rather than guess at a skip
  count, that case is flagged unverifiable.
- A compound stitch's PRODUCES value (how many current-row stitches it
  leaves behind) is, by definition, never read off a fixed table -- but its
  CONSUMES value usually IS grammar-determined regardless (see
  stitch_parser.py: "<stitch> in next st" names exactly one target no
  matter what stitch is worked there). That means a row using exactly one
  unresolved compound-stitch token, with everything else determined, has
  exactly one degree of freedom -- solvable from the row's own declared
  count, the same way an unstated repeat multiplier already is. See
  _solve_compound_ratios: every row that can independently supply such an
  equation is used and cross-checked against every other row using the
  same token; agreement resolves the ratio (reported as solved, not
  stated), disagreement is a real reportable inconsistency, and a token
  with no solvable row at all is left exactly as unverifiable as before.
"""
import re
from collections import defaultdict
from dataclasses import replace

from ..models import Issue

# A clause worked into the foundation ring rather than into previous-round
# stitches ("2 dc in ring", "[3 dc, ch 2] 3 times in ring").
_RE_WORKED_INTO_RING = re.compile(r"\bin(?:to)?\s+(?:the\s+)?(?:magic\s+)?ring\b", re.I)

_NO_OP_TYPES = {"chain", "turn", "join", "note", "fasten_off"}
_RE_CHAIN_NOT_A_ST = re.compile(r"\(\s*does\s+not\s+count\b", re.I)

# Sentinel distinct from a legitimate component value of None (the
# single-piece case), so the very first row always triggers the
# component-boundary reset in check() below.
_UNSET = object()

# Past this many rows sharing the EXACT same "cannot verify" reason, repeating
# the identical explanation once per row stops being useful and starts
# burying any other findings in noise. Real case found on a real sample
# (bobble tote bag, Jun 29 batch): a compound stitch alternating through 40
# of 80 rows produced 40 near-identical warnings before this was added.
_DEDUPE_THRESHOLD = 3
_DEDUPE_PREFIX = "Cannot verify stitch-count math for "


# A tote's top finish is worked on the assembled bag (loopdreams
# buildToteTopFinishRows). Its first round picks up the whole rim -- both
# halves of the folded panel, so twice the body's last row; a Handle Edging is
# worked around one handle's opening, not into the round before it; and the
# round after the Handle Round works into its chains as well as its sts.
_TOTE_PICKUP_ROUND = re.compile(r"^(?:Border|Top Band) Round 1$")
_TOTE_HANDLE_EDGING = re.compile(r"^Handle \d+ Edging$")
# A scarf's fringe/tassels end-prep row (pattern_parser._RE_END_PREP_ROW).
_BODY_ROW = re.compile(r"^Rows? \d")
_END_PREP_LABEL = re.compile(r"^(?:Fringe|Tassels) prep, (first|second) end$")
_TOTE_FINISH_LABEL = re.compile(r"^(?:(?:Border|Top Band|Strap) Round \d+|Handle Round|Edging Round|Handle \d+ Edging)$")


def check(pattern) -> list:
    ratio_overrides, solve_issues = _solve_compound_ratios(pattern)
    issues = list(solve_issues)

    prev_count = None
    prev_label = "Foundation chain"
    prev_groups = None
    prev_component = _UNSET
    prev_chains = None
    body_width = None
    total_rows = 0
    # A scarf's fringe/tassels end-prep rows sit on the two ends before the
    # border, so the border's sides run up their row-ends too (loopdreams
    # builds 64 sts on 20 body rows + 2 prep rows, not 60). Counted for the
    # cornered border check only.
    end_prep_rows = 0
    # Rows after the last body row that are neither body rows nor end-prep
    # rows. The border's sides may run up their row-ends too, so the cornered
    # border check stands aside when there are any.
    unread_after_body = 0

    rim_width, rim_label = None, None
    first_width, first_label = None, None
    body_end = None  # (count, label) of a scarf's last body row, once ribbing starts
    for row in pattern.rows:
        if row.doubled_last_ch and pattern.foundation_chain not in (None, row.declared_count):
            issues.append(Issue(
                category="stitch_count", severity="error", location=row.label,
                message=(f"{row.label} works 1 in each foundation chain and 2 in the last, which on a "
                         f"{pattern.foundation_chain}-chain foundation (first chain skipped) makes "
                         f"{pattern.foundation_chain} sts, but it declares {row.declared_count}."),
            ))
        if row.label == "Border":
            issues.extend(_check_border(row, body_width, total_rows, ratio_overrides,
                                        end_prep_rows, unread_after_body))
            continue

        if _BODY_ROW.match(row.label):
            unread_after_body = 0
        elif not _END_PREP_LABEL.match(row.label):
            unread_after_body += 1

        prep = _END_PREP_LABEL.match(row.label)
        if prep:
            end_prep_rows += 1
            # Worked into the edge it names: the first end into the unused
            # loops of the foundation chain, under Row 1's sts; the second
            # into the last row. Neither changes the running count.
            if prep.group(1) == "first":
                in_count, in_label = first_width, f"{first_label} (worked along its foundation edge)"
            else:
                in_count, in_label = prev_count, prev_label
            if row.also_declared_count is not None and row.also_declared_count != row.declared_count:
                issues.append(Issue(
                    category="stitch_count", severity="error", location=row.label,
                    message=(f"{row.label} states two different counts: {row.also_declared_count} in its "
                             f"text and {row.declared_count} sts at the end."),
                ))
            elif in_count is not None:
                issues.extend(_check_row(row, in_count, in_label, False, ratio_overrides))
            continue

        if _TOTE_FINISH_LABEL.match(row.label):
            if _TOTE_HANDLE_EDGING.match(row.label):
                # Self-contained: what it works into is what it states.
                in_count, in_label = row.declared_count, f"{row.label}'s own opening and strap"
            elif _TOTE_PICKUP_ROUND.match(row.label):
                if rim_width is None:
                    continue
                in_count, in_label = 2 * rim_width, f"the bag's rim (both halves of {rim_label})"
            else:
                in_count = (prev_count or 0) + (prev_chains or 0) if prev_count is not None else None
                in_label = prev_label
            if in_count is None:
                continue
            if prev_chains and not _TOTE_HANDLE_EDGING.match(row.label):
                # The Handle Round's chains are real bases here, not spaces:
                # "sc in each of next 54 ch" uses up 54 of them.
                for c in row.clauses:
                    if c.clause_type == "literal_count" and re.search(r"\bch$", c.raw.strip(), re.I) and not c.consumes:
                        c.consumes = c.produces
            issues.extend(_check_row(row, in_count, in_label, False, ratio_overrides))
            if not _TOTE_HANDLE_EDGING.match(row.label):
                prev_count, prev_label, prev_chains = row.declared_count, row.label, row.declared_chains
            prev_groups, prev_component = None, row.component
            continue
        if row.component is None and row.declared_count is not None:
            rim_width, rim_label = row.declared_count, row.label
            if first_width is None and row.row_start > 0:
                first_width, first_label = row.declared_count, row.label
        prev_chains = None

        # Real sample (sweater, Jul 12 batch): Back Panel/Front Panel/
        # Sleeves are each independently numbered ("component" on
        # RoundRow), so a row-to-row count carried across a component
        # boundary would compare unrelated pieces against each other.
        # Reset the running state at each boundary and seed it from that
        # component's OWN foundation (component_foundations, or the
        # pattern-level foundation_chain/is_magic_ring for the single-piece
        # case -- component is None there, identical to every prior batch).
        if row.component != prev_component:
            prev_count = None
            prev_label = "Foundation chain"
            prev_groups = None
            prev_component = row.component
            cur_foundation_chain, cur_is_magic_ring = pattern.component_foundations.get(
                row.component, (pattern.foundation_chain, pattern.foundation_is_magic_ring)
            )

        total_rows = max(total_rows, row.row_end)

        if row.referenced_rows:
            # A bare "Repeat Row(s) P-Q" back-reference: the referenced
            # row(s) were already individually verified when they were
            # first stated, so there's nothing new to check here -- just
            # carry the count forward.
            prev_count = row.declared_count
            prev_label = row.label
            prev_groups = None
            body_width = row.declared_count if row.declared_count is not None else body_width
            continue

        if row.scarf_end:
            if body_end is None:
                body_end = (prev_count, prev_label)
            end_count, end_label = (first_width, first_label) if row.scarf_end == "first" else body_end
            for what, count in ((f"{end_label} has", end_count), ("its own text says", row.also_declared_count)):
                if count is not None and count != row.declared_count:
                    issues.append(Issue(
                        category="stitch_count", severity="error", location=row.label,
                        message=(f"{row.label} works sc across the scarf's {row.scarf_end} end and declares "
                                 f"{row.declared_count} sts, but {what} {count}."),
                    ))

        if row.clauses and all(c.clause_type in _NO_OP_TYPES for c in row.clauses):
            if len(row.clauses) == 1 and row.clauses[0].clause_type == "chain":
                # A component's own foundation declared AS a numbered row
                # (real sample: sweater, Jul 12 batch, "Row 1 Sleeves
                # (make 2): Ch 35. (32 sts)") -- its declared_count is
                # already the POST-turning-chain-skip stitch count (used
                # above to seed this component's foundation_chain), not a
                # real row-to-row count to carry forward. The very next
                # row typically re-derives directly from the raw chain via
                # its own "Nth ch from hook" clause, which only happens if
                # prev_count is None here (see in_count's "prev_count if
                # not None else cur_foundation_chain" fallback below) --
                # explicitly clear it rather than assuming it's already
                # None: that assumption only holds for the FIRST such row
                # in a component (right after the boundary reset above). A
                # SECOND such reset further into the SAME component (real
                # need, scarf-mossribbed, Jul 15 batch: a second ribbing
                # strip re-joining yarn and starting a fresh chain later in
                # the same "RIBBING" section) would otherwise inherit
                # prev_count from whatever real row came immediately
                # before it, silently reusing the WRONG chain.
                #
                # Also refresh cur_foundation_chain directly from THIS
                # row's own chain count (its clause's explicit_count is the
                # raw chain, set by pattern_parser.py's _RE_ROW_AS_
                # FOUNDATION/_RE_ROW_AS_EDGE_FOUNDATION) -- the component-
                # boundary reset above only fires once, at the FIRST
                # transition into this component, so a later reset within
                # it would otherwise be silently missed and the stale
                # first-chain value used.
                prev_count = None
                cur_foundation_chain = row.clauses[0].explicit_count
                cur_is_magic_ring = False
                continue
            # Any other row with no real stitch content at all can't be
            # "verified" against the in-count the normal way (it has
            # nothing to produce/consume), so just carry its own declared
            # count forward as the new baseline, the same as the
            # referenced_rows bypass above.
            prev_count = row.declared_count
            prev_label = row.label
            prev_groups = None
            body_width = row.declared_count if row.declared_count is not None else body_width
            continue

        in_count = prev_count if prev_count is not None else cur_foundation_chain
        in_label = prev_label
        # A magic-ring foundation (continuous-spiral/amigurumi-style, real
        # sample: mittens Jul 7 batch) has no turning-chain-skip concept at
        # all -- stitches are worked directly into the ring, so there's no
        # "which numbered chain to start in" ambiguity the way there is for
        # a real chain foundation. Only flag the transition ambiguity when
        # the foundation actually came from a chain.
        is_foundation_transition = prev_count is None and not cur_is_magic_ring

        # Phase 2 of the row-to-row model: clauses naming a position inside
        # one of the previous row's groups get their consumes filled in
        # from that row's structure, before anything reads them. Silent
        # when it can't -- the row then reports exactly what it always did.
        _resolve_group_references(row, prev_groups)

        row_issues = _check_row(row, in_count, in_label, is_foundation_transition, ratio_overrides)
        issues.extend(row_issues)

        # Phase 1 of the row-to-row model: record the row's group structure
        # alongside its verdict. Recorded, not read -- no check consults it
        # yet, so it cannot move a verdict either way. See
        # _row_group_structure and SCOPE_ROW_TO_ROW.md.
        row.produced_groups, row.produced_groups_reason = _row_group_structure(
            row, in_count, ratio_overrides
        )
        prev_groups = row.produced_groups

        prev_count = row.declared_count
        prev_label = row.label
        if row.declared_count is not None:
            body_width = row.declared_count

    for row in pattern.rows:
        issues.extend(_check_oval_foundation(row))

    return _dedupe_repeated_warnings(issues)


# An oval worked round both sides of its own foundation chain (loopdreams
# buildOvalRoundRows, the Amigurumi Egg):
#   "Ch 5. Skip the first chain from the hook (...). Sc in the next chain and
#    each of next 2 chs, 3 sc in last ch, working on the opposite side of the
#    foundation chain: sc in each of next 3 chs, 3 sc in next ch."
# Its stitches are counted elsewhere, but nothing tied the chain to its two
# sides, so "Ch 4" or "Ch 6" above correct sides still passed (found by
# mutation testing, loopdreams 2026-09-27). Every number is stated, so the
# geometry is knowable:
#   side 1: skipped + worked along it + the end chain = the whole chain
#   side 2: worked back along it + the far end = side 1's chains + skipped
# Runs only when the whole shape is present in this order, and says nothing
# otherwise -- a partial match is not enough to know which chain is which.
_OVAL_CHAIN = re.compile(r"^ch\s+(\d+)$", re.I)
_OVAL_SIDE1 = re.compile(r"^\w+\s+in\s+the\s+next\s+chain\s+and\s+(?:in\s+)?each\s+of\s+next\s+(\d+)\s+chs?$", re.I)
_OVAL_END1 = re.compile(r"^\d+\s+\w+\s+in\s+last\s+ch$", re.I)
_OVAL_TURN = re.compile(r"opposite\s+side\s+of\s+the\s+foundation\s+chain", re.I)
_OVAL_SIDE2 = re.compile(r"^\w+\s+in\s+each\s+of\s+next\s+(\d+)\s+chs?$", re.I)
_OVAL_END2 = re.compile(r"^\d+\s+\w+\s+in\s+next\s+ch$", re.I)


def _check_oval_foundation(row):
    raws = [c.raw.strip().rstrip(".:") for c in row.clauses]
    skip = next((c for c in row.clauses if c.clause_type == "skip_first_chains_from_hook"), None)
    steps = [_OVAL_CHAIN, None, _OVAL_SIDE1, _OVAL_END1, _OVAL_TURN, _OVAL_SIDE2, _OVAL_END2]
    found, i = [], 0
    for rx in steps:
        if rx is None:  # the skip clause, located by type
            if skip is None or skip.explicit_count is None or skip not in row.clauses[i:]:
                return []
            i = row.clauses.index(skip, i) + 1
            found.append(None)
            continue
        while i < len(raws) and not (rx.search(raws[i]) if rx is _OVAL_TURN else rx.match(raws[i])):
            i += 1
        if i == len(raws):
            return []
        found.append((rx.search(raws[i]) if rx is _OVAL_TURN else rx.match(raws[i])))
        i += 1
    chain = int(found[0].group(1))
    skipped = skip.explicit_count
    side1 = 1 + int(found[2].group(1))
    side2 = int(found[5].group(1))
    problems = []
    if skipped + side1 + 1 != chain:
        problems.append(
            f"the first side skips {skipped}, works {side1} and turns in the last chain, which is "
            f"{skipped + side1 + 1} chains, but the foundation is Ch {chain}")
    if side2 + 1 != side1 + skipped:
        problems.append(
            f"the second side works back along {side2} chains and turns in the next, which is "
            f"{side2 + 1} chains, but the first side left {side1 + skipped} ({side1} worked + {skipped} skipped)")
    if not problems:
        return []
    return [Issue(category="stitch_count", severity="error", location=row.label,
                  message=f"{row.label}'s oval foundation does not add up: {'; '.join(problems)}.")]


# ----------------------------------------------------------------------
# Compound-stitch ratio solving
# ----------------------------------------------------------------------

def _sum_known(clauses):
    """Like _zone_sum, but for the ratio-solving pre-scan. Returns
    (known_produces, consumes_total, unknown) where `unknown` is a dict of
    stitch-token -> occurrence-count for clauses whose produces is
    genuinely undetermined (always a compound stitch, by construction --
    see stitch_parser.py's grammar-based consumes fix). The whole result
    collapses to (0, None, None) if ANY clause is a hard block (an
    unrecognized clause, or one whose CONSUMES can't even be determined,
    like the centre-dc landmark case) -- no equation can be trusted if part
    of it is already unknown for a different reason."""
    known_p = 0
    consumes_total = 0
    unknown = defaultdict(int)
    for c in clauses:
        if c.clause_type in _NO_OP_TYPES or c.clause_type == "repeat_close":
            continue
        if c.clause_type == "unknown" or c.consumes is None:
            return 0, None, None
        consumes_total += c.consumes
        if c.produces is None:
            if c.is_compound and c.stitch:
                # Weight by the clause's own multiplier (e.g. cluster_
                # same_spot's "2 moss in first st" represents 2 units of
                # the unknown ratio, not 1) rather than always +=1. Real
                # bug found (shawl, Jul 8 batch): every compound stitch
                # seen before this always appeared with an implicit
                # multiplier of 1 ("bobble in next st"), so the always-1
                # assumption happened to be correct and this was never
                # exercised -- "2 MOSS in first st" / "MOSS in each of
                # next N sts" (multipliers of 2 and N) exposed it,
                # producing a contradictory-equations false error instead
                # of solving cleanly.
                unknown[c.stitch] += c.explicit_count if c.explicit_count is not None else 1
            else:
                return 0, None, None
        else:
            known_p += c.produces
    return known_p, consumes_total, dict(unknown)


def _solve_row_for_ratio(row, in_count):
    """If this row's stitch-count math has exactly one degree of freedom --
    a single compound-stitch token with an unknown produces value, with
    everything else (consumes, repeat count if any, other stitches'
    produces) fully determined -- solve for that one unknown from the
    row's own declared count. Returns (token, value) if solvable, else
    None. Never forces a solution that isn't a clean non-negative integer;
    those cases are left for the normal verification pass to report on
    their own terms."""
    if row.declared_count is None:
        return None
    clauses = row.clauses

    if any(c.clause_type == "foundation_into_chain" for c in clauses):
        return None  # foundation rows have their own dedicated check; out of scope here

    opener_idx = next((i for i, c in enumerate(clauses) if c.raw.strip().startswith("*")), None)
    closer_idx = None
    if opener_idx is not None:
        closer_idx = next((i for i in range(opener_idx, len(clauses)) if clauses[i].clause_type == "repeat_close"), None)

    if opener_idx is not None and closer_idx is not None:
        pre, unit, post = clauses[:opener_idx], clauses[opener_idx:closer_idx], clauses[closer_idx + 1:]
        pre_p, pre_c, pre_u = _sum_known(pre)
        unit_p, unit_c, unit_u = _sum_known(unit)
        post_p, post_c, post_u = _sum_known(post)
        if pre_c is None or unit_c is None or post_c is None or not unit_c or in_count is None:
            return None

        remainder = in_count - pre_c - post_c
        if remainder < 0 or remainder % unit_c != 0:
            return None  # a real mismatch -- the normal pass reports it; not a ratio-solving job

        r = remainder // unit_c
        all_unknown = defaultdict(int)
        for k, v in pre_u.items():
            all_unknown[k] += v
        for k, v in unit_u.items():
            all_unknown[k] += v * r
        for k, v in post_u.items():
            all_unknown[k] += v
        if len(all_unknown) != 1:
            return None  # zero or multiple distinct unknown tokens -- not a single clean equation

        token, occurrences = next(iter(all_unknown.items()))
        if not occurrences:
            return None
        known_total = pre_p + r * unit_p + post_p
        numerator = row.declared_count - known_total
        if numerator < 0 or numerator % occurrences != 0:
            return None
        return token, numerator // occurrences

    each_st = next((c for c in clauses if c.clause_type in ("each_st_across", "each_st_around")), None)
    if each_st is not None:
        if each_st.produces is not None or not each_st.is_compound or not in_count:
            return None
        if row.declared_count % in_count != 0:
            return None
        return each_st.stitch, row.declared_count // in_count

    known_p, consumes_total, unknown = _sum_known(clauses)
    if consumes_total is None or unknown is None or len(unknown) != 1:
        return None
    token, occurrences = next(iter(unknown.items()))
    if not occurrences:
        return None
    numerator = row.declared_count - known_p
    if numerator < 0 or numerator % occurrences != 0:
        return None
    return token, numerator // occurrences


def _solve_compound_ratios(pattern):
    """Scan every body row in sequence (mirroring check()'s own prev_count
    tracking) collecting, per compound-stitch token, every row that can
    independently solve for that token's produces value. Cross-check the
    results: full agreement resolves the token (used to actually verify
    every row using it, including ones that didn't contribute an
    equation); disagreement is reported as a real error; a token with no
    solvable row at all is left unresolved, exactly as unverifiable as
    before this feature existed."""
    candidates = defaultdict(list)  # token -> [(row_label, value)]
    prev_count = None
    prev_component = _UNSET
    cur_foundation_chain = pattern.foundation_chain

    for row in pattern.rows:
        if row.label == "Border":
            continue

        # Mirror check()'s own per-component reset (see there for why: Back
        # Panel/Front Panel/Sleeves each restart their own numbering).
        if row.component != prev_component:
            prev_count = None
            prev_component = row.component
            cur_foundation_chain, _ = pattern.component_foundations.get(
                row.component, (pattern.foundation_chain, pattern.foundation_is_magic_ring)
            )

        if row.referenced_rows:
            prev_count = row.declared_count if row.declared_count is not None else prev_count
            continue

        if row.clauses and all(c.clause_type in _NO_OP_TYPES for c in row.clauses):
            if len(row.clauses) == 1 and row.clauses[0].clause_type == "chain":
                # See check()'s identical case for why -- also handles a
                # second such reset further into the same component.
                prev_count = None
                cur_foundation_chain = row.clauses[0].explicit_count
                continue
            prev_count = row.declared_count if row.declared_count is not None else prev_count
            continue

        in_count = prev_count if prev_count is not None else cur_foundation_chain
        result = _solve_row_for_ratio(row, in_count)
        if result is not None:
            token, value = result
            candidates[token].append((row.label, value))

        if row.declared_count is not None:
            prev_count = row.declared_count

    overrides = {}
    issues = []
    for token, entries in candidates.items():
        labels = [lbl for lbl, _ in entries]
        values = sorted({v for _, v in entries})
        if len(values) == 1:
            value = values[0]
            overrides[token] = value
            loc = f"{labels[0]}\u2013{labels[-1]} ({len(labels)} rows)" if len(labels) > 1 else labels[0]
            issues.append(Issue(
                category="stitch_count", severity="info", location=loc,
                message=(
                    f"'{token}' has no fixed consumes/produces ratio stated anywhere (its construction is "
                    f"descriptive text, not a number) -- but solving algebraically from {len(labels)} row(s)' "
                    f"own declared stitch counts ({', '.join(labels)}) gives a consistent answer: {value} "
                    f"produced stitch(es) per '{token}'. This is a solved value, not a guess -- every "
                    f"contributing row independently agrees -- and it's used below to actually verify every "
                    f"row using '{token}', including ones that didn't contribute to solving it."
                ),
            ))
        else:
            by_value = defaultdict(list)
            for lbl, v in entries:
                by_value[v].append(lbl)
            detail = "; ".join(f"{v} implied by {', '.join(lbls)}" for v, lbls in sorted(by_value.items()))
            issues.append(Issue(
                category="stitch_count", severity="error",
                location=f"{labels[0]}\u2013{labels[-1]}",
                message=(
                    f"Solving for '{token}''s produces-count from different rows' own declared counts gives "
                    f"contradictory answers depending which row you start from: {detail}. These can't all be "
                    f"correct -- at least one of these rows' declared stitch count is wrong."
                ),
            ))
    return overrides, issues


# ----------------------------------------------------------------------
# Normal per-row verification (uses ratio_overrides resolved above)
# ----------------------------------------------------------------------

def _check_row(row, in_count, in_label, is_foundation_transition, ratio_overrides):
    clauses = row.clauses

    # A clause that contradicts itself is wrong whatever the row's other maths
    # says, so it is reported first and alone (see StitchClause.contradiction).
    contradictions = [c.contradiction for c in clauses if c.contradiction] + [
        s.contradiction for c in clauses for s in (c.sub_clauses or []) if s.contradiction]
    if contradictions:
        return [Issue(category="stitch_count", severity="error", location=row.label,
                      message=f"{row.label} contradicts itself: {'; '.join(contradictions)}.")]

    foundation_clause = next((c for c in clauses if c.clause_type == "foundation_into_chain"), None)
    if foundation_clause is not None:
        idx = clauses.index(foundation_clause)
        inline_chain = next((c for c in reversed(clauses[:idx]) if c.clause_type == "chain"), None)
        if inline_chain is not None:
            # This row starts its OWN fresh foundation chain mid-row (e.g. a
            # second component like handles/straps) rather than continuing
            # the running row-to-row count -- verify against that, not
            # against whatever the main piece's last row declared.
            return _check_foundation_into_chain(row, foundation_clause, inline_chain.explicit_count,
                                                 "its own foundation chain stated in this row")
        return _check_foundation_into_chain(row, foundation_clause, in_count, in_label)

    # Terminal drawstring-cinch closure (real shape, mittens Jul 7 batch:
    # "Fasten off, leaving a long tail. Thread the tail through the front
    # loop of each remaining stitch, pull tight to close..., and weave in
    # the end."). A row whose only real content is fasten_off/closure/note
    # clauses doesn't produce or consume stitches in the normal sense --
    # it gathers up whatever's left and closes the piece. The declared
    # count here just restates how many stitches existed going INTO the
    # closure, not something the row itself produces, so the normal
    # consumed/produced-vs-declared check doesn't apply; the only
    # meaningful invariant is that the restated count matches what was
    # actually carried in from the previous row.
    real_types = {"fasten_off", "closure", "note"}
    if clauses and all(c.clause_type in real_types for c in clauses):
        if in_count is not None and row.declared_count is not None and in_count != row.declared_count:
            return [Issue(
                category="stitch_count", severity="error", location=row.label,
                message=(
                    f"Stitch-count mismatch at {row.label}: {in_label} has {in_count} sts, but this closing "
                    f"row states {row.declared_count} sts going into the closure."
                ),
            )]
        return []

    # Gusset-transition round: sets some stitches aside on a holder, bridges
    # the gap with a chain, and completes the round by folding that chain's
    # stitches back in (real shape found on a real sample, mittens Jul 7
    # batch, thumb gusset). The total math is knowable even though exactly
    # where the held stitches fall within the round isn't stated as a
    # number: produced = (in_count - held) + bridge, regardless of the
    # split -- see _check_gusset_transition.
    held_clause = next((c for c in clauses if c.clause_type == "held_aside"), None)
    bridge_clause = next((c for c in clauses if c.clause_type == "bridge_chain"), None)
    if held_clause is not None and bridge_clause is not None:
        return _check_gusset_transition(row, held_clause, bridge_clause, in_count, in_label)

    # A row resuming stitches set aside by an earlier gusset-transition row
    # (e.g. starting the thumb from held gusset stitches) is its OWN fresh
    # sub-round, not a continuation of the immediately-preceding row's
    # count -- that preceding row is usually a different part of the piece
    # entirely (e.g. the fingertip closure). The held count and any newly
    # picked-up stitches are both stated explicitly in THIS row's own
    # clauses, so the inherited in_count isn't relevant -- and would be
    # actively wrong to check against. Falls through to the normal
    # dispatch below with in_count=None, which still verifies
    # produced == declared_count via _check_flat_sequence.
    if any(c.clause_type == "held_gusset_resume" for c in clauses):
        in_count = None

    # A round worked INTO A RING consumes the ring, not counted stitches, so
    # there is no previous-row count to check its consumption against. Same
    # treatment as the gusset-resume case above and for the same reason: the
    # inherited in_count is not merely unknown, it is the wrong KIND of
    # number, and checking against it is actively wrong. Produced-vs-declared
    # is still verified below.
    #
    # Found by fixing the mixed bracket (phase 3): with "[3 dc, ch 2] 3 times
    # in ring" finally resolving, a Granny Square's Round 2 started comparing
    # its 11 ring-consumptions against the 12 its foundation row happens to
    # declare, and reported a confident mismatch against a correct pattern.
    # The 12 is not a stitch count a round can work into -- Round 1 is
    # "Ch 5, join with sl st to form ring".
    if any(_RE_WORKED_INTO_RING.search(c.raw) for c in clauses):
        in_count = None

    # A round built on SHARED SPOTS -- "Ch 3 ..., 2 dc in the same sp, ch 2,
    # 3 dc in the same sp (corner made)" -- is a motif round worked into the
    # spaces the previous round left, not into its stitches. Its consumption
    # is a count of spaces and the number it would be checked against is a
    # count of stitches: a Granny Square's Round 3 works 4 corner spaces
    # while Round 2 declares 12 dc. Not comparable, so not compared; what the
    # round PRODUCES is still checked against what it declares.
    #
    # Only once that comparison is off the table is it safe to score a "same
    # spot" clause at 0. It genuinely consumes nothing new -- it works into
    # the spot the clause before it already named -- but scoring it 0 while
    # the round's consumption was still being checked is what turned both of
    # LoopDreams' Granny Square corner rounds into confident MISMATCH errors
    # against correct counts (see stitch_parser's own note). The two are only
    # sound together, which is why they are one condition.
    #
    # Keyed on a group worked into a SHARED SPOT, not on "works into a space"
    # and not on the clause being unresolvable. Two near-misses found by
    # measuring, both worth keeping written down:
    #
    #   * gating on the space target instead caught moss and linen, which
    #     work into ch-1 spaces on every row and whose counts ARE comparable
    #     -- four of their tests failed.
    #   * gating on `consumes is None` missed the bracketed corner
    #     "[1 dc, ch 2, 2 dc] in the same sp", which already scores 0. Rounds
    #     5 and 6 of every Granny Square Blanket then computed against a
    #     stitch count they do not consume and reported a confident mismatch
    #     against a correct pattern -- three new FAILs in the sweep.
    if any(c.clause_type in _ONE_GROUP_TYPES and _SAME_SPOT_RE.search(c.raw) for c in clauses):
        in_count = None
        clauses = [
            replace(c, consumes=0, unverifiable_reason=None)
            if c.consumes is None and _SAME_SPOT_RE.search(c.raw) else c
            for c in clauses
        ]

    opener_idx = next((i for i, c in enumerate(clauses) if c.raw.strip().startswith("*")), None)
    closer_idx = None
    if opener_idx is not None:
        closer_idx = next((i for i in range(opener_idx, len(clauses)) if clauses[i].clause_type == "repeat_close"), None)

    if opener_idx is not None and closer_idx is not None:
        # Only one repeat group per row is supported (see ARCHITECTURE.md's
        # V1 scope). A second '*' opener anywhere after the first group
        # closes must be caught HERE, before falling through to
        # _check_repeat_group: that function treats everything after the
        # first closer as flat, one-time "post" content via _zone_sum,
        # which SKIPS repeat_close clauses entirely as no-ops rather than
        # flagging them -- so a second, unrecognized repeat group's own
        # opener/body/closer would silently get summed as if it occurred
        # exactly once, which can happen to produce a numerically
        # consistent (but meaningless) confident PASS instead of the
        # "unsupported" warning this was always supposed to be.
        second_opener_idx = next(
            (i for i in range(closer_idx + 1, len(clauses)) if clauses[i].raw.strip().startswith("*")),
            None,
        )
        if second_opener_idx is not None:
            return _check_multi_repeat_groups(row, clauses, in_count, in_label, ratio_overrides)
        return _check_repeat_group(row, clauses, opener_idx, closer_idx, in_count, in_label, ratio_overrides)

    each_st = next((c for c in clauses if c.clause_type in ("each_st_across", "each_st_around")), None)
    if each_st is not None:
        idx = clauses.index(each_st)
        pre, post = clauses[:idx], clauses[idx + 1:]
        if pre or post:
            # Literal clauses surround the "each st across/around" clause --
            # e.g. short-row increases before finishing the rest of the
            # round plainly (mittens, Jul 7 batch, thumb gusset shaping:
            # "2 sc in each of next 2 sts, sc in each of next 2 sts, sc in
            # each st around to end"). Previously this branch ignored
            # everything except the each_st clause itself and treated the
            # WHOLE row as if it were bare "<stitch> in each st
            # across/around" from the very start -- a confidently WRONG
            # answer (the pre/post clauses' own stitches were neither
            # subtracted from in_count nor added to the total), not just an
            # unverifiable gap. Sum pre/post explicitly and feed the
            # adjusted numbers through.
            pre_p, pre_c, pre_r = _zone_sum(pre, ratio_overrides=ratio_overrides)
            post_p, post_c, post_r = _zone_sum(post, ratio_overrides=ratio_overrides)
            reasons = pre_r + post_r
            if reasons:
                return [Issue(
                    category="stitch_count", severity="warning", location=row.label,
                    message=f"Cannot verify stitch-count math for {row.label}: {'; '.join(reasons)}.",
                )]
            return _check_each_st(row, each_st, in_count, in_label, is_foundation_transition, ratio_overrides,
                                   pre_consumes=pre_c + post_c, pre_produces=pre_p + post_p)
        return _check_each_st(row, each_st, in_count, in_label, is_foundation_transition, ratio_overrides)

    # No repeat group, no each-st clause: a flat, non-repeating sequence of
    # fixed-count clauses (e.g. literal stitch-by-stitch instructions).
    return _check_flat_sequence(row, clauses, in_count, in_label, ratio_overrides, is_foundation_transition)


def _without_turning_chain(clauses):
    """The row's clauses with its trailing TURNING chain removed.

    Moss and linen count their ch-1 spaces toward the row total, so the
    alternate convention has to count chains as stitches — but a row also ends
    with "Ch 1, turn.", and that chain is not fabric. Telling them apart is
    positional and nothing else: the turning chain is the last chain in the
    row with only no-ops after it.

    Without this the convention could only be applied to the repeated unit,
    which is wrong as soon as a colour change unrolls the first unit into the
    clauses before the bracket — a correct 21-stitch coloured moss row then
    read as 20.
    """
    last_chain = None
    for i, c in enumerate(clauses):
        if c.clause_type == "chain":
            last_chain = i
        elif c.clause_type not in _NO_OP_TYPES:
            last_chain = None      # real stitches after it: not the turn
    return clauses if last_chain is None else clauses[:last_chain] + clauses[last_chain + 1:]


def _zone_sum(clauses, count_chains=False, ratio_overrides=None):
    ratio_overrides = ratio_overrides or {}
    produces, consumes = 0, 0
    reasons = []
    for c in clauses:
        if c.clause_type == "chain" and count_chains:
            # A chain the pattern itself says is not a stitch -- "ch 1 (does
            # not count as a st)" after a Left Front V step's slip sts -- stays
            # out of the moss/linen count of ch-1 spaces.
            if not _RE_CHAIN_NOT_A_ST.search(c.raw or ""):
                produces += c.explicit_count or 0
            continue
        if c.clause_type in _NO_OP_TYPES or c.clause_type == "repeat_close":
            continue
        if c.clause_type == "unknown":
            reasons.append(f"unrecognized clause: '{c.raw}'")
            continue
        if c.clause_type == "bracket_group":
            # A bracket holding several DIFFERENT stitches has no single
            # ratio of its own -- its members do. Sum them and multiply, the
            # same expansion _append_clause_groups already does for the group
            # model. Without this the clause reported "'None' has no fixed
            # consumes/produces ratio" (the None being its absent single
            # stitch) and took the whole round with it: every Granny Square's
            # Round 2, "[3 dc, ch 2] 3 times in ring".
            if not c.sub_clauses or c.explicit_count is None:
                reasons.append(c.unverifiable_reason
                               or f"'{c.raw.strip()}' is a bracketed group whose contents aren't broken out")
                continue
            sub_p, sub_c, sub_r = _zone_sum(c.sub_clauses, count_chains=count_chains,
                                            ratio_overrides=ratio_overrides)
            if sub_r:
                reasons.extend(sub_r)
                continue
            produces += sub_p * c.explicit_count
            consumes += sub_c * c.explicit_count
            continue
        if c.consumes is None:
            reasons.append(c.unverifiable_reason or f"'{c.stitch}' has no fixed consumes/produces ratio")
            continue
        consumes += c.consumes
        if c.produces is None:
            if c.is_compound and c.stitch in ratio_overrides:
                # Weight by the clause's own multiplier -- same fix as
                # _sum_known above, for the same reason (shawl, Jul 8
                # batch): "2 moss in first st" is 2 units of the resolved
                # per-unit ratio, not 1.
                weight = c.explicit_count if c.explicit_count is not None else 1
                produces += ratio_overrides[c.stitch] * weight
            else:
                reasons.append(c.unverifiable_reason or f"'{c.stitch}' has no fixed consumes/produces ratio")
                continue
        else:
            produces += c.produces
    return produces, consumes, reasons


# ----------------------------------------------------------------------
# Resolving group references -- phase 2 of the row-to-row model
# ----------------------------------------------------------------------
#
# Phase 1 above records what each row PRODUCES as a list of group widths.
# This reads the other direction: a clause that names a position inside one
# of those groups ("sc in centre dc of next shell") passes over the whole
# group, and now that the previous row's widths are known, over how many
# stitches is knowable too.
#
# This is the phase where a mistake would be expensive. A wrong consumes
# does not produce a warning -- it produces a confident stitch-count
# MISMATCH against a pattern that is correct, which is the one failure mode
# this tool exists to avoid. So the model here is deliberately narrow, and
# every one of its assumptions is checked rather than assumed:
#
#   * one clause, one group. Each stitch-bearing clause in the row accounts
#     for exactly one of the previous row's groups. That is precisely the
#     shape of a shell row ("2 dc in first sc, sc in centre dc of next
#     shell, 5 dc in next sc, ..."), and anything else -- a "skip 2 sts", a
#     clause consuming nothing, a second repeat group -- abstains.
#   * the slots must add up. The clauses' slots, with a repeat unit counted
#     as many times as it divides the remainder, must come to exactly the
#     number of groups the previous row made. Not "at least"; exactly.
#   * every clause that is NOT a group reference must line up with a group
#     of exactly the width it says it consumes. This is what keeps the
#     one-clause-one-group reading honest: if a plain "sc in next st" is
#     sitting over a 5-wide shell, the alignment is wrong somewhere and the
#     row abstains instead of being told a number.
#
# When all of that holds, the clause's consumes is filled in and the row is
# then checked by the ordinary machinery above, unchanged -- including its
# own independent produced-vs-declared comparison. When any of it does not,
# nothing is written and the row reports exactly what it reported before.

def _clause_slots(c):
    """How many of the previous row's groups this clause accounts for.

    Returns (slots, reason). One clause accounts for one group or none;
    anything else means the one-clause-one-group reading doesn't hold for
    this row and there is nothing safe to say.
    """
    t = c.clause_type
    if t in _NO_OP_TYPES or t in ("repeat_close", "closure", "skip_first_chains_from_hook"):
        return 0, None
    if c.group_reference:
        return 1, None
    if c.consumes == 0:
        return 0, None
    if c.consumes == 1:
        return 1, None
    return None, (f"'{c.raw.strip()}' accounts for {c.consumes} of the previous row's stitches rather than "
                  f"one of its groups")


def _zone_slots(clauses):
    total = 0
    for c in clauses:
        slots, reason = _clause_slots(c)
        if slots is None:
            return None, reason
        total += slots
    return total, None


def _resolve_group_references(row, prev_groups):
    """Fill in consumes for this row's clauses that point into a group the
    previous row made. Mutates those clauses in place -- deliberately, so
    that every check above runs on the resolved row without knowing this
    step exists. Idempotent: a clause already resolved simply reads as an
    ordinary one-slot clause on a second pass.

    Returns a reason when there were references it could not resolve, and
    None when there was nothing to do or everything resolved.
    """
    refs = [c for c in row.clauses if c.group_reference and c.consumes is None]
    if not refs:
        return None
    if not prev_groups:
        return "the previous row's group structure isn't known"

    clauses = row.clauses
    opener_idx = next((i for i, c in enumerate(clauses) if c.raw.strip().startswith("*")), None)
    closer_idx = None
    if opener_idx is not None:
        closer_idx = next((i for i in range(opener_idx, len(clauses)) if clauses[i].clause_type == "repeat_close"), None)
        if closer_idx is None:
            return "a repeat group is opened with '*' but never closed"
        if any(c.raw.strip().startswith("*") for c in clauses[closer_idx + 1:]):
            return "the row has more than one repeat group"

    if opener_idx is None:
        pre, unit, post = clauses, [], []
    else:
        pre, unit, post = clauses[:opener_idx], clauses[opener_idx:closer_idx], clauses[closer_idx + 1:]

    pre_s,  r1 = _zone_slots(pre)
    unit_s, r2 = _zone_slots(unit)
    post_s, r3 = _zone_slots(post)
    if r1 or r2 or r3:
        return r1 or r2 or r3

    # How many times the unit runs, solved from the GROUP count the same way
    # _check_repeat_group solves its own repetitions from the stitch count.
    # Deliberately solved rather than read from the text, for the same
    # reason: the stated "N more times" is a stop condition on some rows and
    # a count on others.
    reps = 0
    if unit:
        if unit_s == 0:
            return "the repeated unit accounts for none of the previous row's groups"
        remainder = len(prev_groups) - pre_s - post_s
        if remainder < 0 or remainder % unit_s != 0:
            return (f"the previous row's {len(prev_groups)} groups don't divide evenly into this row's "
                    f"clauses ({pre_s} before the repeat, {unit_s} per repeat, {post_s} after)")
        reps = remainder // unit_s
    elif pre_s + post_s != len(prev_groups):
        return (f"this row accounts for {pre_s + post_s} groups but the previous row made "
                f"{len(prev_groups)}")

    # Walk the groups in order, pairing each with the clause that covers it.
    # Collected first and only written once every pairing has checked out --
    # a half-resolved row would be worse than an unresolved one.
    resolved = {}      # id(clause) -> width
    gi = 0

    def walk(zone):
        nonlocal gi
        for c in zone:
            slots, _ = _clause_slots(c)
            if slots == 0:
                continue
            width = prev_groups[gi]
            gi += 1
            if c.group_reference:
                seen = resolved.get(id(c))
                if seen is not None and seen != width:
                    # The same clause object covers every repetition of the
                    # unit, so it can only be given one answer. Groups of
                    # differing widths under it means there isn't one.
                    return (f"'{c.raw.strip()}' falls over groups of different widths ({seen} and "
                            f"{width}) on different repeats, so it has no single answer")
                resolved[id(c)] = width
            elif c.consumes != width:
                return (f"'{c.raw.strip()}' consumes {c.consumes} but lines up with a group of {width} "
                        f"-- the row and the previous row's structure don't line up")
        return None

    for zone in [pre] + [unit] * reps + [post]:
        reason = walk(zone)
        if reason:
            return reason
    if gi != len(prev_groups):
        return f"this row covers {gi} of the previous row's {len(prev_groups)} groups"

    for c in clauses:
        width = resolved.get(id(c))
        if width is not None:
            c.consumes = width
            c.unverifiable_reason = None
    return None

# ----------------------------------------------------------------------
# Row structure -- phase 1 of the row-to-row model (SCOPE_ROW_TO_ROW.md)
# ----------------------------------------------------------------------
#
# Everything above reads a row as a flat total: how many stitches it
# consumes, how many it produces. That is enough for every row whose
# clauses each name their own target, and not enough for a clause that
# points INTO the previous row -- "sc in centre dc of next shell" cannot
# say how many stitches it passes over, because the width of the thing it
# points at lives in a row this one cannot see.
#
# What follows derives the missing half: the ordered list of GROUPS a row
# produces, a group being a set of stitches worked into one place. A plain
# 5-st row is [1, 1, 1, 1, 1]; a shell row is [3, 1, 5, 1, 3]. Nothing
# reads it in this phase -- it cannot change a verdict yet. Phase 2 will
# resolve the clauses above against the previous row's list.
#
# The safety rule is the same one the rest of this tool follows, applied
# twice over: any clause whose structure isn't determined abstains for the
# whole row (produced_groups stays None with a reason), AND a structure
# that IS derived is only accepted when its widths sum to the count the
# row itself declares. The second gate is what makes this safe to build
# on: a model that disagreed with the row's own arithmetic is a model that
# got something wrong, and it is discarded rather than carried forward.

# Clause types whose stitches all go into ONE place, so they contribute a
# single group that wide rather than that many singles. This is the whole
# distinction the flat total cannot express: "5 dc in next sc" and "dc in
# next 5 sts" both produce 5, but only the first leaves a group a later
# row can aim at the centre of.
_ONE_GROUP_TYPES = {"cluster_same_spot", "corner", "count_in_same_spot"}

# Per-stitch clauses -- their produces value is a RATIO, not a total, so
# how many groups they make depends on the in-count. Handled by the row
# walk below, never by _append_clause_groups.
_PER_STITCH_TYPES = {"each_st_across", "each_st_around", "each_st_to_marker", "each_st_to_last"}

# A clause working into the spot the clause before it already named
# ("3 dc in same corner sp", "1 dc in the same sp"). It does not open a new
# group -- it widens the one just made. Detected from the text because the
# parser gives these the same clause_type as an ordinary cluster; what sets
# them apart is only the word "same".
_SAME_SPOT_RE = re.compile(r"\bsame\b", re.I)

# Rows whose stitches move between pieces rather than stacking on the row
# below (a thumb gusset setting stitches aside on a holder, or a later row
# picking them back up). Their produced order is genuinely not stated, so
# they abstain rather than report a structure that only looks right.
_NO_STRUCTURE_TYPES = {"held_aside", "held_gusset_resume", "bridge_chain"}


def _append_clause_groups(c, groups, count_chains=False):
    """Append the groups this clause produces to `groups`, in place.

    Returns None when the clause's contribution is known (including when it
    contributes nothing), or a reason string when it is not. In place, and
    not a fresh list, so a "same spot" clause can widen the group the
    previous clause just made.
    """
    t = c.clause_type

    if t == "chain":
        # A chain is fabric only under the moss/linen convention, where each
        # ch-1 space is itself a stitch the next row works into -- exactly
        # the same either/or _zone_sum's own count_chains already models.
        if count_chains:
            groups.extend([1] * (c.explicit_count or 0))
        return None
    if t in _NO_OP_TYPES or t in ("repeat_close", "skip", "closure", "skip_first_chains_from_hook"):
        return None
    if t == "unknown":
        return f"unrecognized clause: '{c.raw}'"
    if t in _NO_STRUCTURE_TYPES:
        return f"'{c.raw.strip()}' moves stitches to or from a holder, so where they fall in this row isn't stated"
    if t in _PER_STITCH_TYPES:
        # Unreachable via _row_group_structure, which peels these off first.
        return f"'{c.raw.strip()}' covers a number of stitches the clause itself doesn't state"

    if t == "bracket_group":
        if not c.sub_clauses:
            return f"'{c.raw.strip()}' is a bracketed group whose contents aren't broken out"
        inner = []
        for sub in c.sub_clauses:
            reason = _append_clause_groups(sub, inner, count_chains)
            if reason is not None:
                return reason
        groups.extend(inner * (c.explicit_count or 1))
        return None

    if c.produces is None:
        # Deliberately NOT resolved from ratio_overrides the way _zone_sum
        # resolves a total. Knowing a compound stitch produces 1.5 sts per
        # repeat says nothing about how those stitches are grouped, and this
        # model is about grouping.
        return c.unverifiable_reason or f"'{c.stitch}' has no fixed consumes/produces ratio"

    if t in _ONE_GROUP_TYPES:
        if _SAME_SPOT_RE.search(c.raw):
            if not groups:
                return (f"'{c.raw.strip()}' works into the spot the clause before it named, "
                        f"but it is the first clause in the row")
            groups[-1] += c.produces
            return None
        if c.produces > 0:
            groups.append(c.produces)
        return None

    groups.extend([1] * c.produces)
    return None


def _zone_groups(clauses, count_chains=False):
    """(groups, reason) for a flat run of clauses."""
    groups = []
    for c in clauses:
        reason = _append_clause_groups(c, groups, count_chains)
        if reason is not None:
            return None, reason
    return groups, None


def _row_group_structure(row, in_count, ratio_overrides):
    """(groups, reason) -- the ordered group widths this row produces.

    Mirrors _check_row's own dispatch (repeat group / per-stitch clause /
    flat sequence) rather than re-deriving it, so the structure is read off
    the same shape the arithmetic was.
    """
    clauses = row.clauses
    if not clauses:
        return None, "the row has no parsed clauses"

    def finish(groups, reason, count_chains):
        if reason is not None:
            return None, reason
        if row.declared_count is None:
            return None, "the row states no stitch count to check the derived structure against"
        if sum(groups) != row.declared_count:
            if not count_chains:
                return None, None      # caller retries under the chain convention
            return None, (f"the structure derived for this row totals {sum(groups)} sts, but the row "
                          f"declares {row.declared_count} -- discarded rather than carried forward")
        return groups, None

    def derive(count_chains):
        # The row's own turning chain is never fabric, under either
        # convention -- dropped by position, exactly as the arithmetic above
        # drops it (see _without_turning_chain). Only matters when chains
        # count at all; leaving it in made a correct 21-st moss row derive 22
        # and abstain.
        clauses = _without_turning_chain(row.clauses) if count_chains else row.clauses

        # A row worked into the foundation chain: one stitch per chain
        # (after the ones skipped for height), so every group is 1 wide. The
        # produced count comes from the CHAIN, not from the row's declared
        # count -- deriving it from the declared count would make the check
        # in finish() circular and unable to catch anything.
        foundation_clause = next((c for c in clauses if c.clause_type == "foundation_into_chain"), None)
        if foundation_clause is not None:
            idx = clauses.index(foundation_clause)
            inline_chain = next((c for c in reversed(clauses[:idx]) if c.clause_type == "chain"), None)
            chain = inline_chain.explicit_count if inline_chain is not None else in_count
            if chain is None:
                return None, "no foundation chain count was found to derive this row's structure from"
            produced = (chain - (foundation_clause.explicit_count - 1)
                        + (1 if foundation_clause.chain_counts_as_stitch else 0))
            if produced < 0:
                return None, "the foundation chain is shorter than the chains this row skips"
            return finish([1] * produced, None, count_chains)

        opener_idx = next((i for i, c in enumerate(clauses) if c.raw.strip().startswith("*")), None)
        if opener_idx is not None:
            zones, reason = _split_repeat_groups(clauses)
            if zones is None:
                return None, reason
            groups = []
            for zone in zones:
                if zone[0] == "flat":
                    g, r = _zone_groups(zone[1], count_chains)
                else:
                    _, unit, times = zone
                    g, r = _zone_groups(unit, count_chains)
                    if g is not None:
                        g = g * times
                if r is not None:
                    return None, r
                groups.extend(g)
            return finish(groups, None, count_chains)

        each_st = next((c for c in clauses if c.clause_type in _PER_STITCH_TYPES), None)
        if each_st is not None:
            if in_count is None:
                return None, "no usable starting count, so the per-stitch clause's own width isn't known"
            idx = clauses.index(each_st)
            pre, post = clauses[:idx], clauses[idx + 1:]
            pre_g,  pre_r  = _zone_groups(pre, count_chains)
            post_g, post_r = _zone_groups(post, count_chains)
            if pre_r is not None or post_r is not None:
                return None, pre_r or post_r
            _, pre_c, _   = _zone_sum(pre, ratio_overrides=ratio_overrides)
            _, post_c, _  = _zone_sum(post, ratio_overrides=ratio_overrides)
            if each_st.produces is None or each_st.consumes is None or each_st.consumes <= 0:
                return None, f"'{each_st.raw.strip()}' has no fixed consumes/produces ratio"
            remaining = in_count - pre_c - post_c
            if remaining < 0 or remaining % each_st.consumes != 0:
                return None, (f"the stitches left for '{each_st.raw.strip()}' ({remaining}) don't divide "
                              f"evenly into what it consumes per repeat ({each_st.consumes})")
            reps = remaining // each_st.consumes
            mid = [each_st.produces] * reps if each_st.produces > 0 else []
            return finish(pre_g + mid + post_g, None, count_chains)

        g, r = _zone_groups(clauses, count_chains)
        return finish(g, r, count_chains)

    groups, reason = derive(count_chains=False)
    if groups is None and reason is None:
        # The plain convention's total disagreed with the declared count.
        # Moss and linen count their ch-1 spaces toward the row total, and
        # under that reading those spaces are real groups the next row works
        # into -- try it before giving up, exactly as the arithmetic above
        # already does.
        groups, reason = derive(count_chains=True)
    return groups, reason

def _split_repeat_groups(clauses):
    """Segment a row into [flat clauses, (unit clauses, times)] zones, in order.

    Returns (zones, reason). A zone is either ("flat", clauses) or
    ("group", unit_clauses, times). `reason` is set when the row cannot be
    segmented safely, in which case zones is None -- an unopened or unclosed
    group, or a group whose repetition count the text never states.
    """
    zones, flat = [], []
    i = 0
    while i < len(clauses):
        c = clauses[i]
        if not c.raw.strip().startswith("*"):
            flat.append(c)
            i += 1
            continue
        closer = next((j for j in range(i, len(clauses)) if clauses[j].clause_type == "repeat_close"), None)
        if closer is None:
            return None, "a repeat group is opened with '*' but never closed"
        times = clauses[closer].explicit_count
        if times is None:
            # A bare "N more times" can arrive as its own clause right after
            # the closer -- "rep from * to the last st, 30 more times".
            nxt = clauses[closer + 1] if closer + 1 < len(clauses) else None
            if nxt is not None and nxt.clause_type == "repeat_close" and nxt.explicit_count is not None:
                times = nxt.explicit_count
                closer = closer + 1
        if times is None:
            return None, f"a repeat group does not state how many times it is worked ('{clauses[closer].raw.strip()}')"
        if flat:
            zones.append(("flat", flat))
            flat = []
        zones.append(("group", clauses[i:closer], times + 1))   # "N more times" == N+1 in all
        i = closer + 1
    if flat:
        zones.append(("flat", flat))
    return zones, None


def _check_multi_repeat_groups(row, clauses, in_count, in_label, ratio_overrides):
    """A row with more than one repeat group.

    The single-group checker SOLVES the repetition count from the previous
    row's stitch count and never reads the stated one. That is unambiguous
    with one group and impossible with two -- one equation, two unknowns --
    which is why such rows used to be reported as unverifiable and left
    entirely unchecked.

    Every row the generator writes with two groups states both counts, so they
    are read here instead of solved, and the row is then verified TWICE over:
    the stitches it consumes must equal the previous row's count, and the
    stitches it produces must equal its own declared count. That is a stronger
    check than the single-group path, not a weaker one -- solving for the count
    can never notice a wrong count, and this can.

    Anything less than fully determined still returns a warning. A group whose
    repetitions are stated as a stop condition rather than a number ("rep from
    * to last 2 sts") is not resolved here, for the same reason it is not
    resolved anywhere else in this tool: a wrong parse turns a warning into a
    false accusation.
    """
    zones, reason = _split_repeat_groups(clauses)
    if zones is None:
        return [Issue(
            category="stitch_count", severity="warning", location=row.label,
            message=f"Cannot verify stitch-count math for {row.label}: {reason}.",
        )]

    produced = consumed = 0
    reasons = []
    for zone in zones:
        if zone[0] == "flat":
            p, c, r = _zone_sum(zone[1], ratio_overrides=ratio_overrides)
            produced, consumed = produced + p, consumed + c
        else:
            _, unit, times = zone
            p, c, r = _zone_sum(unit, ratio_overrides=ratio_overrides)
            produced, consumed = produced + p * times, consumed + c * times
        reasons.extend(r)
    if reasons:
        return [Issue(
            category="stitch_count", severity="warning", location=row.label,
            message=f"Cannot verify stitch-count math for {row.label}: {'; '.join(reasons)}.",
        )]

    issues = []
    if in_count is not None and consumed != in_count:
        issues.append(Issue(
            category="stitch_count", severity="error", location=row.label,
            message=(
                f"Stitch-count mismatch at {row.label}: its repeat groups, worked the number of times "
                f"the row states, consume {consumed} stitches, but {in_label} leaves {in_count}."
            ),
        ))
    if row.declared_count is not None and produced != row.declared_count:
        # Same alternate convention as the single-group path, and now the same
        # rule for which chains count: every ch-1 the row works, flat zones
        # included, except the row's own turning chain. Applying it to units
        # only was the earlier, narrower version -- it worked because those
        # rows happened to keep their chains inside the brackets, and it
        # under-counts as soon as one is unrolled into a flat zone.
        alt = 0
        alt_ok = True
        for zone in zones:
            if zone[0] == "flat":
                p, _, r = _zone_sum(_without_turning_chain(zone[1]), count_chains=True, ratio_overrides=ratio_overrides)
                alt += p
            else:
                _, unit, times = zone
                p, _, r = _zone_sum(unit, count_chains=True, ratio_overrides=ratio_overrides)
                alt += p * times
            if r:
                alt_ok = False
        if alt_ok and alt == row.declared_count:
            return issues
        issues.append(Issue(
            category="stitch_count", severity="error", location=row.label,
            message=(
                f"Stitch-count mismatch at {row.label}: its repeat groups, worked the number of times "
                f"the row states, produce {produced} sts, but the pattern declares {row.declared_count}."
            ),
        ))
    return issues


def _partial_repeat(unit, post, ratio_overrides):
    """A trailing "then * to ** once" and what it is worth.

    Returns (post_without_it, produces, consumes, reason). The clause repeats
    the part of the unit BEFORE the ** marker -- a square motif's last side,
    worked without the corner that closes the other three. Nothing to do and
    no reason when the row has no such clause.

    Taken out of `post` here rather than taught to _zone_sum, because only
    this function can see the unit the segment lives in. Everywhere else the
    clause stays unresolved and abstains, which is the safe direction.
    """
    idx = next((i for i, c in enumerate(post) if c.clause_type == "repeat_partial"), None)
    if idx is None:
        return post, 0, 0, None
    times = post[idx].explicit_count
    rest = post[:idx] + post[idx + 1:]
    if times is None:
        return rest, 0, 0, f"'{post[idx].raw.strip()}' does not state how many times"
    mark = next((i for i, c in enumerate(unit) if c.raw.strip().startswith("**")), None)
    if mark is None:
        return rest, 0, 0, f"'{post[idx].raw.strip()}' refers to a ** marker the repeated unit does not have"
    seg_p, seg_c, seg_r = _zone_sum(unit[:mark], ratio_overrides=ratio_overrides)
    if seg_r:
        return rest, 0, 0, "; ".join(seg_r)
    return rest, seg_p * times, seg_c * times, None


def _check_repeat_group(row, clauses, opener_idx, closer_idx, in_count, in_label, ratio_overrides):
    pre, unit, post = clauses[:opener_idx], clauses[opener_idx:closer_idx], clauses[closer_idx + 1:]
    post, partial_p, partial_c, partial_r = _partial_repeat(unit, post, ratio_overrides)
    if partial_r:
        return [Issue(
            category="stitch_count", severity="warning", location=row.label,
            message=f"Cannot verify stitch-count math for {row.label}: {partial_r}.",
        )]
    pre_p, pre_c, pre_r = _zone_sum(pre, ratio_overrides=ratio_overrides)
    unit_p, unit_c, unit_r = _zone_sum(unit, ratio_overrides=ratio_overrides)
    post_p, post_c, post_r = _zone_sum(post, ratio_overrides=ratio_overrides)
    reasons = pre_r + unit_r + post_r

    if reasons:
        return [Issue(
            category="stitch_count", severity="warning", location=row.label,
            message=f"Cannot verify stitch-count math for {row.label}: {'; '.join(reasons)}.",
        )]

    if in_count is None:
        # Nothing to solve the repetition count FROM. If the row states it,
        # read it and check what the row produces against what it declares --
        # half the usual check, but the half that is still available.
        #
        # Deliberately a fallback and not the default: solving from the
        # previous row's count is stronger, because a solved count can
        # disagree with the stated one and that disagreement is itself the
        # finding. Reading the stated count can never notice a wrong stated
        # count. Only rows with no usable in-count at all take this path --
        # today, rounds worked into a ring or into chain spaces, where the
        # previous round's count is the wrong KIND of number.
        zones, zone_reason = _split_repeat_groups(clauses)
        stated = None
        if zones is not None:
            groups = [z for z in zones if z[0] == "group"]
            if len(groups) == 1:
                stated = groups[0][2]
        if stated is None or row.declared_count is None:
            return [Issue(
                category="stitch_count", severity="warning", location=row.label,
                message=(f"Cannot verify stitch-count math for {row.label}: no usable starting count from "
                         f"{in_label}" + (f", and {zone_reason}" if zone_reason else "") + "."),
            )]
        produced_stated = pre_p + stated * unit_p + post_p + partial_p
        if produced_stated != row.declared_count:
            return [Issue(
                category="stitch_count", severity="error", location=row.label,
                message=(
                    f"Stitch-count mismatch at {row.label}: worked the {stated} time(s) the row states, its "
                    f"stitches produce {produced_stated} sts, but the pattern declares {row.declared_count}."
                ),
            )]
        return []

    if unit_c == 0:
        return [Issue(
            category="stitch_count", severity="warning", location=row.label,
            message=f"Cannot verify stitch-count math for {row.label}: the repeated unit consumes 0 stitches per "
                     f"repeat, so the repeat count can't be solved from the previous row's count.",
        )]

    remainder = in_count - pre_c - post_c - partial_c
    if remainder < 0 or remainder % unit_c != 0:
        return [Issue(
            category="stitch_count", severity="error", location=row.label,
            message=(
                f"Stitch-count mismatch at {row.label}: starting from {in_label} ({in_count} sts), after the "
                f"non-repeated stitches ({pre_c + post_c} consumed) there are {remainder} stitches left for the "
                f"repeat, which doesn't divide evenly into the repeat unit ({unit_c} sts per repeat). The repeat "
                f"count for 'rep from *' can't be a whole number here."
            ),
        )]

    r = remainder // unit_c
    # The count the row STATES ("rep from * 9 more times" = 10 in all) is what
    # a maker follows, so a solved count that disagrees with it is a finding
    # even when the row's total still comes out right (the total is checked
    # below, separately). Until 2026-10-16 the stated count was never read on
    # this path: "24 more times" bumped to 25 on a sedge row still PASSed.
    stated_zones, _ = _split_repeat_groups(clauses)
    stated_groups = [z for z in (stated_zones or []) if z[0] == "group"]
    if len(stated_groups) == 1 and stated_groups[0][2] != r:
        stated_times = stated_groups[0][2]
        return [Issue(
            category="stitch_count", severity="error", location=row.label,
            message=(
                f"Repeat-count mismatch at {row.label}: the row says to work the repeat {stated_times} time(s) "
                f"in all ('{stated_times - 1} more'), but starting from {in_label} ({in_count} sts) it fits "
                f"exactly {r} time(s) ('{r - 1} more')."
            ),
        )]
    produced_total = pre_p + r * unit_p + post_p + partial_p
    if row.declared_count is not None and produced_total != row.declared_count:
        # Some stitches (e.g. moss/linen stitch) conventionally count their
        # chain-1 spaces as stitches toward the row total; most patterns'
        # turning chains don't. Try the alternate convention for chains
        # INSIDE the repeated unit before concluding it's a real mismatch.
        # The convention applies to every ch-1 the row actually works, not
        # just the ones inside the bracket: a colour change can unroll the
        # first repeat into the pre-zone, and its ch-1 is as much a stitch as
        # the ones that stayed in the unit. The row's own turning chain is the
        # single exception, and is dropped by position.
        pre_p_alt,  _, pre_r_alt  = _zone_sum(_without_turning_chain(pre), count_chains=True, ratio_overrides=ratio_overrides)
        unit_p_alt, _, unit_r_alt = _zone_sum(unit, count_chains=True, ratio_overrides=ratio_overrides)
        post_p_alt, _, post_r_alt = _zone_sum(_without_turning_chain(post), count_chains=True, ratio_overrides=ratio_overrides)
        if not (pre_r_alt or unit_r_alt or post_r_alt):
            produced_alt = pre_p_alt + r * unit_p_alt + post_p_alt + partial_p
            if produced_alt == row.declared_count:
                return []
        return [Issue(
            category="stitch_count", severity="error", location=row.label,
            message=(
                f"Stitch-count mismatch at {row.label}: starting from {in_label} ({in_count} sts), the repeat "
                f"resolves to {r} repetition(s), producing {produced_total} sts total, but the pattern declares "
                f"{row.declared_count} sts."
            ),
        )]
    return []


def _check_each_st(row, each_st, in_count, in_label, is_foundation_transition, ratio_overrides,
                    pre_consumes=0, pre_produces=0):
    produces = each_st.produces
    if produces is None and each_st.is_compound and each_st.stitch in ratio_overrides:
        produces = ratio_overrides[each_st.stitch]

    if produces is None:
        return [Issue(
            category="stitch_count", severity="warning", location=row.label,
            message=(
                f"Cannot verify stitch-count math for {row.label}: uses '{each_st.stitch}', which has no defined "
                f"consumes/produces ratio."
            ),
        )]

    if is_foundation_transition:
        # Ambiguous: "X in each st across" applied directly to a foundation
        # chain doesn't say which numbered chain to start in, so the number
        # of chains treated as a turning-chain equivalent is unknown.
        # Flagged here (and separately, for clarity, as a completeness
        # issue) rather than guessed at.
        return [Issue(
            category="stitch_count", severity="warning", location=row.label,
            message=(
                f"Cannot verify stitch-count math for {row.label}: the instruction works '{each_st.stitch} in "
                f"each st across' directly off the foundation chain ({in_count} ch) without stating which "
                f"numbered chain to start in (e.g. '2nd ch from hook'), so the number of chains used as a "
                f"turning-chain equivalent is unknown. Declared count: {row.declared_count} sts."
            ),
        )]

    remaining = (in_count - pre_consumes) if in_count is not None else None
    expected = (remaining * produces + pre_produces) if remaining is not None else None
    if expected is not None and row.declared_count is not None and expected != row.declared_count:
        detail = (
            f" ({pre_consumes} consumed by other clauses earlier in this row, {remaining} remaining)"
            if pre_consumes else ""
        )
        message = (
            f"Stitch-count mismatch at {row.label}: {in_label} has {in_count} sts{detail}; working "
            f"'{each_st.stitch}' across the remainder should produce {expected} sts total, but the pattern "
            f"declares {row.declared_count} sts."
        )
        return [Issue(category="stitch_count", severity="error", location=row.label, message=message)]
    return []


def _states_skip(clauses) -> bool:
    """The row says outright how many foundation chains it skips ("Skip the
    first chain / the first 2 chains from the hook (...)"). stitch_parser has
    already added that count to the clause's consumes when it isn't folded
    into a foundation_into_chain, so a row that states it and still accounts
    for too few chains is short, not ambiguous."""
    return any(c.clause_type == "skip_first_chains_from_hook" and c.explicit_count is not None
               for c in clauses)


def _check_flat_sequence(row, clauses, in_count, in_label, ratio_overrides, is_foundation_transition=False):
    p, c, reasons = _zone_sum(clauses, ratio_overrides=ratio_overrides)
    if reasons:
        return [Issue(
            category="stitch_count", severity="warning", location=row.label,
            message=f"Cannot verify stitch-count math for {row.label}: {'; '.join(reasons)}.",
        )]
    if in_count is not None and c != in_count:
        # Only when the row does NOT state its skip. A colourwork first row
        # ("Skip the first chain ... With Colour 2, 5 sc in next 5 chs; ...")
        # states it, so a shortfall there is a stitch missing from a run --
        # before this it came back as this warning, and a run one stitch
        # short passed the batch gate as REVIEW (loopdreams, 2026-09-27).
        if is_foundation_transition and c < in_count and not _states_skip(clauses):
            # Ambiguous, not wrong: this row's clauses consume fewer
            # stitches than the raw foundation chain, with no ordinal
            # "in Nth ch from hook" clause stating how many chains were
            # meant as a turning-chain equivalent. Real sample found
            # (shawl, Jul 8 batch): a triangle shawl's first row works
            # "2 SC in first st, SC in next st, 2 SC in last st" straight
            # off a Ch 4 foundation, consuming only 3 -- almost certainly
            # the standard "skip 1 as if it were a turning chain"
            # convention (matching the declared count exactly), but never
            # stated as such, so left unverifiable rather than assumed --
            # same posture as the analogous each_st-clause ambiguity above.
            return [Issue(
                category="stitch_count", severity="warning", location=row.label,
                message=(
                    f"Cannot verify stitch-count math for {row.label}: this row's stitches only account for "
                    f"{c} of the {in_count} foundation chain sts, with no ordinal clause (e.g. '2nd ch from "
                    f"hook') stating how many chains were meant as a turning-chain equivalent. Declared count: "
                    f"{row.declared_count} sts."
                ),
            )]
        stated = " (including the chains it says to skip)" if _states_skip(clauses) else ""
        return [Issue(
            category="stitch_count", severity="error", location=row.label,
            message=(
                f"Stitch-count mismatch at {row.label}: {in_label} has {in_count} sts, but the row's stitches"
                f"{stated} only account for {c} of them."
            ),
        )]
    if row.declared_count is not None and p != row.declared_count:
        # The moss/linen convention (chain-1 spaces count toward the row
        # total), tried before calling it a mismatch -- the same fallback the
        # repeat path takes. A coloured moss row whose colour changes every
        # repeat has no "rep from *" left at all: each run is written out once
        # ("ch 1, skip 1 st, sc in next st, changing to Colour 2 ..."), so it
        # arrives here and used to read short by one per run (vertical stripes
        # on a moss cardigan, loopdreams 2026-09-27: 15 of a correct 29).
        alt_p, _, alt_r = _zone_sum(_without_turning_chain(clauses), count_chains=True,
                                    ratio_overrides=ratio_overrides)
        if not alt_r and alt_p == row.declared_count:
            return []
        return [Issue(
            category="stitch_count", severity="error", location=row.label,
            message=(
                f"Stitch-count mismatch at {row.label}: the row's stitches produce {p} sts, but the pattern "
                f"declares {row.declared_count} sts."
            ),
        )]
    return []


def _check_foundation_into_chain(row, clause, foundation_chain, in_label):
    if foundation_chain is None:
        return [Issue(
            category="stitch_count", severity="warning", location=row.label,
            message=f"Cannot verify stitch-count math for {row.label}: no foundation chain count was found "
                     f"to check against.",
        )]
    skip = clause.explicit_count - 1  # "2nd ch from hook" -> skip 1, "4th" -> skip 3
    # When the skipped chains are themselves the row's first stitch, the row
    # ends up one stitch wider than it has chains to work into -- and the
    # foundation is written one chain shorter to match. Both halves come from
    # the same convention, so the arithmetic only balances if this is added
    # here (see StitchClause.chain_counts_as_stitch).
    expected = foundation_chain - skip + (1 if clause.chain_counts_as_stitch else 0)
    if row.declared_count is not None and expected != row.declared_count:
        return [Issue(
            category="stitch_count", severity="error", location=row.label,
            message=(
                f"Stitch-count mismatch at {row.label}: starting in the {clause.explicit_count}"
                f"{'st' if clause.explicit_count == 1 else 'nd' if clause.explicit_count == 2 else 'rd' if clause.explicit_count == 3 else 'th'} "
                f"chain from the hook on a {foundation_chain}-chain foundation should produce {expected} sts, "
                f"but the pattern declares {row.declared_count} sts."
            ),
        )]
    return []


def _check_gusset_transition(row, held_clause, bridge_clause, in_count, in_label):
    """A round that sets N stitches aside on a holder (held_aside) and
    bridges the gap with M chain stitches (bridge_chain), later folded back
    in by a round-completion clause. Real shape found on a real sample
    (mittens, Jul 7 batch, thumb gusset transition): "Sc in each st to the
    marked gusset sts. Place the next 10 sts on a holder... Ch 2 to bridge
    the gap, then sc in each remaining st around, working the last 2 sts of
    the round into the 2 ch just made."

    The row's two "each st ..." clauses (one stopping at the marker, one
    finishing the round) each cover an UNKNOWN, unstated number of
    stitches individually -- but their sum is always exactly
    (in_count - N), regardless of exactly where the split falls, since
    together they account for every non-held stitch in the round. Total
    produced = (in_count - N) [the two each-st clauses, both plain 1:1] +
    M [the bridge stitches folded in by the completion clause]. This is
    knowable and checked directly, without needing to know the split."""
    if in_count is None:
        return [Issue(
            category="stitch_count", severity="warning", location=row.label,
            message=f"Cannot verify stitch-count math for {row.label}: no usable starting count from {in_label}.",
        )]
    held = held_clause.explicit_count
    bridge = bridge_clause.explicit_count
    if held is None or bridge is None:
        return [Issue(
            category="stitch_count", severity="warning", location=row.label,
            message=f"Cannot verify stitch-count math for {row.label}: held-aside or bridge-chain count not "
                     f"stated as a number.",
        )]
    expected = in_count - held + bridge
    if row.declared_count is not None and expected != row.declared_count:
        return [Issue(
            category="stitch_count", severity="error", location=row.label,
            message=(
                f"Stitch-count mismatch at {row.label}: starting from {in_label} ({in_count} sts), setting "
                f"aside {held} st(s) and bridging with {bridge} chain st(s) should produce {expected} sts, but "
                f"the pattern declares {row.declared_count} sts."
            ),
        )]
    return []


# ----------------------------------------------------------------------
# LoopDreams' cornered flat border (Square Coaster edge finishes)
# ----------------------------------------------------------------------
#
# One round worked around a flat body: a corner, the top edge (the last row's
# sts), a corner, a side (the row-ends), and so on round, closing in the
# corner it began in (loopdreams builders.ts buildSquareCoasterBorderRow).
# The round's total is knowable: corners, plus each edge's sts, which plain,
# ribbed, crab-stitch and picot work 1 to 1 into the W - 2 sts (W = the last
# row's count) or R - 2 row-ends (R = body rows) between corners, and shell and
# scallop spell out as bracket repeats ("[sc in next row-end, skip next
# row-end, 7 dc in next row-end (shell made)] 3 times"). Picots are not sts.
#
# A flat edge's stitch tops are checked too: it must use exactly its W - 2.
# A side edge's row-ends are not. On a side whose repeat is "anchor, cluster"
# the generator opens with a bare cluster and fits one more element than
# R - 2 row-ends hold (squareCoasterSideClause's boost), because a real
# coaster crocheted that way left a gap without it (2026-08-06, 08-17); why
# it fits was never settled. Row-end placement is the maker's call there, so
# only the total is asserted.
#
# Matched on the generator's own wording only. Any part not recognised returns
# None and _check_border carries on as before: an unrecognised border is never
# guessed at (feedback: parse only what is knowable).

_FB_ST = r"(?:reverse sc|sc)"
_FB_START = re.compile(rf"\b\d+ {_FB_ST} in same corner st \(first corner begun\)")
_FB_END = re.compile(r"\.\s*Join with sl st to first\b")
_FB_OPEN_CORNER = re.compile(rf"^(\d+) {_FB_ST} in same corner st \(first corner begun\)$")
_FB_CORNER = re.compile(rf"^(\d+) {_FB_ST} in corner st$")
_FB_CLOSE_CORNER = re.compile(rf"^{_FB_ST} in same corner st as the beginning \(first corner completed\)$")
_FB_PICOT = r"(?: with \(ch 3, sl st in 3rd ch from hook\) after every \d+(?:st|nd|rd|th) " + _FB_ST + r" \(picot made\))?"
_FB_FLAT_EACH = re.compile(rf"^{_FB_ST}(?: in the back loop only of| in) each st across flat edge{_FB_PICOT}(?: to the next corner st)?$")
# Moss and linen edges count their ch-1 sps as they do their sc.
_FB_FLAT_SPACES = re.compile(r"^(?:reverse sc|sc) in each sc and in each ch-1 sp across flat edge to the next corner st$")
# A flat piece's second flat edge is its foundation chain (loopdreams
# foundationEdgeClause).
_FB_FOUNDATION = "working along the foundation chain"
_FB_FOUNDATION_EACH = re.compile(
    rf"^{_FB_ST} in the free loop (at the base of each st|of each chain) to the next corner st$")
_FB_SIDE_EACH = re.compile(
    rf"^working 1 {_FB_ST} per row-end along side edge(?: \(row-ends have no back loop\))?{_FB_PICOT}(?: to the next corner st)?$")
# A side of taller rows states its own total ("about 76 sc evenly along body
# (about 2 in each row-end)"); one that crosses post-stitch ribbing at both ends
# (loopdreams buildPostRibbedBorderRow) names each stretch.
_FB_SIDE_EVENLY = re.compile(
    rf"^(?:working )?about (\d+) {_FB_ST} evenly along (?:side edge|ribbing|body)"
    r"(?: \([^()]*\)| at the same rate)?( to the next corner st)?$")
_FB_SC_ROW_END = re.compile(rf"^1 {_FB_ST} in end of (?:next )?sc row$")
_FB_RIB_SIDE = ("working along long side, skipping the end of the outermost ribbing row at each end "
                "(the corners cover them): ")
_FB_SIDE_SKIP_ENDS = "skipping the row-ends of the first and last rows (the corners cover them)"
_FB_TO_CORNER = "to the next corner st"
_FB_SINGLE = re.compile(r"^(?:1 )?(sc|sl st|reverse sc) in next (st|row-end)$")
_FB_EACH_OF = re.compile(rf"^(?:1 )?{_FB_ST} in each of next (\d+) (sts|row-ends)$")
_FB_SKIP = re.compile(r"^skip next (st|row-end)$")
_FB_CLUSTER = re.compile(r"^(\d+) dc in next (st|row-end) \((?:shell|scallop) made\)$")
_FB_GROUP = re.compile(r"^\[(.+)\] (\d+) times?$")


def _split_commas(text):
    """Top-level ", " split that leaves [...] and (...) whole."""
    parts, depth, cur = [], 0, ""
    for ch in text:
        if ch in "[(":
            depth += 1
        elif ch in "])":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur.strip())
    return parts


def _fb_unit(tok):
    """(produces, consumes, kind) for one stitch instruction, or None."""
    m = _FB_SINGLE.match(tok)
    if m:
        return 1, 1, m.group(2)
    m = _FB_EACH_OF.match(tok)
    if m:
        n = int(m.group(1))
        return n, n, "st" if m.group(2) == "sts" else "row-end"
    m = _FB_SKIP.match(tok)
    if m:
        return 0, 1, m.group(1)
    m = _FB_CLUSTER.match(tok)
    if m:
        return int(m.group(1)), 1, m.group(2)
    return None


def _check_flat_corner_border(row, body_width, total_rows):
    """Issues for a recognised cornered flat border, or None to fall back."""
    text = row.raw_text
    start, end = _FB_START.search(text), _FB_END.search(text)
    if not start or not end or end.start() <= start.start() or not body_width or not total_rows:
        return None
    edges = []          # one {kind: consumed} per edge, between corners
    produced = 0
    cur = None
    opened = closed = False
    expect_side_tail = on_foundation = False
    for tok in _split_commas(text[start.start():end.start()].replace(_FB_RIB_SIDE, "")):
        if tok == _FB_TO_CORNER:
            continue
        if tok == _FB_SIDE_SKIP_ENDS:
            if not expect_side_tail:
                return None
            expect_side_tail = False
            continue
        if expect_side_tail:
            return None
        m = _FB_OPEN_CORNER.match(tok)
        if m and not opened:
            opened, produced, cur = True, produced + int(m.group(1)), {}
            continue
        if not opened or closed:
            return None
        m = _FB_CORNER.match(tok)
        if m:
            edges.append(cur)
            produced, cur = produced + int(m.group(1)), {}
            continue
        if _FB_CLOSE_CORNER.match(tok):
            edges.append(cur)
            produced, closed, cur = produced + 1, True, None
            continue
        if _FB_FLAT_EACH.match(tok) or _FB_FLAT_SPACES.match(tok):
            produced += body_width - 2
            cur["st"] = cur.get("st", 0) + body_width - 2
            continue
        if tok == _FB_FOUNDATION:
            on_foundation = True
            continue
        m = _FB_FOUNDATION_EACH.match(tok)
        if m and on_foundation:
            # Sedge's Ch N starts N sts on N - 1 chains, so its edge has one
            # fewer to work between the corners than its last row.
            on_foundation = False
            n = body_width - (3 if m.group(1) == "of each chain" else 2)
            produced += n
            cur["st"] = cur.get("st", 0) + body_width - 2
            continue
        if _FB_SIDE_EACH.match(tok):
            produced += total_rows - 2
            cur["row-end"] = cur.get("row-end", 0) + total_rows - 2
            expect_side_tail = True
            continue
        m = _FB_SIDE_EVENLY.match(tok)
        if m:
            produced += int(m.group(1))
            cur["row-end"] = cur.get("row-end", 0) + int(m.group(1))
            expect_side_tail = bool(m.group(2)) and "along ribbing" not in tok
            continue
        if _FB_SC_ROW_END.match(tok):
            produced += 1
            cur["row-end"] = cur.get("row-end", 0) + 1
            continue
        g = _FB_GROUP.match(tok)
        units = [_fb_unit(t) for t in _split_commas(g.group(1))] if g else [_fb_unit(tok)]
        if any(u is None for u in units):
            return None
        times = int(g.group(2)) if g else 1
        for p, c, kind in units:
            produced += p * times
            cur[kind] = cur.get(kind, 0) + c * times
    if not closed or expect_side_tail or on_foundation or len(edges) != 4 or any(len(e) != 1 for e in edges):
        return None
    kinds = [next(iter(e)) for e in edges]
    if kinds != ["st", "row-end", "st", "row-end"]:
        return None

    issues = []
    for i, e in enumerate(edges, 1):
        used = e.get("st")
        if used is not None and used != body_width - 2:
            issues.append(Issue(
                category="stitch_count", severity="error", location="Border",
                message=(
                    f"Border edge {i} works into {used} sts, but the last row's {body_width} sts leave "
                    f"{body_width - 2} between its corners."
                ),
            ))
    if row.declared_count is not None and produced != row.declared_count:
        issues.append(Issue(
            category="stitch_count", severity="error", location="Border",
            message=(
                f"Border stitch-count mismatch: its corners and edges make {produced} sts, but the pattern "
                f"declares {row.declared_count} sts."
            ),
        ))
    return issues


def _check_border(row, body_width, total_rows, ratio_overrides, end_prep_rows=0, unread_after_body=0):
    corner_border = None if unread_after_body else _check_flat_corner_border(
        row, body_width, total_rows + end_prep_rows if total_rows else total_rows)
    if corner_border is not None:
        return corner_border
    issues = []
    bracket_groups = [c for c in row.clauses if c.clause_type == "bracket_group"]

    if bracket_groups:
        grand_total = 0
        problems = []
        for g in bracket_groups:
            if g.explicit_count is None:
                problems.append(f"could not resolve the repeat count for '{g.raw}'")
                continue
            val, unresolved = _bracket_group_value(g, body_width, total_rows, ratio_overrides)
            if unresolved:
                problems.append(f"could not fully resolve '{g.raw}' ({'; '.join(unresolved)})")
                continue
            grand_total += val * g.explicit_count

        if problems:
            issues.append(Issue(
                category="stitch_count", severity="warning", location="Border",
                message=f"Cannot fully verify border stitch count: {'; '.join(problems)}.",
            ))
        elif row.declared_count is not None and grand_total != row.declared_count:
            issues.append(Issue(
                category="stitch_count", severity="error", location="Border",
                message=(
                    f"Border stitch-count mismatch: working through the border's repeat groups gives "
                    f"{grand_total} sts, but the pattern declares {row.declared_count} sts."
                ),
            ))
    else:
        has_repeat_close = any(c.clause_type == "repeat_close" for c in row.clauses)
        has_side_edge_rule = any(c.clause_type == "side_edge_rule" for c in row.clauses)
        if has_repeat_close and has_side_edge_rule:
            issues.append(Issue(
                category="stitch_count", severity="warning", location="Border",
                message=(
                    "Border stitch count cannot be automatically verified: the instruction combines an "
                    "unstated-multiplier repeat group with a separate additive rule for side-edge stitches, "
                    "and never states how many corners the repeat runs around. Declared total "
                    f"({row.declared_count} sts) could not be independently confirmed."
                ),
            ))

    if row.declared_count_is_approx:
        issues.append(Issue(
            category="completeness", severity="warning", location="Border",
            message=(
                f"Final border stitch count is given as approximate ('~{row.declared_count} sts'). A border "
                f"stitch count built from fixed row counts and a fixed stitch count per row is a deterministic "
                f"value, not an approximation -- stating it as '~N' makes it impossible to tell whether a real "
                f"miscount is hiding behind the approximation. Recommend an exact count."
            ),
        ))

    return issues


def _bracket_group_value(group, body_width, total_rows, ratio_overrides):
    total = 0
    unresolved = []
    for c in group.sub_clauses:
        if c.clause_type in _NO_OP_TYPES or c.clause_type == "repeat_close":
            continue
        if c.clause_type == "corner":
            if c.produces is None:
                unresolved.append(c.raw)
            else:
                total += c.produces
        elif c.clause_type in ("each_st_across", "each_st_around"):
            produces = c.produces
            if produces is None and c.is_compound and c.stitch in ratio_overrides:
                produces = ratio_overrides[c.stitch]
            if produces is None or body_width is None:
                unresolved.append(c.raw)
            else:
                total += produces * body_width
        elif c.clause_type == "side_edge_rule":
            if total_rows is None or not total_rows:
                unresolved.append(c.raw)
            else:
                total += (c.explicit_count or 0) * total_rows
        elif c.clause_type == "unknown":
            unresolved.append(c.raw)
        elif c.produces is not None:
            total += c.produces
        elif c.is_compound and c.stitch in ratio_overrides:
            total += ratio_overrides[c.stitch]
        else:
            unresolved.append(c.raw)
    return total, unresolved


# ----------------------------------------------------------------------
# De-duplication of repeated identical warnings
# ----------------------------------------------------------------------

def _dedupe_repeated_warnings(issues: list) -> list:
    """Collapse stitch-count warnings that share the exact same underlying
    reason across _DEDUPE_THRESHOLD+ rows into a single combined issue
    naming all affected rows, instead of repeating the identical
    explanation once per row. This never changes WHAT was detected (every
    affected row is still named, in the combined issue's message) -- it
    only changes how many times the same sentence is printed."""
    groups = defaultdict(list)
    passthrough = []
    for issue in issues:
        if (issue.category == "stitch_count" and issue.severity == "warning"
                and issue.message.startswith(_DEDUPE_PREFIX)):
            rest = issue.message[len(_DEDUPE_PREFIX):]
            _label_part, _, reason = rest.partition(": ")
            groups[reason].append(issue)
        else:
            passthrough.append(issue)

    deduped = list(passthrough)
    for reason, entries in groups.items():
        if len(entries) < _DEDUPE_THRESHOLD:
            deduped.extend(entries)
            continue
        locations = [e.location for e in entries]
        deduped.append(Issue(
            category="stitch_count", severity="warning",
            location=f"{locations[0]}\u2013{locations[-1]} ({len(locations)} rows)",
            message=(
                f"Cannot verify stitch-count math for {len(locations)} rows ({', '.join(locations)}): {reason} "
                f"This exact reason recurs identically across all {len(locations)} of them, so it's reported "
                f"once here instead of once per row."
            ),
        ))
    return deduped
