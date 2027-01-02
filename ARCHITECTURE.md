# LoopDreams pattern QA tool — architecture & decisions log

Keep this file updated as we make decisions. Drop it in the project's
knowledge files so any new chat in this project has it, even without
conversation memory.

## The crochet conventions this tool checks against

The house rules LoopDreams patterns follow (turning chains, what a count means
for a joined cluster vs a group of separate stitches, inline how-tos, colour,
paired pieces) are written down once, in the app repo:
[`loopdreams/docs/crochet-conventions.md`](https://github.com/rinahayashi01-dev/loopdreams/blob/main/docs/crochet-conventions.md) (sibling checkout:
`../loopdreams/docs/crochet-conventions.md`).

**Link to it; don't restate it here.** The conventions start in the generator
(e.g. loopdreams #473 → this repo's #41), and a second copy is how two
definitions drift apart. If this tool's model of a convention disagrees with
that file, one of them is wrong. Find out which before changing either.

## What this tool does
Automatically QA-checks AI-generated crochet patterns (PDF or Word) before
they go to testers/customers. Three check categories:
1. **Stitch-count math** — do round/row counts add up given the stated inc/dec?
2. **Terminology consistency** — does the pattern stick to its declared US/UK convention?
3. **Completeness** — missing turning chains, ambiguous repeats, undefined
   abbreviations, missing gauge/yarn/hook info, missing finishing steps.

## Decisions made so far
- **Language/stack**: Python. `python-docx` for Word, `pdfplumber` for native
  PDF text, `pdf2image` + `pytesseract` (+ system `tesseract`) for OCR fallback
  on scanned/image-based PDF pages. All confirmed available in the build
  environment already — no new installs needed.
- **Stitch-count parsing**: stitch-by-stitch, not just keyword/delta sanity
  checks. Each clause in a round ("sc in next 3", "2 sc in next st", "inc",
  "dec", "skip 2") is tokenized into an exact consumes/produces count.
- **Unstated repeat counts are solved algebraically, not guessed.** When a
  round uses "*...* repeat from * around" or "sc in each st around" with no
  explicit number, the checker solves for the repeat multiplier using the
  previous round's count and/or this round's declared count, then
  cross-checks both. If the multiplier doesn't come out to a clean
  non-negative integer, or the two equations disagree, that's reported as a
  real stitch-count error — not silently passed or guessed at. If 2+
  unstated repeats appear in one round, it's flagged as unverifiable rather
  than guessed.
- **Terminology check only treats genuinely unambiguous abbreviations as
  proof of US vs UK convention**: `sc`, `hdc`, `sc2tog`, `hdc2tog` (US-only)
  and `htr`, `ttr`, `htr2tog`, `dtr2tog` (UK-only). Bare `dc`, `tr`, `dtr`,
  `dc2tog`, `tr2tog` exist in both systems with different meanings and are
  deliberately NOT used as standalone proof of mixing — see
  `abbreviations.py` docstring. This avoids false positives at the cost of
  not catching every possible mixing case; revisit if that gap matters in
  practice.
- **Run mode**: CLI now (`python -m loopdreams_qa.cli path/to/pattern.docx`),
  one file at a time. A batch wrapper looping over a folder is the planned
  next step, built on top of the same `cli.run()` function so nothing in the
  core pipeline needs to change for it.

## Current scope / known limitations (V1)
- Only one repeat group (`*...*` or `[...]`) is parsed per round/row. A
  second one in the same round is flagged as unsupported rather than guessed.
- No nested repeat groups.
- Chain stitches never count toward the stitch total, even in patterns that
  count chain spaces (e.g. some granny-square styles). Could cause false
  positives there — revisit if it comes up.
- "Missing turning chain" detection is a light heuristic (row-based pattern +
  tall stitch + no leading `ch N`) — flagged as a warning, not an error,
  since standing stitches and other techniques are legitimate exceptions.
- Section detection (materials/gauge/abbreviations/instructions/finishing)
  relies on the document having a line that's basically just that heading.
  LoopDreams output should be consistent enough for this, but worth
  revisiting once we see real generated output.
- Abbreviation-key parsing handles `abbr - definition` / `abbr: definition` /
  `abbr = definition` style lines, comma-separated or one per line.
- **Custom compound-stitch tokens (added batch six) assume the Abbreviations
  section appears before Pattern Steps/Finishing in the document** — true
  in every real sample seen so far, and `parse()` processes sections in
  document order, so `pattern.abbreviation_key` is already populated by the
  time instructions/finishing are tokenized. If a future sample ever
  declares abbreviations after the rows that use them, those custom tokens
  would silently fall back to unrecognized rather than being picked up —
  revisit if that ordering shows up in practice.

## Project layout
```
loopdreams_qa/
  abbreviations.py      US/UK term tables + per-stitch consumes/produces math
  models.py              Pattern / Section / RoundRow / StitchClause / Issue dataclasses
  stitch_parser.py        Tokenizes one round/row's text into clauses
  pattern_parser.py        Raw text -> sections, abbreviation key, declared system, rounds
  extraction.py             PDF/docx -> raw text, with OCR fallback for scanned PDF pages
  report.py                  Pattern + issues -> JSON-able report / human-readable text
  cli.py                      Entry point: extract -> parse -> check -> report
  from_pattern_json.py         Entry point for the sibling loopdreams repo's batch-test.ts:
                                 JSON (stdin) -> raw text -> parse -> check -> report (stdout)
  checks/
    stitch_count.py            The round-by-round algebra solver
    terminology.py              US/UK consistency check
    completeness.py             Missing sections / undefined abbrs / unclear repeats / etc.
  tests/
    test_pipeline.py             Regression tests (run: python -m unittest discover -s tests)
  .github/
    workflows/tests.yml          Runs every test on pull requests and on main
    run_tests.py                 Fails if a test goes missing or is skipped unannounced
  requirements-test.in, .txt     What the tests need, and the exact locked versions
```

## Next steps (not yet built)
- Batch wrapper over a folder of patterns, reusing `cli.run()`.
- Decide on output format for batch runs (one JSON per file? one combined
  CSV/spreadsheet for a tester to skim?).

## Real LoopDreams sample validated against (Jun 26, 2026)
First real generated output seen: `loopdreams-scarf-jun-26.pdf` (a 2-color
shell-stitch scarf with a sc border). Ran the full pipeline against it
end-to-end successfully. Findings:

- **Code itself does not persist between chats** — only this file does (it's
  in the project's knowledge files). Each new chat that needs to actually
  run the tool has to rebuild `loopdreams_qa/` from this spec first. Worth
  exporting the working tree as a zip from any session where it's in good
  shape, so a future chat can restore it instead of rewriting from scratch.
- **New extraction-format wrinkles confirmed working**: abbreviation key
  using `·` (middot) as the entry separator instead of commas; en-dash row
  ranges (`Rows 1–198:`); em-dash before a color name (`With Colour A —
  Honey:`); PDF page header/footer noise (timestamp+filename, URL+page
  number) from a web-exported PDF, now stripped before parsing.
- **Gap found — compound/decorative stitches**: the existing abbreviation
  model only had fixed consumes/produces ratios for simple stitches
  (sc/hdc/dc/tr/inc/dec/etc.). Real output used `sh st = shell stitch` —
  defined as a *name* in the abbreviation key, but the construction (how
  many stitches per shell, stitches skipped) was never given anywhere, so
  no consumes/produces ratio could exist for it at all. Added a distinct
  "compound stitch" concept (`COMPOUND_STITCH_WORDS` in `abbreviations.py`):
  these stitches can only be checked if the pattern itself states the
  construction (detected heuristically by checking whether the
  abbreviation's definition text contains a digit). If not, every row using
  that stitch is flagged unverifiable (stitch-count, warning) AND a
  completeness error is raised naming the missing construction — this is a
  more specific, more useful flag than a generic "undefined abbreviation"
  would have been, since the abbreviation key technically does have an
  entry for it.
- **Gap found — composite border/repeat structures**: real border
  instructions combined a `*...* rep from * around` group with a *separate*
  additive rule stated outside the asterisks ("working 1 sc per row-end
  along each side edge"), and never stated the number of corners the repeat
  travels around. This is one step beyond the single-clean-repeat-group
  algebra solver in V1's design — solving it would require assuming a
  corner count (4) that isn't actually in the text, which the project's
  stated philosophy explicitly rules out (no guessing). Resolved by treating
  "repeat group + separate additive rule, with an unstated multiplier" as
  its own unverifiable case, distinct from the plain unsolvable-multiplier
  case already covered. Still V1 scope — not solved, correctly flagged.
- **Gap found — approximate final counts**: the sample stated its border
  count as `(~876 sts)` even though the count is fully determined by
  fixed row counts and a fixed per-row stitch count (and in this case the
  natural hand-computation matches 876 exactly — the `~` adds false
  uncertainty rather than reflecting real uncertainty). Added a
  completeness check flagging `~`/`approx` notation on any final declared
  count as worth a clarity nit, since it can mask a real miscount.
- **Turning-chain heuristic note**: this sample puts `ch 3, turn` at the
  *end* of each row rather than the start. Confirmed this should NOT be
  flagged as a missing turning chain — it's a legitimate, if less common,
  phrasing convention. The "missing turning chain" heuristic needs to check
  for a chain anywhere in the row text near a turn, not just a leading
  `ch N`, or it would false-positive on patterns written this way.
- **Not yet encoded as an automated check, flagged manually this round**:
  this sample's row count (198 rows + 198 rows = 396 rows total before the
  border) is an unusually large, suspiciously exact 50/50 split for a
  scarf. Plausible (≈72 in at this gauge) but exactly the shape of an AI
  generation duplication artifact. Didn't bake a "suspiciously round
  row-count split" heuristic into the checker since it doesn't cleanly fit
  any of the three documented check categories and risks being a pure
  guess — flagged conversationally instead. Revisit if this pattern (heh)
  recurs across more real samples.

## Second real-sample batch (Jun 27, 2026) — 7 patterns: sc, hdc, dc, moss,
## sedge, shell, waffle
Much richer real output than the first sample. Required substantial parser
work; all of it now built and passing against this batch.

- **New section type**: LoopDreams output now includes a `STITCH GUIDE`
  section (between Materials and Abbreviations) with prose + a worked
  example for the pattern's named stitch, sometimes including a `Stitch
  multiple: ...` line. Added `"stitch guide"` to `SECTION_HEADERS`. Not
  deeply parsed yet (no construction-extraction from its prose) because
  this batch's body rows all spell out literal stitch components directly
  (e.g. `(sc, hdc, dc) in next st`) rather than hiding behind an
  unexplained compound abbreviation like Jun 26's `sh st` — so the existing
  per-component math already covers it. Revisit if a future sample names a
  compound stitch in the body *without* spelling out components, the way
  Jun 26's shell stitch did.
- **`Foundation:` vs `Foundation chain:`** — both spellings now seen in the
  wild; marker regex broadened to accept either.
- **"Repeat Row(s) P[-Q]." shorthand**: rows are now frequently written as
  `Rows 3–88: Repeat Row 2.` with no restated stitch count at all. These
  never match the normal counted-row regex (no trailing `(N sts)`), so they
  need their own regex pass or they silently vanish from the parsed
  pattern. Added one. These rows aren't independently re-verified (the
  referenced row already was, the first time its text appeared) — they're
  used only for row-numbering continuity and total-row-count bookkeeping
  (e.g. for border math that depends on total row count).
- **Regex bug found and fixed**: the original counted-row regex's lazy
  `(.*?)` had no guard against crossing into the *next* `Rows? N:` marker,
  so when scanning hit a bare "Repeat Row" line (no count of its own), it
  would skip straight past it and silently attach a *later* row's declared
  count to the wrong row label. Fixed with a negative-lookahead guard so
  the lazy match can never cross a row marker. (This was a real bug, not a
  pattern defect — worth remembering if row parsing ever looks subtly
  wrong again.)
- **New border notation — and it's fully solvable**: this batch's border is
  `[3 sc in corner, sc in each st across flat edge] twice (top and bottom
  edges), [3 sc in corner, working 1 sc per row-end along side edge] twice
  (left and right edges)`. Unlike Jun 26's `*...* rep from * around` (
  unstated multiplier, flagged unverifiable), this states its multiplier
  explicitly (`twice`) and cleanly separates the two edge types. Added
  bracket-group parsing (`[...]  <multiplier>`) with a small word-to-number
  table (`once`/`twice`/`N times`). Border math now verifies exactly
  against the declared count on all 7 samples — first real win for a fully
  *confirmed* (not just "not disproven") stitch count.
- **New clause shapes added to the tokenizer**: parenthesized multi-stitch
  clusters sharing one target spot (`(sc, hdc, dc) in next st`); a leading-
  count version of the same (`5 dc in next st`, `2 dc in first sc`);
  generic single-instance positional clauses (`sc in first st`, `dc in top
  of ch`); post-stitch clauses (`fpdc around next st` / `around next 2
  sts`); a counted turning chain (`Ch 2 (counts as dc)` — produces 1,
  unlike a plain chain); `skip first st` (no explicit number). Also had to
  paren-protect the comma split in the tokenizer itself, since a naive
  split was tearing `(sc, hdc, dc) in next st` apart at the internal
  commas.
- **Gap found — chain-counting convention varies by stitch**: moss/linen
  stitch (`sc, *ch 1, skip 1 st, sc in next st; rep*`) declares a stitch
  count that **includes** its ch-1 spaces as counted stitches, unlike every
  other chain in this corpus (turning chains, which never count). This is
  exactly the ambiguity flagged as a known limitation after the first
  sample ("chain stitches never count... could cause false positives
  there"). Resolved by trying both conventions when a repeat unit's
  produced-count doesn't match the declared count: chains outside a repeat
  unit (PRE/POST zones, i.e. turning chains) still never count; a chain
  *inside* a repeat unit gets a second look counted as a real stitch
  before the mismatch is reported as an error. Avoids hardcoding either
  convention globally.
- **Gap found — positional "landmark" references don't fit the simple
  consumes model**: shell stitch's `sc in the centre dc of the next shell`
  names one specific stitch (the 3rd of 5 dc) inside a multi-stitch group,
  implicitly passing over the rest of that group without ever saying
  "skip" — completely unambiguous to a human crocheter, but the true
  number of previous-row stitches it passes over depends on the named
  group's width (5, in this case), which isn't reliably inferable from
  text alone. Modeling this as "consumes 1" produced a confident but wrong
  stitch-count *error* on a totally valid, idiomatic pattern — a real
  false positive, caught by hand-checking the math before trusting the
  tool's first answer. Fixed by leaving `consumes` unset (unverifiable) for
  this clause shape rather than guessing 1. Flags as a warning instead of
  a (wrong) error. This is the kind of mistake that matters most to avoid,
  since a QA tool that cries wolf on valid patterns gets ignored on real
  ones.
- **Gap found — row-numbering gaps**: both the shell and waffle samples
  jump straight from `Rows 90–178: ... Repeat Rows 2–3.` to `Row 180:`,
  never writing Row 179 at all. Added a generic row-coverage gap check
  (sorts all body rows by row number, flags any break in the sequence).
  Caught real, identical bugs in two independently-generated samples — same
  underlying generation defect, not a one-off.
- **Gap found — missing fasten-off before the border**: the sc/hdc/dc
  tutorial samples never include a "fasten off" instruction anywhere in
  the body, even though the border re-joins with a fresh strand. Added a
  check: if no row anywhere in the body has a fasten-off clause, flag it.
- **Gap found — duplicated/contradictory turning chain**: sc/hdc/dc's
  colour-join row (e.g. `DC in each st across, ch 3, turn.. At end of this
  row, join Colour B — Moss. Ch 1, turn.`) keeps the row's own template
  ending (`ch 3, turn`) *and* appends a second, different chain+turn for
  the colour join — two separate turning instructions in one row, leaving
  it unclear which is real. (The other 5 samples in this batch don't have
  this bug — their colour-join row replaces the row's normal ending rather
  than keeping both, so this is specific to how sc/hdc/dc's join-row was
  generated, not a universal LoopDreams behavior.) Added a check counting
  `turn` clauses per row; >1 is flagged.
- **Gap found — ambiguous foundation row**: sc/hdc/dc's Row 1 says `SC/HDC/
  DC in each st across` directly off the foundation chain, never stating
  which numbered chain to start in (the other 5 samples explicitly say
  "in 2nd ch from hook" or similar). The stated counts are numerically
  consistent with the standard skip-N-for-turning-chain convention, but
  since the row never actually says so, scaling the foundation chain count
  1:1 to verify it would risk a confident wrong answer (or right answer
  for the wrong reason). Now treated as a dedicated unverifiable case
  (distinct from a normal row-to-row each-st-across check, which still
  verifies normally) plus a completeness clarity flag.
- **Confirmed clean**: terminology checking stayed correct across all 7 (no
  false positives) even with the new `fpdc` stitch and the unusual `sh
  st`-free, components-spelled-out style of sedge/shell.

## Third real-sample batch (Jun 28, 2026) — 3 patterns: tote bag (dc, hdc, sc)
First sample with a second component (handles) and no border. All FAIL on
the same two issues; everything else (panel rows, handle chain math) checks
out cleanly once a couple of new format wrinkles were handled.

- **New noise pattern — duplicated stitch-count annotation**: this batch
  states its count twice in a row, e.g. `(70 sts) (70 sts)`, and for the
  colour-join row the two occurrences aren't even adjacent —
  `... (70 sts). At end of this row, join Colour B — Moss. ch 1, turn.
  (70 sts)`. The counted-row regex's guarded-lazy match was stopping at
  the *first* occurrence, which truncated the colour-join row's text
  before its own `ch 1, turn` was even captured (silently hiding a real
  duplicate-turn case from the row-content the checker could see). Fixed
  by making that capture group greedy instead of lazy (still bounded by
  the existing "don't cross another `Row N:` marker" guard), so it now
  grabs the *last* `(N sts)` before the next row marker rather than the
  first.
- **New construction type — a second component embedded in the row
  sequence**: this pattern has no `Finishing` section at all. Instead,
  assembly instructions and a "Handles (make 2)" sub-pattern are given
  literal `Row 81:` / `Row 82:` labels, continuing the main panel's row
  numbering, each with a bogus/unrelated declared stitch count tacked on.
  `_check_finishing_present` already correctly flags the missing Finishing
  section (as an error), but that alone doesn't capture *why* — added a
  new check, `_check_non_stitch_rows`, that flags any numbered row whose
  text contains zero recognizable stitch clauses (only chains/turns/
  unrecognized text): a strong signal the "row" isn't actually a stitch
  row. Caught both Row 81 (assembly) and would have caught Row 82 too, if
  Row 82 hadn't also contained genuinely parseable stitch content (next
  point).
- **Real bug found and fixed — a second component's own foundation chain
  was checked against the wrong row's count**: Row 82 ("Handles (make 2):
  Ch 53. DC in 4th ch from hook and each ch across...") starts a *brand
  new* foundation chain mid-row, unrelated to the main panel's running
  stitch count (70). The checker was naively using the previous row's
  declared count (70) as the "foundation chain" input for this row's
  `foundation_into_chain` math, which would have produced a confidently
  *wrong* error (70 − 3 = 67 ≠ declared 50, when the real chain stated
  right there in the row, 53, gives exactly 53 − 3 = 50). Fixed by
  detecting an inline `chain` clause earlier in the *same* row and using
  *that* count instead of the cross-row running total when one is present.
  All three samples' handle math (53→50 dc, 52→50 hdc, 51→50 sc) now
  verifies correctly and silently.
- **Parser robustness fix**: added `:` to the paren-protected clause
  splitter. Labels like `Handles (make 2):` and `Assembly:` were gluing
  onto the instruction text that followed them (e.g. `"Handles (make 2):
  Ch 53"` as one unsplittable blob), which would have hidden the handle's
  otherwise-correct chain math entirely.
- **Minor wording tolerance**: the handle instruction says "and **each** ch
  across" (missing "in") instead of "and **in** each ch across" used
  everywhere else. Treated as harmless phrasing variance, not a real
  ambiguity (unlike the Row-1-without-an-ordinal case) — made "in"
  optional in that one spot rather than flagging it.
- **Retroactive win**: re-running the now-more-rigorous checks against the
  Jun 26 and Jun 27 samples picked up two more real, previously-missed
  issues on the Jun 26 sample alone (no `fasten off` before its border;
  Row 1's `sh st in each st across` is *also* ambiguous about which
  chain to start in, on top of the already-flagged undefined
  construction) — confirms the new completeness checks generalize rather
  than being overfit to one sample.
- **All 3 patterns: FAIL**, on the same two issues — missing Finishing
  section / non-stitch rows 81-82, and a duplicated-turn-chain on each
  pattern's colour-join row (Row 39, same root cause as the Jun 27 sc/hdc/
  dc tutorial samples: template splicing keeps the row's own ending chain
  *and* appends a second one for the colour join).
- Foundation-row ambiguity (Row 1, no stated chain ordinal) does **not**
  recur here — all three give the ordinal explicitly ("2nd"/"3rd"/"4th ch
  from hook"), unlike the Jun 27 sc/hdc/dc tutorial samples. Worth noting
  since it shows the gap isn't universal to "tutorial-style" LoopDreams
  output, just inconsistent.

## Fourth real-sample batch (Jun 29, 2026) — 3 patterns: tote bag (dc, hdc, sc)
LoopDreams output has visibly evolved since Jun 28 — two of that batch's
issues are gone, but a new one took their place. No checker code changes
were needed this round; the existing pipeline handled the new wrinkle
correctly on the first run.

- **Two Jun 28 bugs appear fixed on LoopDreams' side**: no more duplicated
  `(70 sts) (70 sts)` count annotation, and the colour-join row (Row 39)
  now correctly *replaces* its own ending chain+turn with the join's
  chain+turn instead of keeping both — no duplicate-turn issue this round.
- **Assembly correctly moved into a real `Finishing` section** this time
  (`Finishing` / `Assembly: Fold panel in half...`), instead of being
  numbered as a fake pattern row the way Jun 28's Row 81 was. Since this
  Finishing text has no trailing `(N sts)`, `_parse_finishing` correctly
  leaves it as section prose rather than a phantom RoundRow — no change
  needed there.
- **New bug — Row 81 is now a true numbering gap**: with Assembly no
  longer occupying a row slot, the pattern jumps straight from `Row 80` to
  `Row 82` (the handles component), never reusing 81. The existing
  row-coverage gap check (built for Jun 27's shell/waffle Row 179 gap)
  caught this immediately with no changes — same underlying generator
  habit (component/assembly content nudges row numbers around without the
  rest of the numbering being corrected) as Jun 28, just manifesting as a
  hole instead of a mislabeled row.
- **All 3 patterns: FAIL, on exactly this one issue** — single error, zero
  warnings, across all three. Cleanest result yet on a non-PASS sample:
  one real, genuine defect, no noise.
- Handle chain math (53→50 dc, 52→50 hdc, 51→50 sc) and the rest of the
  panel verify silently again, confirming the Jun 28 fixes (inline
  foundation-chain detection, `:` clause-splitting) generalize to this
  near-identical-but-not-identical sample rather than being a one-off fit.

## Fifth real-sample batch (Jun 29, 2026, second upload) — 3 patterns:
## tote bag (dc, hdc, sc), 3-color beginner variant
Same filenames as the fourth batch, but a genuinely different pattern (3
colours instead of 2, "Forming the Body"/"Creating Handles" prose
sub-headers instead of fake row numbers). No row-gap issue this time —
handles are no longer numbered as a row at all.

- **New gap — a component with no expected stitch count**: the handles are
  now written as plain prose under `Finishing` ("Handles (make 2): Ch 43.
  DC in 4th ch from hook and each ch across..."), with **no trailing
  `(N sts)`** at all. Previously (Jun 28/29 first upload) this same
  construction was numbered as a fake row and always ended in `(50 sts)`.
  Since there's nothing to compare against, this wasn't even being
  *parsed* before — `_parse_finishing` only recognized `Border:`. Added a
  parallel pass recognizing `"<Name> (make N): ..."` as a secondary
  component, capturing its construction whether or not a count is stated,
  and a new completeness check (`_check_missing_component_count`) that
  flags it specifically when one isn't: gives real, verifiable stitch
  instructions but never states a target to verify against.
- **Verified anyway**: even with no stated target, the construction itself
  computes cleanly using the same inline-foundation-chain logic from Jun
  28 (43→40 dc, 42→40 hdc, 41→40 sc) — there's just no declared count in
  the text to confirm it against. The check reports the gap; it doesn't
  invent the missing number.
- **Regex bug found and fixed**: the section's own sub-header text
  ("Creating Handles") sits immediately before the real label ("Handles
  (make 2):"), and a loose label-capture regex grabbed both as one label
  ("Creating Handles Handles (make 2)"). Fixed by requiring the captured
  label to be exactly one capitalized word, which correctly skips past
  the sub-header to the real label.
- Generalized the row-gap / fasten-off / duplicate-turn / non-stitch-row
  checks to exclude any non-body construct by `row_start <= 0` (Border was
  -1; this new component type is -2) rather than only excluding Border by
  name, so they don't misfire against components that aren't body rows.
- **All 3 patterns: REVIEW** (0 errors, 1 warning each) — the only finding
  is the missing handle stitch count. Panel rows, colour joins, and
  fasten-off are all clean.

## Sixth real-sample batch (Jun 29, 2026, third upload) — 4 patterns:
## tote bag (bobble, dc, hdc, sc)
Same panel/handle structure as the fourth and fifth batches (individually
numbered rows for bobble; "Repeat Row N" shorthand for dc/hdc/sc; handles
as Finishing prose with a stated count). New stitch this time: a custom
`bo` abbreviation for bobble stitch. Two real tool gaps found and fixed;
two real pattern defects found (not tool bugs) on the dc and hdc variants.

- **Real pattern defect — dc and hdc foundation-chain math is wrong**: all
  four patterns share the same `Foundation: Ch 71.` line, which is only
  correct for the sc variant (`SC in 2nd ch from hook` → 71 − 1 = 70,
  matches the declared `(70 sts)`). The dc variant works `DC in 4th ch
  from hook` (71 − 3 = 68 ≠ 70) and the hdc variant works `HDC in 3rd ch
  from hook` (71 − 2 = 69 ≠ 70) — both declare 70 anyway. Looks like the
  foundation chain count was copy-pasted from the sc template without
  adjusting for the extra chains taller stitches skip. **Genuine LoopDreams
  generation defect, correctly caught** — first real, clean single-root-
  cause stitch-count error this checker has produced (previous batches'
  findings were all completeness/structural, not raw foundation math).
  sc variant: clean, **PASS** with zero findings.
- **Tool gap found — a pattern's own custom abbreviation for a compound
  stitch was invisible to the tokenizer**: the bobble variant defines `bo
  = bobble (5 incomplete dc in same st, yo pull through all loops)` in its
  abbreviation key and uses `BO` throughout the body, alternating with
  `sc`. Every clause-shape regex matches against a **hardcoded** global
  word list (`STITCH_MATH` + `COMPOUND_STITCH_WORDS` + the literal words
  "shell"/"bobble"/"puff"/etc.) — a pattern's own shorthand for one of
  those concepts was never in that list, so `BO in next st` matched
  nothing and fell through to generic `unknown`/"unrecognized clause"
  noise. Worse, because the clause's `.stitch` field was never populated,
  the completeness check's abbreviation-usage scan never saw `bo` as a
  stitch at all — it couldn't even confirm the construction was (correctly)
  stated, so neither the right "compound stitch, no fixed ratio" warning
  NOR a sanity check on the construction ever ran. **Fixed**: added
  `abbreviations.custom_compound_tokens(abbr_key)`, which scans a pattern's
  own abbreviation-key definitions for one of the known compound-stitch
  words (e.g. "bobble" inside `bo`'s definition) and returns the matching
  custom token(s). `stitch_parser.py` now builds its stitch-word regex
  alternation **per pattern** (base hardcoded words + that pattern's custom
  tokens), cached per distinct token set so this doesn't cost anything
  across the ~80 rows of one pattern. `completeness.py`'s compound-stitch
  detection now also checks the same custom-token set, so the
  digit-in-definition heuristic correctly applies to `bo`'s own definition
  text rather than never firing. Net effect on this sample: `bo`'s
  definition contains a digit (`5`), so the construction is correctly
  treated as stated (no false "undefined construction" error) — but since
  it's still free-text prose, not a fixed ratio, every row using `bo` is
  still correctly flagged unverifiable. This is the intended, honest
  result for a real compound stitch with a real (if prose-only)
  construction, not a regression.
- **Tool gap found — new clause shape, `<stitch> in each of (the)
  first/last N sts`**: the bobble pattern's brick-offset rows (alternating
  between starting the bobble repeat at st 1 vs st 2) write their
  non-repeated edge stitches this way (`SC in each of first 2 sts ... SC
  in each of last 2 sts`), distinct from the existing `in next N` and
  plain `in first/last st` shapes. Neither matched before. **Added** a new
  regex (`each_of_position`) with the same literal-count math as the
  existing `in next N` clause shape.
- **Tool gap found and fixed — same fix exposed a noise problem**: with
  both gaps above fixed, the bobble pattern's `bo` rows (40 of 80) would
  each independently produce an identical "cannot verify: 'bo' has no
  fixed consumes/produces ratio" warning — technically correct, but a wall
  of 40 repeated sentences that buries any other real finding, exactly the
  "QA tool that cries wolf... gets ignored" failure mode the project has
  flagged as the one to avoid since the second batch. **Added** a generic
  de-duplication pass in `stitch_count.check()`: 3+ stitch-count warnings
  that share the *exact same* underlying reason text are collapsed into
  one issue naming every affected row, rather than one issue per row. This
  doesn't drop or weaken any detection — every affected row is still named
  in the combined message — it only changes how many times the identical
  sentence is printed. Threshold of 3 chosen so genuinely-occasional
  unverifiable rows (1-2) still get reported individually with full
  row-specific context.
- **All fixes spot-checked against pre-existing compound-stitch paths**
  (hardcoded `sh st`, paren-clusters `(sc, hdc, dc)`, centre-dc landmark
  references) to confirm no regression — all unchanged. Bundled regression
  test (`test_pipeline.py`, Jun 26 scarf sample) still passes/skips
  identically (sample file isn't bundled in the zip, same as every prior
  batch).
- **Final batch result**: dc — **FAIL** (1 error, the foundation-chain
  defect above); hdc — **FAIL** (1 error, same root cause); sc — **PASS**
  (clean); bobble — **REVIEW** (1 warning, the inherent bo-construction
  unverifiability, correctly de-duplicated to a single issue instead of
  40). Handle math (Ch 51 → 50 sc) verifies silently on all four, same as
  every batch since the inline-foundation-chain fix in batch three.

### Addendum (same batch) — solving compound-stitch ratios algebraically
Asked directly: "how do we make the bobble REVIEW verifiable instead of
just unverifiable?" Answer turned out to extend a technique already in the
codebase, not invent a new one.

- **The insight**: a compound stitch's CONSUMES value is usually
  grammar-determined regardless of which stitch is named — `"<stitch> in
  next st"` (singular) means exactly one previous-row stitch is targeted,
  full stop, whether that stitch is `sc` or an undefined `bo`. Only
  PRODUCES (what that one stitch leaves behind — 1 for a plain decorative
  substitute, more for a fanned-out construction like shell) genuinely
  depends on the stitch and can't be assumed. `stitch_parser.py`'s
  `simple_positional`, `around_post`, and `top_of_chain` clause shapes
  previously set BOTH to `None` for any compound stitch, conflating "we
  don't know consumes" with "we don't know produces" — fixed to set
  consumes from the clause's own grammar even when the stitch is compound,
  leaving produces as the one real unknown. (`centre_dc` is deliberately
  untouched — that clause genuinely can't fix even consumes from grammar
  alone, per its original design.)
- **The consequence**: once consumes is always known, the repeat count in
  a row like `*BO in next st, SC in next st; rep from *...` is solvable
  independent of `bo`'s produces value (exactly the existing
  unstated-repeat-multiplier algebra) — which leaves the row's own
  declared count as one equation in exactly one remaining unknown:
  `bo`'s produces. Solvable the same way an unstated repeat count already
  is, not guessed.
- **Added `_solve_compound_ratios`** (`checks/stitch_count.py`): scans every
  row for this single-degree-of-freedom case (repeat-group rows, flat
  sequences, and `each_st_across/around` rows all handled), solves where
  possible, then cross-checks every row's answer against every other row
  using the same token:
  - **All agree** → resolved. Reported as an `info`-severity issue (doesn't
    count toward errors/warnings, so it doesn't change PASS/REVIEW/FAIL on
    its own) explicitly stating it's a *solved*, not stated, value, naming
    every contributing row. The resolved value is then substituted in
    everywhere that token appears — including rows that didn't contribute
    an equation — so they get genuinely *verified*, not just assumed
    clean.
  - **Disagree** → a real `error`, naming exactly which rows imply which
    conflicting values. This is strictly more useful than "unverifiable"
    — it's now an actual, pinpointed pattern defect (the kind of thing a
    real generation bug would produce: e.g. an inconsistent stitch count
    somewhere in the body).
  - **No row can supply a clean equation** → token stays unresolved,
    falls back to exactly the same honest "unverifiable" warning as
    before this feature existed. Never forces a non-integer or negative
    "solution."
  - Synthetic-case tested: contradictory rows correctly raise the error
    (with both conflicting values and source rows named) while still
    leaving each contributing row's own per-row warning intact for
    traceability; a single solvable row with no other occurrences resolves
    correctly on its own (cross-row agreement is a bonus, not a
    requirement, when there's only one equation to begin with).
- **Real result on the bobble sample**: all 40 rows independently solve to
  the same value — `bo` produces exactly 1 stitch (i.e. it's a true
  decorative *substitute* for a plain stitch, not a fan/increase, which
  matches what "drawn together in one stitch" / "one bobble made" in the
  pattern's own construction text describes, though that text was never
  parsed — only the row math was). **Status upgraded from REVIEW to
  PASS**, with one `info` note disclosing exactly how and from which rows
  the ratio was derived.
- Spot-checked for regressions: dc/hdc/sc (no compound stitches) produce
  byte-identical results to before this change. Hardcoded `sh st`,
  paren-clusters, and the centre-dc landmark case all spot-checked
  unchanged. Bundled regression test still passes/skips identically.
- **Noted, not fixed**: while reading `stitch_parser.py`'s `corner` clause
  handling for this work, found `produces=(prod or 1) * count` — if a
  *compound* stitch ever appeared in a corner clause (`"3 bo in corner"`),
  `prod` would be `None` and `(None or 1)` would silently assume 1 rather
  than leaving it unverifiable, which is exactly the kind of guess this
  project avoids everywhere else. No real sample has ever put a compound
  stitch in a corner (every corner seen so far is plain `sc`), so this
  isn't exercised and isn't fixed yet — flagging it here per the project's
  own "revisit if it comes up" convention rather than fixing speculatively
  against a case with no real test data.

## Seventh real-sample batch (Jul 1, 2026, fourth upload) — 6 patterns:
## tote bag (sc, hdc, dc, linen, bobble, waffle)
Largest batch so far. New stitches: waffle (fpdc + dc 2-row repeat) and
linen (stitch guide only -- body is DC, a generation defect). Two tool
gaps found and fixed.

- **Real pattern defect -- linen: wrong stitch guide attached to a DC
  body**: The linen variant's Stitch Guide describes the Linen Stitch (an
  alternating SC + chain-1 pattern with its own Foundation and Working row
  instructions) but the pattern body is entirely plain DC, identical to the
  DC variant. The abbreviation key has no linen/ls/moss entry and no
  instruction row mentions anything linen-stitch-related. The stitch-count
  math passes because DC rows verify as DC -- the defect is completely
  invisible to math-only checks. Same generation-defect class as the Jun
  29 dc/hdc foundation-chain error: correct body for what it is, wrong
  metadata attached.
- **Tool gap -- fasten-off message hard-coded to reference a border that
  may not exist**: `_check_fasten_off` always emitted "before the border
  begins... 'join yarn at any corner' (implying a fresh strand)..." even
  for patterns with no border row at all. The waffle variant triggered
  this: its last body row (Row 80) genuinely has no "Fasten off." but the
  pattern has no border. **Fixed**: check whether a border row
  (`row_start == -1`) actually exists; if so, use the original
  border-specific message; if not, use a generic "last row has no
  explicit fasten-off before Finishing" message.
- **Tool gap -- no stitch-guide-vs-body mismatch check**: The Stitch
  Guide section was previously parsed (to split it from Materials and
  Instructions) but never analysed for consistency with the body. A
  pattern with a completely wrong stitch guide silently PASSed because
  math-only checks don't care what the guide says. **Added**
  `_check_stitch_guide_body_mismatch` to `completeness.py`:
  - Scope: only "complex" stitch guides that describe a full stitch
    pattern row-by-row, detected by any of: "foundation:", "working row",
    or "stitch multiple" in the guide text (case-insensitive). Basic
    technique guides ("here is how a dc works") don't contain these and
    are skipped. This prevents false positives on the SC/HDC/DC guides.
  - Detection strategy A: extract any parenthetical abbreviations from
    anywhere in the guide (e.g. "(FPdc)", "(bo)"). If any appear in the
    body stitch tokens or abbreviation key, the guide is being used →
    pass. Catches the waffle correctly: "(FPdc)" → "fpdc" in body.
  - Detection strategy B: extract heading keywords from "Name Stitch:" /
    "Name (abbr):" lines at the start of guide lines. If any keyword
    appears in the body-token + abbreviation-definition corpus, pass.
    Catches the bobble correctly: "Bobble Stitch" → "bobble" in "bo"'s
    definition.
  - If NEITHER strategy finds a match → error. Catches the linen
    correctly: "Linen Stitch" → "linen" in neither body tokens nor
    abbreviation key values.
  - Regression confirmed: SC/HDC/DC (not complex) → not checked.
    Bobble (complex via "working row pattern:" in guide) → passes via
    keyword match. Waffle (complex via "stitch multiple:") → passes via
    parenthetical abbreviation match. Jun 29 sc, dc, bobble results
    byte-identical to before.
- **Waffle stitch-count math clean**: fpdc clauses (both singular
  "around next st" and plural "around next 2 sts") parse correctly via
  the around-post regex with the grammar-based consumes fix from batch
  six. Counted ch-2 turning chains ("Ch 2 (counts as dc)") and "dc in
  top of ch" also parse correctly. All 80 rows verify with 22 repeats
  per row; three-colour joins and handles clean.
- **Bobble 3-colour**: same algebraic solving as Jun 29; colour B joins
  at Row 28 (parsed as "With Colour B -- Moss:"), colour C at Row 55.
  All 40 bo rows solve consistently to 1 produces, PASS with INFO.
- **SC/HDC/DC all PASS**: foundation chain math correct for all three
  (57-1=56, 58-2=56, 59-3=56). Jul 1 correctly fixed the Jun 29 dc/hdc
  foundation-chain defect.
- **Final batch result**: sc — **PASS**; hdc — **PASS**; dc — **PASS**;
  linen — **FAIL** (wrong stitch guide); bobble — **PASS** (with INFO);
  waffle — **REVIEW** (1 warning, missing fasten-off on final row).

## Eighth real sample (Jul 1, 2026, third upload) — linen tote bag, corrected
A revised linen variant (Beginner difficulty, worsted/H-8, different gauge
from the batch above -- clearly a distinct generation, not a re-upload of
the same file). Unlike every prior linen sample, the body genuinely IS
Linen Stitch this time: Row 1/Row 2 read "SC in 2nd ch from hook, *ch 1,
skip 1 ch, SC in next ch; rep from * to end" / "SC in first st, *ch 1,
skip ch-1 sp, SC in next SC; rep from * to end" -- copied almost verbatim
from the guide's own Foundation:/Working row: lines. The real defect from
the earlier batches (wrong guide on a DC body) appears fixed. Running the
existing pipeline against it produced a **false FAIL**, from two tool gaps:

- **Tool gap -- stitch-guide-vs-body mismatch check only recognized named-
  token reuse, not construction-text reuse**: `_check_stitch_guide_body_mismatch`
  only passed a guide as "in use" if a literal word from the guide's
  heading (e.g. "linen") or a parenthetical abbreviation appeared in the
  body/abbreviation key. A pattern that spells the construction out
  directly in the body (real `sc`/`ch` clauses matching the guide's own
  text) instead of using a named shorthand token was invisible to both
  existing strategies -- the body never writes "linen" and never defines
  an abbreviation for it, so the check flagged a real, matching guide as
  mismatched. **Fixed**: added a third detection strategy in
  `checks/completeness.py` -- extract the guide's own
  "Foundation:"/"Working row:" lines, tokenize their meaningful words, and
  check whether >=70% of those words appear verbatim somewhere in the
  pattern's actual body row text. High overlap (near-verbatim reuse) passes;
  incidental shared crochet vocabulary alone ("sc", "in", "next") doesn't
  meet the threshold. Regression-checked with a synthetic wrong-body-DC
  case (same guide, DC body, no textual overlap) -- still correctly FAILs;
  all six Jul 1 second-upload samples (sc/hdc/dc/waffle/bobble unaffected,
  now-correct linen) re-verified unchanged/fixed.
- **Tool gap -- stitch_parser.py had no clause shape for a standalone
  ordinal foundation-chain start mixed with a separate repeat group, or
  for skipping a previously-made chain-1 space**: linen/moss-stitch-style
  rows write "SC in 2nd ch from hook" as one clause and a separate
  "*ch 1, skip 1 ch/skip the ch-1 space, SC in next ch/sc; rep from *"
  group -- a shape stitch_parser.py didn't recognize, so both clauses fell
  through to generic "unrecognized clause" text. **Partially fixed**:
  added explicit recognition for both shapes.
  - `skip (the) ch-1 sp(ace)` -- skips a chain-1 *space* created by an
    earlier `ch 1`, not a real previous-row stitch, so it consumes 0 (per
    the existing "chain stitches never count toward stitch total"
    convention). This IS safely computable and now resolves cleanly:
    e.g. Row 2's repeat (`sc in first st` pre + `ch1/skip-space/sc-in-
    next-sc` unit) now solves to exactly 55 repeats, matching the
    declared 56 sts, with **no warning** (previously an unrecognized-
    clause warning).
  - `<stitch> in Nth ch from hook` (no trailing "and each ch across") is
    recognized as its own clause shape now, but its consumes/produces are
    deliberately left `None`/unverifiable rather than computed. Reason:
    the existing whole-row `foundation_into_chain` offset formula
    (`chain_count - (ordinal-1)`) is a *whole-row* property; worked out
    by hand for this specific mixed-row shape (ordinal clause + separate
    repeat group), the repeat's own chain consumption doesn't divide
    evenly regardless of how the one-time ordinal offset is distributed
    (55 remaining chains / 2 chains-per-repeat is non-integer) -- meaning
    a real, valid linen-stitch row of this exact shape can legitimately
    have "leftover" asymmetric chain handling at the row's tail that a
    single-clean-repeat-group model can't resolve. Assigning a concrete
    number here risked turning an honest "can't verify" into a *wrong*
    "error" on a correct pattern. Left unverifiable per the project's
    "never silently guess" rule -- Row 1 of this sample now reports one
    clear, specific warning naming exactly this reason, instead of a
    generic "unrecognized clause" message.
- **Result after both fixes**: linen — **REVIEW** (0 errors, 1 warning:
  Row 1's foundation-ordinal-clause is honestly unverifiable). Previously
  FAIL (1 error, false positive) is now correctly not-a-hard-failure; the
  one remaining warning is a real, accurate statement of what the tool
  can't check, not a defect finding.
- **Next step, not yet built**: a proper row-level model for mixed
  foundation rows (ordinal single-stitch clause + separate repeat group)
  that correctly distributes the one-time ordinal offset and handles
  asymmetric/leftover chain endings, so Row 1 of constructions like this
  can eventually resolve to a real PASS/ERROR instead of staying
  unverifiable. Revisit if more linen/moss-stitch samples show up.

## Ninth real-sample batch (Jul 2, 2026) — 10 patterns: throw blanket
## (sedge, waffle, linen, moss, bobble, shell, tr, dc, hdc, sc)
Largest single-day batch: one stitch-variant per file, same blanket
otherwise (2-colour, 151-row body, standard 4-edge border). Run three
times the same day as fixes landed between rounds. Confirms the project's
"a QA tool that cries wolf gets ignored" risk cuts both ways — this round
surfaced a real false positive in the tool itself, not just in the
patterns.

### Round 1 — root cause: all 10 files share one identical body
Every file's Pattern Steps section was byte-identical (plain sc + ch-1
mesh, 151 rows) regardless of the file's namesake stitch — only the
Stitch Guide section was swapped per variant. The shared body happens to
BE moss/linen stitch construction, so:
- **linen, moss**: guide genuinely matches the (identical) body → PASS.
- **sedge, waffle, bobble, shell**: caught correctly by
  `_check_stitch_guide_body_mismatch` (all four guides are "complex" —
  contain "Foundation:"/"Working row:"/"Stitch multiple:" — and none of
  their named stitches appear anywhere in the shared generic body).
- **tr, dc, hdc, sc**: same underlying defect (body never uses tr/dc/hdc,
  and sc's body is a mesh, not a plain sc fabric) but NOT caught — these
  four guides teach the basic stitch technique using a "Turning chain:"
  heading instead of "Foundation:"/"Working row:"/"Stitch multiple:", so
  `is_complex` never recognizes them and the check skips them entirely.
  **Confirmed tool gap, not yet fixed this round** (content was
  genuinely broken here too, so fixing the detection wasn't the
  immediate priority — the generation-pipeline defect was the bigger
  problem). Revisit `complex_markers` if a future batch needs this path
  covered.
- Stitch-count math and terminology checks stayed clean across all 10 —
  expected, since the one shared body is internally self-consistent;
  this class of defect (right math, wrong stitch) is structurally
  invisible to those two check categories, exactly as documented for the
  Jul 1 linen defect.
- Also noted: each file's own embedded "Confidence Summary" (LoopDreams'
  internal QA) claimed 99% confidence with every sub-check green on all
  10 files, including the four with a completely wrong stitch guide —
  not a reliable independent signal.

### Round 2 — generation defect fixed; new real bugs; a real tool false positive
Every file now has its own distinct, stitch-correct body (verified by
hand for sedge/waffle in addition to the automated PASS). Two genuinely
new, real pattern defects surfaced, plus the tool's first confirmed false
positive on a real sample:

- **Real defect — bobble**: `bobble` is used throughout the body and
  described in the Stitch Guide, but was never added to the
  Abbreviations key (only ch/sl st/sc/dc/rep/rs listed). Correctly
  flagged as a completeness error by the existing undefined-abbreviation
  check — no tool change needed, this one just worked.
- **Real defect — tr, dc, hdc, sc**: body ends at "Rows 75–150: Repeat
  Row 2" with no final capping row and no explicit "Fasten off" before
  the Border begins, unlike the other 6 variants in the batch (which all
  have an explicit final numbered row ending in "Fasten off."). Correctly
  flagged as a warning by the existing `_check_fasten_off` check.
- **linen**: unchanged from the Jul 1 eighth-batch finding — same Row 1
  text, same honest "unverifiable" warning. Manually re-attempted the
  hand-computation and still couldn't resolve it cleanly either way;
  recommended a physical swatch check rather than trusting either
  reading. Not a confirmed defect, not newly investigated further this
  round.
- **Tool false positive — shell**: `_check_stitch_guide_body_mismatch`
  flagged shell as a guide/body mismatch again, but manual verification
  showed the body genuinely works the shell construction ("5 dc in next
  st (shell made)", "sc in centre dc of next shell", matching the
  guide's "Stitch multiple: Multiple of 6 + 1" exactly). Root cause:
  strategy (a) only checks a guide heading's keyword (e.g. "shell")
  against `body_tokens` (recognized stitch abbreviations like sc/dc) and
  `abbr_corpus` (the abbreviation key) — never against literal words
  actually written in the row text. "Shell" only ever appears inside
  descriptive parenthetical annotations `(shell made)`, never as a
  parsed stitch token or an abbreviation-key entry, so strategy (a)
  can't see it. Strategy (c) (construction-text overlap) also missed it:
  it only fires for guides using "Foundation:"/"Working row:" headers
  with ≥70% word overlap, but shell's guide uses "Shell row:"/"SC row:"
  headers, and its "Foundation:" line phrasing ("work 5 dc all in the
  next ch") differs enough from the body's ("5 dc in next st") to fall
  under the threshold. **Not fixed this round** — flagged to the user,
  confirmed real via manual read, deferred to the next round.

### Round 3 — all three real defects confirmed fixed; tool false positive fixed
Re-ran after fixes: bobble (abbreviation key now includes
`bobble = bobble (5 incomplete dc in same st, yo pull through all
loops)`) and tr/dc/hdc/sc (each now has an explicit final row ending
"Fasten off.") all now PASS clean. shell's guide/body mismatch persisted
unchanged (byte-identical body text to Round 2) — as expected, since it
was never a content bug.

- **Tool fix — strategy (a) now also checks literal body words, not just
  tokens/abbreviations**: `checks/completeness.py`'s
  `_check_stitch_guide_body_mismatch` now computes `body_words` (every
  literal word in `row.raw_text`, lowercased) once, before strategy (a),
  and checks `name_keywords & (combined | body_words)` instead of just
  `combined`. This directly catches "shell" via its parenthetical
  annotations. Verified safe against reintroducing the Round-1-style
  genuine mismatch: that content never contained the words
  "sedge"/"waffle"/"bobble"/"shell" anywhere in the body at all (pure
  generic mesh, zero reference to any named stitch), so the broadened
  match target doesn't mask it.
- **Regression tests added** (`tests/test_stitch_guide_mismatch.py`,
  synthetic pattern text, no external sample file needed):
  `test_named_stitch_only_in_body_annotations_not_flagged` (the shell
  case — must NOT flag) and
  `test_genuinely_unused_named_stitch_still_flagged` (a Round-1-style
  sedge-guide-on-plain-sc-mesh case — must still flag). Both pass; full
  existing suite unaffected; all 10 live batch files re-verified against
  the fix with no other regressions.
- **Known gap still open, not addressed this round**: the Round 1
  tr/dc/hdc/sc detection gap (guides using a "Turning chain:" heading
  bypass `is_complex` entirely) is unrelated to this fix and remains
  unaddressed — those guides happened to be content-correct by Round 2,
  so there was no live defect to catch, but the detection blind spot
  itself is unchanged. Revisit `complex_markers` in `is_complex` if a
  future batch has a genuinely wrong tr/dc/hdc/sc-style (simple
  "Turning chain:"-only) guide.
- **Final batch result (Round 3)**: sedge, waffle, moss, bobble, tr, dc,
  hdc, sc — all PASS. linen — REVIEW (1 warning, same known
  unverifiable Row 1 shape, recommend physical swatch). shell — REVIEW
  (1 warning, the pre-existing and legitimate "centre dc of next shell"
  landmark-reference math limitation from the Jun 27 batch) — no error,
  false positive resolved.

### Tech-debt pass (Jul 2, 2026) — closing the Round 1 tr/dc/hdc/sc detection gap
Asked directly which open tech-debt items to tackle next; started with the
gap flagged (not fixed) two entries above. Turned into a two-bug fix, not
one — the straightforward version of this change would have silently
defeated its own purpose.

- **Fix attempt 1 — add `"turning chain:"` to `complex_markers`**: makes
  basic single-stitch technique guides (dc/hdc/tr/sc's "Turning chain:
  Ch 2, turn..." style) subject to the same guide/body cross-check as
  named compound-stitch guides, closing the Round 1 blind spot. Reasoned
  safe against false positives because genuinely-correct simple guides
  are independently confirmed two ways before this even matters: strategy
  (b)'s parenthetical-abbreviation match (heading's own "(dc)" against the
  abbreviation key, which always has a "dc" entry for a real dc pattern)
  and strategy (a)'s word overlap (heading "Double Crochet" vs. abbr
  key's own "dc = double crochet" definition text).
- **Bug found in that reasoning — the generic word "crochet" self-matches
  everything**: `abbr_corpus` includes every meaningful word from every
  abbreviation's own definition text, and "crochet" appears in literally
  every stitch's definition ("single crochet", "double crochet", "half
  double crochet", ...). So strategy (a)'s word-overlap check would have
  spuriously matched ANY "___ Crochet" heading regardless of which
  specific stitch was actually named -- caught by testing a genuinely
  broken synthetic case (a "Double Crochet (dc):" guide attached to a
  body that only ever uses sc) before trusting the fix. **Fixed**: added
  "crochet" to `skip_words` -- same category and same justification as
  "stitch" already being there (a domain-generic word that appears in
  every heading and therefore can't discriminate between them).
- **Second bug found in the same test — `heading_re` itself also matches
  "Turning chain:"**: the regex used to extract "named stitch" headings
  for strategy (a) doesn't distinguish a real stitch-name heading
  ("Double Crochet (dc):") from a construction-detail label that happens
  to share the same "Capitalized Words:" shape ("Turning chain:",
  "Foundation:", "Working row:", "Stitch multiple:"). This was harmless
  for the pre-existing three markers (their keywords -- "foundation",
  "working", "row", "stitch", "multiple" -- don't coincidentally collide
  with anything in a typical abbreviation corpus), but "Turning chain:"
  extracts the keyword "chain", which trivially matches because nearly
  every real pattern defines `ch = chain`. Left unfixed, this would have
  made ANY guide containing a "Turning chain:" line auto-pass via that
  line alone, regardless of whether the guide's actual named stitch
  matched the body -- silently defeating the entire point of enabling
  this marker. **Fixed**: headings whose text exactly matches one of
  `complex_markers` (colon stripped) are now excluded from the
  strategy-(a) heading list entirely, so only genuine named-stitch
  headings are ever checked for keyword overlap.
- **Regression tests added** (`tests/test_stitch_guide_mismatch.py`):
  `test_turning_chain_guide_with_matching_body_not_flagged` (a real,
  correct dc pattern via "Turning chain:" -- must pass) and
  `test_turning_chain_guide_mismatch_flagged` (the actual Round 1 bug
  shape -- a "Turning chain:"-style dc guide on a body that never uses
  dc -- must now flag). Both required the second bug fix above to pass;
  neither passed after fix attempt 1 alone, which is exactly why the
  synthetic mismatch test existed before declaring this done. Full
  4-test suite passes; all 10 live Jul 2 batch files re-verified
  unchanged (byte-identical PASS/REVIEW results to Round 3).
- **Remaining open items, not addressed this pass** (see the "tech debt"
  discussion this entry came from): the linen Row-1 mixed-foundation-row
  model is still not built (recurring unverifiable warning, three rounds
  running); the corner-clause `(prod or 1)` silent-guess for a compound
  stitch is still unfixed (never triggered by real data); no batch-runner
  exists yet (every round including this one was still a manual per-file
  loop).

### Tech-debt pass (Jul 2, 2026) — batch runner
Closed the other item raised in the same tech-debt discussion: a batch
wrapper over a folder of patterns, the "next step" flagged since the very
first version of this doc and manually worked around every round since
(a shell for-loop calling the single-file CLI once per file).

- **Added `loopdreams_qa/batch.py`** (`python -m loopdreams_qa.batch
  <folder> [--json]`), built on top of `cli.run()` per the original plan
  rather than duplicating the extract/parse/check pipeline.
  `cli.run()` gained one new optional parameter, `quiet: bool = False`
  (default preserves every existing call site's behaviour exactly,
  including `test_pipeline.py`'s use of the underlying checks directly,
  which doesn't call `run()` at all).
  - Human-readable mode (default): prints each file's full report
    exactly as the single-file CLI always has -- byte-for-byte the same
    experience as every for-loop run this project has done by hand so
    far -- then appends one combined `BATCH SUMMARY` table (filename,
    status, error/warning counts, plus a final PASS/REVIEW/FAIL tally).
    This table is exactly the shape manually retyped for the user after
    every batch round to date.
  - `--json` mode: suppresses per-file printing (`quiet=True` on each
    `cli.run()` call) and instead emits one combined JSON document
    (`{"files": {filename: report, ...}, "batch_summary": {...}}`) --
    deliberately not N separate JSON blobs on stdout, since that isn't
    something a downstream script could parse cleanly.
  - Discovers `.pdf`/`.docx` files case-insensitively (`B.PDF`, `c.DOCX`,
    etc. all found), ignores everything else (`.DS_Store`, stray `.txt`
    notes). Directory-not-found and no-patterns-found are both handled
    as a clear stderr message + exit code 2, distinct from exit code 1
    (reserved for "checked the batch, at least one file FAILed" --
    mirrors the single-file CLI's error-vs-usage exit code convention).
- **Tested**: unit tests (`tests/test_batch.py`) for the two pure-logic
  pieces that don't need a real PDF fixture (`discover_patterns`'
  extension/case handling, `_batch_summary`'s count aggregation).
  End-to-end verified by copying the actual 10-file Jul 2 throw-blanket
  batch into a scratch folder and running both modes against it: text
  mode reproduced the exact 8-PASS/2-REVIEW/0-FAIL summary from the Round
  3 + tech-debt-pass results; `--json` mode produced one clean combined
  document with no per-file prints leaking into it and the correct
  per-file statuses inside; both error paths (missing directory, empty
  directory) confirmed to exit 2 with a clear message rather than a
  traceback.

### Tech-debt pass (Jul 2, 2026) — corner-clause silent guess for a compound stitch
Closed the third item from the same tech-debt discussion (`stitch_parser.py`'s
corner-clause `produces=(prod or 1) * count`), which was the one place in the
codebase that guessed instead of reporting "can't verify" for a compound
stitch. Never triggered by real data -- every corner seen across all 9+ real
sample batches so far is plain `sc` -- but inconsistent with how every other
compound-stitch clause shape (`each_st_across`/`each_st_around`, etc.)
already handles this.

- **Fix**: `_stitch_lookup` always returns `prod=None` for any compound
  stitch (confirmed by reading it directly), so the fix is exactly the
  same `is_compound` branch already used everywhere else: `produces =
  None if is_compound else (prod or 1) * count`, plus the matching
  `unverifiable_reason` message. A compound stitch's produced count for
  N corner repeats genuinely isn't knowable without a stated ratio, so
  this correctly falls through to the standard "cannot verify" path
  instead of confidently asserting 1-per-repeat.
- **Not attempted, and deliberately so**: resolving a compound corner
  stitch's ratio via the existing `ratio_overrides` mechanism (the
  algebraic solver from the Jun 29 bobble batch). `_zone_sum` adds
  `ratio_overrides[stitch]` once per clause with no multiplier, so even
  if a ratio were resolved elsewhere, a corner's explicit count > 1
  would still need dedicated multiplication logic that doesn't exist
  yet. Building that now, with zero real samples ever exercising a
  compound stitch in a corner, would be exactly the kind of speculative
  work against no test data the project avoids -- left as a known,
  documented gap for if/when a real sample needs it.
- **Regression tests added** (`tests/test_stitch_parser.py`, the first
  direct unit tests of `stitch_parser.tokenize_round` in this project --
  everything before this was tested indirectly via full-pattern parsing):
  a plain-sc corner (`"3 sc in corner"`) still resolves `produces=3`
  exactly as before; a synthetic compound-stitch corner (`"3 bo in
  corner"`, since no real sample has ever done this) now correctly
  leaves `produces=None` with a specific `unverifiable_reason` instead of
  silently returning `3`. Full suite passes (10 tests, 1 skip); all 10
  live Jul 2 throw-blanket files re-verified byte-identical to before
  this change.
- **Remaining open tech-debt item at the time, addressed next**: single
  repeat group per row / no nested repeat groups -- see below. Turned out
  not to be as purely theoretical as first thought.

### Tech-debt pass (Jul 2, 2026) — second repeat group per row wasn't actually caught
The last item from the same tech-debt discussion was framed as "a
structural V1 limitation, never violated by any real sample so far, worth
keeping in mind as a ceiling" -- i.e. assumed to be a documented, inert
gap. Checking it properly (rather than leaving it as a note) found it
wasn't inert: the "flagged as unsupported rather than guessed" behavior
`ARCHITECTURE.md`'s own V1-limitations list has claimed since the very
first version of this doc was **not actually implemented** -- a row with
two separate repeat groups could silently produce a confidently wrong
PASS instead.

- **Reproduced the actual (mis)behavior** with a synthetic row (`"*Sc in
  next st; rep from *. *Dc in next st; rep from *."`, no other real
  sample has ever needed this shape): `_check_row` only ever locates the
  FIRST `*` opener and the FIRST `repeat_close` after it
  (`checks/stitch_count.py`'s `opener_idx`/`closer_idx`), then hands
  everything from the first closer onward to `_check_repeat_group` as a
  flat "post" zone via `_zone_sum`. Critically, `_zone_sum` explicitly
  **skips any `repeat_close` clause as a no-op** rather than checking its
  `consumes` value (which is always `None` on that clause type) --
  meaning a second, unrecognized repeat group's own opener/body/closer
  gets summed as if it were flat, one-time literal content instead of
  being flagged as an unhandled shape. With the right declared row count
  (constructed so "19 reps of the first group + 1 literal occurrence of
  the second" arithmetically totals the declared count), this returned a
  clean, confident PASS with zero warnings -- numerically self-consistent
  but meaningless, since the second group was never actually verified as
  a repeat construct at all.
- **Fixed**: `_check_row` now checks for a second `*` opener anywhere
  after the first repeat group's closer *before* dispatching to
  `_check_repeat_group`, and returns a specific "more than one repeat
  group... currently unsupported" warning instead of attempting the
  flawed flat-sequence math. This makes the actual behavior match what
  `ARCHITECTURE.md` has claimed all along, rather than changing the
  claim to match the (wrong) behavior.
- **Regression tests added** (`tests/test_multiple_repeat_groups.py`):
  confirms the ordinary single-repeat-group shape still verifies cleanly
  (no regression), and that the two-repeat-group shape above is now
  caught with a clear warning instead of silently passing. Full suite
  passes (12 tests, 1 skip); all 10 live Jul 2 throw-blanket files
  re-verified byte-identical to before this change (none of them use
  more than one repeat group per row).
- **Not attempted, and correctly so**: actually parsing/verifying
  multiple or nested repeat groups. Zero real samples have ever needed
  this; the fix here is scoped to detecting the unsupported shape
  honestly, not building support for it speculatively.

## Tenth real-sample batch (Jul 2, 2026, regenerated) — same 10 throw-blanket
## variants (sedge, waffle, linen, moss, bobble, shell, tr, dc, hdc, sc)
Same filenames as the Jul 2 batch, but regenerated content -- first real
use of the batch runner (`python -m loopdreams_qa.batch`) built two
tech-debt passes ago. It immediately paid for itself: **moss regressed
from PASS to REVIEW**, caught instantly by the summary table rather than
requiring a manual per-file eyeball comparison against the prior round.

- **Investigated the moss regression -- new phrasing, not a new defect**:
  moss and linen's repeat unit changed from the earlier "*ch 1, skip 1
  st, sc in next st*" / "*ch 1, skip ch-1 sp, SC in next SC*" ordering to
  "*ch 1, sc in next ch-1 sp, skip next st*" -- the chain-1 space itself
  is now the stitch's target noun, and the skip comes after rather than
  before. Neither half of this new ordering matched any existing clause
  shape, so both fell through to "unrecognized clause" and correctly
  turned the row unverifiable -- a real tool gap, not a false alarm, but
  also not a pattern defect: hand-verified using the existing moss/linen
  "chains count inside the repeat unit" convention (from the Jun 27
  batch) that 241 sts in resolves cleanly to 241 sts out with this
  phrasing, exactly as the older phrasing did.
- **Fixed two clause-shape gaps in `stitch_parser.py`**:
  - New `stitch_in_ch1_space` pattern: `"<stitch> in (first|next|last)
    ch-1 sp(ace)"` -- same semantics as the existing `simple_positional`
    clause (one previous-row slot in, the stitch's own produces out),
    just a different noun (a chain-1 space instead of an actual
    previous-row stitch).
  - `_RE_SKIP_POSITIONAL` previously only matched `"skip (the) first
    <noun>"`; broadened to use the shared `_POS` group so `"skip next
    st"` and `"skip last st"` are recognized too, not just `"first"`.
- **Regression tests added** (`tests/test_stitch_parser.py`): both new
  clause shapes tokenize correctly in isolation, `"skip next/last st"`
  now resolves (previously only `"first"` did), and a full synthetic
  moss-style row using the new phrasing verifies end-to-end with zero
  stitch-count issues. Full suite passes (15 tests, 1 skip); moss
  confirmed back to PASS, linen back down to just its one pre-existing
  Row 1 warning (same known unverifiable mixed-foundation-row shape as
  every prior round, not new), shell's pre-existing centre-dc warning
  unchanged -- all other files re-verified byte-identical.
- **Batch result**: sedge, waffle, moss, bobble, tr, dc, hdc, sc -- all
  PASS. linen, shell -- REVIEW (both pre-existing, known, non-blocking
  warnings). 8 PASS / 2 REVIEW / 0 FAIL, matching the healthiest prior
  round once the phrasing gap was closed.

### linen's recurring Row 1 warning resolved via external reference -- new check added (Jul 2, 2026)
Asked directly: a real crochet-technique tutorial video (moss stitch)
shows foundation chain -> a full plain sc row across -> THEN the
alternating chain-1 pattern begins. moss.pdf does exactly this. linen.pdf
does not -- it starts the alternating pattern immediately in Row 1, with
no separate plain setup row. Is linen actually missing a step, and if so,
why didn't the QA tool catch it as an error?

- **Why the tool only ever flagged this as an ambiguity, not an error**:
  this exact Row 1 shape (starting the alternating chain-1 pattern
  immediately, no plain setup row) is, on its own, ALSO a legitimate and
  common way real patterns write linen stitch -- plenty of published
  patterns do it this way. The tool has correctly refused to call it
  wrong in isolation every round so far (the recurring "cannot verify
  Row 1" warning), because doing so would require an external
  ground-truth reference for "the one true way to make stitch X", which
  the tool has no access to and shouldn't fabricate.
- **What actually makes THIS case resolvable, though**: LoopDreams' own
  generated Stitch Guide text for both files explicitly claims
  equivalence -- linen's guide says "Also called the moss stitch",
  moss's says "Also called the linen stitch". Given the pattern set
  itself asserts these are the same construction, they SHOULD match each
  other, and demonstrably don't (moss has the setup row, linen doesn't).
  The external video reference confirms which one is correct (moss's
  setup-row version), but the tool doesn't need the video to detect the
  *inconsistency* -- only LoopDreams' own claim of equivalence, which is
  already present in every generated file.
- **Added `cross_variant.py`** (new top-level module, not inside
  `checks/`, since every existing check operates on ONE pattern and this
  inherently compares sibling files against each other): extracts each
  pattern's Stitch Guide heading name and any "Also called the X stitch"
  aliases; for any two files in a batch whose names/aliases claim mutual
  equivalence, compares whether Row 1 starts the alternating pattern
  immediately (`*` opener present) or has a separate plain setup row
  first. Disagreement -> a completeness-category warning naming both
  files and which one has the setup row. Deliberately scoped to the
  pattern's OWN claims, not an external hardcoded "correct" convention --
  this is what keeps it from false-positiving on genuinely-correct
  patterns that legitimately skip the setup row (e.g. it correctly leaves
  sedge/shell alone despite sedge's guide loosely referencing "the shell
  cluster stitch", since that's a different name than shell's own
  "shell", not an exact match).
- **Wired into `batch.py`**: `run_batch()` now also re-parses each file
  (separately from `cli.run()`'s own internal parse, so `cli.run()`'s
  single-file contract stays untouched -- these files are small, the
  extra parse is cheap) purely to build the `{name: Pattern}` map
  `cross_variant.check()` needs. Results append a new `CROSS-VARIANT
  CONSISTENCY` section to the text summary and a `cross_variant_issues`
  key to the combined JSON document.
- **Tests**: `tests/test_cross_variant.py` covers the real mismatched
  case, a matching (not-flagged) case, an unrelated-stitches case
  (confirms no false positive on sedge/shell despite loose naming
  overlap), and a no-Stitch-Guide-section case. `tests/test_batch.py`
  adds a true end-to-end `run_batch()` integration test with
  `extract_text` mocked per-filename (no real PDF fixtures needed,
  matching this project's existing synthetic-text testing convention) --
  confirms the cross-variant section actually surfaces correctly through
  the full batch pipeline, not just in the standalone check function.
  Full suite passes (21 tests, 1 skip).
- **Not attempted**: actually determining which side of a mismatch is
  "correct" -- the check only reports that two claimed-equivalent files
  disagree, exactly as the real case required a human (with an external
  video reference) to resolve which one was actually right. Building
  that judgment into the tool would mean encoding a crochet-technique
  knowledge base, which is a fundamentally different and much larger
  scope than anything else this project does.

## Eleventh real-sample batch (Jul 4, 2026) — tote bag (waffle stitch)
One file. Two real, unrelated findings -- a genuine parser gap (new row-
shorthand phrasing) and a genuine content defect (wrong chain-skip
convention for the named stitch), the latter requiring three rounds of
back-and-forth with an external source before landing on the right
answer. Worth reading in full if a similar "the video says X" claim comes
up again -- the first two attempts to resolve it were each wrong in a
different, instructive way.

### Parser gap: "Repeat Rows P-Q x N more times." with no row-range label
Running the QA tool immediately produced a false `"No instructions are
given for Rows 4-79"` error. The pattern used `"Repeat Rows 2-3 x 38 more
times."` as a standalone sentence -- unlike the previously-supported
`"Rows 4-79: Repeat Row 2."` shorthand, this has NO leading row-range
label at all, only a repeat count. **Fixed** in `pattern_parser.py`: a
new regex anchors immediately after the LAST already-parsed occurrence of
the referenced range's own last row (e.g. Row 3), spanning `N * (Q-P+1)`
more rows; if no such anchor exists (e.g. a typo referencing a row that
was never parsed), it's left unrecognized rather than guessed. Hand-
verified the row math first (1 + 1 + 1 + 38×2 + 1 = 80 rows, ending
correctly on the row type the guide describes). Tests in
`tests/test_pattern_parser.py`. With this fixed, the pattern's own
stitch-count math is fully clean using its existing "4th ch from hook"
Row 1 wording -- which turned out to matter a lot for the next part.

### Content defect: wrong chain-skip convention for Waffle Stitch's Row 1 -- three rounds to resolve
The user flagged, from a YouTube video, that Row 1 should skip only 1
chain ("2nd ch from hook"), not 3 ("4th ch from hook" as generated).

**Round 1 (wrong on my end)**: pointed out that "4th ch from hook" is the
generic US double-crochet convention (skip 3, matching a ch-3 turning-
chain-equivalent), and that switching to "2nd ch from hook" would break
the row's own stated count (72 chain - 1 = 71 sts, not the declared 69).
Both true, but beside the point -- I was defending the *generic* dc
convention without checking whether THIS specific named, sourced
technique actually follows it.

**Round 2 (closer, still wrong)**: identified the video as Bella Coco's
"How to crochet the Waffle Stitch" -- confirmed via `oembed` (full video
pages don't render through WebFetch, but oembed reliably returns title/
author) -- and via web search that her patterns are written in **UK
terminology**, where "double crochet" is a different, shorter stitch
than the US term (UK dc = US sc). Correctly concluded the video's "dc"
and this pattern's US "dc" aren't the same stitch. But a search-result
snippet paraphrase claimed her tutorial specifies "third chain, not
second" -- and when the user then handwrote out Row 2/Row 3 from memory
based on the video, Row 3's stitch math (checked the same way as Round
1's foundation-row check) didn't divide evenly. Flagged this discrepancy
directly instead of accepting the recalled description at face value --
the right move, since the exact wording mattered and secondhand
paraphrase/memory wasn't precise enough to resolve it.

**Round 3 (resolved)**: the user provided a screenshot of Bella Coco's
actual published written pattern (blog.bellacococrochet.com/waffle-
stitch/), in UK terms. Translating precisely (UK tr -> US dc, UK FPtr ->
US FPdc) and checking the arithmetic:
- Row 1: `dc in 3rd ch from hook (skipped 2-ch does not count as st)` --
  skip 2, not skip 3 as LoopDreams generated, and not skip 1 as the
  user's first video-recall suggested either.
- Row 2/Row 3 translated exactly (not the user's earlier from-memory
  version) both resolve cleanly: 69 sts - 3 (edges) = 66, / 3 = exactly
  22 repeats each.
- Critically: the canonical construction requires the foundation chain
  to be `3n + 2` for the resulting stitch count to be a clean multiple of
  3 (needed for Row 2/3's own repeat math). LoopDreams' foundation of
  Ch 72 does NOT satisfy this (72 isn't `3n+2` for any integer n) -- with
  the *canonical* skip of 2, Ch 72 gives 70 sts, which does NOT divide
  cleanly for Row 2/3 (66.67). LoopDreams' actual "skip 3" choice is what
  makes Ch 72 produce a workable 69 stitches (a clean multiple of 3) --
  an internally self-consistent variant, but not a faithful reproduction
  of the named, sourced technique. **Confirmed real defect**: both Row 1's
  wording and the foundation chain count need to change together (e.g.
  Ch 71 -> 69 sts with the corrected "3rd ch from hook", leaving Rows
  2-80 unchanged since 69 sts still resolves the same way).
- **The lesson**: neither "internally self-consistent" nor "matches
  generic stitch-family convention" is sufficient to confirm a named,
  sourced stitch is constructed correctly -- only checking against the
  actual verified source settled it, and it took three passes (generic-
  convention defense, video-title + secondhand-paraphrase, actual
  published-pattern screenshot) to get there. Each intermediate step was
  reasoned about carefully rather than accepted at face value, and each
  wrong conclusion was caught by the same discipline that's been used
  throughout this project: check the arithmetic before trusting an
  answer, whichever direction it points.

**Tool addition**: `checks/known_constructions.py` -- a small, explicit
reference table of verified stitch constructions (currently one entry:
Waffle Stitch, sourced to Bella Coco's published pattern), checked
against any pattern whose own Stitch Guide heading names a stitch in the
table. Flags (a) a Row 1 chain-skip that doesn't match the verified skip,
and (b) a foundation chain that doesn't satisfy the verified stitch
multiple. Both as warnings, not errors, since a pattern can still be
internally self-consistent while deviating from the named technique --
this is a "worth confirming" flag, not a hard failure, the same posture
as the cross-variant check. Deliberately kept small: entries are only
added after a real, human-verified case, never speculatively, to avoid
false-positiving on legitimate variants of a stitch family that share a
name loosely. Tests in `tests/test_known_constructions.py` cover the real
mismatched case (both warnings fire), the corrected/canonical case (no
warnings), an unrelated stitch name (not checked), and no-Stitch-Guide-
section (not checked). Wired into `cli.run()` directly (not just
`batch.py`, since this check operates on one pattern at a time, unlike
`cross_variant.py`). Full suite passes (27 tests, 1 skip).
- **Not attempted**: broader coverage of other named stitches. This
  table is intentionally minimal and grows only from real, sourced cases
  -- the same discipline as `cross_variant.py`'s "don't add features
  beyond a verified real case" approach.

## Twelfth real-sample batch (Jul 5, 2026) — tote bag with lining + zipper
First LoopDreams sample to add a lining/zipper component on top of the
crocheted body (previous tote bags stopped at handles). Also the first
sample whose PDF genuinely needed OCR and didn't have it available --
surfaced a real extraction crash, a real parser gap, and a real content
defect, all in the same file.

- **Extraction crash, fixed**: this PDF's trailing screenshot/confidence-
  summary pages have ZERO embedded text at all -- unlike every prior
  sample, which always had at least a URL/timestamp footer keeping those
  pages above `MIN_CHARS_BEFORE_OCR_FALLBACK`. That pushed them into the
  OCR fallback path, and this environment doesn't have `pdf2image`
  installed, so `extract_text()` crashed with `ModuleNotFoundError`
  instead of returning the (perfectly readable) real pattern content on
  the earlier text-layer pages. **Fixed**: `_ocr_pages` now catches
  `ImportError` (broadened from a narrower `ModuleNotFoundError` catch,
  to also cover a partially-broken install) and returns empty strings
  for the affected pages with a printed warning, instead of crashing the
  whole extraction. OCR is a fallback for genuinely scanned pages, not
  something that should hard-crash QA of an otherwise-fine PDF just
  because it's unavailable in a given environment. Tests in
  `tests/test_extraction.py` simulate the missing-dependency case
  deterministically (via mocking `__import__`) rather than depending on
  whatever happens to be installed wherever the suite runs.
- **Parser gap, fixed**: neither `"Adding a Zipper & Liner"` nor
  `"TESTER EXPECTATIONS"` (a new heading wording, distinct from the Jul 4
  batch's `"TESTER FEEDBACK"`) were recognized `SECTION_HEADERS`. Both
  got silently absorbed into `"finishing"`'s `raw_text`, which broke the
  Handles component's own `"(N sts)"` extraction -- that regex anchors to
  the end of the whole blob to find the trailing count, and with
  unrelated trailing content (zipper/liner instructions, then the entire
  tester questionnaire) glued on, the real count was no longer at the
  true end. Produced a false "Handles gives real stitch construction
  instructions but never states an expected stitch count" warning on a
  pattern that actually states one. **Fixed**: added both headings to
  `SECTION_HEADERS` -- `"tester feedback"`/`"tester expectations"` as
  `ignored_meta` (same treatment as `"confidence summary"`: a request for
  the human tester's own notes, not pattern content), `"adding a zipper &
  liner"` as its own new `"zipper_liner"` section type (real pattern
  content that needs its own completeness check -- see below, not just a
  boundary fix). Tests in `tests/test_pattern_parser.py`.
- **Content defect, confirmed and now caught automatically**: the
  `"zipper_liner"` section's own heading explicitly promises both a
  zipper AND a liner, but the body only ever gave liner installation
  instructions -- the word "zipper" appears exactly twice in the whole
  document (the Materials list heading, and this section's own title)
  and never again in any actual instructional sentence. A tester
  literally has no way to complete the zipper step from this pattern as
  written. **Added** `_check_zipper_liner_section` to
  `checks/completeness.py`: flags (as an error, same severity as a
  missing Materials/Finishing section) when a `"zipper_liner"` section
  exists but its body is missing "zipper" and/or "liner"/"lining"
  content. Tests in `tests/test_zipper_liner_check.py` cover missing-
  zipper (the real case), missing-liner (for symmetry), both-present
  (not flagged), and no-such-section (not checked).
- **Liner technique spot-checked against a user-provided reference**
  (Mason Jar Yarn Designs, "Adding A Fabric Lining to your Crochet Bag")
  and found consistent, not defective: both use the same core sequence
  (fold fabric right-sides-together, sew the side seams, turn right-side
  out, nest inside the finished bag, hand-stitch the folded top hem to
  the bag's top edge). LoopDreams' specific fixed hem/seam-allowance
  numbers (0.5in side seam, 0.75in top hem) are a reasonable
  simplification of the reference's "size it to your actual bag" approach,
  not a contradiction. Fabric cut dimensions (15in x 33.5in) independently
  verified against the pattern's own stated 14in x 16in finished size:
  14+1=15 and 2(16)+1.5=33.5, both exact. No defect found here --
  included to record that the comparison was actually done, not skipped,
  given the user had proactively gathered reference material for this
  exact scenario.
- **Final result**: was previously uncheckable at all (crashed before
  reaching the checks). After all three fixes: **FAIL** (1 error -- the
  real missing-zipper-instructions defect; 0 warnings; stitch-count math,
  terminology, and the linen-stitch body -- using the ch-1-space
  phrasing fixed two batches ago -- all verify cleanly).

## Thirteenth real-sample batch (Jul 6, 2026) — same 10 throw-blanket
## variants, regenerated
Best batch result yet: 9 PASS / 1 REVIEW / 0 FAIL. Notably, this batch
confirms **two previously-reported real content defects were actually
fixed on LoopDreams' side**, not just internal tool changes -- the first
direct evidence this feedback loop (QA finding -> reported -> LoopDreams
regenerates -> re-verify) is working end to end.

- **Waffle Stitch's chain-skip defect is fixed**: Row 1 now reads "Dc in
  3rd ch from hook (skipped 2-ch does not count as st) and in each ch
  across", on a Ch 242 foundation. This is *exactly* the corrected
  construction verified against Bella Coco's published pattern (tote bag,
  Jul 4 batch): skip 2 (not 3), and 242 satisfies the required "multiple
  of 3, plus 2" ((242-2)/3 = 80 clean). `checks/known_constructions.py`
  confirms both independently -- no warnings from that check on this
  file.
- **Linen's missing setup row is fixed**: Linen's own Stitch Guide
  "Foundation:" line now reads "SC in 2nd ch from hook and in each ch
  across" (the same plain, unambiguous whole-row shape Moss has always
  used) followed by a separate Row 2 for the alternating pattern --
  instead of the old ambiguous "SC in 2nd ch from hook, *ch 1, skip 1 ch,
  SC in next ch; rep from * to end" mixed shape that jumped straight into
  alternating with no setup row (the exact inconsistency `cross_variant.py`
  was built to catch, Jul 2 batch tenth round). The body's own Row 1
  matches the guide change. Result: Linen now resolves with zero
  warnings for the first time across every batch this project has QA'd --
  the recurring "Row 1 cannot verify" warning is gone because the
  underlying ambiguous construction itself is gone, not because the tool
  changed.
- **Tool gap found and fixed**: the corrected Waffle Row 1 introduced a
  new clause shape our own `foundation_into_chain` regex didn't allow --
  a parenthetical clarification ("(skipped 2-ch does not count as st)")
  inserted between the ordinal clause and "and in each ch across". This
  fell through to unrecognized, which cascaded into a false "Row 1 reads
  like non-stitch content" completeness warning on an otherwise-already-
  fixed, correct row. **Fixed**: the regex now optionally allows any
  parenthetical there. Tests in `tests/test_stitch_parser.py` cover both
  the new phrasing and confirm the plain shape (no parenthetical) still
  works unchanged.
- **Batch result**: sedge, waffle, linen, moss, bobble, tr, dc, hdc, sc --
  all PASS. shell -- REVIEW (1 warning, the same pre-existing "centre dc
  of next shell" landmark-reference math limitation from the Jun 27
  batch, unchanged and expected). Full suite passes (36 tests, 1 skip).

## Fourteenth real-sample batch (Jul 7, 2026) — Mittens (thumb gusset)
First new pattern TYPE beyond blankets/tote bags: a Mittens pattern, and
the first continuous-spiral/amigurumi-style construction this project has
QA'd -- magic ring foundation, no join/turn, decrease rounds, a thumb
gusset (held stitches + bridge chain), and a drawstring-cinch closure.
Explicitly asked "do we recommend building this out now or parking it" --
recommended building it now (same bar as the Jun 27 six-clause-shape
batch: every new shape here is driven by this one real, hand-verified-
correct sample, not speculative), given the false-positive ERROR had to
be fixed regardless and LoopDreams has been shipping a new pattern type
roughly every couple of days.

- **Hand-verified the entire pattern correct before touching any code**:
  traced all 28 rounds by hand, including the thumb gusset region growing
  4 -> 6 -> 8 -> 10 sts across rounds 6-8 (a textbook-correct gusset
  increase), the set-aside/bridge-chain transition math at round 9
  (36 sts - 10 held + 2 bridge = 28, provably independent of exactly
  where the gusset falls in the round), all 12 decrease rounds down to
  each closure, and both drawstring-cinch closures (fingertip, thumb
  tip). Confirmed correct. The automated tool's *initial* output (4
  errors, 35 warnings) was almost entirely noise/false alarms from never
  having seen this construction style before -- this is the reference
  point for everything fixed below.
- **Real false-positive ERROR, fixed (highest priority, confidently
  wrong not just unverifiable)**: `_check_row`'s each_st dispatch assumed
  an `each_st_across`/`each_st_around` clause is always the WHOLE row (no
  preceding real content) -- true for every prior sample, but not for
  this one, where short-row increases ("2 sc in each of next 2 sts, sc
  in each of next 2 sts") precede a trailing "sc in each st around to
  end." The dispatch ignored everything before that trailing clause and
  verified the row as if it were bare "sc in each st around" from the
  start -- 30 sts in, 30 out expected, but the pattern (correctly)
  declares 32/34/36. **Fixed**: `_check_row` now sums any pre/post
  clauses around the each_st clause and feeds the adjusted totals through
  (`_check_each_st` gained `pre_consumes`/`pre_produces` params). Verified
  the fix doesn't just paper over a real mismatch: a deliberately-wrong
  synthetic declared count is still caught as a real error (`tests/
  test_gusset_and_closure_rows.py`).
- **Magic-ring foundation**: `pattern_parser.py` previously only
  recognized `Foundation: Ch N` -- a magic-ring foundation ("magic ring.
  30 sc in ring") has no chain at all. Added recognition, plus a new
  `Pattern.foundation_is_magic_ring` flag. Used to suppress the "which
  numbered chain to start in" ambiguity check (both in `stitch_count.py`
  and `completeness.py`) -- a magic ring has no turning-chain-skip
  concept whatsoever, so that ambiguity genuinely doesn't apply, unlike
  every prior sample's real chain foundations.
- **New clause shapes added to `stitch_parser.py`** (all driven directly
  by this sample's actual text): back-loop-only/front-loop-only infix on
  `each_st_across`/`around`; an optional "remaining" qualifier on the
  same (`"each remaining st around"`); `each_of_position` extended from
  `first|last` to also accept `next`; a new increase shape ("N `<stitch>`
  in each of next/first/last M sts" -- N copies into EACH of M stitches,
  distinct from the plain 1:1 `each_of_position` pickup); a bare stitch
  token with no positional phrase at all (`sc2tog`, which already had a
  fixed ratio in `abbreviations.STITCH_MATH` but had no clause shape to
  reach it); marker-placement and inline colour-change clauses as no-ops;
  `held_aside` (`"place the next N sts on a holder..."`); `bridge_chain`
  (`"ch N to bridge the gap"`); `each_st_to_marker` (a partial round
  completion stopping at a marked point, left unverifiable *at the clause
  level* -- see the gusset-transition row handler for why the row's
  total is still knowable); `held_gusset_resume` (`"sc in each of the N
  held gusset sts"`, resuming stitches set aside earlier); an
  evenly-across-bridge pickup; and a "closure" clause type for the
  drawstring-cinch sentence's several comma-split fragments (`"leaving a
  long tail"`, `"thread the tail through..."`, `"pull tight to close..."`,
  `"...weave in the end"`).
- **New dedicated row-shape handler, `_check_gusset_transition`** (mirrors
  the existing `_check_foundation_into_chain` precedent): detects a row
  containing both a `held_aside` and a `bridge_chain` clause, and computes
  `produced = in_count - held + bridge` directly -- correct regardless of
  exactly where the gusset falls within the round, matching the by-hand
  proof above. Still an actual check, not a rubber stamp: a deliberately-
  wrong declared count in the same shape is still caught as a real error.
- **`held_gusset_resume` forces a fresh sub-count**: a row resuming held
  stitches (e.g. starting the thumb) is NOT a continuation of the
  immediately-preceding row's count -- that row is usually a different
  part of the piece entirely (here, the fingertip closure). `_check_row`
  now detects this clause type and overrides `in_count` to `None` for
  that row, falling through to the normal flat-sequence path, which still
  verifies `produced == declared_count` from the row's own explicit
  numbers -- and still catches a wrong declared count as a real error.
- **New terminal "closure" row shape**: a row whose only content is
  `fasten_off`/`closure`/`note` clauses doesn't produce or consume
  stitches in the normal sense -- it gathers up whatever's left and
  closes the piece. The old model would compute `consumed = 0` and
  compare against `in_count`, a guaranteed false mismatch. Now checked as
  its own shape: the declared count must simply match what was carried in
  from the previous row (a real, meaningful invariant -- a wrong number
  here is still caught).
- **New parser gap, unrelated to the construction style**: every row
  states BOTH a stitch-abbreviation count and a generic count, e.g.
  `"...(30 sc) (30 sts)"`. The existing greedy capture correctly anchors
  the declared count on the LAST `"(N sts)"` (same reasoning as the Jun
  28 duplicated-count fix), but left the earlier `"(N sc)"` embedded in
  the row's instruction text as noise on literally every row. Fixed by
  stripping a trailing `"(N sc)"` off the captured instruction text.
- **Two genuine, confirmed content defects, now caught automatically**:
  (1) the pattern's title identifies it as Mittens -- an item always made
  as a matched pair -- but the body only ever constructs one mitten, with
  no "make 2"/"second mitten"/pair instruction anywhere; a tester
  following this exactly ends up with a single mitten. Added
  `_check_paired_item`: a small, explicit list of unambiguously-paired
  item types (mittens, gloves, socks -- deliberately NOT generalized to
  "everything with two of something," since e.g. a hat or scarf is
  legitimately single-piece), checked against the pattern's own title,
  flagged only if no "second piece" language appears anywhere in the
  pattern text. (2) the second colour is referred to as both "Colour 2"
  (Foundation, Row 3) and "Colour B" (Rows 4-5), both paired with the
  same name ("Moss"), never reconciled. Added
  `_check_colour_naming_consistency`: collects every colour identifier
  paired with every colour name across the pattern's own text, flags any
  name mapped to 2+ distinct identifiers -- detected purely from what the
  pattern itself says, not an external naming convention.
- **Tests**: `tests/test_stitch_parser.py` (new `TestMittensClauseShapes`,
  every new clause shape in isolation), `tests/test_gusset_and_closure_
  rows.py` (new file: magic-ring foundation, the pre-clauses-before-
  each_st fix, gusset-transition math, held-resume fresh-start behavior,
  terminal-closure rows -- each with both a correct case AND a
  deliberately-wrong case, to confirm these are real checks and not rubber
  stamps), `tests/test_pattern_parser.py` (duplicate `(N sc)` stripping),
  `tests/test_paired_item_and_colour_naming.py` (new file: both new
  completeness checks, each with a flagged case, a not-flagged/fixed
  case, and -- for the paired-item check -- a non-paired-item title
  confirming no false positive). Full suite passes (65 tests, 1 skip).
- **Final result**: was previously **FAIL** (4 errors, 35 warnings, almost
  entirely tool noise/false-positives). After all fixes: **FAIL** (1
  error, 1 warning) -- now down to exactly the two real, confirmed
  content defects, with all 28 rounds of genuinely correct stitch-count
  math verifying silently.

## Fifteenth real-sample batch (Jul 8, 2026) — Shawl, Coaster, Dishcloth
## (14 patterns, 3 brand-new pattern types)
Three new pattern TYPEs in one batch: a triangular top-down Shawl (sedge,
moss, tr, dc, hdc, sc -- 6 variants, 149 rows each), a joined-round flat
Coaster motif (dc, hdc, sc), and a flat-panel Dishcloth (linen, moss, dc,
hdc, sc). Asked "how should I scope today's tool work" after finding a
significant confirmed defect plus substantial new tool gaps across all
three types -- explicitly chose to build out full support for all three
(same bar as the Jul 7 mittens batch: every gap here is driven by real,
now-understood samples, not speculative).

- **Coaster introduces a genuinely new construction style**: JOINED
  rounds (magic ring -> `sl st ... to join` closes each round), distinct
  from mittens' continuous-spiral (never joins). New clause shapes in
  `stitch_parser.py`: `join` (`"sl st to top of ch N to join"` for
  dc/hdc, and `"sl st to first <stitch> to join"` for sc, which has no
  counted turning chain to join back to -- same no-op, two anchor
  phrases, both matched by one broadened `_RE_SL_ST_JOIN`); `same_st`
  (`"dc in same st"`, hand-verified against the real file's rounds 1-2 as
  consumes=1/produces=2*ratio, since the preceding bare "Ch 3" carries no
  stitch value of its own here); an optional leading-count multiplier on
  `each_st_across`/`each_st_around` (`"2 dc in each remaining st
  around"`); and a new magic-ring-with-counted-turning-chain foundation
  shape (`"Magic ring. Ch 3 (counts as first dc), 11 dc in ring..."` --
  the counted chain always represents exactly 1 stitch regardless of how
  many literal chains form it).
- **Real confirmed content defect (coaster)**: no Finishing/assembly
  section and no explicit fasten-off anywhere in the body. Investigated
  whether this should be suppressed as a false positive (the way
  continuous-spiral drawstring closures self-close without one) --
  concluded it's a genuine gap: joined-round motifs don't self-close the
  way a spiral's cinch does, so the existing `_check_fasten_off`/`_check
  completeness` checks are correct to flag it. Round 3's stitch-count
  math (35 remaining sts ÷ 3-st repeat unit doesn't divide evenly) is
  also a likely real defect, not a tool artifact -- rounds 1-2 verify
  exactly under the identical model.
- **Dangerous unvalidated-assumption fix, `literal_next`**: this clause
  (`"N <stitch> in next M sts"`) previously treated ANY leading count as
  an unconditional "N per EACH of M sts" multiplier. Checked whether any
  real sample or test had ever exercised a leading count > 1 combined
  with "in next M sts" -- none had. The dishcloth sample introduced the
  first real case, but it's the `N == M` shape (`"45 DC in next 45
  sts"`), a redundant restatement meaning 1 per stitch, NOT a multiplier.
  Fixed to resolve only the validated `N == M` case; the untested `N !=
  M` combination is now left honestly unverifiable instead of guessed.
- **Dishcloth parser gaps**: foundation line can carry a leading colour
  clause (`"Foundation chain:With Colour 1 — Honey, Ch 48, turn."`) --
  previously only bare `"Ch N"` matched. Row-opening colour join
  previously required a single-letter identifier + colon
  (`"With Colour B — Moss:"`); this sample uses a numbered identifier
  with a comma (`"With Colour 2 — Moss, 45 DC in next 45 sts."`) --
  broadened both `row_re` and `repeat_ref_re` to accept either. All 5
  dishcloth variants now PASS clean.
- **Shawl Row 1 foundation-chain-skip ambiguity, new shape**: the
  existing each_st-clause-based ambiguity check (added for an earlier
  batch) didn't cover a flat INCREASE sequence worked directly off the
  raw chain with no each_st clause at all (`"2 SC in first st, SC in
  next st, 2 SC in last st"`, consuming only 3 of a 4-ch foundation, no
  ordinal clause explaining the skip). Extended both `stitch_count.py`'s
  `_check_flat_sequence` (new `is_foundation_transition` param,
  downgrades a confident ERROR to an honest "unverifiable" WARNING) and
  `completeness.py`'s `_check_foundation_row_ambiguity` to cover this
  shape, mirroring the existing each_st-based handling.
- **Shawl "missing fasten off" false positive, fixed**: the Border's own
  leading `"Fasten off."` (before it re-joins yarn to work the border
  itself) wasn't recognized as satisfying the body's fasten-off
  requirement. `_check_fasten_off` now checks the border row's first
  clause for this.
- **Real confirmed content defect (shawl border geometry)**: hand-
  computed the border's own stated formula (`[3 sc in corner, sc in
  each st across flat edge] x2 + [3 sc in corner, 1 sc per row-end along
  side edge] x2` -- a rectangular 4-edge template) against the actual
  body_width=301 and total_rows=149, getting 912 sts; the pattern
  declares 320. Root cause: this shawl is geometrically a TRIANGLE (one
  wide edge, two slanted sides), but the border instructions were
  written for a 4-edge rectangle. Confirmed as a real pattern defect, not
  a tool bug -- the existing border-math ERROR check is working
  correctly.
- **moss/sedge used as literal stitch TOKENS for the first time**: every
  earlier moss/sedge sample (throw blanket batches) always spelled out
  the underlying sc/ch1 or sc+hdc+dc construction literally in the row
  text; this shawl uses "MOSS"/"SEDGE" directly as stitch tokens (`"2
  MOSS in first st, MOSS in next st, 2 MOSS in last st"`), the same
  shorthand-token style already used for shell/bobble/etc. Added to
  `abbreviations.COMPOUND_STITCH_WORDS`. This alone did NOT fix it:
  `stitch_parser.py`'s `_BASE_STITCH_WORDS` had its own separately
  hardcoded compound-word list, disconnected from
  `abbreviations.COMPOUND_STITCH_WORDS` -- the actual regex alternation
  the tokenizer uses. Fixed by properly unioning the two sets, closing a
  duplicate-maintenance gap that had been silently there since the
  compound-stitch-word list was first introduced.
- **Two-part latent bug in the compound-ratio solving pipeline
  (`checks/stitch_count.py`)**, only now exercised because every prior
  compound stitch (bobble, shell, etc.) always appeared with an implicit
  multiplier of 1. Moss's row shape uses multiplier-2 clauses (`"2 MOSS
  in first st"`) alongside multiplier-N clauses (`"MOSS in each of next
  N sts"`) in the same row. (1) `_sum_known` (used while ALGEBRAICALLY
  SOLVING an unknown ratio from rows' own declared counts) always
  incremented the unknown-token occurrence count by exactly 1 per
  clause, ignoring the clause's own multiplier -- produced wildly
  contradictory "solved" ratios per row (3, 5, 7, 9...99 implied by
  different rows) instead of a single consistent answer. Fixed to weight
  by `c.explicit_count`. (2) `_zone_sum` (the SEPARATE function used for
  the actual per-row VERIFICATION pass once a ratio has been resolved)
  had the identical bug: `produces += ratio_overrides[c.stitch]` added
  the resolved per-unit ratio once per clause, never multiplied by the
  clause's own multiplier -- would have silently undercounted any row
  using "2 moss..." even after the ratio was correctly solved. Fixed the
  same way. Both moss and sedge now solve to a consistent ratio of 1
  (matching plain-sc-equivalent behavior) across all 149 rows, with no
  contradictions.
- **Real confirmed content defect (shawl moss/sedge)**: "MOSS"/"SEDGE"
  are used throughout the pattern body but never appear in the
  ABBREVIATIONS key at all -- confirmed by reading the actual extracted
  key text, not a parser gap.
- **Duplicate count annotation, generalized further**: the Jul 7 mittens
  fix only stripped a single trailing `"(N sc)"`. This batch introduced
  a same-unit duplicate (shawl: `"(N sts) (N sts)"`) and a different-
  unit duplicate (coaster: `"(N dc) (N sts)"`). Generalized the strip to
  a loop that removes any number of trailing `"(N sc|hdc|dc|tr|dtr|htr|
  ttr|sts?)"` annotations, regardless of unit or how many pile up.
- **Tests**: new file `tests/test_shawl_coaster_dishcloth.py` -- 20 tests
  covering every fix above (literal_next's three-way disambiguation,
  coaster's same_st/join/multiplier/magic-ring-with-turning-chain,
  dishcloth's colour-prefixed foundation and numbered-comma colour join,
  the generalized duplicate-count stripping, the shawl foundation-skip
  ambiguity generalization, the border fasten-off recognition, and the
  moss/sedge compound-token + ratio-solving fix), each with both a
  correct case and a deliberately-wrong case still caught where
  applicable. Full suite passes (85 tests, 1 skip).
- **Final result**: dishcloth (5 variants) now PASS clean. Coaster (3
  variants) FAILs on exactly its real defects (missing Finishing/fasten-
  off, and for dc/hdc a real round-math error). Shawl (6 variants) FAILs
  on exactly its real defects (border geometry mismatch on all 6; moss/
  sedge's undefined-abbreviation error on those 2 variants) -- down from
  an initial wall of hundreds of tool-gap warnings per file to only
  genuine, hand-verified content findings.

## Sixteenth real-sample batch (Jul 10, 2026) — Tote Bag (waffle stitch),
## new "Pattern Test v1" cover-page template
A single new file (Easy Tote Bag.pdf), but a first-of-its-kind cover-page
TEMPLATE change from LoopDreams: "PATTERN TEST V1" branding, a diagonal
"DRAFT" watermark, a "Pattern Overview" + "You Will Need" header pair
replacing "Materials" entirely, a "Seaming Techniques" tutorial section,
a "Tester Feedback" section, and a copyright-style page footer instead of
the earlier URL-based one. The pattern body itself is the
already-validated waffle-stitch tote bag construction (see Jul 4/Jul 6
batches) -- hand-verified correct end-to-end (gauge-to-dimension math,
80-row count, handle count) before touching any code. Asked whether to
build out recognition for the new template now or park it as a one-off;
chose to build it now since both gaps are real, well-understood, and
narrowly scoped (not the large speculative lift a brand-new construction
style would be).

- **Hand-verified the pattern correct first**: gauge is 20 sts/10 rows =
  4in; foundation 71 ch -> 69 sts is 69/20*4 ≈ 13.8in ≈ the declared 14in
  finished width. 32in unfolded panel height / 4in * 10 rows/4in = 80
  rows, exactly matching the pattern's final "Row 80". Handles: Ch 121 ->
  120 sc, matching the declared "(120 sts)". No construction defects
  found -- both tool findings below were extraction/parsing gaps, not
  content problems.
- **New footer format broke the Handles component's trailing count**: the
  existing `_RE_PAGE_FOOTER` only recognized the old URL-based single-
  line footer. This template's footer is a copyright/branding line with
  the page number on its OWN following line ("© 2026 LoopDreams Studio
  Pattern Test v1" / "Page 4"), which `_strip_noise_lines` didn't
  recognize -- it glued onto whatever content preceded it (here, the
  Handles component's own "(120 sts)"), breaking the trailing-count
  regex anchor the same way an unstripped URL footer would have, and
  producing a false "Handles gives real stitch instructions but never
  states an expected count" warning. Fixed with two new patterns,
  `_RE_PAGE_FOOTER_COPYRIGHT` and `_RE_PAGE_FOOTER_PAGE_NUM`.
- **"Pattern Overview"/"You Will Need" replacing "Materials" entirely**:
  gauge/terminology/colours are still given as "Label: value" fields
  (now under a "Pattern Overview" heading instead of "Materials" --
  simple alias added to `SECTION_HEADERS`), but yarn/hook are given as
  plain "You Will Need" bullet-list prose ("4.0 mm (G-6 US) crochet
  hook") with no label structure at all. Since this is a fundamentally
  different shape (unlabeled bullets, not wrapped label values), gave it
  its own section name (`supplies_list`) and a dedicated parser
  (`_parse_supplies_list`) that scans for a yarn and a hook mention
  specifically (skipping the "Yarn needle" notions bullet so it's never
  mistaken for the yarn field itself). `parse()` then folds whatever
  `supplies_list` found into the `materials` section's fields via
  `setdefault`, so a real labeled field is never overridden -- this
  eliminated the false "No Materials section found" error without
  weakening the required-fields check for every other pattern (still
  correctly flags a genuinely missing yarn/hook mention).
- **Known limitation, not fixed (low priority, no incorrect output)**:
  the diagonal "DRAFT" watermark's rasterized characters get scattered
  into the extracted text stream at effectively random points -- e.g.
  "Terminology:US" comes out as "TermiTnology:US" with a stray watermark
  "T" spliced mid-word, breaking the `Terminology:` label match. This
  downgrades `declared_system_source` from `explicit_field` to
  `heuristic` (the heuristic fallback still lands on the correct value,
  "US", since no UK-only tokens appear anywhere in the pattern -- so this
  never produces an actually-wrong result, just a less-confident
  provenance label). Not chased further: unlike the footer/materials
  gaps above, this is sub-word-granularity noise from a rasterized
  watermark, not a stable, well-defined text shape -- any narrow regex
  fix here risks being fragile or over-fit to this one PDF's exact
  watermark rendering.
- **Tests**: new file `tests/test_pattern_test_v1_template.py` (7 tests):
  the copyright/page-number footer stripping, the Handles trailing-count
  no longer corrupted by it, Pattern-Overview-as-materials recognition,
  gauge/terminology/yarn/hook all resolving correctly (including
  `declared_system_source == "explicit_field"` for a non-watermarked
  synthetic sample), the "Yarn needle" bullet not being mistaken for the
  yarn field, and a genuinely-missing yarn field still being caught as a
  real error. Full suite passes (92 tests, 1 skip).
- **Final result**: was FAIL (1 error, 1 warning, both tool artifacts of
  the new template). After both fixes: **PASS** (0 errors, 0 warnings) --
  the pattern itself has no real defects.

## Seventeenth real-sample batch (Jul 12, 2026) — Sweater (dc, hdc, sc),
## first multi-panel garment + first OCR'd sample
Three new files, all completely text-free PDFs (pure vector curves/shapes,
zero embedded text characters, zero images) -- the first sample this
project has needed OCR for at all. Asked the user before installing OCR
tooling (`brew install tesseract`, `pip install pdf2image pytesseract`),
since that's a system-level environment change, not a code change; user
approved. Once OCR'd, this turned out to be the first multi-panel garment
(Back Panel, Front Panel, Sleeves (make 2) as three independently
row-numbered pieces) this project has QA'd, plus a new cover-page
template (colon-less "badge label" formatting) and several OCR-specific
extraction artifacts. Asked separately whether to build out full
multi-panel support now or park it (the architecturally bigger piece of
this batch) -- user chose to build it now.

- **OCR quality caveats, confirmed harmless or worked around**: a
  decorative logo graphic and small icon glyphs before each section
  heading OCR into scattered garbage characters/short tokens ("ypDre",
  "@ PATTERN OVERVIEW", "Wt ABBREVIATIONS", "Q Note:"/"Qy Note:").
  Inconsistent space-dropping around single-digit row numbers ("Row1",
  "Row3", "Row9" alongside normally-spaced "Row 2", "Row 10") and around
  "in each" ("SC ineach st across", one row only). A stray "_" character
  glued onto one row number ("Row 8_"). None of these are pattern
  defects -- all are OCR-rendering noise, addressed below.
- **Title heuristic broken by the logo garbage**: the "first non-empty
  line" heuristic grabbed OCR garbage instead of the real title line.
  Fixed by finding the metadata line ("<Title> - <Level> - <Month> <Day>,
  <Year>", a stable convention across every batch) and using the line
  immediately before it as the title, falling back to the old behavior
  when no such line is found.
- **`_match_section_header` helper, new**: tries an exact header match
  first, then tolerates a single short (<=4 char) leading garbage token
  before a still-exact header phrase -- covers the icon-glyph-prefixed
  headings without risking a false match on unrelated content (everything
  after the stripped token must still be a complete, exact header). The
  same tolerant-prefix idea was applied to `_check_stitch_guide_body_
  mismatch`'s heading detector in `completeness.py` (fixing a false "Q
  Note" named-stitch mismatch -- "Note:" itself is now also added to the
  excluded structural labels, a latent gap even without the icon prefix).
- **Colon-optional badge-label format, both "Row N" and "Foundation"**:
  this template's row/foundation labels are visual badges with NO literal
  colon at all ("Row 2 DC in each st across...", "Foundation Ch 87."),
  unlike every earlier pattern's "Row 2: DC in..."/"Foundation: Ch 87".
  Made the colon optional in `row_re`, `repeat_ref_re`, and the
  foundation-chain regex. This required ALSO widening the instr_text
  lookahead that stops each row's capture at the next "Row N" -- it used
  to only fire when followed by a colon/dash, which (with the colon now
  optional) never fired at all, silently swallowing whole subsequent rows
  into one giant clause blob. Now stops at any "Row N", and uses `(?!\d)`
  instead of a `\b` word-boundary check (the "Row 8_" stray underscore is
  itself a `\w` character, so `\b` doesn't fire between the digit and it
  -- `(?!\d)` doesn't care).
- **Multi-panel construction, the main new capability**: Back Panel,
  Front Panel, and Sleeves (make 2) are three separate row-by-row
  constructions, each restarting its OWN numbering at Row 1 -- the first
  sample where row_start is no longer globally unique within a pattern.
  Added `RoundRow.component` (tagging which piece a row belongs to,
  `None` for every single-piece pattern before this batch) and
  `Pattern.component_foundations` (per-piece foundation chain/magic-ring
  info, same `None`-key convention). `_parse_instructions` now splits its
  section into per-component chunks at each ALL-CAPS heading
  (`_split_component_chunks`/`_RE_COMPONENT_HEADER`, requiring the WHOLE
  line to be uppercase so it can't accidentally match real title/
  sentence-case row text) and parses each chunk independently, tagging
  results with that chunk's component name.
- **Every row-sequence-dependent check updated to reset at component
  boundaries**: `stitch_count.check()` and `_solve_compound_ratios` now
  reset `prev_count`/`prev_label` and re-seed the active foundation
  chain/magic-ring flag whenever `row.component` changes, instead of
  threading a single running count across the whole pattern.
  `completeness._check_row_gaps` now groups rows by component before
  walking for gaps, so each piece's own Row 1 starting over doesn't read
  as "the pattern jumps backward" and a genuine same-component gap is
  still caught precisely.
- **Sleeves' own foundation declared AS a numbered row**: unlike
  Back/Front (which have a separate "Foundation Ch 87." line), Sleeves
  states its foundation as "Row 1 Sleeves (make 2): Ch 35. (32 sts)" --
  no real stitch construction, just a declaration. Detected via
  `_RE_ROW_AS_FOUNDATION`, which captures BOTH the raw chain count (35,
  stored as this component's `component_foundations` entry) and the
  restated post-skip stitch count (32, kept only as the row's own
  `declared_count` for row-gap continuity). Modeled as a single bare
  "chain" clause -- a real latent bug surfaced here: the existing
  no-op-row bypass in `stitch_count.check()` carried a no-op row's
  `declared_count` forward as `prev_count`, which was correct for every
  prior no-op shape (a bare `Repeat Row(s)` back-reference, etc.) but
  WRONG here, since the very next row re-derives straight from the raw
  chain via its own "Nth ch from hook" clause -- carrying 32 forward
  would have made that row subtract the turning-chain skip a second
  time (87 -> 84 style math becoming 32 -> 29). Fixed by special-casing
  a row whose clauses are exactly one bare "chain" clause: skip
  entirely, leaving `prev_count` untouched (`None`, right after the
  component-boundary reset) so the next row correctly re-derives from
  the RAW chain count instead.
- **New clause shape, `each_st_to_last`**: "2 DC in first st, DC in each
  st to last st, 2 DC in last st" (the sleeve increase-row shape). The
  pre-existing broad `each_st_to_marker` pattern (`"<stitch> in each st
  to .+$"`, designed for an actual marker reference) was silently
  swallowing this too, since "last st" matches its catch-all just as well
  as a real marker phrase -- misclassifying a fully well-defined position
  as an unverifiable one. Added a narrower `each_st_to_last` pattern,
  checked BEFORE `each_st_to_marker`, that reuses the existing
  `each_st_across` clause TYPE (not a new one) -- the pre/post each_st
  dispatch already in `checks/stitch_count.py` (added for mittens' short-
  row gusset shaping) handles the surrounding "2 DC in first/last st"
  clauses for free with no further changes needed.
- **"Increase row:"/"Decrease row:" leading label, new no-op**: purely
  descriptive row-type label preceding the real stitch clauses -- the
  increase itself is fully accounted for by the row's own clauses.
  Tolerates a short leading OCR-noise prefix (the stray "_" from "Row 8_"
  above ends up glued onto the front of this label after row-splitting).
- **"ASSEMBLY" as a `finishing`-equivalent heading**: a multi-panel
  garment's finishing content is headed "Assembly" (seaming instructions)
  rather than "Finishing" -- same role, added as a `SECTION_HEADERS`
  alias.
- **Diagram-caption false positive, `_parse_finishing`'s "make N"
  detector**: the Assembly section's diagram caption ("Sleeve (make 2):
  worked cuff-up, increasing evenly from 8 in to 15 in wide over 17 in.")
  matches the same "<Label> (make N):" shape the Handles-style secondary-
  component detector looks for, but it's describing a picture, not new
  construction -- Sleeves' real row-by-row instructions already exist as
  their own component. Fixed by skipping this detection when a component
  with a matching (case/pluralization-loose) name already exists among
  the pattern's own parsed rows.
- **Real confirmed content defect, all 3 variants**: Sleeves' Row 15 is
  completely missing -- the pattern jumps from "Row 14" (44 sts) straight
  to "Row 16" (46 sts), verified against the actual rendered PDF pages
  (not just the extracted text), breaking the established one-plain-row-
  between-increases rhythm every other row in the same section follows
  exactly.
- **Tests**: new file `tests/test_sweater_multi_panel.py` (17 tests) --
  multi-panel row numbering and per-component foundations, no cross-
  component stitch-count bleed, the row-gap check catching a real
  same-component gap without a false cross-component positive, the
  colon-optional Row/Foundation badge format (including the missing-space
  and stray-underscore OCR variants), `each_st_to_last`'s math (both a
  correct case and a deliberately-wrong case still caught, plus
  confirming the real marker-based shape is unaffected), the "Increase
  row" no-op label, the ASSEMBLY alias, and the diagram-caption false
  positive (plus confirming a genuine new "make N" component is still
  recognized). Full suite passes (109 tests, 1 skip).
- **Final result**: all 3 variants were completely unreadable (0
  characters extracted) before OCR setup. After OCR + all fixes: **FAIL
  (1 error)** on all 3 -- down to exactly the one real, confirmed content
  defect (Sleeves' missing Row 15), with the rest of the four-piece
  construction (Back Panel, Front Panel, 2x Sleeves, Neckline) verifying
  cleanly.

## Eighteenth real-sample batch (Jul 15, 2026) — Scarf (moss stitch),
## batch/extraction infra improvements
One new file, confirmed to use the same OCR'd/vector-only export template
as the Jul 12 sweater batch -- the user confirmed this template (no text
layer at all) will be the permanent format for all future patterns going
forward, not a one-off. Prompted two kinds of follow-up work: (1) small
parsing fixes for two more colonless-badge-label variants this template
introduces, found while reviewing this specific file, and (2) a separate,
explicitly-scoped improvement to batch.py/extraction.py's handling of
OCR-heavy batches, since OCR is slow (~15-20s/page) and every future batch
will need it for every file.

- **Title heuristic: "Generated:" label before the date**: this
  sample's metadata line reads "Scarf - Beginner - Generated: July 15,
  2026" -- an extra label before the date that no earlier sample's
  metadata line had. `_RE_TITLE_METADATA_LINE` (added for the Jul 12
  sweater batch to skip past OCR'd logo-graphic garbage) didn't allow for
  it, so the metadata line went unrecognized and the title fell back to
  the logo garbage again. Fixed by making an optional generic `"<word>:
  "` label before the date part of the pattern (not hardcoded to
  "Generated" specifically, since this template is expected to keep
  recurring with possible further label variations).
- **Stitch Guide mismatch check: colonless heading + colonless
  construction labels**: this guide's own heading ("MOSS STITCH") and its
  "Foundation"/"Row 2" construction labels have no colon at all --
  same badge-label convention as Pattern Steps' colonless "Row
  N"/"Foundation" (Jul 12 sweater batch), but this time affecting the
  Stitch Guide section specifically, which `_check_stitch_guide_body_
  mismatch` had never needed to handle before. Both `heading_re` (which
  finds a guide's named-stitch headings) and `construction_re` (which
  finds its own Foundation/Working row text for the construction-overlap
  strategy) required a literal colon, so neither matched anything at all,
  and the check fell through to reporting a false "(unnamed stitch)"
  mismatch on an otherwise fully-correct guide. Fixed narrowly: added a
  SEPARATE, stricter all-caps-only heading pattern (mirrors pattern_
  parser.py's `_RE_COMPONENT_HEADER`) alongside the existing colon-based
  one, rather than loosening the existing one's colon requirement --
  removing that requirement outright would have made it match almost any
  capitalized sentence start in the guide's prose. Made `construction_re`'s
  colon optional too (lower risk there, since "foundation"/"working row"
  are themselves already a strong anchor).
- **Batch/extraction infra, explicitly scoped separately from the file
  review above**: with OCR now a permanent, recurring cost, two follow-up
  improvements were made, per explicit discussion with the user (chose
  "progress printing only" over also parallelizing file processing):
  (1) `extraction.py` now prints a note (to stderr) when a file has pages
  needing OCR, plus a per-page "OCR'ing page N (i/total)..." progress
  line -- previously silent, easy to mistake a multi-minute wait for a
  hang. (2) A real, now much more costly inefficiency found while adding
  this: `batch.py` extracted (and thus OCR'd) every file TWICE -- once
  inside `cli.run()` for the report, and again separately for `cross_
  variant.check()`'s own parsed `Pattern`. Fixed by splitting `cli.run()`
  into `run()` (unchanged, single-file entry point) and a new
  `run_for_pattern(pattern, ...)` that takes an already-parsed `Pattern`;
  `batch.py` now extracts+parses each file exactly once and reuses it for
  both. (3) `batch.py` also prints a "Checking <name>..." progress line
  per file (to stdout normally, to stderr in `--json` mode so it can
  never corrupt the single combined JSON document on stdout).
- **Real content review, this file**: hand-verified correct end-to-end.
  Gauge 16 sts/8 rows = 4in; foundation Ch 34 -> 33 sts (skip 1, standard
  sc convention) -> 33/16*4 ≈ 8.25in, matching the declared "est. 8in
  wide". 145 rows -> 145/8*4 ≈ 72.5in, matching "72in tall". Border's
  own stated formula ([3 sc corner + sc across flat edge] x2 for top/
  bottom + [3 sc corner + 1 sc per row-end] x2 for the sides) computes to
  exactly 368 sts against this scarf's real dimensions (33 sts wide, 145
  rows), matching the declared count exactly -- unlike the Jul 8 shawl's
  border, this one's rectangular template is the CORRECT shape for a
  rectangular scarf, so no mismatch. No real defects found.
- **Tests**: new cases in `tests/test_stitch_guide_mismatch.py` (colonless
  all-caps heading, both a correct-match case and a genuine-mismatch
  case still caught), `tests/test_pattern_parser.py` (the "Generated:"
  label, plus confirming the original no-label metadata format still
  works), `tests/test_extraction.py` (per-page and per-file OCR progress
  notes), and `tests/test_batch.py` (extract_text called exactly once
  per file, the progress line printed per file, and going to stderr
  specifically in `--json` mode without corrupting the JSON on stdout).
  Full suite passes (118 tests, 1 skip).
- **Final result**: was FAIL (1 error, a tool artifact of the new
  template's colonless Stitch Guide labels). After the fix: **PASS**
  (0 errors, 0 warnings) -- the pattern itself has no real defects.

## Nineteenth real-sample batch (Jul 15, 2026, second file) — Scarf
## (moss stitch + slip-stitch ribbing variant)
Same day, same base pattern, but a new "Options: slip stitch ribbing"
variant -- a moss-stitch main panel ("FORMING THE BODY") followed by a
"RIBBING" section adding a slip-stitch-ribbed edging attached
perpendicular to each short end. Surfaced a genuine Tesseract page-
segmentation bug (not just a colon/spacing quirk like prior OCR batches),
a real stitch-math gap ("sl st" never had a fixed ratio), and an
important new architectural distinction: not every ALL-CAPS heading in
Pattern Steps is a genuinely new, independently-numbered piece.

- **OCR reading-order bug, root-caused by rendering the actual page**:
  the extracted text for the Ribbing section was badly scrambled --
  entire runs of "Row N" labels with no instruction text, followed
  separately by entire runs of instruction text with no labels,
  completely decoupled from each other. Rendered the actual PDF page to
  an image and confirmed the real layout is a perfectly clean, unambiguous
  list of "Row N" badge + instruction pairs -- the scrambling was purely
  a Tesseract page-segmentation artifact (default PSM 3, "fully automatic
  page segmentation", badly misjudged the reading order on a page with
  many short, densely-stacked badge+text pairs). Tested PSM 4 and PSM 6
  directly against the problem page -- both read it correctly. Verified
  PSM 6 doesn't regress a genuine multi-column layout elsewhere in the
  SAME file (the Pattern Overview's Finished Size/Yarn/Hook/Yardage
  table) before changing the default, rather than fixing this one page at
  the risk of breaking others.
- **OCR character confusion, "Sl st" -> "SI st"/"S| st"/"sI st"**: the
  lowercase "l" in "Sl st" gets misread as a capital "I" or a pipe "|",
  inconsistently across the same file (alongside correctly-read "sl st"
  elsewhere). Added a narrow post-OCR text substitution (`\bs[lI|]\s*
  st\b` -> "sl st") in `extraction.py`'s OCR path specifically -- doesn't
  touch text from a genuine text layer, since this exact confusion is an
  OCR-only artifact.
- **"sl st" never had a fixed consumes/produces ratio -- real gap**:
  every prior sample only ever used "sl st" as a round-closing JOIN
  marker (a no-op), never as the primary working stitch of real fabric
  rows. This is the first sample using it that way (an entire ribbing
  section, worked in the back loop only for a corded texture) --
  `abbreviations.STITCH_MATH` only had it in `NEUTRAL` (for US/UK
  detection), with no ratio, so every row using it as a real stitch came
  back "no fixed consumes/produces ratio". Added `"sl st": (1, 1)`.
  Confirmed this doesn't conflict with the existing join-clause patterns
  (`_RE_SL_ST_JOIN` etc.), which are matched first in the clause-
  classification order and never fall through to this lookup.
- **New no-op clause, edge attachment**: "sl st in next 2 sts of the
  foundation chain"/"...of the final row" -- the ribbing strip is fused
  to the main panel row-by-row via extra slip stitches into the panel's
  OWN edge (the foundation chain on one side, the final row on the
  other). A no-op for the ribbing row's own declared width: that width
  is already fully accounted for by the row's OTHER clause(s); this is a
  side action consuming from a DIFFERENT reference frame (the main
  panel's edge), not the ribbing row's own stitch count.
- **"Ch1" (no space) tolerated**, same OCR space-dropping pattern as the
  earlier "Row1"/"Row3" fix, this time on the chain-clause regex itself.
- **Architectural fix: not every ALL-CAPS heading is a new,
  independently-numbered piece.** The sweater's Back Panel/Front Panel/
  Sleeves each genuinely restart their OWN numbering at Row 1. This
  scarf's "RIBBING" heading does NOT -- its rows continue the SAME
  overall numbering straight on from "FORMING THE BODY" (136 following
  135), while still needing its own fresh foundation-chain baseline
  (a narrower strip, not a continuation of the panel's own stitch count).
  These two concerns (row-NUMBERING continuity vs. stitch-count/
  foundation BASELINE resets) turned out to be independent, not the same
  thing as originally modeled for the sweater batch:
  - `completeness._check_row_gaps` now only resets its running row-number
    baseline when a component's own FIRST row genuinely restarts at 1 --
    otherwise it keeps accumulating across the heading boundary, so a
    real continuation (like RIBBING) isn't misread as "the pattern jumps
    backward" or "skips everything before it."
  - `pattern_parser.py` gained a second foundation-declared-as-a-row
    shape, `_RE_ROW_AS_EDGE_FOUNDATION` ("Row 136 With RS facing, join
    yarn to the first stitch of the foundation chain. Ch 11, turn. (10
    sts)"), alongside the existing `_RE_ROW_AS_FOUNDATION` (the sweater's
    "Sleeves (make 2): Ch 35." shape) -- both now matched in a loop
    (rather than just once), since this file re-joins a SECOND time
    later in the SAME "RIBBING" section (the other short end's ribbing
    strip, starting from "the final row"'s edge instead).
  - **Real latent bug found and fixed**: `stitch_count.py`'s existing
    bare-chain-clause bypass (added for the sweater's single Row-1
    foundation-declaration) only correctly handled ONE such reset per
    component -- it updated `cur_foundation_chain` but never cleared
    `prev_count`, so a SECOND reset further into the same component (this
    file's second ribbing strip) silently inherited `prev_count` from
    whatever real row came immediately before it, using the WRONG chain
    for every row after. Fixed by explicitly clearing `prev_count` in that
    bypass (not just leaving it "already None" as the sweater-only case
    had assumed), and refreshing `cur_foundation_chain` directly from
    the resetting row's own chain count rather than relying solely on the
    once-per-component-boundary lookup.
- **Real, rare OCR miss, not chased**: Row 172's actual rendered text is
  "Ch 1, sl st in back loop only..." (identical in shape to every
  neighboring row), but OCR dropped the "1" on this ONE occurrence,
  producing a bare "Ch" with nothing following it. Confirmed against the
  rendered page image. Unlike the systematic patterns above (consistent
  space-dropping, consistent l/I/| confusion), this is a one-off,
  non-systematic single-character miss -- guessing a default number when
  one is missing would risk masking a genuine content error elsewhere, so
  this is left as an honest "unrecognized clause" warning rather than
  patched over.
- **Border stitch-count check: passed, but flagged as a caveat, not a
  confirmed correct value.** The border's declared count (438 sts)
  numerically matches what `_check_border` computes from `body_width`
  (the LAST row's declared count, 10 -- the ribbing strip's own width)
  and `total_rows` (the highest row number seen, 203) -- but this
  pattern's actual finished shape is no longer a simple rectangle (a
  33-st/135-row moss panel with two narrower ribbing strips attached at
  the ends). `_check_border`'s inputs were never designed to represent
  a multi-section shape like this -- the numeric match here likely
  reflects LoopDreams' own border-generation formula agreeing with
  itself (both sides using the same "last row width + total rows"
  shortcut) rather than an independently verified true perimeter. Noted
  as a caveat in the QA report rather than claimed as either confirmed
  correct or confirmed wrong, since verifying the TRUE perimeter would
  need a stated sl-st ribbing gauge this pattern doesn't provide.
- **Tests**: new file `tests/test_scarf_ribbing.py` (12 tests) -- sl st's
  real 1:1 ratio (plus confirming the join-clause no-op still works
  correctly), colonless "Ch1", the edge-attachment no-ops, the RIBBING-
  continuation row-gap fix, RIBBING getting its own foundation (not the
  panel's), stitch math verifying correctly against it (plus a
  deliberately-wrong case still caught), and the core second-reset-
  within-one-component bug (both a correct case and confirming it no
  longer goes stale). New cases in `tests/test_extraction.py`: PSM 6
  actually used, and the sl/I/| character-confusion normalization. Full
  suite passes (130 tests, 1 skip).
- **Final result**: was unreadable in the sense that the OCR reading-
  order bug produced 14 errors/18 warnings of near-total noise. After all
  fixes: **REVIEW** (0 errors, 1 warning) -- down to exactly one honest,
  rare, non-systematic OCR miss (Row 172's dropped "1"), with the entire
  moss-panel-plus-ribbing construction otherwise verifying cleanly
  (modulo the border caveat above).

## Batch-generation integration (Jul 16, 2026) — `from_pattern_json.py`

The sibling `loopdreams` repo built `scripts/batch-test.ts`: a regression
runner that calls `generate-pattern`'s new `dry_run` mode across a curated
matrix of (template, skill level, materials) cases, checking each result
against the app's own in-process `validate-pattern` rule engine (gauge/
size/turning-chain/stitch-multiple math — a simpler, faster rule set than
this tool's, since it runs inside the same request as generation and
never sees rendered text).

Rina asked whether this tool could be leveraged there too. The gap: `dry_run`
produces structured JSON (`rows[]` with `row_number`/`stitch_count`/
`instructions`), not a PDF/docx file — nothing for `extraction.py` to read.
Rather than have the TypeScript side duplicate this tool's text-format
knowledge (section headers, the required trailing `(N sts)` per row,
required Materials fields), added `from_pattern_json.py`: reads a small
JSON payload from stdin, builds the raw text `pattern_parser.parse()`
expects, runs the normal `stitch_count`/`terminology`/`completeness`/
`known_constructions` check pipeline, prints the same JSON report shape
`cli.run_for_pattern` does. Invoked as `python3 -m loopdreams_qa.from_pattern_json`
from the parent of this repo, JSON piped via stdin — no file I/O, no OCR
path touched at all.

Row → text mapping decisions:
- Round-construction output ends `(N dc)`/`(N sc)` etc., not `(N sts)` —
  `row_re` requires the latter to recognize a row. Append a normalized
  `(N sts)` whenever one isn't already present. This mirrors real samples
  this tool was already built against (coaster/mitten batches, Jun–Jul):
  those restate the count twice for exactly this reason, and the tool
  already strips the earlier, now-redundant annotation as noise — so this
  isn't a new behavior, just deliberately triggering the existing one.
- A last row whose instructions start with `Border:` is moved under a
  synthesized `Finishing` heading rather than staying a numbered `Row N:`
  line in `PATTERN STEPS`. The `Row N:` prefix is left in place ahead of
  `Border:` rather than stripped — `_parse_finishing`'s own regex is an
  unanchored `re.search`, so it doesn't matter.
- Rows carrying a non-null `section` (the drop-shoulder sweater's
  Back/Front/Sleeves/Assembly pieces) get an all-caps component header
  line injected before the first row of each new section, matching
  `_RE_COMPONENT_HEADER`'s convention — reuses data the sweater builder
  already tags each row with, no new parsing needed on either side.

**Verified**: piped a real dry-run Coaster payload through by hand — got a
real REVIEW status back (2 stitch-count warnings: "Magic ring" and "11 dc
in ring" aren't clauses `stitch_parser.py` recognizes yet, an honest gap in
this tool's own vocabulary, not a defect in the generated pattern). This is
the expected, correct behavior for an unrecognized construction — flagged
rather than guessed, per this tool's whole design philosophy.

**Known gap, deliberately out of scope for now**: this only validates what
can be derived from the synthesized text approximation. It says nothing
about the real exported PDF's actual layout/formatting (page breaks, font
rendering, images) — validating *that* is a separate problem, to be solved
separately once this text-level integration proves useful in practice.

New file: `tests/test_from_pattern_json.py` (6 tests: row-line
normalization both directions, required-fields presence, the Border→
Finishing move, component header injection, one full pipeline smoke test).
Full suite passes (136 tests, 1 skip).

## "No Finishing" false-positive follow-ups (Jul 17, 2026)

Two of the four flat-panel/oval templates flagged by the batch integration's
"No Finishing/assembly section found" check turned out to be genuine
false positives once examined individually, not content gaps — fixed here
rather than in the sibling `loopdreams` repo's generators. (Dishcloth,
Throw Blanket, and Shawl *were* real content gaps — the sibling repo's
`buildGenericFlatRows`/`buildScarfRows`/moss-linen-waffle-sedge-bobble-shell
builders now fasten off with "weave in ends" instead of a bare "Fasten
off.", same-day fix, not tracked here.)

- **Tote Bag**: `buildToteBagRows` already emits real `Assembly:` and
  `Handles (make N): ...(N sts)` content as its last row (in the default,
  no zipper/liner/pocket configuration `scripts/batch-test.ts`'s seeded
  matrix exercises) — this adapter just never recognized either shape as
  Finishing content, only `Border:`. Renamed `_BORDER_ROW_RE` →
  `_FINISHING_ROW_RE`, broadened to `^(?:Border|Assembly)\s*:` or
  `^Handles\s*\(` (Handles' label is always followed by a parenthetical
  variant clause — `(make 2)`/`(leather, purchased)`/`(make 2,
  shoulder-strap length)` — before its colon, unlike Border/Assembly).
  `_parse_finishing`'s existing `<Label> (make N):` extraction (built
  originally for the sweater's sleeve component) already knows how to pull
  a checkable `RoundRow` out of the Handles shape, so nothing is lost from
  stitch-count verification by moving it under Finishing.
- **Amigurumi Egg**: `buildOvalRoundRows`'s oval foundation is a real
  chain (`Ch 5. Sc in 2nd ch from hook...`), not a magic ring, so it never
  qualified for `_check_finishing_present`'s existing "no seams to join"
  exception — even though it closes with the *exact same* "Fasten off,
  leaving a long tail... weave in the end." clause the magic-ring shapes
  (sphere/cylinder/mitten) use, and is just as seamless a continuous
  spiral. Replaced the `foundation_is_magic_ring` gate with "never turns
  anywhere in the body" — checking every row's clauses for `clause_type ==
  "turn"`, not just the last row. That distinction matters: a flat panel's
  *last* row also just fastens off without turning (same as a continuous
  round's last row), so checking only the last row can't tell a flat
  panel and a continuous-round construction apart — but a flat panel's
  earlier rows always do turn, while a continuous round's never do,
  foundation included. Verified this doesn't swallow the real gaps:
  Dishcloth (still turns on every row but its last) still correctly fails
  "No Finishing" with no explicit Finishing section.

New file: `tests/test_completeness_finishing_exception.py` (4 tests: oval
foundation + closure clause clears the check, oval foundation without a
closure clause still fails it, flat panel with a plain fasten-off last row
still fails it). `tests/test_from_pattern_json.py` gained a
`TestFinishingRowRecognition` case for the Tote Bag Handles shape. Full
suite passes (148 tests, 1 skip).

## Real-pattern triage follow-ups (Jul 23, 2026) — loopdreams_qa#20-23

LoopDreams shipped its own maker-facing issue triage (`report_pattern_issue`
+ `scripts/qa-triage.ts`), which runs the real production pattern backlog
through this tool for the first time at scale. That surfaced four real
generator phrasings this tool had never been exercised against, since the
curated `Batch_Test_Case` matrix never happened to cover multi-colour
colourwork or every Tote Bag add-on combination.

- **#20 — bare colour identifier, no name.** Every colour-clause regex
  (foundation, row-opening, repeat-reference, inline colour-change) required
  a `"-- Name"` suffix (e.g. `"With Colour 2 -- Moss,"`), but the generator's
  *stored* pattern text never actually includes one — the name is a
  frontend-only display enrichment added at render time, never persisted.
  Caused `"unrecognized clause"` on essentially every row of every
  colourwork pattern. Also fixed the far more common plain closing
  `"Fasten off, weave in ends."` (plural, no "and"/"the"), which only the
  amigurumi/mitten drawstring-cinch singular form had matched before.
  Re-ran the real backlog (41 previously-flagged patterns) before/after: 2
  additional patterns now come back clean.
- **#21 — the same bug, missed in a fifth site.** #20 fixed
  `pattern_parser.py`/`stitch_parser.py` but missed `from_pattern_json.py`'s
  own `_FOUNDATION_CHAIN_RE`. A bare `"With Colour 1, Ch 33, turn."`
  foundation row failed `_is_chain_only_foundation`, fell through to being
  rendered as an ordinary numbered row with the *next* row's `stitch_count`
  wrongly stamped onto its own declared count, and `pattern.foundation_chain`
  was never set — the true root cause of a recurring false positive seen
  across 14+ real production Scarf patterns after #20 shipped (`"Row 2:
  ... should produce 31 sts, but the pattern declares 32 sts"`), which
  looked like a real generator bug but was this tool double-applying the
  "-1 for 2nd-ch-from-hook" rule on top of an already-correct chain-to-stitch
  conversion. Re-ran the backlog: that false positive dropped from 14+ to 0.
- **#22 — bare "With White" designator.** Margin/blank cells in a
  picture-grid colourwork design that aren't part of the chosen palette are
  labelled literally `"With White,"` / `"changing to White in the last
  st"` by `generate-pattern`'s own `colourLabel()` (`colourwork.ts`) — no
  "Colour" word at all, so it fell through every one of the same five sites
  #20/#21 had just fixed, which all required that literal word. Confirmed
  against a real production pattern mixing both forms in the same row.
  Re-ran the backlog: `"With White"` false positives dropped from 2 affected
  patterns (57 row-level occurrences) to 0.
- **#23 — Tote Bag's full Assembly/Handles/Pocket/Liner trailing run.**
  `buildToteBagRows` with add-ons emits up to four consecutive
  finishing-shaped rows (Assembly, Handles, Pocket, then an Adding-a-Zipper/
  Liner row), but this adapter only ever checked the single last row against
  `_FINISHING_ROW_RE` — whenever a Liner/Zipper row came last, Assembly/
  Handles/Pocket stayed stuck as ordinary numbered rows, producing genuine
  false stitch-count errors (`"unrecognized clause: 'Assembly'"`). Broadened
  `_FINISHING_ROW_RE` and made `build_raw_text` walk backward from the true
  last row collecting every *consecutive* finishing-shaped row, rather than
  checking only the final one. Also fixed a second real bug this surfaced in
  `_parse_finishing`: collapsing the whole Finishing section into one blob
  let one label's capture bleed into the next label's own text once more
  than one labeled clause was present (e.g. Handles' declared count silently
  overwritten by a later `"(N sts)"` from Pocket's own text) — fixed by
  chunking per-label first, searching each independently. The real
  production Tote Bag pattern that originally surfaced this went from FAIL
  to PASS (0 errors, 0 warnings), and `qa-triage.ts` correctly auto-promoted
  it past `review_needed`.

New tests across `test_shawl_coaster_dishcloth.py`, `test_stitch_parser.py`,
and a new `TestMultipleTrailingFinishingRows` case in
`test_from_pattern_json.py`; each confirmed to fail with the exact real
symptom when temporarily reverted, before being fixed. Full suite passes
(160 tests, 1 skip) as of #23.

## Loop-variant stitches: bl sc / fl sc / hhdc / wc st (Jul 24, 2026) — loopdreams_qa#24

The last open item from the Jul 23 triage round. `bl sc`/`fl sc`/`hhdc`/
`wc st` had been assumed to be typos or test-only data — they turned out to
be real, fully-supported stitches in the app (Back/Front Loop Single
Crochet, Herringbone Half Double Crochet, Waistcoat Stitch), each with its
own stitch guide, yardage factor, and `Stitch_Library` entry in the sibling
`loopdreams` repo (its Stitch_Library skill-tier expansion had reclassified
and wired them in shortly before).
Each is a single insertion-point variant of an existing base stitch (back/
front loop only, front-loop-pull-through, or the post below) with the same
fixed 1:1 consumes/produces ratio as a plain `sc`/`hdc` — not a compound/
decorative stitch needing a pattern-defined construction — so this tool had
simply never learned the words, and every real pattern using one came back
as a mass of "unrecognized clause" findings instead of a real opinion.
Added to `abbreviations.STITCH_MATH`.

**Verified**: re-ran the real production backlog — `"hhdc"`/`"wc st"`/
`"bl sc"` findings dropped to 0, down from several across multiple
patterns. **This closed the last open item from the real-pattern triage
work — the only FAIL findings remaining anywhere in the backlog were the
already-documented "No Finishing" content gap.**

New tests covering both the mid-sentence lowercase form (`"32 bl sc in next
32 sts"`) and the Title-cased sentence-start form (`"Hhdc in 3rd ch from
hook..."`). Full suite passes (162 tests, 1 skip).

## Waffle Tote Bag's dropped turning-chain restatement (Jul 26, 2026) — loopdreams_qa#25

Running the Waffle Tote Bag (post-loopdreams#318/#319 fixes, the tester
round-2 wording/gauge round in the sibling `loopdreams` repo) through this
tool false-flagged all 79 working rows as stitch-count mismatches (68 vs
declared 69).
Root cause: loopdreams#318 dropped the redundant `"Ch 2 (counts as dc)"`
restatement from each waffle row's opener, in response to real tester
feedback that it read as a second turning chain and caused makers to
over-chain. This tool's stitch-count algebra had relied on that exact
phrase's `counted_chain` clause (produces=1) to balance the paired `"skip
first st"` clause (consumes=1, produces=0) — with the restatement gone,
`"skip first st"` alone read as an unbalanced decrease.

`tokenize_round` now recognizes a bare `"skip first st"` at clause index 0
(the row's own opening clause, with no preceding `counted_chain`) as
implicitly balanced by the *previous* row's own trailing `"Ch N, turn."` —
produces=1 instead of 0. Scoped tightly to the literal phrase and clause
index 0 only, so it can't reinterpret a real mid-row decrease (bobble's
`"*dc in next st, skip next st, ...*"`, or moss/linen's chain-1-space
offset) — neither of those is ever clause 0 or says "first". Verified the
older `"Ch 2 (counts as dc), skip first st"` phrasing is untouched (the
skip clause sits at index 1 there, not 0).

**Verified**: re-ran the actual Waffle Tote Bag dry-run payload (14x16in,
24in handles) that originally triggered this — PASS with 0 errors/0
warnings, was FAIL with 79 stitch-count errors before. Control: fed the
tool the OLD pre-#318 wording for the same rows — unaffected, verifies
exactly as before.

Full suite passes (166 tests, 1 skip).

## Scarf ribbing wording fixes (Jul 28, 2026) — loopdreams_qa#26, #27

Two same-day rounds of scarf-ribbing wording fixes, both triggered by
loopdreams' own same-day follow-up PRs to `buildAppliedRibbingPanel` (its
Scarf finish-options feature, still under active tester-feedback iteration
at the time).

**#26** — two fixes found together while investigating a tester-reported
bug:
- **Real breakage from loopdreams PR #333** (unrelated to the reported bug,
  discovered while investigating it): #333 changed the ribbing panel's
  attach-anchor text from "of the foundation chain"/"of the final row" to
  "of the sc row" (a new preliminary sc row worked across the raw edge
  first). `_RE_SL_ST_EDGE_ATTACH` (stitch_parser.py) and
  `_RE_ROW_AS_EDGE_FOUNDATION` (pattern_parser.py) only recognized the older
  wording — every ribbing row in a pattern generated since #333 shipped was
  silently misparsed. Both now also accept "sc row" (old wording kept for
  backward compat).
- **The actual reported bug**: a tester-visible duplicate turning chain in
  scarf ribbing, fixed same-day in loopdreams' `builders.ts`
  (`ribbingAlternatingRow`) — every alternating ribbing row used to restate
  its own leading `"Ch N,"`, redundantly duplicating the previous row's own
  trailing `"Ch N, turn."`. Numerically invisible to this tool's algebra (a
  bare, uncounted chain always produces=0), so a new dedicated completeness
  check (`_check_ribbing_redundant_leading_chain`) flags it directly by text
  shape, scoped to rows inside a "RIBBING" component so it can't misfire
  elsewhere.
- Directly tokenized real ribbing row text (both old-buggy and new-fixed
  wording) via `tokenize_round()` to confirm the exact clause shapes before
  writing the check.

**#27** — two more wording fixes, needed by loopdreams' own further
same-day follow-ups:
1. **Merged ribbing opening row.** `buildAppliedRibbingPanel` now folds the
   preliminary sc pass directly into the panel's own opening row (join → sc
   across → chain straight up, no fasten off/rejoin) — real crocheter
   feedback flagged the earlier two-row version as an unnecessary fasten
   off immediately followed by a rejoin, since the sc pass and the chain-up
   traverse the same edge in the same direction. `_RE_ROW_AS_EDGE_FOUNDATION`
   required the chain-up to immediately follow the join clause with nothing
   in between; now tolerates an optional sc-pass clause folded in the
   middle, with both older phrasings still matching unchanged.
2. **Body-length checkpoint.** loopdreams' new `"Body measures
   approximately X in."` checkpoint (appended to a scarf body's own last
   row before Ribbing/Fringe/Tassels) wasn't recognized at all, flagging a
   spurious "Cannot verify stitch-count math" warning on every such row.
   Added as a no-op `note` clause.
3. **General bug found along the way**: `_split_top_level`'s period-based
   clause splitter was tearing a decimal number like `"19.5"` into two
   separate clauses (`"19"` + `"5"`) — nothing before this had ever needed
   an inline decimal. Fixed: a `"."` with a digit immediately before AND
   after is now part of the number, not a clause boundary.
- Ran a full realistic current-day scarf-ribbing sample (including the
  body-length checkpoint) through the actual `stitch_count.check()`/
  `completeness.check()` pipeline before and after, confirming zero
  spurious issues either way and isolating one unrelated test-data typo of
  its own along the way from the real regressions.

`tests/test_scarf_ribbing.py` updated/extended across both PRs. Full suite
passes (171 tests, 1 skip) as of #26, (176 tests, 1 skip) as of #27.

## Magic-ring/oval foundation clauses + the "bo" bobble abbreviation (Jul 29, 2026) — loopdreams_qa#28

Running `scripts/batch-test.ts` against a local Supabase stack (all 39
curated `Batch_Test_Case` rows — 13 templates × 3 skill levels) for the
first time closed the exact gap this tool had flagged as a known
limitation of its own back on Jul 16 (see "Batch-generation integration"
above: *"'Magic ring' and '11 dc in ring' aren't clauses `stitch_parser.py`
recognizes yet"*). Two related gaps, both real:

- **Magic-ring/continuous-round constructions** (Amigurumi Ball/Cone/Limb,
  Coaster, Mittens, plus Amigurumi Egg's two-sided oval foundation chain):
  `"Magic ring"`, `"N <stitch> in ring"`, `"do not join or turn"`, and a
  `"Ch N (counts as first X)"` variant — only the "first"-less `"(counts as
  X)"` form (used elsewhere, e.g. motif corner rounds) had ever matched.
  `"N <stitch> in ring"` gets a real `literal_count` clause: the ring has no
  independently-stated previous count, so the stated N directly is both the
  consumed "ring size" and (via the stitch's own ratio) the produced count
  — the same "N == N" collapsing already used elsewhere for redundant
  restatements. For the Coaster's counted-chain joined-round shape, a
  tokenize-time adjustment makes the counted chain claim 1 of the ring's own
  slots (`consumes=1`) right after a `"Magic ring"` clause specifically —
  `pattern_parser.py`'s own magic-ring foundation detection already folds
  that chain's implicit stitch into the ring's total size (`foundation_chain
  = N + 1`), so the row's own consumed total has to reach that same N + 1.
- **Tote Bag advanced's `"*bo in next st"` bobble abbreviation** — the
  generator hardcodes this literal `"bo"` text inline
  (`buildToteBagRows`'s `isBobble` branch) and never emits an
  abbreviation-key definition for it anywhere in the pattern text, so the
  existing per-pattern `custom_compound_tokens` mechanism (built for
  exactly this class of problem — its own docstring cites a real "bobble
  tote bag, Jun 29 batch" sample) could never catch it, since that
  mechanism needs such a definition to recognize a token at all. Confirmed
  against `builders.ts` that a bobble is always a fixed
  1-in/1-out stitch regardless of which pattern uses it (unlike
  shell/cluster/moss, whose construction genuinely varies pattern to
  pattern) — so `"bo"` is taught as a real, always-known ratio in
  `abbreviations.STITCH_MATH`, the same category as `bl sc`/`fl sc`/`hhdc`/
  `wc st` from #24, rather than a per-pattern compound token.

**Verified against the real integration path, not just hand-written
text**: piping realistic row text through `from_pattern_json.build_raw_text`
+ `parse()` + `stitch_count.check()` (not just `tokenize_round()` in
isolation) caught two things a text-only check would have missed —
`pattern_parser.py`'s `row_re` only ever recognizes a row via a trailing
`"(N sts)"` annotation, never the stitch-abbreviation unit the generator
embeds inline (e.g. `"(12 dc)"`), which would have made early hand-written
unit tests pass *vacuously* (0 rows actually parsed) without this check;
and the missing "first" variant of `"counts as"`, only found by tracing
through why a from-real-payload Coaster round still didn't balance after
the ring-literal fix alone.

Left untouched: the accepted "No Finishing" content gap on Dishcloth/Shawl/
Throw Blanket (product decision, out of scope, see the Jul 17 entry above).

New files: `tests/test_magic_ring_foundation.py`,
`tests/test_bobble_abbreviation.py` (27 new tests total, covering both
clause-level `tokenize_round()` checks and full-pattern
`parse()`/`stitch_count.check()` verification per construction, including a
wrong-declared-count regression check for each). One pre-existing test in
`tests/test_stitch_parser.py` updated: its arbitrary custom-compound
placeholder token happened to be `"bo"`, renamed to `"zz"` now that `"bo"`
is a real recognized token. Full suite passes (203 tests, 1 skip).

## Split "skip the first N chain(s) from the hook" foundation clause (Aug 1, 2026) — loopdreams_qa#30

Running `scripts/batch-test.ts` from loopdreams against production surfaced
Row 1 (or Row 1-2) as an "unrecognized clause" REVIEW on 35+ of 42 test
cases — nearly the whole flat-panel matrix (Scarf, Sweater, Tote Bag, Throw
Blanket, Dishcloth, Cardigan, all three square-Coaster variants, every skill
level). Not a generator bug: this is real, current, widely-used output from
`generate-pattern/builders.ts`'s `skipChainsClause()` helper, shared across
most flat-row builders. It states the foundation start as two sentences
instead of the single ordinal clause `foundation_into_chain` already
recognized:

```
Skip the first 1 chain from the hook (it doesn't count as a stitch). Sc in
the next chain and in each ch across.
```

Neither half matched any existing shape — `foundation_into_chain` requires
an ordinal ("2nd ch from hook"), and nothing recognized a bare "skip the
first N chain(s)... (it/they doesn't/don't count as a stitch)" clause or a
non-ordinal "in the next chain and in each ch across" continuation.

Fix, in `stitch_parser.py`: two new regexes —
`skip_first_chains_from_hook` (matches the skip sentence, singular/plural
both handled, `explicit_count` = N chains skipped, `consumes=0`/`produces=0`
since it's a skip, not a stitch) and `foundation_stitch_in_next_chain`
(matches the stitch sentence alone, left deliberately unverifiable —
`consumes`/`produces=None` — if it ever appears unpaired, since the
starting position genuinely isn't stated without the skip clause ahead of
it). A new post-processing pass in `tokenize_round()` (same convention as
the existing "skip first st" row-opener and "Magic ring" + counted-chain
fix-ups) then detects the two clauses adjacent and folds them into a single
real `foundation_into_chain` clause with `explicit_count = N + 1` — skipping
N chains and starting in the next one is exactly the same position as the
`(N+1)`th chain from the hook, so every downstream consumer
(`checks/stitch_count.py`'s dedicated foundation check,
`checks/completeness.py`'s foundation-ambiguity check) verifies it through
the exact same path it already used for the ordinal phrasing — no new
verification logic, just a new way of recognizing the same shape.

5 new tests in `tests/test_stitch_parser.py` (singular/plural chain-count
forms, sc/dc/hdc variants, an unpaired-clause scoping check, and a
full-pipeline `parse()` + `stitch_count.check()` regression). Full suite
passes (208 tests, 1 skip).

Re-ran `scripts/batch-test.ts` against production afterward: Scarf, Sweater,
Tote Bag, Cardigan, all three round-Coaster variants, and Mittens moved to
PASS. Dishcloth, Throw Blanket, and square Coaster still show REVIEW, but
now only for pre-existing, unrelated reasons (missing "fasten off",
bobble/shell-ratio solving) — confirming this fix closed exactly the target
finding and nothing else shifted.

## "No Finishing" content gap on Dishcloth/Throw Blanket/square Coaster: reopened and actually fixed (Aug 1, 2026) — loopdreams_qa#31

The Jul 17 "No Finishing" thread (see above) concluded Dishcloth/Throw
Blanket's missing-fasten-off REVIEW was an accepted *content* gap in those
templates, not a checker bug — reasoning that a real Finishing/Assembly
section header was required and flat single-panel constructions could never
produce one. Re-investigated after the split-foundation-clause fix (previous
entry) cleared enough noise to look at the remaining REVIEWs directly, and
that conclusion was wrong: `generate-pattern`'s `buildGenericFlatRows`
already ends these templates correctly ("Fasten off, weave in ends.",
`section: "Assembly"`), and the real PDF (`PatternPrintView.tsx`) already
renders it under a genuine "Finishing" heading — the content was never
missing. The bug was entirely in this tool.

Root cause, traced end to end: `pattern_parser.py`'s top-level section
splitter already maps an "ASSEMBLY" heading line to the `finishing` section
(`SECTION_HEADERS["assembly"] = "finishing"`), so `_check_finishing_present`
(which only checks whether a `finishing` *section* exists at all) was
already satisfied and never the source of the REVIEW. The actual culprit is
a sibling check, `_check_fasten_off`, which only looks at rows that became
real `RoundRow` objects — and `_parse_finishing` only ever recognized
labeled content (`Border:`/`Pocket:`/`"<Label> (make N):"`). A closing
instruction with NO label at all — real shape for any template using
`buildGenericFlatRows` with no separate Border/Handles/Pocket component —
matched neither shape and was silently dropped, leaving `_check_fasten_off`
with nothing to find. Confirmed this reproduces on real-PDF-shaped text
directly (`"Finishing\nFasten off, weave in ends.\n"`), not just the JSON
adapter's own rendering quirks, so it wasn't just an adapter-side gap either.

Fix: `_parse_finishing` gets a final fallback — a chunk with no recognized
label is still captured as a real `Finishing` row (`row_start=-1`, same
sentinel `_check_fasten_off` already knows how to read) whenever it
tokenizes into genuine closing content (a `fasten_off`/`closure` clause),
tolerating an optional leftover `"Row N:"` badge and `"(N sts)"` annotation
so it also covers the JSON adapter's messier rendering of the same
generator output (which routes unlabeled finishing content through as an
ordinary numbered row under a bare all-caps header, rather than embedding
the label in the instruction text the way Tote Bag's Assembly/Handles
content does). Scoped narrowly to chunks with real closing content so it
can't sweep up unrelated Finishing-section prose as a bogus row.

3 new tests (`tests/test_pattern_parser.py`'s direct real-PDF-shape case +
an unrelated-prose scoping check, `tests/test_from_pattern_json.py`'s
JSON-adapter-shape case with the leftover "Row N:"/"(N sts)" cruft). Full
suite passes (211 tests, 1 skip). Re-ran `scripts/batch-test.ts` against
production: Dishcloth (all 3 tiers), Throw Blanket (all 3 tiers), and
square Coaster's beginner + bobble-intermediate variants all moved
REVIEW → PASS (18 → 26 passing). Remaining REVIEWs are unrelated,
pre-existing findings (Amigurumi stuffing/tail clauses, square Coaster
shell's centre-dc width, Shawl's moss-ratio/Row-1 foundation) — untouched,
confirming this closed exactly its target and nothing else shifted.

**How to apply:** the "No Finishing" thread is now genuinely closed for
every template in the curated batch matrix — there is no remaining known
content gap. If a *new* template's Finishing section ever produces a REVIEW
again, don't default to "accepted content gap" without first tracing
whether it's this same checker-side gap in a new shape, given this was
wrongly assumed once already.

## Amigurumi stuffing/tail clauses (Aug 1, 2026) — loopdreams_qa#32

Continuing to work down the remaining `scripts/batch-test.ts` REVIEW list
after PRs #30/#31 cleared enough noise to see it clearly: Amigurumi Ball
(all 3 tiers), Amigurumi Limb (all 3 tiers), and Amigurumi Cone (all 3
tiers) were flagged "unrecognized clause" on their decrease/closing rounds.
Three real, current generator clause shapes, all in
`generate-pattern/builders.ts`'s shaped-round builders, none previously
recognized by `stitch_parser.py`:

- `"Stuff the piece firmly as you go."` — prefixed onto the FIRST
  decrease-phase round (Ball/Limb).
- `"Finish stuffing firmly."` — prefixed onto the closing drawstring-cinch
  round (Ball/Limb) — the shape already recognized (mittens Jul 7 batch)
  minus this new leading reminder.
- `"Fasten off, leaving a long tail for seaming."` — Amigurumi Cone's own
  closing row (left open, no drawstring closure, meant to be stuffed and
  attached to a body — see the builder's own comment); the existing
  `_RE_LEAVING_LONG_TAIL` only matched the bare "leaving a long tail" form,
  not this one with a stated purpose.

A single unrecognized clause fails stitch-count verification for the WHOLE
row it's in, not just itself — so these three purely-informational,
zero-stitch-count-effect reminders were masking otherwise-correctly-shaped
rows underneath them. Fixed with a new `_RE_STUFF_NOTE` (both stuffing
reminders, same `note`/no-op treatment as the existing "do not join or
turn"/magic-ring construction notes) and a broadened `_RE_LEAVING_LONG_TAIL`
(optional trailing `"for <word>"` purpose phrase).

3 new tests in `tests/test_magic_ring_foundation.py`. Full suite passes
(214 tests, 1 skip). Re-ran `scripts/batch-test.ts` against production: all
9 Amigurumi Ball/Cone/Limb cases moved REVIEW → PASS (26 → 35 passing).
Remaining REVIEWs are unrelated, pre-existing findings (Amigurumi Egg's
oval two-sided foundation clause, Coaster shell's centre-dc width, Shawl's
moss-ratio/Row-1 foundation) — untouched.

## Amigurumi Egg's oval foundation clause (Aug 1, 2026) — loopdreams_qa#33

Last item on the post-PR-#30 REVIEW list: Amigurumi Egg (all 3 tiers)
flagged "unrecognized clause: 'Sc in the next chain and each of next 2
chs'" on Row 1. `stitch_parser.py` already had a two-sided-foundation
clause shape for this exact construction (`foundation_ordinal_and_next_chs`,
added in PR #28) — but it required an ORDINAL lead-in ("Sc in 2nd ch from
hook and each of next 2 chs"). Reading `generate-pattern/builders.ts`'s
`buildOvalRoundRows` directly confirmed the generator no longer emits that
form: like the flat-row builders PR #30 fixed, it now calls the shared
`skipChainsClause()` helper and follows it with "Sc in the next chain and
each of next N chs" -- the ordinal test from PR #28 was accurate as of Jul
29, but the generator has since moved on and this tool hadn't caught up.

Unlike PR #30's paired shape (`foundation_into_chain`, which needs a
`tokenize_round()` post-processing step to combine two sentences into one
clause), this one classifies standalone: the "N chains" span is stated
directly in the clause itself, and the skipped-chain count from the
preceding `skip_first_chains_from_hook` clause isn't needed to compute
this clause's own consumes/produces (both are foundation content either
way, `consumes=0` regardless of how many chains were skipped before it).
Added a new `foundation_next_chain_and_next_chs` regex, classified
identically to the existing ordinal form (`clause_type="literal_count"`,
`produces` = 1 + N). The old ordinal regex/test are left in place --
harmless, and worth keeping in case any historical/legacy sample still
uses that phrasing.

3 new tests in `tests/test_magic_ring_foundation.py` (the new clause shape
alone, plus a full Row 1 + Row 2 `parse()`/`stitch_count.check()`
regression using the real paired skip+next-chain text). Full suite passes
(216 tests, 1 skip). Re-ran `scripts/batch-test.ts` against production: all
3 Amigurumi Egg cases moved REVIEW → PASS (35 → 38 passing). Only 4
REVIEWs remain, all unrelated pre-existing findings (Coaster shell's
centre-dc width, Shawl's moss-ratio/Row-1 foundation).

## Bare "N more time(s)" fragment (Aug 23, 2026) — loopdreams_qa#36

loopdreams shipped `timesWord()` (generate-pattern/builders.ts) so every
compound stitch's `rep from *` clause states its count explicitly instead
of leaving crafters to count for themselves — "rep from * 2 more times",
or, for stitches whose closer already names a positional landmark, "rep
from * to last shell, 1 more time, sc in centre dc of last shell...". Ran
`scripts/batch-test.ts` against production right after that fix's own PR
merged (standing practice — see the tool's own README/this file's intro)
and found 2 REVIEWs that weren't there before: Square Coaster sedge and
shell both downgraded from PASS.

Root cause was in this tool, not the generator. `_RE_REP_FROM` matches a
whole "rep from * <tail>" clause in one piece — fine for the plain "rep
from * 2 more times" shape, which never splits. But "rep from * to last
shell, 1 more time, ..." has a comma between the positional landmark and
the count: `pattern_parser`'s clause splitter breaks it in two, and the
second half ("1 more time") has no "rep from *" left in it for
`_RE_REP_FROM` (or anything else) to match. It fell through to `unknown`,
and a single unrecognized clause fails stitch-count verification for the
whole row it's in — the same failure mode as the Jul 29 stuffing-note
entry above, different clause shape.

Added `_RE_MORE_TIMES` (`^(\d+)\s+more\s+times?$`), classified identically
to `_RE_REP_FROM`'s own closer (`clause_type="repeat_close"`) so
`checks/stitch_count.py`'s `_zone_sum` skips it as the same kind of no-op
that closer already is. This is correct, not just convenient: per this
tool's whole design (see this file's stitch-count section and
`stitch_count.py`'s own module docstring), the repeat count is always
*solved* algebraically from each row's declared stitch total, never read
off the stated text — so the stated number was never load-bearing for the
math, only for whether the clause gets recognized at all.

While in the area, refreshed two adjacent tests whose fixtures had gone
stale (both predated other loopdreams fixes from the same day, unrelated
to this bug): `test_sedge_second_row_*` documented a real 1-stitch
construction gap in the row 2+ opener ("dc in SAME st") that loopdreams'
"Fix Sedge Stitch row 2+ opener" already closed (now "dc in NEXT st",
confirmed by hand and by this suite to balance on its own without row 1's
foundation-chain skip to compensate) — renamed to `..._now_verifies_
cleanly_opener_gap_fixed` and asserts 0 issues instead of a specific
error. `test_shell_row_still_reports_review_not_pass_or_fail` was still
using pre-fix text (a restated leading turning chain, no stated repeat
count, asymmetric 2dc/4dc half-shell edges) from three loopdreams PRs ago
-- refreshed to current real generator output; its own assertion (exactly
1 warning, the centre-dc finding) didn't change, it's just proven against
text that actually matches production now.

2 new tests (`TestBareMoreTimesFragment`) plus the 3 refreshed above. Full
suite passes (234 tests, 5 skips). Re-ran `scripts/batch-test.ts` against
production: sedge moved REVIEW → PASS; shell stayed REVIEW but lost the
spurious "unrecognized clause: '1 more time'" reason, down to only its
pre-existing centre-dc finding (41 → 42 passing, 2 → 1 review). Shawl's
moss-ratio/Row-1 foundation REVIEW remains, unrelated and untouched.

## Shell Stitch half-shell row's turning-chain-credit opener (Aug 29, 2026) — loopdreams_qa#37

loopdreams' PR #436 fixed a real half-shell edge-width bug the same way
the Aug 23 fix above (loopdreams_qa#36) did for a different edge: the
half-shell row's opening clause was `"3 dc in first sc (half shell
made)"`, restating the previous row's own physical turning chain as 3
MORE dc on top of it -- reading as 4 total legs at that edge against the
closing edge's real, chain-less 3 (the exact width mismatch the Aug 23
fix chased, just re-introduced on the opposite edge by that fix's own
"symmetric 3dc/3dc" wording). PR #436's fix: explicitly credit the chain
instead of restating it -- `"2 dc in first sc (turning ch-3 counts as
first dc; half shell made)"` (2 explicit dc + 1 borrowed from the chain =
3, matching the closing edge). The credit can't be its own separate
leading `"Ch 3 (counts as first dc),"` clause (the shape `counts_as_chain`
already handles) -- that breaks TURNING_CHAIN_ERROR's row-opener
recognition in `validate-pattern/rules.ts`, which needs the row to open
directly on a stitch count/abbreviation -- so PR #436 folds it into a
TRAILING parenthetical on the opening stitch clause instead, a shape this
parser had never seen.

`_strip_trailing_annotation` correctly refuses to strip it (it contains
"counts as", real math, by design -- see that function's own docstring),
so the clause fell through every pattern to `unknown`, adding a spurious
extra "unrecognized clause" reason on top of the row's normal, pre-
existing, by-design centre-dc-width REVIEW (see the Jul 24 entry above
and `test_shell_centre_dc_still_unverifiable_not_swept_into_paren_
cluster`). Non-blocking (`validate-pattern`'s own structural rules
already pass this construction cleanly, confirmed via loopdreams'
`validation-crosscheck.test.ts`) but worth fixing so this tool's deep
cross-check stays meaningful for Shell Stitch instead of drowning the one
real, permanent finding in a spurious one.

Also confirmed, before writing any new logic: the row's other two
"unrecognized"-adjacent symptoms reported alongside it ("sc in centre dc
of next/last shell") are NOT the same root cause. They already match
`patterns.centre_dc` (added long before PR #436) and are deliberately left
unverifiable (`consumes=None`) because the centre stitch's position
depends on the referenced shell's width, which isn't reliably inferable
from text alone -- confirmed still correct and untouched by hand
(`tokenize_round` in isolation) and by the existing
`test_shell_centre_dc_still_unverifiable_not_swept_into_paren_cluster`
test, which still passes unmodified.

Added `patterns.turning_chain_credit`, matched right after
`cluster_same_spot` (same "N stitch in first/next/last noun" shape) and
classified identically (`clause_type="cluster_same_spot"`, `consumes=1`)
with one addition: a flat +1 on `produces` for the credited turning-chain
stitch -- same flat credit `counts_as_chain` itself always gives,
regardless of which stitch is named.

2 new clause-level tests, plus `test_shell_row_still_reports_review_not_
pass_or_fail` refreshed to PR #436's current wording (assertion unchanged
-- still exactly 1 warning, the pre-existing centre-dc finding). Full
suite passes (236 tests, 5 skips). Re-ran `scripts/batch-test.ts` against
production: the real "Coaster (square) — shell, intermediate" case lost
the spurious "unrecognized clause" reason, down to only its pre-existing
centre-dc finding, same as sedge's Aug 23 outcome (46/47 passing, 1
review -- the shell case; 0 fail). Shawl's own historical moss-ratio/Row-1
foundation REVIEW no longer appears in this run at all, resolved by
unrelated work sometime since Aug 23.

Built and pushed from an isolated `git worktree` rather than the shared
sibling checkout: mid-task, another concurrent session was found to be
using that same checkout for an unrelated fix (`recognize-wc-st-join-and-
count-annotation` -- a `sl st to first wc st to join`/multi-word-
abbreviation join-clause gap, plus a matching `trailing_count_
restatement` no-op), and its uncommitted changes had already landed
interleaved with this fix's own edits on disk by the time that was
noticed. Untangled by hand (the two touched disjoint regions of
`stitch_parser.py`, so nothing was destructively overwritten either way),
restored the shared checkout to exactly that session's own in-progress
state, and moved this fix to a `git worktree add` copy to finish and push
without further risk of the two interleaving. The batch-test run above
happened to run while both fixes were live on disk simultaneously and
shows both working correctly together (the "Coaster — wc st,
intermediate" case PASSes in the same run) -- not a design decision, just
how the timing fell; each fix's own commit is independent and self-
contained regardless.

## wc st's two-word join clause and count restatement (Aug 29, 2026) — loopdreams_qa#38

loopdreams' "Batch-test regression matrix" CI job (run 33269385156) --
the first run after loopdreams PR #437/#438 actually wired loopdreams_qa's
deep cross-check into that job -- surfaced a pre-existing gap invisible
until then: `"Coaster — wc st, intermediate [REVIEW]: Row 1: ...
unrecognized clause: 'sl st to first wc st to join'; unrecognized clause:
'(8 wc st)'."` Confirmed the exact real generated text before writing any
fix (per this project's own standing discipline) against loopdreams'
`generate-pattern/builders.ts` (`buildCoasterRows`) rather than assuming
it matched sc/hdc/dc's phrasing: wc st takes the `turningChain <= 1`
branch (increment=8, no counted chain, same as sc), producing `"Magic
ring. 8 wc st in ring, sl st to first wc st to join. (8 wc st)"`
verbatim -- matching the CI error exactly, both clauses.

Two related but distinct root causes, both ultimately from the same
source: `wc st` is this tool's first-ever TWO-WORD stitch abbreviation
(`abbreviations.STITCH_MATH["wc st"]`, added Jul 24 -- see that entry
above), and neither the join-clause anchor nor the count-restatement
noise-stripper had ever been exercised by a multi-word token before.

1. `_RE_SL_ST_JOIN`'s `"first <stitch>"` anchor was a bare `[a-z]+` --
   fine for every single-word abbreviation this shape had seen (sc/hdc/dc
   even hhdc), but `[a-z]+` can't span the space in `"wc st"`: it matched
   only as far as `"wc"`, leaving `"st to join"` unconsumed and the whole
   clause falling through to `unknown`.
2. The trailing `"(8 wc st)"` restatement is normally invisible to this
   tool entirely -- for single-word abbreviations, `pattern_parser.py`'s
   `row_re` strips it as noise (its own comment: coaster/mitten samples
   restate the count twice, `"(24 dc) (24 sts)"`) via a regex hardcoded
   to `sc|hdc|dc|tr|dtr|htr|ttr`. `"wc st"` isn't in that list (nor could
   it be, cleanly, without the same word-boundary problem as #1), so it
   sails through unstripped into `tokenize_round`, which had no clause
   shape at all for a bare `"(N <stitch>)"` restatement -- single-word
   abbreviations had simply never needed one.

Fixed both in `stitch_parser.py` itself (not `pattern_parser.py`'s
stripping regex), and both generically rather than special-cased to `"wc
st"`: moved `_RE_SL_ST_JOIN` off its own hardcoded module-level pattern
and into `_Patterns` as `sl_st_join`, built from the same `stitch_alt`
alternation every other per-pattern clause shape already matches against
(the real, dynamically-built list of every known stitch word, custom
compound tokens included) -- so the anchor now matches any known stitch
word regardless of how many words it's spelled with. Added a sibling
`trailing_count_restatement` pattern (`^\(\s*~?\s*\d+\s*(?:{stitch_alt})\s*\)$`,
classified as a no-op `note`, same as `_RE_MAGIC_RING`/`_RE_STUFF_NOTE`)
for the bare-parenthetical case. Since both now key off the real known-
word list instead of a narrow hardcoded one, this transitively closes the
same latent gap for `hhdc`/`bl sc`/`fl sc`/`bo` too -- none of the four
had ever been exercised through either code path before, so none had a
confirmed real-sample failure yet, but all four would have hit the exact
same `[a-z]+`/hardcoded-list mismatch the moment a real sample used one
in this position.

3 new tests (`TestCoasterJoinClause`/`TestCoasterTrailingCountRestatement`
in `test_shawl_coaster_dishcloth.py`): the two-word join clause in
isolation, the bare count-restatement clause in isolation (plus a control
case confirming the existing single-word dc restatement still works
identically), and a full row -- built from the *exact* text
`from_pattern_json.py`'s `_with_trailing_count` actually produces for a
wc st round (the un-stripped `"(8 wc st)"` plus its own appended `"(8
sts)"`) -- verified against `stitch_count.check` end to end. Full suite
passes (240 tests, 5 skips). Also ran `from_pattern_json.py`'s real
adapter entry point directly against a realistic 3-round wc st coaster
payload (mirroring `buildCoasterRows`' actual output shape): `PASS`, 0
errors, 0 warnings.

Built on the same shared sibling checkout the Shell Stitch fix above
(loopdreams_qa#37) was concurrently using -- see that entry's own closing
paragraph for the collision and how it was untangled. Once flagged, moved
this fix to its own dedicated branch immediately (no commits lost, the
Shell Stitch commit stayed fully intact/recoverable throughout via its
own SHA) and left `main` and the Shell Stitch branch untouched; rebased
cleanly onto `main` once loopdreams_qa#37 merged, no conflicts (the two
fixes touch disjoint regions of `stitch_parser.py`).

## Inline fasten-off now satisfies the Finishing check (Aug 30, 2026) — loopdreams_qa#39

`_check_finishing_present` gated its "the last row closes this inline"
exception behind a construction test — `foundation_is_magic_ring or
never_turns` — so it only ever applied to continuous-round pieces. Flat
panels turn, so they were always required to carry a *separate*
Finishing/assembly section.

That was a reasonable rule while it held, and it held only because the
LoopDreams generator guaranteed it: `splitClosingRow` moved
`"Fasten off, weave in ends."` onto its own zero-count `Assembly` row,
added specifically to satisfy this check (see loopdreams_qa#31, which
built this exception in the first place).

**That guarantee was removed upstream on Aug 30 (loopdreams PR #449.)**
The split row surfaced in the project Tracker as a phantom extra
checkbox — a separate thing to tick off for something a maker does as
part of working the last row — and was reported as such against a
finished bobble coaster. The generator now folds the narration back onto
the real last row.

Consequence, caught on the very next post-merge batch run: **16 of 48
regression-matrix patterns went from clean to FAIL** (32 pass / 0 review
/ 16 fail, against 47/1/0 the run before) — every coaster, dishcloth,
blanket and scarf, all reporting `No Finishing/assembly section found.`
Every one a false alarm: each pattern does say how to finish, on its
last row. Note the CI job itself still reported success — `batch-test.ts`
only exits non-zero on Medium/High severity from `validate-pattern`'s own
rules, so this degraded the deep-QA signal silently rather than breaking
the build.

Fix: drop the construction gate. A fasten-off on the real last row tells
the maker how to finish, which is the only question this check actually
asks; whether the piece turns was never more than a proxy for "is there
other assembly work I should insist on?". Genuinely multi-piece
constructions are unaffected — tote/sweater/cardigan emit real
`Assembly:` / `Handles(` rows that `_FINISHING_ROW_RE` matches, so they
pass via the section check and never reach this branch.

`TestFlatPanelStillRequiresFinishing` asserted exactly the old premise
and is inverted accordingly (renamed `TestFlatPanelClosingInline`), with
a second case added so the check still earns its keep: a panel that
simply *stops*, with no fasten-off and no Finishing section, is still
flagged. 241 tests pass. Verified against real deployed-generator output
for bobble/shell/sc square coasters (`PASS`, 0 errors, 0 warnings).

## Trailing annotation downgraded "in each st to last st" (Aug 31, 2026) — loopdreams_qa#40

loopdreams began appending an inline how-to to the first row that works a
stitch whose abbreviation hides a construction (its PR #462) — e.g.

    Sc in first st, wc st in each st to last st (wc st: insert the hook
    through the middle of the "v" of the st below, splitting it, rather
    than under its top two loops), sc in last st, ch 1, turn.

Every such row came back `Cannot verify stitch-count math`. The same row
without the parenthetical verified fine.

Cause is narrower than it first looked, and is NOT about parentheticals in
general. `_split_top_level` handled the embedded commas correctly, and
`_strip_trailing_annotation` stripped the note correctly when called. The
problem was match ORDER. `each_st_to_last` was hard-anchored:

    ^(stitch)\s+in\s+each\s+st\s+to\s+last\s+st$

so the annotation made it miss, and `each_st_to_marker`'s broad `.+$`
catch-all — checked immediately after — swallowed the clause as an
unverifiable partial round completion. That is precisely the swallowing
`each_st_to_last` was added to prevent (see its own comment, and
`TestEachStToLastClause`); it was just reached via an annotation rather
than via ordering. `_classify`'s strip-and-retry fallback could not rescue
it either, since that only runs once every pattern has failed to match and
`each_st_to_marker` matches first.

Fix: `each_st_to_last` now tolerates one optional trailing parenthetical.
Deliberately `(?:\([^)]*\))?$` rather than `each_st_across`'s looser
`(.*)$` — only a parenthetical is accepted, so genuinely unparsed trailing
prose ("...to last st then work something odd") still falls through to the
marker pattern and stays unverifiable rather than being silently accepted
as a full row. Both directions are asserted.

Worth noting for future wording changes on the loopdreams side: this class
of bug is invisible from the generator's end — the pattern text is
correct, reads correctly, and only the QA signal degrades. loopdreams
worked around it first by relocating the note to the row's final stitch
clause, chosen by probing all four candidate placements against the real
checker. That workaround is still in place and still passes; this fix
removes the constraint that forced it rather than requiring it be undone.

243 tests pass. Verified end-to-end against real deployed-generator output
for tr/hhdc/bl sc/fl sc/wc st (flat and circle)/waffle: `PASS`, 0 errors,
0 warnings.

## The turning chain now counts as a stitch (Sep 2, 2026) — loopdreams_qa#41

loopdreams switched every turning chain of 2 or more (hdc/hhdc/dc/tr) to the
counts-as-a-stitch convention. The chain IS the row's first stitch: the stitch
at its base is skipped, the row's last stitch goes into the top of the previous
row's chain, and the foundation is written one chain shorter because the chain
is now one of the stitches rather than an extra on top of them. A ch 1
(sc/bl sc/fl sc/wc st) is unchanged — too short to stand in for anything.

Checked against real generator output before touching anything, which is worth
recording because the result was not what the change looked like it would be.
Nothing produced a wrong answer: the checker declined to verify instead.
Three gaps, and a fourth thing that turned out to be already handled.

**Already handled, and the reason most of this was a small change.** A row
opening with a bare "skip first st" has been credited +1 since Jul 26 (see
"skip first st as a row opener"), precisely because the previous row's turning
chain stands in for the stitch being skipped. That is this same convention,
and it means every plain converted row — `Skip first st, hhdc in each st
across, hhdc in top of ch` — already verified correctly, and waffle was never
relying on anything accidental. An earlier reading of this as a modelling bug
(a skip "producing" a stitch) was wrong; the credit is deliberate and the
comment above it says so.

**Gap 1 — the foundation clause.** `skip_first_chains_from_hook` matched only
the parenthetical "(they don't count as a stitch)", so the new "(they count as
this row's first stitch)" fell through as an unrecognized clause and took the
whole foundation row with it. Added as a SEPARATE pattern rather than an
optional branch: the two forms differ by exactly one stitch in the row's total,
and one regex swallowing both parentheticals would silently pick one answer for
the other's rows. `StitchClause.chain_counts_as_stitch` carries it through the
fold into `foundation_into_chain`, and `_check_foundation_into_chain` adds it:
`expected = foundation_chain - skip + 1`.

**Gap 2 — `2 dc in top of ch`.** `top_of_chain` allowed no leading multiple, so
every row of every shawl came back unverifiable. One chain-top is still
consumed; the multiple only changes how many stitches are produced there.

**Gap 3 — shaped rows lost the turning-chain credit.** This is the one worth
understanding. A shaped row WORKS its first stitch rather than skipping it —
that worked stitch is the near-edge increase — so the "skip first st" opener
that normally carries the credit is simply absent, while the chain is still
standing in for the row's first stitch. Detected by the FAR edge instead: a row
working into the top of the previous row's chain is necessarily a row whose own
chain counts. Credited as a synthetic `counted_chain`, which is exactly what the
older explicit "Ch N (counts as dc)" phrasing already produced.

Guarded twice against double-crediting, one chain getting one credit: not when
the row already opens with the skip (waffle has BOTH tells), and not when an
explicit counted_chain is already present (the older phrasing). The second
guard was not hypothetical — it broke
`test_leading_counted_chain_still_balances_the_old_way` before it was added.

**Verified** against real deployed-shape generator output: 45 patterns spanning
8 stitches × 5 constructions (generic flat, triangle shawl, scarf, drop-shoulder
sweater, cardigan) plus the five compound stitches. All 40 tall-stitch
combinations report 0 errors and 0 warnings. The only two findings across the
whole sweep are shell's and bobble's known, pre-existing, by-design ones on
constructions this change does not touch. Detection was re-confirmed rather than
assumed: perturbing a row's declared count by ±1 still errors on every
construction — including the shawl, whose count is stated inline in the row text
and so needs the text perturbed, not just the payload field (perturbing the
field alone reads as a false "missed", which it did at first).

Full suite passes (250 tests, 5 skipped).

## Comparing the fabric against the design (Sep 3, 2026) — loopdreams_qa#42

Every other check in this package reads pattern TEXT alone. This one is the
exception: given the design grid a colourwork pattern was generated FROM, it
reconstructs the fabric the instructions actually produce and compares the two.

That comparison had no home before, and its absence is exactly how two bugs
shipped in as many days, both with every existing signal green:

- **loopdreams #474.** The grid was fed to all seven flat colourwork builders in
  STORED order. `grid[0]` is the top of the image, but the first row crocheted is
  the BOTTOM of the piece; and flat rows are turned, so consecutive rows travel
  in opposite directions relative to the fabric. An "F" came out upside down AND
  combed apart, its stem alternating edges row by row.
- **loopdreams #477.** The Tote Bag branch returned before the colourwork
  dispatch, so a photo tote generated as a plain one-colour bag. Silent in the
  strongest sense: valid rows, correct stitch counts, no colour anywhere.

Both were found by hand-simulating the fabric on paper. This does that
simulation on every batch run.

**What it does.** `to_working_order` applies the two transforms the generator
must: bottom-up, and every other row reversed. `_row_colours` reads a row's
per-stitch colours from the verbatim instruction text, tracking `With Colour N`,
`changing to Colour N in the last st`, counted runs, `in each st across` spans
and single stitches — including the turning chain, which under loopdreams'
counts-as-a-stitch convention is the row's first stitch and wears the colour
carried in from the previous row. The result is compared to the design resampled
with the same nearest-neighbour arithmetic the generator uses.

**Diagnosis, not just a mismatch.** When the fabric does not match the design it
is tested against the known wrong layouts -- stored order, upside down, mirrored,
and for a folded panel "stretched across both faces" or "the first face not
rotated" -- so the report names the actual mistake rather than pointing at a
stitch. A tote is one panel folded in half and carries the design twice, the
first face rotated 180°, detected from the "Fold it in half" assembly row rather
than a template name this tool never sees.

**Scope, deliberately narrow.** It verifies the plain colourwork row grammar
(one grid cell per stitch) and says "cannot verify" for anything else, the same
posture stitch_count already takes. A compound colourwork row states its texture
as well as its colour; moss and waffle come back unverifiable, and both are
already REVIEW for unrelated reasons, so nothing changes for them.

Two things worth carrying forward. First, the row's opening `With Colour N,` is
stripped by pattern_parser before any check sees it -- it is not a stitch clause
-- so this check reads `pattern.design_rows`, the verbatim instructions the JSON
adapter now attaches, rather than depending on parser internals never meant to
preserve colour. Second, "Fasten off" must NOT be treated as a non-body row: the
last body row fastens off, and dropping it shortens the panel and silently
misaligns every expected row against the resampled design. That cost an hour.

A dropped design is an ERROR, not a "cannot verify": a grid with two colours and
instructions with none is not ambiguity in the text, it is #477.

**Verified** against real generator output, not reconstructions: the five plain
colourwork batch cases (sc/hdc/dc/tr and the tote) all come back clean, so no
currently-passing case is destabilised; moss and waffle decline to verify and
keep their existing REVIEW status. #474 was reproduced by feeding the fixed
builder a preimage that makes it emit exactly what the buggy one did -- the check
errors on it. #477 was reproduced by generating a tote with a grid through the
plain builder -- the check errors on that too. The unit tests use verbatim
generator output as their fixture rather than a hand-written imitation, which
would only prove the check agrees with my idea of the generator.

Full suite passes (257 tests, 5 skipped).

## Partial-coverage wording (Sep 4, 2026) — loopdreams_qa#44

Follow-up to #43. When the orientation check could read none of a pattern's
colourwork rows it still reported "The design checks out on the 0 of 45 rows
this can read" — true, and actively misleading: it presented having verified
nothing as though it were agreement. Moss and linen both hit it, being almost
entirely repeat-bracket colour rows.

The two cases are now worded separately. With nothing read it says outright that
the design could not be checked at all, and that nothing contradicts it and
nothing confirms it. With some rows read it claims only those, and states the
unread count alongside rather than subtracting it from a total — rows that
establish no colour are neither read nor unreadable, so the two do not sum to
the pattern's row count and implying they do would be its own small lie.

**Verified** against all ten colourwork cases in the live Batch_Test_Case
matrix, regenerated from the deployed function: seven verify their design
completely (dishcloth sc/hdc, blanket dc/tr/waffle, tote dc/waffle), bobble
reports 48 rows read of 128, and moss and linen now say plainly that they could
read none. No orientation errors, so the gate stays green.

Full suite passes (260 tests, 5 skip).

## Repeat brackets and colour resolution (Sep 5, 2026) — loopdreams_qa#45

The gap #44 could only describe honestly. Three constructions read badly or not
at all — moss and linen none, bobble 48 rows of 128 — and it was one cause with
two faces, not three separate problems.

**Repeat brackets.** "*ch 1, sc in next ch-1 sp, skip next st; rep from * 19
more times" works its body 20 times, not once. Unexpanded, every such row came
up short of its stitch count and was discarded as unreadable. Brackets are now
written out in full before tokenizing. Two forms are deliberately refused rather
than guessed at: a colour change inside a bracket (repeating it would invent a
meaning the text does not have), and the plain builders' "rep from * to last 2
sts, 22 more times", whose body is bounded by a stitch count rather than a plain
multiplier. Both fall through to the length assertion and report as unverifiable.

**Colour resolution.** A moss or linen row DECLARES 2n+1 stitches but places
only n+1 real single crochets — the ch-1 spaces between them are holes, not
stitches — and the generator resamples the design down to that literal count
before writing the colours out (buildMossLinenStitchColourRowsInternal's
`literalCount`). So a row's colour list is now at its own resolution and the
expected row is resampled to meet it, by the same nearest-neighbour call the
generator makes. Comparing 24 positions against the 47-wide design would have
failed a correct pattern almost everywhere. This had to be settled before the
"row names no colour" shortcut too, not just before the tokenizer: a SOLID moss
row is 6 positions wide as well.

Every derived count is still asserted against what the row must come to, so a
grammar that drifts fails loudly as "cannot verify" rather than quietly
comparing the wrong thing. That posture is the point, and it is what turned up
the bug below.

**A real check bug it exposed.** `_candidate_expectations` treated an odd body
row count as "not a folded panel" and fell back to the unfolded layout. Linen
works one row MORE than the panel (its row 3 converts the plain setup row into
the pattern), so a linen tote's body is ALWAYS odd — meaning the moment linen
became readable, a correct tote was compared against the design stretched over
the whole panel and reported as wrong at row 11. The generator composes the two
faces at their natural height and resamples the pair to the body's row count;
this now does the same. Not introduced here, but unreachable until now.

**Verified** against all ten colourwork cases in the live Batch_Test_Case
matrix, regenerated from the deployed function: every row of all ten now reads,
zero unreadable, and all ten verify their design with no orientation errors. The
first run of this flagged tote-linen — investigated before reporting, and it was
the folded-panel bug above, not the generator. Fixtures for the new grammars are
verbatim generator output (moss at 11 sts, bobble at 7), and a companion test
runs the same moss rows against a DIFFERENT design and requires an error:
coverage that cannot fail anything would only have bought a green light.

Still unread: the opening rows of every pattern, which abstain because no colour
is established yet — between 1 and 27 rows each, the design's bottom edge. Those
are holes, not "unreadable", so they are not reported. Separate cause, separate
fix.

Full suite passes (275 tests, 5 skip).

## Reading the foundation's colour (Sep 5, 2026) — loopdreams_qa#46

Closes the blind spot #45 left: between 1 and 27 rows at the START of every
pattern, which is the design's bottom edge and exactly where an orientation
fault shows first. They abstained because no colour had been established yet.

The cause was reading order. A foundation chain names the colour its first
worked row is made in ("Foundation: With Colour 2, Ch 48."), but the row was
judged to be a chain and skipped BEFORE its colour was read. The opening rows
that follow name no colour of their own — they have no change to announce — so
nothing carried. The colour is now read first and the row still holds no slot.

**And a real generator defect it surfaced, fixed as loopdreams#487.** Two of the
ten live cases had no foundation colour to read because the generator never put
one there: all six compound colourwork builders left the chain colourless. The
moss dishcloth named no colour until row 7; the 60" waffle blanket not until row
29 — 28 rows, about a foot of fabric, worked on a coin flip with no remedy but
to frog it. Nothing in this package could see it: the pattern was internally
consistent the whole way down, and it takes the design grid to know the omission
matters. `_blind_rows` now reports it as an ERROR, so it cannot come back.

**One interaction bug of my own, caught by a test.** The "design was dropped"
error (#477) was gated on how many rows could be READ. A pattern whose opening
rows are worked blind has few readable rows precisely BECAUSE of that defect, so
the check accused it of dropping its design when it had merely named its colours
late. Those are different questions; it is now gated on whether a colour was
ever established at all.

**Verified** against all ten live colourwork cases regenerated from the deployed
function, both sides of loopdreams#487: on today's output all ten pass with
**999 of 999 rows compared** — no abstentions anywhere, up from 920 of 999
before this and 0 for moss and linen two days ago. Run against yesterday's
pre-#487 output the same code raises the blind-row error on exactly the two
patterns that had it, naming 5 rows and 27. So the guard fires on the real
defect and is silent on the fix.

Full suite passes (281 tests, 5 skip).

## Multi-panel patterns (Sep 5, 2026) — loopdreams_qa#47

Garment colourwork shipped with no live regression coverage, because a case
would have failed the gate outright. Three separate reasons, all fixed here.

**The orientation check read a garment as one panel.** A sweater's Back and
Front are two 40x48 rectangles, each carrying the whole design; concatenated
they look like a single 96-row panel that matches nothing, so a correct pattern
reported as wrong. `check()` now splits on `section` and runs the existing
single-panel analysis per piece, prefixing findings with the panel name — "the
Front is upside down" is worth much more than "something is off" when a garment
has four pieces.

A panel naming no colour is a **placement choice**, not a dropped design: the
maker picks which pieces carry the picture (loopdreams#493), and faulting a
plain panel would fail every "front only" garment. What is still an error is
nothing carrying it at all.

Sleeves are excluded by name rather than incidentally. They taper, so they never
carry a design — but they DO state the colour they are worked in, so "does it
mention a colour" is not enough to exclude them. That became true the same day
(#487's reasoning applied to sleeves), and there is a test pinning it.

**A cardigan's front is two half-width panels** meeting at the button band, so
one design spans them. Panels are named as WORN and a viewer sees the wearer's
right on their own left, so "Right Front" holds the design's LEFT half —
mirroring the generator's own columnSlice. Backwards reports a correct cardigan
as mirrored, and nothing else would notice, so it has its own test.

**Two parsers rejected a repeated piece that names its colour.**
`_MAKE_N_FOUNDATION_RE` and `_RE_ROW_AS_FOUNDATION` both required `Ch N` to
follow the "(make N):" colon directly. "Sleeves (make 2): With Colour 2, Ch 18."
then stopped being read as a component, and the misread cascaded into a false
row-range gap where the panel rows were and a false stitch-count mismatch on the
row after. Both now accept the colour clause in exactly the position
`_FOUNDATION_CHAIN_RE` already accepted it.

The generator half of that was loopdreams#494 — its first wording,
"Sleeves (make 2), in Colour 2:", split the label entirely.

**Verified** against the deployed function: sweater and cardigan × all three
placements, run through the real from_pattern_json pipeline. **0 errors on all
six** (REVIEW, from pre-existing colourwork warnings), and all six verify their
design panel by panel. Before this chain they were 2 errors each.

The check still catches what it should: the same rows against a different design
error on every placement, naming the offending panel; a garment with its colours
stripped out reports as a dropped design; and all ten existing colourwork cases
still pass, so the panel split did not disturb the single-panel path.

The three new parser tests were run against main's parser and two of them fail
there, the colourless control passing — they target the fix rather than
describing it.

## Rounds worked into spaces (Sep 5, 2026) — loopdreams_qa#48

The first two motif templates ever put through this tool — LoopDreams' Granny
Square and Granny Square Blanket, neither of which had ever had a
`Batch_Test_Case` row — came back as almost nothing but noise: 16 warnings on
the blanket and 7 on the square, nearly all "unrecognized clause", and with them
completeness's "numbered as a pattern row but none of its text matches any
recognizable stitch instruction" fired on real, ordinary stitch rows.

One missing word explains most of it. `_NOUN` listed the stitch nouns and
`chain`, but not `sp`/`space` — and a motif round is worked into the SPACES the
previous round left, not into its stitches. "3 dc in the same sp", "in next
corner sp", "in the sp between any 2 dc" is the entire grammar of the
construction, and none of it could match. With `sp`/`space` added, plus a
modifier slot so a space can be qualified by the corner or the chain that made
it ("next ch-2 corner sp"), most clauses in both templates resolve.

Four shapes on top of that, all of them things the generator already writes:

- **A group worked into one shared spot** — `[3 dc, ch 2, 3 dc] in next corner
  sp`, the four-corner increase every square motif is built from. Neither
  existing shape could take it: `_RE_PAREN_CLUSTER` is parens-only with a
  letters-only capture (no counts, no `ch 2`), and `_RE_BRACKET_GROUP` is the
  `[...] N times` REPEAT and wants a multiplier a corner group never has.
  Members are scored individually, chains at zero, and one unknown member makes
  the whole group unverifiable rather than an undercount.
- **A travel slip stitch** — `Sl st to corner sp`, which opens every round of
  the square. It works over an existing stitch and the round's count never
  includes it, so it is a no-op like the closing `sl st ... to join` already is.
- **A colour-specific fasten off** — `Fasten off Colour 1`, a colour broken
  part-way through a pattern that carries on in another. Deliberately typed
  `note`, not `fasten_off`: completeness reads a `fasten_off` on the last body
  row as proof the piece tells the maker how to finish, and a mid-pattern colour
  break is not that.
- **A multi-part count restatement** — `(24 dc, 4 ch-2 corner sps, 4 ch-1 sps)`.
  Pure restatement, the same no-op the single-tally form already was, and as one
  unmatched clause per round it was the commonest single piece of noise.

**Where this deliberately stops short.** `N <stitch> in the same sp` is
recognised but scored `consumes=None` — unverifiable — rather than 0. Measured,
not assumed: scoring it 0 made both of the square's corner rounds parse fully
and then fail with confident stitch-count MISMATCH errors against counts that
are in fact correct (Round 2 "producing 78 sts total, but the pattern declares
24"). The clause claims no new slot, but what precedes it is routinely a travel
slip stitch or a bare turning chain, which claim none either, so the round
under-consumes and the repeat resolver then divides by the wrong unit. A round
worked into corner spaces needs a consumption model this tool does not have; per
this file's standing rule it stays unverifiable rather than guessed. The gain is
that the row now says WHICH clause and why, instead of reporting the text as
unrecognized. `*...**` repeat notation (Basic Motif Rounds 5-6) is left
unrecognized for the same reason — resolving it would mean guessing the partial
final repeat.

**And two real generator defects it surfaced, fixed as loopdreams#495.** The
square had no fasten off anywhere in it, at any round count: every round closed
"sl st to top of ch 3 to join." and the pattern then simply stopped. The blanket
named a "Cluster" in Rounds 3 and 4 and defined it nowhere — not in the row
text, not in the abbreviation key, not in a Stitch Guide. That same PR also
found that the batch harness had been sending this tool a one-entry abbreviation
key (the case's primary stitch alone) rather than the key the exported PDF
actually ships, so any stitch a builder names beyond the primary one read as
undefined here whether or not the product defines it.

**Verified** against all 67 cases in the live `Batch_Test_Case` matrix,
regenerated from the deployed function — re-run after merging #47, since that
is the code that actually ships: no case's status moved in either direction and
nothing FAILs. The only counts that move at all are the three Granny Square
Blanket cases, 6 warnings to 4, which is this package doing its job. Everything
already covered is byte-identical; this is purely additive.

Measured before the generator fixes landed, the two new templates were 16
warnings on the blanket and 7 on the square, both FAIL. They are now 4 and 4,
REVIEW, and the residual warnings on both are the corner-space rounds above,
reported honestly as unverifiable.

Full suite passes (303 tests, 5 skip).

## A plain panel names its colour (Sep 6, 2026) — loopdreams_qa#48

Paired with loopdreams#501. A garment panel the placement deliberately leaves
plain still has to tell the maker which yarn it is worked in — a sweater
generated "front only" had a Back of 49 rows naming no colour anywhere. That is
loopdreams#487's omission again, reintroduced by the placement feature that
fixed it for sleeves in the same commit.

Fixing it in the generator alone would have broken this check. The multi-panel
path treated "names no colour" as the mark of a deliberately plain panel, so the
moment a plain Back named one it was judged as carrying the design, compared
against a multi-colour grid, and failed. Verified rather than assumed: the new
generator output run against this repo's previous `main` errors on every "front
only" and "back only" garment, at `Back — Row 7`, `Front — Row 7` and
`Right Front — Row 7`.

The test is now "one colour and never changes" (`_carries_design`), which is the
real distinction and reads the same way on either side of the fence. Also
corrected the dropped-design message, which said "not one of its panels names a
colour" — no longer true of the case it fires on, since every panel now names
one. It says they do not WORK the design.

**Verified** against sweater and cardigan × all three placements, built from the
paired generator branch: every panel names a colour, the orientation check
passes all six, and the full from_pattern_json pipeline returns PASS / 0 errors
/ 0 warnings on each.

Full suite passes (307 tests, 5 skip).

## The skip clause may explain its own arithmetic (Sep 6, 2026) — loopdreams_qa#50

Paired with loopdreams#507. A maker reported a cardigan reading "Ch 77" above a
76-stitch row as an off-by-one. It is not — the counts-as-a-stitch convention
makes the skipped turning chain the row's first stitch, so the chain is one
shorter — but the report was fair: under the older convention the sum was
self-evident (chain − skipped = stitches), and under this one it is not. Skip 2
of 77, work 75, and the 76th is the skipped chain itself, which nothing said.

The generator now spells that out inside the parenthetical. Both skip-clause
patterns here were anchored immediately after the closing paren, so they now
allow a trailing `, ...` explanation. What stays exact is the
counts/doesn't-count phrase itself: the two conventions differ by exactly one
stitch per row, and a regex loose enough to swallow both would silently pick one
answer for the other's rows.

**Why the explanation went in the skip clause rather than on the foundation
line**, which is where it would most naturally sit: measured, not reasoned. Four
phrasings were run through the real from_pattern_json pipeline on a live
cardigan — a count appended to the foundation row gives **3 errors**, an
explanation appended gives **5**, because both parser layers match that line
with an end-anchored regex and anything after `Ch N.` costs the pattern its
foundation verification. Extending the skip clause gives **0 errors**, and reads
on the line directly under the number being doubted.

Full suite passes (309 tests, 5 skip).

## "at the end of the row" is a position, not a stitch (Sep 7, 2026) — loopdreams_qa#51

Paired with loopdreams#508. A maker asked for the counts-as-a-stitch row edge to
be spelled out: "Skip first st (the chain already 'fills' that slot), hhdc in
each st across, at the end of the row, hhdc in top of the ch-2." The last stitch
going into the previous row's turning chain is easy to miss when it is stated as
a bare clause.

`at the end of the row` arrives as its own comma-delimited clause and was
unrecognized, and one unknown clause fails the WHOLE row's stitch-count check —
measured at 236 rows of a single cardigan going unverified. It now joins the
established informational no-op list (place-a-marker, do-not-join-or-turn, the
stuffing notes), consuming and producing nothing. "beginning"/"start" are
accepted too; recognising only one end would be arbitrary.

**Measured before writing, per [[reference_pattern_text_is_parsed]].** Each half
of the requested wording was run through the real from_pattern_json pipeline on a
live cardigan first: the `(the chain already 'fills' that slot)` parenthetical
passes untouched, `in top of the ch-2` passes untouched, and only the positional
phrase warns — in ANY position, so no rewording avoided it and the parser was the
right place to fix it. That also ruled out four alternative phrasings in about a
minute each, rather than shipping one and finding out.

Verified that the fix does not blind the check: with the new wording a row whose
declared count is perturbed by −1 still FAILS.

Full suite passes (313 tests, 5 skip).

## A component's foundation need not say "(make N)" (Sep 13, 2026) — loopdreams_qa#52

`_MAKE_N_FOUNDATION_RE` (from_pattern_json) and `_RE_ROW_AS_FOUNDATION`
(pattern_parser) both required a literal `(make N)` clause to recognise a
component that declares its own foundation chain as its "Row 1". That made the
clause load-bearing for something it does not actually mean: whether a piece is
a COMPONENT, not whether it is REPEATED.

loopdreams' cardigan now writes its two sleeves out in full as `Sleeve 1:` /
`Sleeve 2:` rather than once as `Sleeves (make 2):`, because the row tracker
keys progress off a row's id — a shared piece meant the maker ticked every
sleeve row, then had to UNTICK them all to work the second one, losing the
first sleeve's record. Reported from tracking a real cardigan.

Both regexes now make `(make N)` optional. Widening is safe because
`_is_component_foundation` is only ever tested against a section's FIRST row
(see `build_raw_text`), so an ordinary mid-section row that happens to end in
`Ch N.` cannot reach it.

**Reproduced on a real generated cardigan before fixing**, per
[[reference_pattern_text_is_parsed]]: the unmodified builder scored PASS 0/0,
and the split-sleeve build scored FAIL with exactly the cascade the old
comments predicted — a false `No instructions are given for Rows 68-204` gap
under SLEEVE 1 and a false stitch-count mismatch on the row after it. After the
fix, the split cardigan, the unchanged pullover (still `Sleeves (make 2)`) and
the pre-change cardigan all score PASS 0/0.

The new tests are driven through `build_raw_text`, not hand-written raw text.
A first attempt hand-wrote the parsed text directly and passed against the
UNFIXED code — the adapter is what decides whether a section's first row is a
component foundation at all, so skipping it tested nothing. Both tests were
confirmed to fail on a worktree of `main` before being kept.

Full suite passes (316 tests, 5 skip).

## A pair can be stated by structure, not only by prose (Sep 13, 2026) — loopdreams_qa#53

Follow-on from #52, which accepted a component foundation without `(make N)`.
loopdreams has now split every paired piece the same way — the pullover's
sleeves, the mittens, and the tote's handles — for the same reason: the row
tracker keys progress off a row's id, so one written piece meant ticking it all
and then UNTICKING it to make the second.

Two checks were reading the old prose form as the only valid one.

**`_check_paired_item` (completeness).** It searched `raw_text` for "second
mitten" / "make 2" / "repeat for the other hand". The mittens now express the
pair structurally, as `Mitten 1` and `Mitten 2` components with every row
written out — and FAILED, because the note it wanted was gone. That is
backwards: the structural form is the more complete pattern. `_has_structural_pair`
now also accepts two or more components named `<item> <n>`. The check still
fires for a pattern that genuinely builds one piece, which has its own test.

**`_FINISHING_ROW_RE` (from_pattern_json).** It matched `Handles (` but not
`Handle 1:`. This regex drives a BACKWARD walk over the trailing run of
finishing rows, so an unrecognised last row stops the walk and strands
everything before it — observed as the tote's Assembly row becoming an ordinary
numbered row carrying a declared stitch count and no recognisable stitch
instruction. Two warnings, against a tote that had been clean. Both label
shapes are now accepted; the single-row form is still produced for purchased
leather handles, where nothing is crocheted.

**Baselines taken before and after, per [[verify-after-every-deploy]].** Built
from a worktree of loopdreams' `main` and from the branch:

| | pre-change build | split build |
|---|---|---|
| sweater | PASS 0/0 | PASS 0/0 |
| mittens | PASS 0/0 | FAIL 1 error → PASS 0/0 |
| tote | PASS 0/0 | REVIEW 2 warnings → PASS 0/0 |

Pre-change patterns still score PASS 0/0 against the new code, so both widenings
are backward compatible.

New tests are driven through `build_raw_text` + `parse`, and both were confirmed
to FAIL on a worktree of `main` before being kept — the same discipline #52
needed after a first attempt hand-wrote the parsed text and passed against
unfixed code. One assertion in that first draft was invented rather than
observed (`Row 3: Assembly:` must not appear — it does, legitimately, under the
Finishing header); replaced with the property that actually matters, that the
row falls after the Finishing header.

Full suite passes (320 tests, 5 skip).

## A post stitch may carry a leading count (Sep 14, 2026) — loopdreams_qa#54

`around_post` matched `fpdc around next 1 st` but not `1 fpdc around next 1 st`.
One unrecognized clause fails the WHOLE row's stitch-count check, so that single
missing prefix left **86 rows of a colourwork waffle Throw Blanket and 46 of a
colourwork waffle Tote Bag entirely unverified** — nothing at all was checking
the stitch maths on either.

The gap was specific to post stitches. loopdreams' colourwork run-builder writes
every run as `${count} ${stitch} ${verb} next ${count} st(s)`, and the ordinary
form `1 dc in next 1 st` already parsed; `around_post` was simply the one
positional pattern without the optional leading count its siblings
(`top_of_chain`, the generic counted positional) already had.

Named groups now, deliberately: adding a leading capture to a numbered pattern
would have renumbered `count` and silently changed which digit the consumes
calculation reads.

**The disagreeing case is left UNRESOLVED rather than guessed.**
`3 fpdc around next 1 st` would be an increase into a single post, and which of
the two numbers governs consumption is not stated. Per this document's own rule,
that returns `consumes=None` with a reason instead of picking one — a wrong
parse turns a warning into a FAIL. Nothing generates it today (the builder
always emits equal counts), so this is defensive, and it has a test.

**Measured against live production, before and after:**

| | qa-tool |
|---|---|
| before | 67/67 run — 55 pass, 12 review, 0 fail |
| after | 67/67 run — **57 pass, 10 review**, 0 fail |

The two that cleared are exactly `Throw Blanket — colourwork, waffle` and
`Tote Bag — colourwork, waffle`. The remaining ten are the genuinely unknowable
ones (shell positions inside a multi-stitch group, clusters with no fixed ratio,
rows carrying two repeat groups) and are expected to persist.

Full suite passes (325 tests, 5 skip).

---

## Reading a sedge colourwork row (2026-09-17)

`colourwork_orientation` could not read a compound colourwork row at all. Every
one became a hole, and holes are not free: an unreadable row deliberately
CLEARS `carried`, because a wrong carried colour would be worse than a second
hole. On a garment panel whose design ends in a uniform band, the few rows that
WERE readable were the silent ones, so the check reported a correct pattern as
worked with no colour ever named — the loopdreams#487 shape — and failed the
batch gate. loopdreams#543 had to delete the case to get main green.

Two separate faults, and the second was only visible once the first was fixed.

**1. The row was not tokenized.** A sedge row places its colours per CLUSTER,
not per stitch: an opener column covering its `hdc`/`dc` pair, one per
`(sc, hdc, dc)` cluster, and a closer. A 96-stitch row carries 33 colour
positions. `_colour_positions` now returns `width // 3 + 1` for one, and
`_sedge_row_colours` reads it with its own tokenizer.

Its own tokenizer, not new alternatives in `_TOKENS`, and that is deliberate:
the phrases it needs — `sc in last st` above all — occur in other fabrics'
rows, where nothing currently matches them. Adding them globally would change
the token count of grammars that already read correctly. A row takes this path
only when it says `(sedge made)`, which is the generator's own marker.

**2. The expectation was resampled twice.** `_compare` builds the design at the
row's STITCH count and `_at_resolution` then down-samples each row to its
colour resolution. For moss that is right — it mirrors the generator, which
resamples to the stitch count and then to the row's real single crochets, the
same two steps. Sedge is written the other way: its colours come from the
design resampled ONCE, straight to one column per cluster. Re-deriving that as
8 → 96 → 33 is a different sampling and disagrees at run boundaries. It
reported a correct pattern as working Colour 2 where the design called for
Colour 1. `expect_width` builds the expectation at the resolution the generator
actually used, and only for sedge panels.

**Verified against the generator, not against my reading of it.** Every one of
the 64 rows of a real 46 in cardigan Back was parsed and compared to
`resizeGridNN`'s own column colours: 64/64 read, 0 mismatches. The two
resamplers were also compared directly at 33 columns and agree exactly — which
is what proves the fault was the double step and not the rounding.

**Measured on a real coloured sedge cardigan Back:**

| | rows read | result |
|---|---|---|
| before | 16 / 64 | FAIL — 3 errors, all false |
| after | **64 / 64** | REVIEW — 0 errors, design actually verified |

The remaining warnings are the pre-existing "more than one repeat group" limit
in the stitch-count check, which is a different grammar and untouched here.

**What did NOT change.** Moss and linen keep the two-step path, because that is
what their generator does. Waffle, shell and bobble colourwork rows are still
holes — they have their own shapes and none of this guesses at them.

The new reader can still FAIL a wrong pattern, which is the property worth
testing: an upside-down sedge design and a single mis-coloured cluster are both
caught, and both are tests. Full suite passes (331 tests, 5 skip).

---

## More than one repeat group in a row (2026-09-17)

"Only one repeat group per row" has been a documented V1 limitation since the
first version. Every coloured compound row hits it — a colour change splits the
fabric's repeat into two bracketed groups — so those rows were warned about and
never checked at all.

The limitation was real, not laziness. `_check_repeat_group` SOLVES the
repetition count from the previous row's stitch count and never reads the
stated one; with two groups that is one equation and two unknowns.

**The counts are in the text.** `rep from * 26 more times` states its own
repetitions, and the parser was throwing that number away: `_RE_REP_FROM`
matched the whole clause and kept only an unverifiable reason. It now reads a
bare `N more time(s)` tail. Any other tail (`to last 2 sts`, `around`) is a
stop condition and is still left unresolved, per this document's rule.

With the counts known, `_check_multi_repeat_groups` segments the row into flat
and repeated zones and verifies it TWICE: consumed must equal the previous
row's count, produced must equal the row's own declared count. That is
*stronger* than the single-group path, not weaker — solving for the count can
never notice a wrong count, and this can. A row where any group's count is
unstated still gets a warning, and the message now names that reason instead of
the old blanket one.

**A false FAIL I caught in my own implementation, before it shipped.** The
alternate moss/linen convention — ch-1 spaces counting toward the row total —
has to apply to the repeated UNIT only, which is what the single-group path
does. Applying it to the flat zones too also counts the row's own turning
chain, and turned a correct 97-stitch moss row into a mismatch at 98. It was
caught by running real generated patterns rather than by the unit tests, which
is the only reason this entry is not a bug report.

**Measured on real generator output, before and after:**

| pattern | before | after |
|---|---|---|
| cardigan colourwork, sedge | REVIEW, 88 warnings | **PASS, 0/0** |
| cardigan colourwork, moss | REVIEW, 132 warnings | **PASS, 0/0** |
| cardigan colourwork, linen | REVIEW, 132 warnings | **PASS, 0/0** |
| scarf colourwork, sedge | REVIEW, 120 warnings | REVIEW, 1 warning |
| scarf colourwork, moss | REVIEW, 121 warnings | REVIEW, 2 warnings |
| garments, single colour (9 combinations) | PASS, 0/0 | PASS, 0/0 |

The scarf leftovers are a different, pre-existing thing: a leading
`With Colour 1,` on a row that `pattern_parser` does not strip in that shape.
Verified present before this change too, so it is untouched here rather than
hidden.

Full suite passes (334 tests, 5 skip).

---

## Colour clauses the stitch parser could not read (2026-09-17)

Two one-line gaps, both of which made an otherwise clean row unverifiable.

`pattern_parser` strips a colour marker that OPENS a row, which covers most of
them. A compound fabric's first worked row is the exception — "Skip the first 1
chain from the hook (it doesn't count as a stitch). With Colour 1, hdc in the
next chain, ..." — where the marker arrives as its own mid-row clause and was
classified `unknown`. That alone is enough to make the row unverifiable, even
though naming the yarn in hand places no stitches. It is a no-op now, for the
same reason `_RE_INLINE_COLOUR_CHANGE` already was.

`_RE_INLINE_COLOUR_CHANGE` itself required "changing to Colour 2 in the last
**st**". A row worked into the foundation chain says "in the last **chain**"
throughout, so every colour change on a compound fabric's first row was
unreadable for want of one word.

Both are anchored whole-clause, so neither can swallow a clause that merely
begins with a colour marker — there is a test for that specifically, because
swallowing one would under-count the row silently.

| | before | after |
|---|---|---|
| scarf colourwork, sedge | REVIEW, 1 warning | **PASS, 0/0** |
| scarf colourwork, moss | REVIEW, 2 warnings | REVIEW, 2 warnings |
| coloured compound garments (4) | PASS, 0/0 | PASS, 0/0 |

**Still unread, deliberately:** a foundation row's counted colour runs, e.g.
`9 Sc in the next chain and in next 8 chs across` and `8 Sc in next 8 chs`.
Those are knowable — N in, N out — but they are NOT specific to colourwork:
the plain `6 dc in next 6 chs` does not parse either, so teaching them would
newly verify the first worked row of a great many patterns at once. That is a
much wider blast radius than the two clauses here, and today's work produced
two false FAILs that only real generated patterns caught, so it belongs in its
own change with its own sweep rather than bolted onto this one.

Full suite passes (338 tests, 5 skip).

---

## A colourwork foundation row's counted runs (2026-09-17)

The last systematic gap on coloured patterns, and the one with the widest
reach, so it went in on its own with its own sweep.

The generator writes a foundation row's colour runs as
`9 Sc in the next chain and in next 8 chs across` for the first and
`8 Sc in next 8 chs` for every later one. Neither parsed: `literal_next`'s
trailing unit accepted only `sts?`. The noun was the only difference, and one
unrecognized clause is enough to leave a whole row unverified — so the first
worked row of every coloured pattern was unchecked, plain `6 dc in next 6 chs`
included. That is why this was never a colourwork fix.

`literal_next` now accepts a chain noun, and `counted_next_chain_and_next_chs`
reads the first run. Its two numbers corroborate each other — the stated total
should be one more than the span — so they are checked against each other, and
a pair that disagrees is left unverifiable with a reason rather than resolved
by picking one.

**consumes, and the mistake worth recording.** The first attempt set
`consumes=0` for a chain noun, copying `each_of_next_chs` and its siblings. It
is wrong here. Those clauses describe an oval worked around BOTH sides of the
foundation, where no "did this row account for every chain" question arises. A
flat foundation row consumes one chain per stitch exactly as a later row
consumes one stitch per stitch, and with 0 the completeness check saw a correct
moss row working 1 of its 34 chains — it swapped one warning for another. Found
by running real patterns, not by reasoning about the two conventions.

**Swept across every builder this could reach, before and after:**

| | before | after |
|---|---|---|
| scarf colourwork, moss | REVIEW, 2 warnings | **PASS, 0/0** |
| the other 16 shapes measured | unchanged | unchanged |

Seventeen shapes in all — plain flat, moss, waffle, shell, shawl, the five
colourwork builders, coloured compound garments and scarves. Exactly one moved.
The two that fail (bobble and shell colourwork in this harness) failed
identically beforehand and are untouched.

Full suite passes (344 tests, 5 skip).

---

## Reading a shell colourwork row, and how the design is resampled (2026-09-17)

The same hole sedge had, still open for shell: its colourwork rows were
unreadable, 16 of 18 on a real piece, and an unreadable row clears `carried`.
A design with a uniform band then left silent rows reading as worked with no
colour ever named — a hard error on a correct pattern. Nothing exercised it
(there is no coloured-shell batch case), but shell plus a multi-colour design
is offered on scarf, blanket and square coaster.

Shell alternates two row shapes and colours both at cluster resolution: a
13-stitch row carries 5 colour positions. `_shell_row_colours` reads them, with
its own tokenizer for the same reason sedge has one, gated on the generator's
own "(shell made)" / "(half shell made)". A coloured shell row writes every
cluster longhand, so unlike the monochrome form there is no bracket to expand.

**The part worth reading: rows in one panel do not share a sampling.**

`_compare` used to build the expectation at the row's STITCH count and
down-sample each row to its colour resolution. Sedge's fix replaced that with a
single resample to the row's own resolution. Both are right, for different
fabrics, and making it uniform broke a real test:

  - moss/linen resample the design to the stitch count and THEN to the row's
    real single crochets. Two steps. Re-deriving those rows in one step fails
    against moss's own verbatim generator output — which is exactly what
    happened, and the test caught it.
  - sedge and shell resample ONCE, straight to their cluster columns, never
    passing through the stitch count. Re-deriving those in two steps reported
    correct patterns as working the wrong colour.

So it is decided PER ROW, from the row's own text, and `directs` carries that
alongside `actual`. A coloured shell panel genuinely mixes both: its setup row
is coloured per stitch (43) and every row after it per cluster (15).

The sedge-only `expect_width` parameter added earlier is gone, subsumed by this.

**Swept across the same seventeen shapes, before and after:**

| | before | after |
|---|---|---|
| shell colourwork | FAIL, 1 error, 4 warnings | **REVIEW, 0 errors, 3 warnings** |
| the other 16 | unchanged | unchanged |

The three remaining warnings are the stitch-count check's own
`sc in centre dc of next shell` limitation — a position inside a multi-stitch
group, genuinely unknowable from the text, and deliberately out of scope here.

Full suite passes (351 tests, 5 skip).

---

## Known-unverifiable rows

The REVIEWs the batch suite still reports are catalogued in
**KNOWN_UNVERIFIABLE.md**, with the reason each row cannot be checked and what
it would take to change that. Read it before investigating a REVIEW; all of
them have been read by hand and none is a wrong pattern.


---

## Counting the ch-1 spaces a colour change unrolls (2026-09-17)

Moss and linen count their ch-1 spaces toward the row total, and
`_check_repeat_group` has always allowed for that with an alternate pass that
counts chains as stitches. It applied that pass to the REPEATED UNIT only.

That holds while every ch-1 stays inside the bracket. It breaks the moment a
colour change unrolls the first repeat into the clauses before it — which a
coloured moss row does whenever the design's first run is short. A correct
21-stitch row then came to 20 and every body row after it failed. Found on a
coloured moss square coaster at 5 in; confirmed pre-existing back to this
tool's PR #40, and confirmed by hand that the pattern is right (the row
consumes 21 and produces 21).

The convention now applies to every ch-1 the row actually works — pre-zone,
unit and post-zone alike — with one exception, identified by position rather
than by wording: `_without_turning_chain` drops the last chain in the row when
only no-ops follow it. That chain is the "Ch 1, turn." and is not fabric.
Counting it as well overshoots by exactly one, which is a mistake this
codebase has now made twice (see the multi-group entry above, where the
narrower unit-only rule was the workaround). The multi-group path uses the
same rule now, so the two are no longer asymmetric.

**Measured:**

| | before | after |
|---|---|---|
| coloured moss, 5 in square coaster | FAIL, 13 errors | **PASS, 0/0** |
| the other 16 shapes swept | unchanged | unchanged |

**A test that passed for the wrong reason, and was fixed.** The natural way to
check "a wrong row is still caught" is to edit the stated repeat count. This
path SOLVES the repetitions from the previous row and never reads that number,
so the mutation changes nothing it looks at and the test passed while proving
nothing. It perturbs the declared stitch count instead, which is what the
comparison actually uses.

Full suite passes (357 tests, 5 skip).

---

## Phase 1 of the row-to-row model: rows emit their group structure (2026-09-18)

Per SCOPE_ROW_TO_ROW.md. Every check above this point reads a row as a flat
total — how many stitches it consumes, how many it produces. That is enough
for a row whose clauses each name their own target, and not enough for one
that points INTO the row below it: `sc in centre dc of next shell` cannot say
how many stitches it passes over, because the width of the thing it names
lives in a row the clause cannot see.

Rows now also record the ordered widths of the GROUPS they produce, a group
being a set of stitches worked into one place — `RoundRow.produced_groups`,
filled in by `checks/stitch_count.py`'s own row walk (the only place that
knows each row's in-count). A plain 20-st row is `[1] * 20`; a shell row is
`[1, 5, 1, 5, 1]`; its alternating half-shell row is `[3, 1, 5, 1, 3]`.

**Nothing reads it.** No check consults `produced_groups`, so this phase
cannot move a verdict in either direction — which is the point of landing it
on its own: phase 2, where the risk actually lives, starts with the plumbing
already proven. Full suite passes unchanged (372 tests, 5 skip — 357 before,
15 new).

**What the distinction actually is.** `dc in next 5 sts` and `5 dc in next st`
both produce 5. Only the second leaves a group a later row can aim at the
centre of, and the flat total cannot tell them apart. So `cluster_same_spot`/
`corner` contribute one group that wide, and everything else with a known
produces contributes that many groups of 1.

**Two things it refuses to guess:**

- A compound stitch whose per-repeat ratio was *solved* (`ratio_overrides`)
  is deliberately NOT resolved here. Knowing moss produces 1.5 sts per repeat
  says nothing about how those stitches are grouped, and grouping is the whole
  subject. It abstains, as the arithmetic does for other reasons.
- A row worked into the foundation chain derives its width from the CHAIN
  (`chain - skipped + counts-as-stitch`), never from the row's declared count.
  Deriving it from the declared count would make the check below circular.

**The gate that makes phase 2 safe to build on.** A derived structure is only
kept when its widths sum to the count the row itself declares. A model that
disagrees with the row's own arithmetic is a model that got something wrong,
and it is discarded with a reason rather than carried forward. In testing this
fired exactly where the arithmetic independently reported an error, which is
the behaviour wanted: the two abstain together rather than quietly disagreeing.

**Conventions it had to learn, both already settled elsewhere in this file:**

- The row's own turning chain is never fabric. `_without_turning_chain` is
  applied by position before deriving under the chain-counting convention —
  without it a correct 21-stitch moss row derived 22 and abstained. Same
  mistake as the two entries above; same fix.
- A clause working into the spot the clause before it named (`3 dc in same
  corner sp`, `1 dc in the same sp`) widens that group rather than opening a
  new one. The parser gives these the same `clause_type` as an ordinary
  cluster, so the model reads the word "same".

**Fixtures.** The tests reuse verbatim generator output already in this suite
(`SHELL_ROWS`, the moss rows) rather than re-typing it. A hand-written
imitation would only prove the model agrees with my idea of the generator —
and one invented waffle row in the scratch diagnostics did turn out to be
wrong, which is how the declared-count gate got exercised in the first place.

**Still to come (phase 2):** `centre_dc`, `count_in_same_spot` and
`each_of_position` resolve their `consumes` against the previous row's list,
advancing a cursor as the row is read. That is where a wrong answer could turn
a warning into a false accusation, so it lands separately and is swept against
every builder before and after.

---

## A tote's "Attaching Handle N:" rows (2026-09-18)

loopdreams split its Tote Bag handle rows: making a strip is crochet and now
sits above the Finishing section as its own piece, and only attaching it is
finishing, worded `Attaching Handle 1: ...`.

`_FINISHING_ROW_RE` drives a BACKWARD walk over the trailing run of finishing
rows, so an unrecognised last row stops the walk and strands everything before
it. Measured on a locally rebuilt tote before this wording was added:

```
FAIL  errors=2 warnings=6
  error   | Pattern | No Finishing/assembly section found.
  warning | Row 80  | Row 80 is numbered as a pattern row with a declared
                      stitch count (46 sts), but none of its text matches any
                      recognizable stitch instruction
  ... same for Rows 81 and 82
```

The identical failure missing the numbered `Handle N:` form caused, and for
the identical reason — the entry above this one already records it. Adding the
wording takes the same tote back to PASS, 0/0.

The 79-case sweep shows no change at all, which is expected: none of the live
corpus emits the new wording yet. That is why the measurement above was taken
against rebuilt generator output directly rather than from the sweep.

Also worth recording, because it is what settled the shape on the generator
side: a strip written as ONE combined row kept its global row number under its
own section heading, and this tool reported a false
`No instructions are given for Row 77` gap under `HANDLE 1`. A section is
renumbered from its own Row 1 only when its first row is a recognised
foundation (`_is_chain_only_foundation` / `_is_component_foundation`), so the
strips are now a foundation row plus a worked row, exactly like a garment
panel. Suite: 373 tests, 5 skip.

---

## Phase 2 of the row-to-row model: clauses resolve against those groups (2026-09-18)

The other direction from the phase 1 entry above (this one landed after the
tote entry between them, so "above" is no longer adjacent). A clause naming a position inside
one of the previous row's groups — `sc in centre dc of next shell` — passes
over the whole group, and now that the previous row's widths are recorded,
over how many stitches is knowable. `_resolve_group_references` fills in the
clause's `consumes` before anything reads the row; every check above then runs
on it unchanged, not knowing this step exists.

**Measured, 79-case sweep, identical generated input to both sides:**

| | before | after |
|---|---|---|
| batch suite | 71 PASS, 8 REVIEW, 0 FAIL | **73 PASS, 6 REVIEW, 0 FAIL** |
| `Coaster (square) — shell, intermediate` | REVIEW | **PASS** |
| `Throw Blanket — colourwork, shell` | REVIEW | **PASS** |
| the other 77 cases | — | **byte-identical findings** |
| shell rows verified by nothing at all | 74 | **0** |

The remaining 6 REVIEWs are the two granny causes, which need phase 3.

**This is the phase where a mistake is expensive.** A wrong `consumes` does
not produce a warning — it produces a confident MISMATCH against a correct
pattern, the one failure mode this tool exists to avoid. So the model is
deliberately narrow and each of its assumptions is checked rather than
assumed:

- **One clause, one group.** Each stitch-bearing clause accounts for exactly
  one of the previous row's groups. That is the shape of a shell row, and
  anything else — a `skip 2 sts`, a second repeat group — abstains.
- **The slots must add up exactly.** Clause slots, with a repeat unit counted
  as many times as it divides the remainder, must come to the number of groups
  the previous row made. Not "at least".
- **Every non-reference clause must line up with a group of exactly the width
  it says it consumes.** This is what keeps the one-clause-one-group reading
  honest: a plain `sc in next st` sitting over a 5-wide shell means the
  alignment is wrong somewhere, and the row abstains rather than being handed
  a number.
- **All or nothing.** Nothing is written unless every pairing checks out. A
  half-resolved row would be worse than an unresolved one, because the
  arithmetic would then run on a row it only partly understands.
- **One clause, one answer.** The same clause object covers every repetition
  of a repeat unit, so groups of differing widths under it abstain.

**The repeat count is solved twice, independently.** `_resolve_group_
references` divides the previous row's groups into pre + unit×r + post; the
arithmetic then solves the same r from the stitch count. On the shell row that
is 7 groups into 1 + 2×2 + 2, and (19 − 1 − 6) / 6. They agree, and if they
did not the row would fail its own produced-vs-declared check.

**The width is read, not assumed — and the corpus cannot prove that.** Every
shell in the live corpus is 5 dc, so 74 rows passing is equally consistent
with a hardcoded 5. What distinguishes them is a test that drives the same
half-shell row over 3-, 5- and 7-wide shells and gets 3, 5 and 7. That
distinction was the whole argument in KNOWN_UNVERIFIABLE.md for not fixing
this with a regex, and it is why the fix reads the previous row instead.

**`in the same sp` is deliberately NOT resolved yet**, though SCOPE_ROW_TO_
ROW.md lists it under phase 2. The rounds that use it (Granny Square Blanket
round 3) also abstain for the mixed bracket and the undeclared `cluster`, so
resolving it alone cannot move a single verdict — it would mean shipping code
that no measurement could check. It lands with phase 3, where it can be.

Also note `each_of_position` in that scope table is already fully resolved
(`consumes=n` in the parser) and needed nothing.

**Mutation is in place and on purpose.** The resolver writes `consumes` onto
the clause objects so the dispatch above needs no changes at all. It is
idempotent — a resolved clause reads as an ordinary one-slot clause on a
second pass.

Full suite passes (384 tests, 5 skip).

---

## A tote names its handles but not its body (2026-09-18)

`main` went red on the batch-test gate immediately after loopdreams #551: all
four colourwork Tote Bag cases FAILed with

> The pattern was generated from a colourwork design, but not one of its
> panels works the design — every piece is a single colour throughout.

The patterns are correct. A rebuilt colourwork tote names a colour in **121 of
its 169 rows**; checking that first is what stopped this being chased on the
generator side.

**What happened.** #551 split the handles into two rows each, carrying their
own section (`Handle 1`, `Handle 2`), where they had been one unsectioned row.
`_panels` treats a pattern as sectioned the moment ANY row has a section, and
then discarded every row *without* one — the entire bag body. What remained
were the two plain sc straps, so nothing carried the design.

Two separate faults, both fixed:

- **`_NON_PANEL_SECTIONS` held the bare `"handles"`** and matched none of the
  new per-piece names. `_is_non_panel` now also matches `Handle 1`,
  `Handle 2` and `Handle 1 (shoulder strap)`. A strip is plain sc whatever the
  bag is worked in and is never a design panel. (Same family of slip as
  loopdreams #550's `Handles` vs `Handle 1:` — a name that gained a number.)
- **Unsectioned rows were dropped rather than collected.** They are a piece
  too, and are now gathered into one unnamed panel. The old behaviour rested
  on "a sectioned pattern names every piece", which is true of garments and
  false as soon as a pattern names only its accessories.

**Measured** — 79 payloads captured from the deployed post-#551 function, so
both sides saw exactly what CI saw:

| | qa `main` (what CI ran) | with the fix |
|---|---|---|
| batch suite | 69 PASS, 6 REVIEW, **4 FAIL** | **73 PASS, 6 REVIEW, 0 FAIL** |
| the four colourwork tote cases | FAIL | **PASS** |
| the other 75 cases | — | identical findings |

Four new tests. The two that matter fail on `main` with this exact error; the
other two are guards — a flipped design is still caught with handles present,
and a garment's real named panels still split per piece rather than merging
into the new unnamed one.

---

## Phase 3 of the row-to-row model: the motif rounds (2026-09-20)

The last phase of SCOPE_ROW_TO_ROW.md, and the one that doc recommended
deferring ("granny rounds are hardcoded in the generator... correspondingly
less to gain"). Done on request; the measurement below is what it bought.

**Measured, 79-case sweep, identical generated input to both sides:**

| | before | after |
|---|---|---|
| batch suite | 73 PASS, 6 REVIEW, 0 FAIL | **76 PASS, 3 REVIEW, 0 FAIL** |
| `Granny Square — beginner / intermediate / advanced` | REVIEW (4 warnings) | **PASS, 0** |
| `Granny Square Blanket — ×3` | REVIEW, 4 warnings | REVIEW, **2** |
| the other 73 cases | — | identical findings |

The three remaining REVIEWs are one cause, and it is arguably a finding about
the pattern rather than a gap here — see KNOWN_UNVERIFIABLE.md.

**The doc named two blockers; there were four.** It was written before phases
1–2 landed and had gone stale. What actually stopped these rounds:

1. **A bracket of mixed stitches** — `[3 dc, ch 2] 3 times in ring`. The real
   problem was NOT the bracket wrapper, which already carries `sub_clauses`:
   it was that the members name no target of their own, because the bracket
   names it once for all of them. A bare `3 dc` matched no clause shape and
   came back `unknown`. A shared trailing target is now pushed onto any
   member that fails to parse alone — and only onto those, so a member with
   its own target (`[3 dc in next sp, ch 1] 2 times`) and a chain are
   untouched. `_zone_sum` then expands the bracket the way
   `_append_clause_groups` already did for the group model.
2. **`in the same sp`** — see below.
3. **`then * to ** once`** — a square's fourth side, worked without the
   corner that closes the other three. New clause type `repeat_partial`,
   resolved in `_check_repeat_group` against the `**` marker inside the unit
   (only that function can see the unit, so `_zone_sum` still abstains on it
   everywhere else, which is the safe direction).
4. **No usable in-count** — the one that made the other three dangerous.

**A motif round's consumption is not comparable to the previous round's
count, and that is the whole difficulty.** A Granny Square's Round 3 works
into 4 corner SPACES; Round 2 declares 12 dc. Fixing any of 1–3 on its own
made the round computable and it promptly reported a confident MISMATCH
against a correct pattern — twice, during this work:

- fixing the bracket alone: Round 2's 11 ring-consumptions against the 12 its
  foundation row happens to declare (`Ch 5, join with sl st to form ring`);
- fixing `then * to **` alone: three new FAILs on the Blanket's Rounds 5–6.

So the in-count is now dropped for a round worked into a ring, and for one
worked into a SHARED SPOT, and only then is a "same spot" clause scored 0.
Those two are one condition on purpose — scoring it 0 while the consumption
was still being checked is exactly what stitch_parser's own note records as
having turned both corner rounds into false errors. What the round PRODUCES
is still checked against what it declares.

**Two near-misses on that gate, both found by measuring, both worth keeping:**

- gating on "works into a space" caught **moss and linen**, which work into
  ch-1 spaces on every row and whose counts ARE comparable — four of their
  tests failed;
- gating on `consumes is None` missed the bracketed corner
  `[1 dc, ch 2, 2 dc] in the same sp`, which already scores 0 — three new
  FAILs. The gate is on a clause type worked into a shared spot, not on
  either of those.

**Reading a stated repeat count, as a fallback only.** With no in-count there
is nothing to solve the repetition from, so `_check_repeat_group` reads the
number the row states and checks produced-vs-declared. Deliberately second
choice: solving from the previous row is stronger, because a solved count can
disagree with the stated one and that disagreement is itself the finding.
Reading can never notice a wrong stated count — so it is used only where
there is no in-count at all.

**Verification.** 14 new tests, 10 of which fail on `main` (the other 4 are
guards that should pass both ways). Every new check was mutation-tested
against real generated patterns before being believed: a wrong declared
count, a wrong stated repeat count, a dropped stitch inside the bracket, a
partial worked twice, and a partial removed entirely are all caught, each
with a message naming the produced total. Full suite 402 tests, 5 skip.

## The Granny Blanket REVIEW, re-diagnosed; linking the shared conventions (2026-09-26)

Docs only; no code change.

**KNOWN_UNVERIFIABLE §1 was half right.** It said a stated repeat count would
clear Granny Square Blanket Rounds 3–4. loopdreams #577 added exactly that (for
the maker's sake, not this tool's), and both rounds still abstain. The reason
is that there were two independent blockers, and the entry named only one.
Measured by swapping `Cluster` for a known-yield stitch in the real generated
rows:

- old text ("rep from * around"): still REVIEW, because of the unstated repeat;
- new text (stated repeats): PASS, and a +1 on either round's declared count is
  caught.

So the Cluster's unknown yield (`cluster` comes from the pattern's own key and
is scored as a custom compound, `produces=None`) is now the only blocker. The
entry now says so, and it records why the fix must read "worked together" from
the key rather than hardcode "cluster = 1": granny patterns also use "cluster"
for a group of separate dc.

**Shared conventions.** Linked `loopdreams/docs/crochet-conventions.md` at the
top of this file and from KNOWN_UNVERIFIABLE.md, rather than copying it. The
reasoning is in the section at the top.


## A garment's "Notes" section no longer swallows the sleeves (2026-09-26)

**The bug.** A moss/linen/sedge sweater or cardigan files a straight-sleeve
note under section `Notes` (loopdreams' `GARMENT_NOTES_SECTION`), just before
its sleeves. `build_raw_text` emitted every section as an all-caps component
heading, so this one became a `NOTES` line, and `parse()` reads `notes` as a
document section header. From that line on, the whole remainder of the
pattern, both sleeves included, was parsed as notes. Nothing was checked and
nothing warned.

**Measured before the fix.** On 36 builder-generated garments (moss, linen and
sedge; sweater and cardigan; three sizes; plain and colourwork), `main` read
**0 sleeve rows in every case**, and a +1 on any sleeve row's count was never
caught. The status was still PASS, because an unread row cannot fail. This
went unnoticed since the compound garment cases were added (loopdreams #541).
It was found while shaping the cardigan's V-neck, where a note placed the same
way hid both Fronts.

**The fix.** Rows whose section name `_match_section_header` maps to `notes`
are routed to the trailing Notes section, uncounted, the same treatment the
Mittens "repeat the whole pattern" note already gets. The adapter uses the
parser's own matcher rather than a hardcoded `"Notes"`, so whatever would switch
sections is exactly what is diverted.

**After.** All 36 cases read every sleeve row: 40–146 per garment. All still
PASS with 0 errors and 0 warnings, so the sleeves held no hidden errors, but
now they are actually checked. +1 mutations on sleeve rows are caught on every
real row sampled (17/17; the one "miss" in the sample was a `Sleeve 2: Ch 70.`
foundation line, which states no count to perturb). The 3 new tests fail on
`main` and pass here. Full suite: 405 passed, 5 skipped.

## Stepped decreases and naming the right side (2026-09-26)

loopdreams' cardigan now has a V-neck. In sedge, moss and linen it is shaped
a whole pattern repeat at a time, because a one-stitch decrease breaks the
repeat at the edge. That needed two clauses this tool could not read.

**"leaving the last N sts unworked"** (`_RE_LEAVE_UNWORKED`). The row stops N
stitches short and turns. Those stitches exist but nothing is worked into
them, so they are consumed and make nothing, exactly a `skip`, and scored as
one. The count is stated in the clause, so this is knowable and not a guess.
A bare "leaving the last st unworked" with no number is deliberately still
unrecognised.

**Naming and marking the right side** (`_RE_RS_DESIGNATION`): "The side facing
you as you work this row is the right side (RS); clip a marker to it". This is
pure instruction and a no-op, like placing a marker. A shaped piece needs it,
because which end of a row is the neck edge follows from it. Plain rows had
been slipping past it via the foundation-row path, but a sedge first row lost
its verification wherever the sentence was placed (probed at four positions).

**Measured** on builder-generated V-neck cardigans:
- sedge, moss and linen at chest 46/36/20: all PASS 0/0;
- every Front row's +1 is caught (320/320), and so is every step with its
  "leaving … unworked" removed (68/68);
- plain-stitch V-necks (8 stitches × 2 sizes) and the 36 compound garments from
  the #72 sweep are unchanged, all PASS.

6 new tests; 4 fail on `main`. The other 2 are guards that hold either way.

## A V-neck Front carrying a colourwork design (2026-09-26)

loopdreams now shapes a coloured cardigan Front into a V. Its narrower rows
are the design with the V's cells cut from the centre-front edge. The
colourwork check dropped every row whose width differed from the panel's first
row ("a finishing row of a different width"), then compared the shortened panel
against the full design. The result was a **false FAIL** on a correct pattern,
at "stitch 23 of crocheted row 5" on both Fronts.

**Shaped Fronts.** In a Right Front or Left Front, a narrower row now keeps its
slot and is compared against the full-width expectation minus its lost cells
(`_shape_expectation`). The cells come off the **centre-front** end, which
follows from the garment rather than the text. The Right Front carries the
design's left half (worn on the viewer's left), so its centre-front is that
half's right-hand side. `to_working_order` keeps even rows in design order and
reverses odd ones. Other panels keep the old rule.

**Reading a coloured decrease row.**
- A bare `dc2tog`/`sc2tog`/`hdc2tog`/`tr2tog` is one colour position.
- A decrease's inline how-to, "(dc2tog: [yo, insert hook in next st, …])", is
  stripped before reading runs. Its "insert hook in next st" had been counted
  as a stitch, which is why a row with the how-to *happened* to add up while
  the bare decrease was unknown.

**The design-face RS sentence** ("The right side (RS) is the side on which
this row ends at the right-hand edge …; this Front carries the left half of
the design …") is a no-op, alongside the #73 forms.

**Measured** on builder output:
- sc, hdc, hhdc, dc and tr with the design on front-and-back, front only or
  back only: all PASS 0/0 (15/15). `main` gave a false FAIL on every one with
  shaped coloured Fronts.
- A wrong colour in any V row is caught (16/16).
- A generator deliberately made to cut the design at the **wrong** edge is
  caught, at the exact row.
- +1 on any coloured V row is caught (96/96).
- Plain V-necks and the 36 compound garments are unchanged.

4 new tests, all failing on `main`.

## Stepped (textured) V-neck Fronts carrying a design (2026-09-27)

loopdreams now steps a sedge, moss or linen cardigan Front into a V even when
it carries a colourwork design: a whole repeat at a time, the design cut at
the centre-front edge. Three things this check did not handle.

**Reading a step row.**
- `", leaving the last N sts unworked"` and the anchor on the row after a step
  ("(the sc you just made — …)") are stripped before reading colours. Neither
  is a stitch, and both broke the texture grammars.
- A sedge step row closes on "sc in **next** st" (the last *worked* stitch);
  `_SEDGE_TOKENS` now accepts it as the closer. Nothing else in a sedge row
  reads that way.

**Matching a narrowed sedge row.** The generator lays the design out at the
panel's full width, cuts it in *design* orientation, resamples to the row's
cluster columns, and only then reverses odd rows. Nearest-neighbour resampling
does not commute with that reversal. So a narrowed direct (sedge/shell) row's
expectation is built in the same order instead of being cut from the
working-order grid. Moss and linen resample *after* reversal, so they match
through the existing truncated expectation.

**The generator's `resizeGridNN` was not exact.** It used
`floor((c / target) * cols)` in floating point, which floors one column short
in 427 of ~871k cases up to 120 wide, 231 of them same-size resizes that
should be no-ops. `_resize_nn` here was always exact, so the two disagreed
exactly at those cells. The V path resizes a cut row to its own width and hit
this constantly. It is fixed in the generator (loopdreams, same change), not
here.

**Measured.**
- sedge, moss and linen at chest 46/36/20 × design on front-and-back / front /
  back: **27/27 PASS**.
- Wrong colour in a V row caught (89/89); +1 on a V row caught (135/135); a
  generator deliberately cutting at the wrong edge caught for sedge and moss.
- Regression unchanged: plain-stitch coloured V (15), plain V (16), 36
  compound garments, blankets and a sweater.

4 new tests, all failing on `main`.

## Tidied V-neck edge: `neckline_edge` (2026-09-27)

Where a cardigan's V-neck cuts a Front's design down to a sliver at the
centre-front edge, loopdreams now folds that sliver into its neighbour by
default. The maker can choose "keep the design to the edge" instead. A reviewer
found the sliver on a live sedge Left Front: 1–2 stitches of Colour 1
zigzagging along the edge the button band is picked up from.

**The rule** (`_tidy_neck_edge`, a mirror of loopdreams `tidyNeckEdge`):
- It applies on each narrowed row, at the row's **own colour resolution**.
- If the neck-end colour run is shorter than 3 positions (plain stitches, one
  per stitch) or 2 (textured: a lone sedge opener or closer, or a lone moss/linen
  sc), it takes its inward neighbour's colour.
- A row that is all one run is left alone.
- The neck end in working order is the same as `_shape_expectation`'s.
- The tidy runs after every resample, so it doesn't matter which order the
  resampling happened in. Both sides apply the rule to the same cells.

**The flag.** The pattern JSON carries `neckline_edge: "tidy" | "keep"`.
generate-pattern echoes the value it applied, and loopdreams' batch-test
forwards it. If the flag is absent, the check behaves as `keep`, which is what
every earlier pattern is. A tidied row's expectation is written into the
per-resolution grid and read from there, so plain, moss and sedge rows all
share one route.

**Measured.**
- sedge, moss and linen × chest 46/36/20 × 3 placements, plus sc, hdc, hhdc, dc
  and tr × 3 placements: **84/84 PASS**, each setting against its own output
  (42 tidy, 42 keep).
- Tidy changed rows in 28 of the 42 cases. None of them were back-only
  placements, which have no V to cut.
- **Cross-checks: 56/56 FAIL.** Tidy output judged as keep, and keep output
  judged as tidy, both fail, so the flag really is checked.

9 new tests, using real generator fixtures in `tests/data/neckline_edge_fronts.json`;
7 of them fail on `main`. The rule is the same in both repos: change them
together.

## Garment stripes: `design_panels` (2026-09-27)

loopdreams now offers horizontal and vertical stripes on sweaters and cardigans
from its Set Parameters page. Before this, the extra colours were silently
dropped: a live 3-colour cardigan named no colour in any row. Each body panel is
coloured from its **own** stripe grid at its exact stitch × row size
(`garmentStripePanels`):
- Horizontal stripes count from the first worked row, so they meet at the side
  seams.
- Vertical stripes count from each side seam: the Fronts mirror each other, and
  the Back and a sweater Front are symmetric.

Slicing one grid in half would have stretched the Fronts' stripes, so the
pattern JSON carries the grids as `design_panels` (section → grid). A panel
listed there is compared against its own grid instead of a slice of
`design_grid`.

**Two fixes the stripes exposed.** Vertical stripes change colour nearly every
stitch, which exercises row shapes a photo rarely produces:

1. **A moss/linen row with no `rep from *`.** When the colour changes every
   unit, each `ch 1, sc` unit is written out once. The chain-counting
   convention was only tried for rows that have a repeat, so these rows read
   one short per unit (15 of a correct 29). `_check_flat_sequence` now tries the
   same convention before reporting a mismatch.
   - An exact match is required: adding or dropping one unit still FAILs, 48/48.
   - A declared count equal to the plain reading was already accepted before
     this change, and still is.
2. **`_COLOUR_MENTION_RE` read loopdreams#592's own wording as a colour
   name.** "(…in Colour 1 — pick up Colour 2 for the next st)" became a colour
   called "Pick" with two identifiers, warning on every striped tall-stitch
   cardigan. The name must now start with a capital letter, as a proper noun
   does. The mittens case this check exists for ("Colour 2 — Moss" /
   "Colour B — Moss") still warns.

**Measured.**
- 2 garments × 8 stitches (sc/hdc/hhdc/dc/tr/sedge/moss/linen) × 2 directions ×
  2 and 3 colours × 2 sizes: **128/128 PASS**, 0 errors and 0 warnings. Before
  the two fixes, 12 of them failed.
- Mutations:
  - wrong colour: **64/64 FAIL**;
  - swapped Fronts: **12/12 FAIL** (4 more were no-ops, where the Fronts are
    identical);
  - +1 on a repeat count: FAIL or REVIEW, never PASS.
- The earlier sweeps are unchanged: 140/140 PASS.

8 new tests; 3 of them fail on `main`.

## Striped sleeves and stripe widths (2026-09-27)

loopdreams garment stripes now have a real width: vertical stripes are at least 3 sts, and horizontal stripes are an even number of rows. Horizontal stripes also go round the sleeves, counted from the cuff. That makes the sleeve the first labelled, widening piece this check compares, and exposed two gaps:

1. **A labelled foundation wasn't a chain.** "Sleeve 1: With Colour 1, Ch 13." missed `_RE_CHAIN_ONLY`, took a row slot, and shifted every sleeve row by one. That read as "upside down" plus a batch of rows naming no colour. The regex now takes the `Sleeve N:` / `Sleeves (make 2):` labels.
2. **One-colour rows outside the colour grammar.** A sleeve's increase row ("2 sc in first st, sc in each st to last st, 2 sc in last st") and a sedge row whose colour changes after its closing sc can't be read stitch by stitch. `carried` then reset, and every following row looked colourless.
   - `_one_colour_row` reads such a row as one colour across, used **only on a row-striped panel**, and only for the two shapes that are knowable: an optional leading "With Colour N," and an optional change on the last stitch before "Ch N, turn.".
   - Any other colour mention returns None, so a real mid-row change is still read properly.
   - A row-striped panel (every design row one colour) is also compared at every width, since a sleeve widens as it goes.

**Measured.**
- 2 garments × 8 stitches × 2 directions × 2/3 colours × 1 in / 2 in widths × 2 sizes: **256/256 PASS**, 0 errors, 0 warnings. Before these fixes, all 128 horizontal cases failed on their sleeves.
- Mutations:
  - wrong colour on a sleeve row: **64/64 FAIL**;
  - a sleeve stripe boundary moved one row: **49/49 FAIL**;
  - wrong colour on a body panel: **128/128 FAIL**.
- Earlier sweeps: 140/140 unchanged.

## "Skip the first chain" with no number (2026-09-27)

loopdreams is dropping the "1" from its one-chain skip clause: "Skip the first chain from the hook (it doesn't count as a stitch)." used to read "Skip the first 1 chain …". A bare 1 read as a typo, and the app's own Stitch Guide already wrote it the number-less way.

Both skip regexes (`skip_first_chains_from_hook`, `skip_first_chains_counting`) required a digit. With the new generator text, every flat pattern's first worked row became an unrecognized clause, and 46 of 84 generated cases dropped from PASS to REVIEW. The count is now `_SKIP_FIRST_COUNT`: either "N chain(s)" or the bare singular "chain", which reads as 1 (`_skip_first_count`). A bare plural ("the first chains") states no count and is still refused. The counts / doesn't-count phrase is unchanged, so the one-stitch difference between the two conventions still decides which regex matches.

**Measured.**
- 84 generated cases (flat, tote, compound, sweater and cardigan photo designs, garment stripes), current and new generator text: **84/84 PASS on both** with this branch. qa main passes the current text 84/84 and the new text only 38 PASS / 46 REVIEW. This branch changes nothing on the current text.
- The 79-case live matrix with its 35 skip clauses rewritten: 76 PASS / 3 REVIEW, the same as today (the known Granny Square cluster reviews).
- Foundation chain ±1 on each of those 35 cases (70 mutants): 63 FAIL / 6 PASS / 1 REVIEW, **identical case by case** to the same mutations on the old wording. The 6 passes are the Amigurumi Egg's oval foundation, whose `Ch N` is not cross-checked under either wording.

New tests in `test_stitch_parser.py`: the number-less form folds exactly as "the first 1 chain" does; it keeps the counting convention; "the first chains" is not read; and end to end, a correct chain passes while a chain one too long is still an error. Full suite passes (444 tests, 1 skip).

## Rows that state their numbers are held to them (2026-09-27)

Mutation testing of correct loopdreams output (change one number, see whether the gate notices) found three places where a row stated everything needed to check it. A wrong number there still reached only REVIEW, or passed.

1. **A stated skip, then too few chains.** The "only account for 41 of the 42 foundation chains, with no ordinal clause" warning was written for rows that never say how many chains they skip, such as the old shawl. It also fired on rows that do say ("Skip the first chain … With Colour 2, 4 sc in next 4 chs; …"), so a colour run one stitch short passed the gate as REVIEW. `_states_skip` now keeps that warning for rows with no stated skip only. A row that states its skip and still falls short is an error, and completeness no longer says the skip is unstated.
2. **A run that contradicts itself.** `5 sc in next 4 chs` was "two different numbers, no precedent" (unverifiable). If N is not a whole multiple of M, neither reading works: the stitches can't go one per chain, and they can't go the same number into each. That is knowable without choosing which number is right, so it is now `StitchClause.contradiction` and an error ("Row 1 contradicts itself: …"). A clean multiple (`6 sc in next 3 sts`) can be a real increase and stays unverifiable.
3. **The oval foundation.** The Amigurumi Egg's round 1 ("Ch 5. Skip the first chain … Sc in the next chain and each of next 2 chs, 3 sc in last ch, working on the opposite side …: sc in each of next 3 chs, 3 sc in next ch") totals 12 whatever the `Ch` says, so `Ch 4` and `Ch 6` both passed. `_check_oval_foundation` checks both sides of the chain: skipped + worked + end chain must equal the foundation, and the second side must work back what the first left. It runs only when the whole shape is present, in order.

**Measured** (qa main → this branch):
- Real output: 79 live-matrix cases, 84 generated cases and 8 forced-design dry runs gave **identical statuses and identical finding text**.
- Mutants:

| mutant | main | branch |
|---|---|---|
| a first-row run one stitch short (118) | 12 FAIL / 106 REVIEW | **118 FAIL** |
| a run's two numbers disagreeing (148) | 148 REVIEW | **148 FAIL** |
| foundation chain ±1 on 35 live cases (70) | 63 FAIL / 6 PASS / 1 REVIEW | **70 FAIL** |
| Egg chain ±1 (6) | 6 PASS | **6 FAIL** |

- No mutant scores weaker on the branch than on main.

New `tests/test_stated_counts.py` (10 tests, including controls: the unstated-skip warning and the clean-multiple increase are unchanged). Full suite passes (454 tests, 1 skip).

## A scarf's finishing is not part of its design (2026-09-30)

loopdreams now keeps a striped scarf's stripes when it also has ribbing, fringe, tassels or a border (before, the wizard dropped the stripes). The body comes from the stitch's colour builder, and the one-colour scarf's finishing rows follow it, naming the colour they are worked in ("join Colour 1").

`colourwork_orientation` read those finishing rows as more of the design. A row-striped design is compared at any width, so the width filter that normally skips "a finishing row of a different width" was off. Every border round, ribbing row and fringe row became one more stripe, and a ribbed scarf failed from row 3.

`_RE_FINISHING_START` (`Border:`, `Ribbing (Panel N):`, `Fringe:`, `Tassels:`) now ends the body. It stops at the first one rather than skipping each labelled row, because a ribbing panel's rows after its opening carry no label. Finishing always follows the body in every builder that writes these labels, so nothing after one is a design row.

**Measured.**
- 36 generated striped scarves (dc, sc, moss, waffle, sedge and shell × straight with sc border, crab-stitch border with rounded corners, 1x1 ribbing with a border, front/back-post ribbing without one, fringe, tassels). On main, 12 had a `colourwork_orientation` error, and 28 FAIL overall. On this branch, every case grades exactly as the same scarf in one colour does: same status, same errors.
- Body rows alone (no finishing): 36/36 match the design on both main and this branch, so the stripes themselves were right.
- The ribbing, fringe and tassels cases still FAIL on both, as their one-colour versions already did. The stitch-count check reads a ribbing panel's chain-up against the body's foundation. Completeness finds no finishing section in a fringe or tassels scarf. Both are separate from this change.

New `tests/test_scarf_colour_finishing.py`, with real generator output (a ribbed scarf with a border and a fringed one). Controls: a body row in the wrong colour, and a dropped body row, are still errors. Without the fix the two real-output tests fail. Full suite passes (458 tests, 1 skip).

## A labelled turning chain belongs to the next row (2026-09-30)

loopdreams now labels a turning chain that counts as a stitch where the maker makes it: "... hdc in top of the ch-2. Ch 2 (counts as first hdc), turn." Many published patterns use a ch 2 that does *not* count, so the bare "Ch 2, turn." was ambiguous until the next row's "Skip first st" (loopdreams `turningChainClause`).

`counts_as_chain` already read "Ch N (counts as first X)" as a `counted_chain` (produces 1), which is right at the start of a round. At the end of a row it credited the chain to the row it closes, so every row read one stitch too wide. It also switched off the far-edge credit (which refuses to fire on top of an explicit counted chain), so a shaped row would have read one short. Every other wording measured ("… of next row", "… here and throughout", or the label moved into the next row's skip clause) was an unrecognised clause and dropped whole garments to REVIEW. So the parser was taught rather than the wording bent, as with "at the end of the row" (#51).

`tokenize_round` now demotes a `counted_chain` immediately followed by a `turn` clause to a plain chain (produces 0), which is exactly how the unlabelled "Ch 2, turn." has always parsed. The next row keeps its credit from "skip first st" or "in top of the ch-N", as before. A leading "Ch 3 (counts as dc), …" is untouched.

**Measured** (46 generated cases: sc/hdc/hhdc/dc/tr × generic flat, scarf, triangle shawl, sweater, cardigan, coloured sweater and cardigan panels on two placements, waffle):
- Old wording: identical statuses and finding text on main and this branch (46/46 PASS).
- New wording: main FAILs every counting-chain case (14–181 errors each); this branch gives 46/46 PASS with findings identical to the old wording on main.
- Mutants, old wording on main vs new wording on this branch: a stated row count +1 gives 41 FAIL / 5 PASS on both; foundation chain +1 gives 46 FAIL on both. None scores weaker.

**Two follow-on phrasings**, from the crochet review of the same change:
- Where an inline "(N sts)" follows the chain, loopdreams writes "(counts as first dc **of next row**)", so a maker doesn't count the new chain into that total. `counts_as_chain` accepts the optional "of (the) next row". It only ever sits before "turn", so it is demoted like the plain label.
- The counts-as near-edge increase is now "Dc in same st as the ch-3" rather than "Dc in first st", which next to "counts as first dc" read as the chain itself. `_RE_SAME_ST_AS_TURNING_CH` rewrites exactly that phrase (ending in the turning chain) to "in first st" before classification. It is the same stitch, the one the chain stands on. "Same st as the last dc" and every other "same st" are untouched.

Re-measured with both in place: the same 46 cases give 46/46 PASS with findings identical to the old wording, and the same mutants give the same results (41 FAIL / 5 PASS for count +1, 46 FAIL for foundation +1). None scores weaker.

New `TestLabelledTrailingTurningChain` in `test_stitch_parser.py` (7 tests):
- a labelled trailing chain, and its "of next row" form, tokenize exactly like the plain one;
- a shaped row keeps its far-edge credit;
- "in same st as the ch-3" reads as "in first st", and "same st as the last dc" does not;
- a leading counted chain is unchanged;
- end to end, a labelled row with a wrong stated count is still an error.

Full suite passes (461 tests, 1 skip).

## A waffle's first texture row closes in its last st (2026-09-30)

loopdreams' waffle setup row starts from skipped foundation chains that don't count ("Skip the first 2 chains from the hook (they don't count as a stitch). Dc in the next chain …"). The first texture row above it used to close "at the end of the row, dc in top of the ch-2", but there is no ch-2 at that edge, only a dc in the 3rd chain (crochet-pattern-reviewer). It now closes "dc in last st" (loopdreams `waffleFarEdge`). Every later texture row still closes in the ch-2.

The stitch-count check already read that row correctly. `colourwork_orientation` did not, so a coloured waffle's first texture row dropped to "could not be read" (REVIEW):
- `_TOKENS`' single-stitch alternative (`one`) knew "first st" and "top of ch" but not "last st". It now accepts "last st". A colour change's own "in the last st" is still matched first, by `change`.
- `_RE_CHAIN_COUNTS` recognised a counting chain only by "counts as this row's first stitch" or "in top of ch". That row has neither, but it opens with loopdreams' "skip first st (the chain already 'fills' that slot)", which is only written when the chain counts. That phrase is now a third signal.

**Measured** (qa main → this branch, 86 generated payloads: the 46 turning-chain cases, 8 coloured scarves, and 16 waffle/tote/sleeve cases with both the current and the new wording):
- Only 3 differ: the coloured waffle and coloured tote waffle with the new wording, which go from REVIEW to PASS.
- Mutant (the first texture row's opening colour flipped): main REVIEW (the row went unread) → **FAIL** on this branch, on all 3.

New `tests/test_waffle_first_texture_row.py` with a real generated fixture: the row is read and matches, and a wrong colour on it is an error. Both fail on main. Full suite passes.

## A travel sl st makes no fabric, whatever it lands in (2026-09-30)

loopdreams' Granny Square Blanket now writes its motif in the colours the maker has (loopdreams #619). With a 1-colour palette there is no new yarn to join, so Rounds 3–5 open by slipping across to their start:

- Round 3: "Sl st in the sp between the ch 3 and the next dc."
- Round 5: "Sl st in next ch-1 sp, sl st in next Cluster, sl st in next ch-1 sp (the sp between the 2 Clusters of an increase; in this round, every Cluster and every ch-1 sp counts as 1 st)."

`_RE_SL_ST_TRAVEL` already made "Sl st in next ch-2 corner sp" a no-op, but three things were unrecognised: a Cluster as the target, a space named by what it sits between, and a trailing note. The note was the hard one. `_strip_trailing_annotation` deliberately keeps any parenthetical containing "counts as", because on a chain "(counts as dc)" is real math. So Round 5 lost its count check at 1 colour, although its body is the same 60-stitch round that verifies at 2 and 3 colours. The only wording the parser accepted dropped the "counts as 1 st" note, which a maker needs to get round all four sides (crochet-pattern-reviewer), so the parser was taught rather than the wording bent.

A travel sl st creates no fabric whatever it lands in, so these stay no-ops. `_RE_SL_ST_TRAVEL` now accepts `next/first/last Cluster(s)` and `the sp between …`, with an optional trailing parenthetical. `_is_sl_st_travel` refuses the note, leaving the clause unrecognised as before, when the note opens with the sl st itself claiming to count ("(counts as first sc)") or contains stitch work ("2 dc", "ch 3"). A note without "counts as" never reaches this check: it was already stripped, as before.

**Measured:**
- Full live `Batch_Test_Case` matrix (79 active cases, regenerated from the deployed function in dry-run), qa main vs this branch: 76 PASS / 3 REVIEW on both, and **0 cases with any different finding**. No batch case uses a 1-colour Blanket.
- The live 1-colour 48×60 Blanket: Round 5 goes from unverifiable to **verified (60 sts)**. Round 3 is still unverifiable, now for the Cluster alone (KNOWN_UNVERIFIABLE item 1) rather than also for an unrecognised clause.
- Mutant (one side's "3 sc" made "4 sc" on that Round 5): **FAIL**, a stitch-count mismatch. On main it was only a warning.

New `tests/test_travel_sl_st.py` (9 tests) with the live 1-colour dry-run as its fixture (`tests/data/granny_blanket_one_colour.json`):
- the new targets and a "counts as" note about the round's stitches are no-ops;
- a sl st claiming to count, or a note carrying stitch work, is not guessed;
- the existing travel forms are unchanged;
- Round 5 verifies, a wrong count on it is an error, and Round 3 is unverifiable for the Cluster only.

5 of the 9 fail on main. Full suite passes (477 tests, 1 skip).

## A ribbing panel's labelled opening row sets its own foundation (2026-09-30)

Every ribbed scarf FAILed. loopdreams labels each applied ribbing panel's opening row `Ribbing (Panel N): With RS facing, join yarn to … Sc in each st evenly across, ending at the opposite corner. Ch 12, turn.`, and `from_pattern_json` writes it as `Row 111: Ribbing (Panel 1): …`. `_RE_ROW_AS_EDGE_FOUNDATION` wanted `Row 111 With RS facing` (no colon, no label), so the panel's chain-up was never read as the strip's foundation. The strip's first row ("Skip the first 2 chains from the hook … Hdc in the next chain and in each ch across") was then checked against the scarf body's foundation chain: "on a 32-chain foundation should produce 30 sts, but the pattern declares 10 sts", on both panels.

The regex now accepts a colon after the row number and an optional `Ribbing (Panel N):` label. The rest of the phrase is unchanged, so nothing new can match it.

**Measured** on 35 locally built scarf variants (4 ribbing types × 3 borders × 2 corner styles on a dc body, sc bodies, moss/sedge/waffle, plus unribbed controls), found while fixing the ribbed scarf's border (loopdreams, fix/scarf-ribbing-border-perimeter):
- qa main: 33 FAIL / 2 PASS (the 2 are the unribbed controls).
- This branch: 16 PASS / 19 REVIEW / 0 FAIL. The REVIEWs are all 1x1/2x2 ribbing and compound bodies: `Fphdc`/`bphdc` is not in the stitch vocabulary, a separate gap.
- Mutants: the strip's first row declared 11 instead of 10, or the chain-up made `Ch 14`: both FAIL.

Still unchecked: the scarf's border round (`_check_border` returns nothing for this shape, see #71). A +7 miscount on it PASSes.

New `TestLabelledPanelOpeningThroughPayload` in `tests/test_scarf_ribbing.py` goes through `build_raw_text`, the path batch-test uses. Both tests fail on main.

## "Do not fasten off" is a no-op, not a finish (2026-10-01)

loopdreams' new double-layer potholder writes two identical squares. Square 2's last row ends `Sc in each st across. Do not fasten off.`, because its loop starts the joining round worked through both layers. That clause was unrecognised, so the row's stitch count was unverifiable: REVIEW on an otherwise clean pattern.

`_RE_DO_NOT_FASTEN_OFF` in `stitch_parser.py` types it as a `note` that consumes and produces nothing. Not `fasten_off`: it says the opposite, and `_check_finishing_present` must not take it as proof the piece is finished.

**Measured** on locally built 8 in potholders (sc and wc st, worsted, through `from_pattern_json`): main REVIEW (1 warning each, Row 30 / Row 34); this branch PASS, 0 warnings.

Still unchecked: the joining round. It is costed and its arithmetic tested in loopdreams' `builders.test.ts`, but here a +2 on its total or on one side's run PASSes, the same blind spot as the scarf border (#71).

New `tests/test_do_not_fasten_off.py` (2 tests). Full suite passes (481 tests, 1 skip).

## A scarf's fringe and tassel rows are finishing (2026-10-01)

Every fringed or tasselled scarf FAILed "No Finishing/assembly section found." loopdreams labels three rows at the end of such a scarf `Fringe: …` or `Tassels: …`: an sc row across each short end, and the fringe/tassel step itself. When there is a border, it comes between them (loopdreams fix/scarf-fringe-before-border moved the sc rows ahead of the border). `_FINISHING_ROW_RE` knew neither label. The backward walk that collects the trailing finishing rows therefore stopped at the very last row. Nothing was collected, and a Border round in the middle was left as a numbered row with no recognisable stitch instruction.

`_FINISHING_ROW_RE` now accepts `Fringe:` and `Tassels:`. The two sc rows are finishing, so their counts are not checked. They were unverifiable before too ("unrecognized clause: 'Fringe'").

**Measured** on 63 locally built scarf variants (fringe/tassels/straight × 4 borders × 2 corner styles × dc/sc/hdc), with the sc rows both before and after the border:
- qa main: 42 FAIL / 21 PASS. All 42 fringe/tassel variants fail.
- This branch: 42 REVIEW / 21 PASS / 0 FAIL. The REVIEW is the sc rows' and the border's counts, which can't be verified. The straight-end variants are unchanged.
- Mutant (one body row's count +1): still FAIL.

New `tests/test_scarf_fringe_tassels_finishing.py` with real generator output (`tests/data/scarf_fringe_tassels.json`). It checks:
- no missing-finishing error and no stranded Border round;
- a miscounted body row still FAILs;
- an unlabelled closing row still needs finishing.

2 of the 4 tests fail on main. Full suite passes.

## Post hdc (fphdc/bphdc) is a 1:1 stitch (2026-10-01)

loopdreams writes 1x1 and 2x2 scarf ribbing in post hdc: `*Fphdc around next st, bphdc around next st; rep from * across.` (2x2: `around next 2 sts`). Neither word was in the stitch vocabulary, so every ribbing row was "unrecognized clause": about 60 rows per ribbed scarf went unchecked, and a wrong count on any of them hid inside the REVIEW.

`STITCH_MATH` now has `fphdc` and `bphdc` at (1, 1), the same as `fpdc`/`bpdc`. The existing `around_post` clause shape already reads `around next N sts`, so no parser change was needed. They are also in `US_ONLY`: `hdc` is a US-only name (UK: htr), so its post forms are too (UK: fphtr/bphtr). `fpdc`/`bpdc` stay out of it, because they name a different height in each system, like bare dc.

Only the ribbing generates these words (loopdreams `ribbingAlternatingRow`), so no other pattern's parse can change.

**Measured:**
- Live dry-runs of the deployed generator (2026-10-01): two 1x1-ribbed scarves go from REVIEW (61 warnings) to **PASS**. Six others (front-back-post, slip-stitch ribbing, square coasters) are unchanged.
- Locally built 1x1 and 2x2 ribbing on dc, sc (odd width), sedge and waffle bodies: 8 cases go from REVIEW (57–65 warnings) to **PASS**.
- Mutants (a ribbing row declaring one stitch too many, for both 1x1 and 2x2; a 2x2 repeat changed to `bphdc around next 3 sts`): **FAIL** on this branch. On main all three were REVIEW, because the wrong row was not read at all.

New `TestPostHdcRibbing` in `tests/test_scarf_ribbing.py` (5 tests, all fail on main): the clause is 1:1, 1x1 and 2x2 rows verify, a wrong count and a wrong repeat are errors, and a UK-declared pattern using fphdc is a terminology error.

## Mitten chain-ring cuff and skipped thumb stitches (2026-10-10)

loopdreams fix/mitten-cuff-thumb rewrites three mitten rows that were wrong as crochet:
- The cuff opened on "Magic ring. 30 sc in ring". The mitten is worked cuff-up, and a magic ring is pulled shut, so it can't make an open cuff.
- The thumb stitches went "on a holder or scrap yarn". That is knitting; a crochet stitch has no live loop to hold.
- The thumb gathered 12 sts shut with no decrease.

The cuff is now its own foundation row, "Ch 30, join with sl st to form ring, taking care not to twist the chain.", the same shape as the Granny Square's ring. Round 1 follows: "Ch 1, sc in same ch as join and in each ch around." The thumb sts are "Skip the next 10 sts and leave them unworked", and later "the 10 skipped gusset sts".

Three parser changes, none of which changes what any existing wording means:
- `_RE_DO_NOT_TWIST`: "taking/being careful not to twist (the chain)" is a no-op note, like "do not join or turn".
- `_RE_HELD_ASIDE` also accepts "Skip the next N sts and leave them unworked". The holder form stays, for saved patterns.
- `held_gusset_resume` accepts "skipped" as well as "held".
- `each_st_around` takes an optional "same ch/st as join and in" prefix. It names where the round starts, not an extra stitch: the join's ch is the first of "each".

**Measured**, on the three Mittens batch cases rebuilt locally with the branch builder:
- qa main: REVIEW (unrecognised clauses on the ring, skip and pickup rows).
- This branch: PASS. The old wording, from the live dry-run, stays PASS.
- Mutants (first round +1, skip count −1, pickup +1, thumb decrease +1): all FAIL.

New `tests/test_mitten_chain_ring_cuff.py`, using real generator output (`tests/data/mitten_chain_ring_cuff.json`). 5 of its 7 tests fail on main. The full suite passes.

## Celtic weave's crossed post trebles (2026-10-11)

loopdreams added Celtic weave (#694, #695), the first stitch whose rows cross pairs of post trebles: "Dc in first st, *skip next 2 sts, fptr around next 2 sts, working in front of the 2 sts just made, fptr around the 2 skipped sts; rep from * N more times, dc in last st." The back row is the same with bptr, "working behind", and a bpdc pair at each end. Every texture row came back "cannot verify stitch-count math", so a Celtic pattern could never FAIL.

Four additions, none of which changes what any existing wording means:
- `fptr` and `bptr` are 1:1 stitches in `STITCH_MATH`, like fpdc/bpdc, and neutral for US/UK detection like them.
- `_RE_SKIP_NEXT_N`: "skip next N sts" consumes N, like "skip N sts".
- `_RE_WORKING_IN_FRONT_OR_BEHIND`: "working in front of / behind the N sts just made" is a direction, a no-op note.
- `around_skipped`: "<stitch> around the N skipped sts" consumes 0 and makes N. Those stitches were consumed by the skip earlier in the same repeat. A wrong N can't hide: the row's declared total still has to come out.

**Measured:**
- Celtic rows from the live dry-run (scarf straight and ribbed, blanket) and locally built ones (blanket 36x48 and 4x4, scarf with border and ribbing): REVIEW on main, PASS on this branch. A fringe scarf stays REVIEW only for the fringe rows, the same as every stitch.
- Mutants on the live scarf (bpdc pair dropped, "3 skipped sts", "skip next 3 sts"): all FAIL. A wrong "rep from * N more times" still passes: the repeat count is solved from the row's total, as for every stitch (module docstring).
- 78 non-Celtic scarf payloads (plain, compound and coloured, every ribbing type): identical summaries and findings on main and this branch.

New `tests/test_celtic_weave.py` (6 tests). The full suite passes.

## A tote's top finish: built-in handles and a top band (2026-10-11)

loopdreams added two Tote Bag options, worked in joined rounds on the assembled bag's rim (buildToteTopFinishRows):
- Built-in handles: Border Rounds 1-3, a Handle Round (sc, ch C, skip S on each half), Strap Rounds into the chains, and a Handle N Edging round per handle.
- A top band: Top Band Rounds in sc, hdc or bl sc.

Either can end with a crab-stitch Edging Round, and either can be in an accent colour. Every round states its count outright ("sc in same st and in each of next 109 sts"), with its guidance in sentences of its own, so each round can be checked.

All of it came back "cannot verify". After sewn handle strips, the rounds were also filed under the last strip as a false "no instructions for Rows 2-65" error. And an accent band's colour-naming first round was read as part of the design.

**Changes:**
- The labels join `_FINISHING_ROW_RE` and `_RE_FINISHING_LABEL_START`, so the rounds are finishing chunks, each parsed with its declared count. A Handle Round's "(60 sts, 112 ch)" keeps the chains in `declared_chains`. "Reinforcing the Straps" (sewing) starts a chunk but isn't counted.
- `stitch_count.check` gives each round what it works into:
  - Border/Top Band Round 1: the whole rim, twice the body's last row.
  - The round after the Handle Round: its sts plus its chains, with "sc in each of next N ch" using up N there.
  - A Handle Edging: its own opening and strap.
- New clauses:
  - "<st> in same st and in each of next N sts" (N + 1).
  - "<st> in the free loop of each of the N ch".
  - "work reverse sc (crab st) in each of next N sts".
  - "ch N loosely".
  - "in each of next N ch".
  - The guidance sentences, matched exactly as notes.
- The colourwork check stops at the first top-finish round.

**Measured:**
- Six builder-output totes (sc, hdc, bobble with built-in handles; dc and linen bands; a striped tote with an accent band): REVIEW/FAIL on main, PASS on this branch.
- Mutants (one fewer pick-up increase, a border st short, one more skipped st, a strap chain short, a dropped sc2tog, an edging chain short, a wrong crab count): all FAIL.
- 96 payloads without a top finish (plain, compound, coloured and ribbed scarves, Celtic weave, bobble, existing totes): identical summaries and findings on main and this branch.

New `tests/test_tote_top_finish.py` (6 tests, fixtures in `tests/data/tote_top_finish.json`).

## Tote top finish: review wording (2026-10-11)

The tote top-finish rows were reworded after crochet review (loopdreams feat/tote-continuous-handles), before any of them shipped. The changes:
- How to hold the bag and which way to work now come before the join.
- A foundation-edge note covers bodies whose turning chain counts.
- "Starting in the same st as the join (count it as the first)".
- "Keep the count at N ch" plus a rework sentence replace "should measure about".
- The guidance sentences are descriptive ("This round puts…", "This round goes…").
- A left-handed note sits on the crab round.
- A linen/moss pick-up now reads "sc in each of next N sc and ch-1 sps".

`_RE_TOTE_FINISH_NOTE` matches the new sentences exactly (the old ones never reached a saved pattern). A new clause, `each_of_next_sts_and_spaces`, counts the linen pick-up as 1 per position.

**Measured:**
- Seven builder-output totes (now including a tr tote with a liner): PASS.
- A linen pick-up one position short: FAIL.
- 96 payloads without a top finish: identical to main.
- The fixture is refreshed with the new wording; the suite passes (510).

## A V-neck Left Front that steps at the row start (2026-10-16)

loopdreams' textured (sedge, moss/linen) cardigan V narrows in whole-repeat
steps. A step used to be made only at a row END ("..., leaving the last 3 sts
unworked", `_RE_LEAVE_UNWORKED`), so the Left Front, whose neck edge ends the
other parity of rows, stepped one row later than the Right, and Rina's chunky
cardigan showed the two V's a row apart. Both Fronts now step on the same rows,
and the Left Front's step opens the row:

`Decrease row: Sl st in each of the first 3 sts, ch 1 (does not count as a st), hdc in next st, ...`

- `_RE_SL_ST_FIRST_N` (stitch_parser.py) reads "sl st in each of the first N
  sts" as a skip: N consumed, 0 produced. Checked first in `_classify`, because
  the counted shapes would otherwise read it as N slip STITCHES produced.
- A chain the text marks "(does not count ...)" stays out of moss/linen's
  counted ch-1 spaces (`_RE_CHAIN_NOT_A_ST` in checks/stitch_count.py's
  `_zone_sum`). Unmarked, it is counted, and the row FAILs.
- A descriptive note after a repeat count, "rep from * 16 more times (the row
  ends with an sc in the last ch-1 sp; ...)", is stripped before the count is
  read, like any trailing note (`_strip_trailing_annotation`).
- colourwork_orientation strips the slip-stitch opening to "<st> in first st"
  and drops the after-step notes, so the row reads at its own width.

The V-cut side in `_shape_expectation` was already geometric (centre-front
side by Front), not tied to where the step happens, so it needed no change.

Probed with real generator output: 12 plain (child/M/XXL x sedge/moss/linen,
two gauges) and 24 coloured cardigans PASS 0/0. Mutations (wrong slip count,
dropped step clause, unmarked chain, wrong colour on the step) FAIL. Old rows
still PASS. Coverage: tests/test_left_front_slip_step.py.

Known blind spot found while probing, NOT fixed here: an extra repeat on a
moss/linen row ("rep from * 22 more times" for 21) still PASSes on main, on
ordinary rows too. The moss count path appears to fall back to the
chains-count convention without checking the stated count.

## The stated repeat count is checked (2026-10-16)

Closes the blind spot noted in the entry above. On a row with ONE repeat
group, `_check_row_with_repeat` solves how many times the group runs from the
previous row's count (`r = remainder // unit_c`) and checks the row's total.
Its own comment said a solved count that disagrees with the stated one "is
itself the finding", but nothing compared them. A pattern that printed the
wrong "rep from * N more times" passed whenever the declared total was right,
and that number is the one a maker follows. Shown on main with a sedge and a
moss cardigan Back row: "24 more times" bumped to 25 still PASSed.

Now, when the row states its count (`_split_repeat_groups`; "N more times" =
N+1 in all) and that differs from the solved `r`, it is an error naming both:
"Repeat-count mismatch at Row 20: the row says to work the repeat 26 time(s)
in all ('25 more'), but starting from Row 19 (78 sts) it fits exactly 25
time(s) ('24 more')." The total check after it is unchanged, moss/linen
chains-count fallback included.

The other paths already used the stated count: `_check_multi_repeat_groups`
works each group the stated number of times, and the no-usable-in-count path
uses the stated count because it has nothing to solve from.

Swept before adding it to the gate: all 91 active loopdreams batch cases,
payloads captured once (dry run, nothing recorded) and replayed through main
and this branch. Statuses and finding text were identical (85 PASS, 6 REVIEW
on both), so there were no false FAILs. Then one stated count per case was
bumped +1 in the 32 cases that state one: main FAILed 11, this branch FAILs
all 32. Coverage: tests/test_stated_repeat_count.py (fails on main).

## "Linen/Moss Stitch" heading and "Written for …" meta line (2026-10-18)

loopdreams #768 changed two strings this tool reads on the PDF/OCR path:

- The Stitch Guide heading is now "Linen/Moss Stitch", printed in capitals as
  `LINEN/MOSS STITCH`. It was "Moss Stitch (aka Linen Stitch)". Neither
  heading pattern in `_check_stitch_guide_body_mismatch` allowed "/", so the
  guide's heading wasn't found. That left only strategies (b) and (c), and a
  miss would name it "(unnamed stitch)". Both patterns now allow "/", and the
  heading's keywords are split on whitespace and "/", so `linen` and `moss`
  are each matched against the body.
- The line under the title now says "Written for beginners" (or
  "intermediate makers" / "advanced makers") rather than a bare "Beginner".
  `_RE_TITLE_METADATA_LINE` accepts it, so the title heuristic still finds
  the line on OCR'd PDFs with logo text above the title.

The batch path (`from_pattern_json.py`) carries neither string, so CI's gate
is unchanged. Coverage: `TestSlashedGuideHeading` in
tests/test_stitch_guide_mismatch.py and `TestWrittenForMetadataLine` in
tests/test_pattern_parser.py. Three of the four fail on main.

## Lengths in inches and cm (2026-11-10)

loopdreams now writes every length a maker reads in one style, inches then cm
after a slash: "6 in / 15 cm", "15 × 9.5 in / 38 × 24 cm". Of the row shapes
this tool parses, only the scarf body's length checkpoint changed in a way it
noticed: "Body measures approximately 60 in / 152 cm." was an unrecognized
clause, which sent every scarf with ribbing, fringe or tassels to REVIEW.
`_RE_BODY_LENGTH_CHECKPOINT` now accepts an optional "/ N cm" after the inches,
and nothing else (a stray unit is still a finding).

Swept before merging: 11 affected loopdreams templates (scarf fringe, tassels
and ribbing; three totes with liner, pocket, straps and leather handles; motif
blanket; cardigan button band; sweater blocking; potholder; cushion), built
from loopdreams main and from its units branch. Run through this tool's main
and this branch respectively, every status and finding was identical once the
cm figures were set aside. Coverage: `TestBodyLengthCheckpointWithCm` in
tests/test_stitch_parser.py (two of three fail on main).

## One-colour rows with a bracketed colour note (2026-11-10)

loopdreams #837 added two row shapes, both on rows that are one colour all
the way across:

- `With Colour 2 (cut Colour 1 — it is not used again on this piece), ...`
  opens the first solid row after a design's last change.
- `... changing to Colour 2 in the last st (before you start that st, cut
  Colour 2 where it hangs, ...). Ch 1, turn.` A far-yarn change now goes on
  the previous row's last st.

`_row_colours` only short-cut a row naming no colour at all. These rows name
one, so they fell through to the run grammar, and a waffle or bobble repeat
is outside it. The row became a hole and cleared `carried`. On the waffle
throw, every later row then read as naming no colour, which is an error.
Batch-test on main went Throw Blanket waffle PASS → FAIL and Tote bobble
PASS → REVIEW.

`_row_colours` now reads a row as solid when its only colour words are a
leading `With X` and/or a closing `changing to X in the last st`, each
optionally followed by one unnested bracketed note. This matches the run
grammar exactly: a counted turning chain is in the colour already on the
hook, then the row's colour. The ending colour is the closing change's. A
row with any other colour word is still left to the run grammar.
`_RE_LEAD_WITH` and `_RE_END_CHANGE` (the striped-panel reader) accept the
same note. The note names a colour only after "cut", which no colour regex
reads.

Swept all 19 active colourwork batch cases, generated from loopdreams main
plus the units branch and replayed through main and this branch. 17 were
identical. Throw waffle and Tote bobble went from error/warning to clean.
A throw mutation (row 200 opened in the wrong colour) is still caught.
Coverage: tests/test_colour_note_rows.py (4 of 5 fail on main).

## The tote strap-chain check with cm (2026-11-11)

loopdreams#839 deployed, and the batch matrix flagged two built-in-handle tote
cases PASS → REVIEW. The tote's top-finish note "If a strap chain measures well
short of 14 in flat then rework it …" is matched exactly by
`_RE_TOTE_FINISH_NOTE` so that a real stitch clause can't slip through as a
note. That exact match required "N in flat", and the generator now writes
"14 in / 36 cm flat". The note became an unrecognized clause, and the Handle
Round lost its stitch-count check.

The fix accepts the same optional `/ N cm` as the body checkpoint above, and
nothing else. `test_strap_length_may_carry_cm` uses the deployed wording,
fails without the fix, and still FAILs a Handle Round skip count that is one
off.

The #96 sweep missed this because it searched for lengths in the checkpoint
and colour shapes, not inside the no-op note list. Every other "in" in the
parser's patterns is a stitch position ("sc in next 3 sts"), not a length.

## Scarf end-prep rows and the Cluster's yield (2026-11-11)

After loopdreams#841 the batch matrix was 92 pass, 6 review. Every REVIEW had
one of two causes, and both are now checked.

**Fringe/Tassels end-prep rows (3 scarf cases).** A fringed or tasselled scarf
works an sc row across each short end before the border (loopdreams
`buildScarfEdgeScRow`). `_RE_FINISHING_LABEL_START` had no `Fringe`/`Tassels`
label, so both rows went into one unlabelled chunk. Its "Fasten off" made the
fallback keep the chunk as a row full of prose the tokenizer didn't know.
`Fringe`/`Tassels` now start a chunk. `_RE_END_PREP_ROW` reads the
generator's exact shape and nothing else: purpose sentence, join, position
phrase, "sc in the same ch|st and in each ch|st across", the corner phrase
with its "(N sc …)" and the "(N sts)" badge. The first end must join to the
foundation chain and the second to the final row, and the stitch worked must
be the stitch counted. Each row becomes `"<Label> prep, first|second end"`,
tokenized as one sc in each st across. `stitch_count.check` checks the first
end against Row 1's count, since it runs along the foundation edge under
Row 1, and the second end against the last row. Neither changes the running
count. The two stated counts must agree (`RoundRow.also_declared_count`).
The fringe/tassel step itself ("Cut 72 strands …", "Make 4 …", "Attach …")
is still unverified prose, as before.

**The Cluster's yield (3 Granny Square Blanket cases, KNOWN_UNVERIFIABLE §1).**
`abbreviations.one_stitch_tokens` reads the pattern's key. A named stitch
whose definition says it is "worked together in the same st/space" makes one
stitch in one place. `custom_compound_tokens` returns a `StitchVocab`, a
frozenset of the same tokens that also carries `one_stitch`, and
`_stitch_lookup` gives those tokens consumes 1, produces 1. Carrying it on
the set means none of the tokenizer's helpers needed a new parameter.
`tokenize_round` no longer re-wraps a frozenset, so the attribute survives.
Without that phrase in the key nothing changes: "3 dc in the same space" (a
granny "cluster" of separate dc) and "worked together over the next 2 sts"
(a decrease) both still abstain.

Replayed, old main against this branch, on the current generator:
- 13 simple-stitch scarves: sc/hdc/dc, fringe/tassels, sc/crab/no border.
  These include the three batch cases' parameters.
- 12 compound scarves: moss, linen, waffle, sedge, shell and celtic, each
  with fringe and with tassels.
- 2 Granny motifs.
All went REVIEW → PASS with no new warnings. Every mutation FAILs:
- either end's count ±1;
- the inline count disagreeing with the badge;
- Round 3/4's count ±1;
- a repeat count one short.
A reworded prep row, or a "first end" joined to the final row, stays
unverified.
`test_travel_sl_st` asserted that Round 3 abstains for the Cluster. It now
asserts that Round 3 verifies, and that a miscount there is an error.
Coverage: tests/test_scarf_end_prep_rows.py and
tests/test_cluster_yield_from_key.py. 12 of their 15 tests fail on main; the
other 3 are abstain cases that held before too. Fixtures are current
generator output.

---

## Mitten thumb corner stitches (2026-11-18)

loopdreams fix/mitten-gusset-and-top changes the mitten's thumb pickup. It
now adds one sc in the gap at each corner where the bridge chain meets the
skipped gusset sts, the usual place for holes, and takes them out on the
next round:

"…Sc in each of the 12 skipped gusset sts (…), sc in the gap at the corner,
then sc 4 sts evenly across the bridge chain (…), sc in the gap at the other
corner. … (18 sc)"

`stitch_parser.py` gains a `corner_gap` clause, `<stitch> in the gap at the
(other) corner`, which produces 1 and consumes 0. It is the same kind of
clause as the bridge pickup: a new st worked into a gap, not into a st of
the previous round. Only the single-st form is read; "2 sc in the gap" is
not written and would need its own count. Before this, the two clauses were
unrecognised and the pickup round was REVIEW. The pickup is a
`held_gusset_resume` row, so its own produced total is what gets checked.

Replayed on the branch's generator output, 9×8.5, 8.5×8.5, 6×6,
10.5×11, 7×7.5 and 2×4 in at 3–5 sts/in, plus a 2-colour cuff: REVIEW (4
warnings each) → PASS. A ±1 on the gusset, split, top-decrease, pickup and
corner rounds each FAILs. Coverage: tests/test_mitten_thumb_corner_gap.py;
all three of its tests fail on main.

---

## Even-row stripes on flat pieces (2026-11-21)

loopdreams feat/even-row-flat-stripes makes a whole flat piece's horizontal
stripes (Blanket, Scarf, Placemat, Dishcloth, Square Coaster) an even number
of rows, counted from the first worked row, so each colour comes back to the
edge it was left at and is carried up the side. Garments already did this.
Before it, plain NN gave a stripe step whatever rows it landed on: a striped
worsted dc Blanket was 1-row stripes, bobble and shell mixed 1 and 2, and tr
dropped steps.

The generator's `resizeGridNN` takes `evenStripes` from the flat builders.
For a grid where every row is one colour and there are at least two colours,
it resamples plainly and then runs `evenStripeRows`: bottom-up, each stripe's
top edge moves down to an even row, but never to fewer than 2 rows; the
topmost stripe takes what is left. Even stripes are untouched, a painted
3-row band stays in place as 2 or 4 rows, and a stripe grid saved before
this (one grid row per worked row) has each step doubled rather than half
its steps dropped; the steps that no longer fit drop off the top. Below 3
target rows the plain resample stands (at 2 the first stripe would take both
rows). The wizard now writes each step twice at the stitch's full row count,
so for its grids the evening is close to a no-op.

Runs are compared on raw cells, before `_labelled` maps off-palette colours
to "White", exactly as the generator compares hexes.

`_resize_nn(grid, cols, rows, even_stripes)` mirrors it with
`_even_stripe_rows`. `_compare` passes `even_stripes` only for a panel with
no section that isn't folded: a garment's column slice can be one colour per
row by chance and must keep the plain resample, and the tote's two faces are
resampled separately. 3,000 random stripe grids (1–40 rows, 1–130 target
rows, 2–4 colours) give identical cells from both sides.

**Order matters.** Merge this before the loopdreams change deploys. On main,
2 of 9 batch-style striped Blankets (stored 12-row grids) FAIL against the
evened fabric; on this branch all 9 PASS. A wrong colour in an evened stripe
still FAILs.

Fixtures: both Scarf fixtures in tests/test_scarf_colour_finishing.py were
regenerated verbatim from the new generator (the ribbed body is now A A B B,
from A B B A). Coverage: tests/test_even_flat_stripes.py.

## Shell's Flattened top in colour (2026-11-23)

The Flattened (straight-edge) last row of a shell piece, the default top on a
shell Blanket, works 1-for-1 into the shell row below: the opening position
rises to a dc, each shell's five sts become "hdc, sc, sc, sc, hdc", each sc
point a dc. The generator colours it at the half-shell row's cluster
resolution (one colour per opening position, per five-st group and per dc:
1 + 2 x shells, the same as a shell row), resampling the design once,
straight to cluster columns.

It names no "(shell made)", so `_RE_SHELL_ROW` missed it. It was read stitch
by stitch (25 positions where the generator wrote 7) and compared with a
finer resample, so a coloured top with blocks smaller than a shell FAILed:
13 of 48 shell Flattened payloads (checker, diagonal, halves at 8 x 50 in),
on loopdreams main before and after #884. Every failure was on the top row.

`_RE_SHELL_TOP_ROW` matches its "hdc in next st, sc in next st, sc in next
st, sc in next st, hdc in next st" group, which no other row writes.
`_shell_top_row_colours` reads it per position, in `_colour_positions`
(1 + 2 x shells) and as a direct row (`directs`). The opening position is
either the counted ch 3, "skip first st (the chain already 'fills' that slot
as a dc)" (loopdreams #884), which takes the colour `carried` in from the
row below whatever "With" the row opens with, because the chain was made at
the end of that row; or "dc in first st (the ch-3 does not count as a st on
this row)", worked in the row's own colour. A one-colour top after a
cut-colour note keeps its "rep from *" bracket, so it is expanded with
`_expand_repeats` first. `chain_counts` is off for these rows: the counted
chain is already one of their positions.

Checks: the 48 payloads all PASS (both generator versions); swapping the
top's colours FAILs on every coloured one, and dropping the row below's final
change, which leaves a counted ch 3 in the old colour, FAILs on all 11 that
count it. 97 other saved generator payloads give identical results on main
and this branch. Coverage: tests/test_shell_flattened_top.py (fixtures copied
verbatim from buildShellStitchColourRows).

## The tote's pocket, sewn on before Assembly (2026-11-23)

loopdreams now makes a tote's pocket as its own piece (a "Pocket" section:
"Foundation: Ch N." then one worked row), and sews it to the flat panel in a
section-less row just before Assembly: "Attaching the Pocket: Lay the finished
panel flat with the side that will be the outside (or inside) of the bag ...
whip stitch the pocket's sides and bottom to the panel ...". An inside pocket
on a lined bag goes on the liner instead, inside "Adding a Liner".

Two gaps read that row wrongly. `_FINISHING_ROW_RE` didn't know the label, so
the backward walk stopped at it and it stayed a numbered row with a declared
count. Once it was finishing, `_parse_finishing` searched the chunk for
"Pocket:", found it inside "Attaching the Pocket:", and checked the sewing
prose as a counted piece: a REVIEW warning ("Cannot verify stitch-count math
for Pocket") on every tote whose pocket is sewn to the crochet.

`_FINISHING_ROW_RE` now takes "Attaching the Pocket:" beside "Attaching
Handle N:". `_RE_FINISHING_LABEL_START` starts a chunk at it, and
`_RE_ATTACHING_POCKET` skips that chunk, like "Reinforcing the Straps":
sewing, not stitches. The older counted "Pocket: Ch N. ... (N sts)" row that
saved patterns carry is read as before.

Checks: 13 builder payloads (outside/inside, with and without liner and
zipper, hdc, bobble, built-in handles) all PASS; 6 were REVIEW before this.
A pocket piece declaring one stitch too many still FAILs. Coverage:
tests/test_tote_attaching_pocket.py.

## The potholder's joining round (2026-11-28)

loopdreams buildDoubleLayerPotholderRows joins its two squares with one sc
round worked through both layers, labelled "Joining round:". No Finishing
label knew it, so `_parse_finishing` read it as part of the line-up step's
chunk and dropped it: nothing checked the round's total, its runs or its
corners, and every potholder came back PASS whatever the round said. The
crochet review that day found the round gave each side 31 row-ends of 33 rows
without saying which two the corners take, so a maker reached each corner
with a row-end still to work.

`checks/joining_round.py` is a check of its own, run from `cli.py`. It reads
the round from the Finishing section in the generator's exact shape
(`_RE_JOINING_ROUND`) and checks only what the text states:

- the corners and runs add up to the stated `(N sts)`;
- each side is the squares' worked rows less 2, and names the skipped
  row-ends (loopdreams `SIDE_SKIP`, the same clause as every square border);
- the foundation-chain and last-row runs are the squares' stitch count less 2;
- the four corners are the same size, and the first corner closes on the
  number it opened with;
- the squares are the same size (rows and stitches) as each other.

A "Joining round:" in any other shape is a warning, never an error. So is a
side clause other than `SIDE_SKIP`'s exact words: only no clause at all is an
error. Where the
corners sit, and whether a maker can find the matching stitch behind, isn't
read: text can't settle it.

Order matters, because the old round has no skip clause and FAILs here:

- Batch-test runs after each loopdreams `main` deploy (or by hand), against
  loopdreams_qa `main` as it is then, and any qa FAIL fails it. Merge this
  only once loopdreams#900 has deployed and
  `generate-pattern` is confirmed live with the new wording. Before that,
  any loopdreams `main` push or manual run FAILs the three potholder cases.
- Saved potholders keep the old wording (patterns are snapshots), so
  `qa-triage.ts` reads every potholder made before that deploy as FAIL, and
  none of them can be auto-passed. That's true of those rows, not a false
  result, and merge order can't avoid it.

Checks: the reworded builder's output PASSes for sc, bl sc and wc st in one
and two colours; the previous wording FAILs on both sides' missing skip clause
and nothing else; 288 generated cases (4 stitches, 4 gauges, 1–12 in, one and two
colours) PASS. 585 tests pass. Coverage:
tests/test_potholder_joining_round.py (fixtures copied verbatim from the
builder, one mutation per number or clause).

## Two-word and digit keys in the abbreviation line (2026-11-28)

`_parse_abbreviations` split the ABBREVIATIONS line at a comma only when a
one-word, letters-only key followed it (`[a-z]{1,8}`). loopdreams' legend
(deriveLegendEntries) has keys of two words (sl st, bl sc, fl sc, wc st, sh
st, reverse sc) and keys with a digit (sc2tog and the other decreases), and
each one stayed inside the entry before it. "ch = chain, sl st = slip stitch"
read as `ch` → "chain, sl st = slip stitch". Of the legend's 14 entries for
those stitches, 7 reached the key.

A comma now also starts an entry before a key of letters and digits, and
before a key of two or three words followed by " = ". A multi-word key only
counts before "=", the separator from_pattern_json writes, so prose such as
", pull up: a loop" inside a definition stays put.

Nothing changed in the results. sl st, bl sc, fl sc and wc st are all in
ALL_KNOWN_TOKENS, so their absence never raised "never defined". The
difference shows where the key's own content is read: custom compound
tokens, one-stitch tokens, and the compound-construction check, which reads
sh st's definition for its "5 dc". 306 payloads (the tests/data fixtures, 4
potholder cases and 288 generated potholders) give identical statuses and
issues before and after. The key gains sl st in 302, bl sc in 74, wc st in
73, fl sc in 72 and sc2tog in 5, and loses nothing. Coverage:
tests/test_abbreviation_line.py (the legend copied verbatim).

## A labelled chain before "dc in same st" (2026-11-28)

"Ch 3, dc in same st" is a joined round's increase opener: the chain and the
dc share the base st. The bare chain parses as a plain chain (0 consumed,
0 produced), and the `same_st` clause after it doubles (1 consumed,
2 produced), so the unlabelled chain is counted through it. A labelled chain,
"Ch 3 (counts as first dc)", is a `counted_chain` that already produces its 1
st. The `same_st` after it still doubled, so the chain counted twice and every
labelled increase round read one over: 25 for a 24-dc round 2. Because of
this, loopdreams left the circle's increase rounds bare (Placemat review,
2026-11-28), though its house rule asks joined rounds to say their convention.

After a `counted_chain`, `same_st` now consumes 1 and produces 1: 2 sts from 1.
`test_same_st_after_counted_chain_still_doubles` pinned the old reading as the
coaster's idiom. The coaster has only ever written the bare chain, which still
doubles. The test is now `test_same_st_after_counted_chain_is_one_st`, with a
bare-chain twin.

Nothing changed in the results. No generator text writes a labelled chain
before "in same st" today. 196 batch payloads, the 98 cases from the deployed
generator and the 98 from loopdreams#902's branch, give identical statuses and
issues before and after. Coverage: tests/test_counted_chain_same_st_rounds.py.
It checks that a labelled circle passes, that the bare one still passes, and
that a labelled round one over or one under still FAILs.

## A bobble tote's extra row at the fold (2026-12-02)

loopdreams#909 ends every bobble tote's body on a closing plain sc row, so a
bobble tote's body is an odd number of rows, like linen's. The generator puts
the design's extra row at the fold. It repeats the second face's bottom design
row, so both faces stay mirror images and the stripes meet at the side seams.
qa composed every odd folded panel linen's way, by stretching the pair of faces
to the body's row count. That expects the second face one row out of line, so
the post-merge batch run turned "Tote Bag — colourwork, bobble" PASS → FAIL
("Row 73: the design calls for Colour 2 there").

`_check_panel` now reads `fold_row` from the rows: a folded panel with a
"bobble in next st" row. `_candidate_expectations` then builds the panel image
as `half + [second[0]] + second`. Linen and every other odd panel are still
stretched. Bobble totes saved before #909 have an even body and are
unaffected.

Results: the 98 cases from the deployed generator go from 97 PASS / 1 FAIL to
98 PASS, and only that case changes. Coverage:
tests/test_tote_bobble_fold_row.py, with real builder output. A correct
striped bobble tote passes. The layout #909 rejected (the second face stretched
a row) FAILs. The old code got both backwards: the correct tote FAILed and the
misaligned one PASSed.

## A linen tote's extra row at the fold too (2026-12-02)

A linen tote's body is an odd number of rows (its row 3 converts the setup
row), and the generator stretched the pair of faces to that count. That put the
second face one row out of line, so stripes didn't meet at the side seams. With the
generator's linen fold-row change, linen's extra row goes at the fold, as bobble's has since
#909. qa now gives a folded panel with a "sc in next ch-1 sp" row the same
`fold_row` layout. Saved patterns keep their rows, so a linen tote saved before
the change is still correct as saved. For linen only (`legacy_stretch`),
`_compare` therefore also accepts the old stretched layout before reporting a
difference. Bobble never shipped a stretched odd body, so it gets no such
fallback.

The trade-off: because the stretched layout stays accepted for linen, qa can't
catch the generator going back to it. The generator's own Deno test guards
that instead (`toteDesignPanel` and the linen mirror test in
tote-top-finish.test.ts).

Merge order: this PR first, then the generator change. Without it the new linen
tote FAILs, and with it the old one still passes. Results: the 98 cases from
the deployed generator (old linen) and the 98 from the generator branch (new
linen) all PASS. Coverage: tests/test_tote_linen_fold_row.py, with real builder
output. The fold-row layout and the saved stretched layout pass, and the extra
row at the rim (neither) FAILs.

## The length-check pointer is a note (2026-12-07)

loopdreams is adding "(Check your length now: see Pattern Notes.)" to the row
before a flat body's last row (Dishcloth, Blanket, Placemat, Scarf), after the
turning chain. It sends the maker to a Pattern Note that says how long the
piece should be and which rows to repeat if it's short (report 9bbcf5a3: an sc
Dishcloth came out 4.75 in tall against 6). It names no stitch, but the parser
read it as an unrecognized clause, so every such row would have gone from PASS
to REVIEW. Probed before the generator change, as #875 taught.

`_RE_LENGTH_CHECK_POINTER` reads that exact wording, brackets included, as a
`note` (0 consumed, 0 produced), beside `_RE_BODY_LENGTH_CHECKPOINT`. Other
wording is still a finding.

Results: 22 dry-run payloads (Dishcloth in 14 stitches, Blanket dc and bobble,
Placemat sc, Scarf with ribbing, fringe and tassels) give identical statuses
and issues before and after on unchanged rows. With the pointer added they
match the same rows without it. Coverage: tests/test_length_check_pointer.py
(the pointer alone, rows with and without it count the same, near-miss
wordings are not swallowed).

## Square Coaster borders are counted, shell and scallop included (2026-12-16)

A shell or scallop Square Coaster always came back REVIEW: the border's side
repeats ("[sc in next row-end, skip next row-end, 7 dc in next row-end (shell
made)] 3 times") were unknown clauses to the bracket-group evaluator, so the
total was "Cannot fully verify". A wrong stated total stayed REVIEW. Plain,
ribbed, crab-stitch and picot borders weren't checked at all: a border with no
bracket groups was never added up, so a wrong total PASSed.

`_check_flat_corner_border` reads loopdreams' cornered flat border
(buildSquareCornerBorderRow) in the generator's own wording: the corners, the
flat edges ("each st across flat edge", W - 2 sts with W the last row's count),
the sides ("1 sc per row-end", R - 2 row-ends), and the shell and scallop
repeats with their fillers. Picots are not sts, as the generator counts them.
It asserts:

- the total against the stated count (error);
- each flat edge working exactly its W - 2 sts (error).

It does not assert a side's row-ends. On a side whose repeat is "anchor,
cluster" the generator opens with a bare cluster and fits one more element
than R - 2 row-ends strictly hold (squareCoasterSideClause's boost). That
comes from crocheted coasters (2026-08-06, 08-17), and why it fits was never
settled, so it is the maker's call, not a count.

A scarf's end-prep rows (fringe, tassels) lengthen the sides: 20 body rows + 2
prep rows give 64, not 60. They are added to R. Any other unread row between the
body and the border makes the check stand aside, since its row-ends can't be
known. Wording it doesn't recognise falls back to `_check_border`'s old path
unchanged, so nothing is guessed.

Results: 36 dry-run coasters (all six finishes × sc, hdc, dc × 4 and 5 in) all
PASS; 12 shell and scallop ones were REVIEW before. The 100 batch-case payloads
give identical statuses and issues before and after. Three of them now take
this path (the bordered hdc coaster, Scarf advanced and Scarf fl sc, whose 870
and 690 are now summed). Mutations: a stated total +4 FAILs on every finish; a
top edge 1 st short or with one shell too many FAILs.
Coverage: tests/test_square_coaster_border_count.py with real builder output
(tests/data/square_coaster_borders.json).

## A scarf's ends: coloured joins, named corners, ch-1 sps (2026-12-23)

Two things. A coloured scarf's ribbing opens "join Colour 1 to ..." and only
"join yarn to" was read, so the strip's chain was missed and its first row was
checked against the body's foundation (a false FAIL); its fringe and tassel end
rows were unread (REVIEW). And loopdreams reworded both ends (scarfEndScPass):
the end is held along the top, the corner is named for both hands, moss and
linen name their ch-1 sps, and sedge works 2 sc in the last chain because its
foundation has N - 1.

`_END_SC_PASS` reads that wording once, for a ribbing panel's opening row and
for the fringe/tassels end rows; the older wording is still read, coloured or
not. A panel's pass is now also checked against the end it works across (Row 1
or the last body row) and against its own inline count, and sedge's "2 sc in
the last ch" against the foundation chain. Which wording a body should get is
otherwise not checked here (plain "each st" on moss still passes); loopdreams'
own tests pin that. The cornered-border check reads the foundation edge ("working along the foundation chain, sc in the
free loop at the base of each st" / "of each chain", one fewer) and moss/linen's
"in each sc and in each ch-1 sp".

Results: 585 local builder payloads (nine stitches, every end finish, ribbing
type, border and corner, one and two colours) all PASS. The 39 production
payloads in the old wording go from 36 PASS / 2 REVIEW / 1 FAIL to 39 PASS.
Merge this before the loopdreams change: the old checker FAILs the new rows.
Coverage: tests/test_scarf_end_rows.py (tests/data/scarf_ends_2026_12.json).

## Post-stitch ribbing worked up from a scarf's ends (2026-12-24)

loopdreams rebuilt front/back post, 1x1 and 2x2 scarf ribbing: no longer a
sideways strip, but full-width rows on each end (buildPostRibbingPanel). The
panel's opening sc pass now turns on a counted chain, so
`_RE_ROW_AS_END_PASS_UP` reads it as a row whose stitches the next row works
into, and leaves the foundation alone. The rib rows need no new grammar.

`_check_flat_corner_border` now adds up sides that state "about N sc evenly
along side edge/body/ribbing" and the sc rows' ends, so those borders (square
corners) have their totals checked; they were skipped before. Two informational
sentences are read by exact wording: "Ribbing measures approximately ..." and
"(To keep the ribs lined up, ...)".

Results: 585 local builder scarves PASS, 39 older production payloads PASS.
Slip-stitch ribbing, and post-stitch ribbing saved as strips, read as before.
Coverage: tests/test_scarf_post_ribbing.py.

## A leftover top row joins the stripe below (2026-12-29)

A flat striped piece with an odd number of rows used to end on a one-row
stripe. loopdreams' evenStripeRows now works that row in the colour of the
stripe below, so the last stripe is 3 rows, unless it is the only row in its
colour. `_even_stripe_rows` does the same, and `even_stripe_resize_parity.json`
was regenerated from the generator (12 of 150 cases changed).

Patterns saved before this keep their one-row stripe and are correct as saved,
so `_compare` also accepts the earlier rule (`UNJOINED`), as it does for older
linen totes. Merge this before the loopdreams change. The wizard's own grid
already has the row joined, so the old checker reads those patterns too, but a
grid the generator has to resample to an odd row count (12 of the 150 parity
cases) would no longer match it.

Results: 238 local builder payloads in the new form and 194 in the old all
PASS. Coverage: tests/test_even_flat_stripes.py.

## Tests run on every pull request (2027-01-01)

loopdreams releases fetch this repository's main, and nothing tested a change
before it was merged. `.github/workflows/tests.yml` now runs the whole suite on
pull requests and on main, on Python 3.14, as releases do today. It can only
read the repository and holds no secrets. Actions are fixed to full commits
and packages to versions and hashes (`requirements-test.txt`).

Three OCR tests in test_extraction.py failed on a Mac with an Intel build of
Pillow. They need `pdf2image` and `pytesseract` to import, not the tesseract
program, so locked packages are enough. No test changed.

`.github/run_tests.py` also fails when the number of tests isn't the one it
expects, or when a test is skipped without being listed. A pull request that
adds tests updates that number. One skip is listed: TestScarfPattern in test_pipeline.py
(5 tests) reads the Jun 26 scarf PDF, which has never been in the repository.
