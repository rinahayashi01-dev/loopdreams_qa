from dataclasses import dataclass, field
from typing import Optional


@dataclass
class StitchClause:
    raw: str
    stitch: Optional[str] = None          # normalized token, e.g. "sc", "sh st", None if unrecognized
    clause_type: str = "unknown"          # literal_count | each_st_across | each_st_around | inc | dec |
                                           # skip | chain | counted_chain | turn | join | note |
                                           # corner | side_edge_rule | cluster_same_spot |
                                           # positional_single | foundation_into_chain |
                                           # bracket_group | repeat_close | unknown
    explicit_count: Optional[int] = None  # explicit number stated, e.g. "sc in next 3" -> 3
    consumes: Optional[int] = None
    produces: Optional[int] = None
    is_compound: bool = False
    # foundation_into_chain only: the chains skipped at the start of the row
    # are themselves that row's first stitch, so the row produces one more
    # stitch than it has chains to work into. See stitch_parser's
    # skip_first_chains_counting and checks/stitch_count's own foundation
    # check. False is the older convention, where the skipped chains are
    # purely a height-up and produce nothing.
    chain_counts_as_stitch: bool = False
    unverifiable_reason: Optional[str] = None
    # Set when the clause's own text contradicts itself whatever it was meant
    # to say -- "5 sc in next 4 chs" can be neither one per chain nor the same
    # number in each. Reported as an error; unlike unverifiable_reason it is
    # not a gap in what the tool knows.
    contradiction: Optional[str] = None
    sub_clauses: list = field(default_factory=list)   # for clause_type == "bracket_group"
    # Set when the clause names a position INSIDE a group the previous row
    # made, rather than naming its own target ("sc in centre dc of next
    # shell"). Such a clause cannot state its own consumes -- the width of
    # the thing it points at lives in the previous row. Phase 2 of the
    # row-to-row model resolves these against that row's produced_groups;
    # see checks/stitch_count.py's _resolve_group_references.
    group_reference: Optional[str] = None


@dataclass
class RoundRow:
    label: str                  # "Row 1", "Rows 1-198", "Round 4", "Border"
    row_start: int
    row_end: int
    raw_text: str
    color: Optional[str] = None
    clauses: list = field(default_factory=list)
    declared_count: Optional[int] = None
    declared_count_is_approx: bool = False
    # Chains a row leaves to be worked into, beyond its sts: a tote's Handle
    # Round states "(60 sts, 112 ch)", and the next round works into both.
    declared_chains: Optional[int] = None
    # A second statement of the same count inside the row's own text, e.g. a
    # scarf end-prep row's "(32 sc; ...)" beside its "(32 sts)". The two must
    # agree (checks/stitch_count.py).
    also_declared_count: Optional[int] = None
    # A ribbing panel's opening row: which end of the scarf's body its sc pass
    # works across, "first" (the foundation) or "second" (the last row). Its
    # count must be that end's (checks/stitch_count.py).
    scarf_end: Optional[str] = None
    # That pass (or a fringe/tassels end row) works a stitch in each chain and 2
    # in the last. The first chain is skipped, so it makes as many stitches as
    # the foundation has chains.
    doubled_last_ch: bool = False
    referenced_rows: list = field(default_factory=list)   # e.g. [2, 3] for "Repeat Rows 2-3"
    # Which independently-numbered piece this row belongs to (e.g. "BACK
    # PANEL", "SLEEVES (MAKE 2)"), None for single-piece patterns (every
    # pattern before the Jul 12 sweater batch). Real sample: a sweater made
    # of 4 separate row-by-row pieces (Back, Front, 2x Sleeves), each
    # restarting its own numbering at Row 1 -- row_start alone is no longer
    # globally unique within a pattern, so checks that walk pattern.rows in
    # row-number order must group by component first.
    component: Optional[str] = None
    # Phase 1 of the row-to-row model (see SCOPE_ROW_TO_ROW.md): the ordered
    # widths of the GROUPS this row produces, where a group is a set of
    # stitches worked into one place. A plain 5-st row is [1, 1, 1, 1, 1]; a
    # shell row is [3, 1, 5, 1, 3]. None when the row's structure could not
    # be established, with produced_groups_reason saying why -- the same
    # abstain-rather-than-guess rule the rest of this tool follows.
    #
    # Filled in by checks/stitch_count.py's own row walk, which is the only
    # place that knows each row's in-count. Nothing reads it yet; phase 2
    # will, to resolve clauses that point INTO a previous row's group
    # ("sc in centre dc of next shell").
    produced_groups: Optional[list] = None
    produced_groups_reason: Optional[str] = None


@dataclass
class Section:
    name: str
    raw_text: str
    fields: dict = field(default_factory=dict)


@dataclass
class Pattern:
    title: Optional[str] = None
    raw_text: str = ""
    sections: list = field(default_factory=list)
    abbreviation_key: dict = field(default_factory=dict)   # lower(abbr) -> definition text
    declared_system: Optional[str] = None                  # "US" | "UK" | None
    declared_system_source: Optional[str] = None            # "explicit_field" | "heuristic" | None
    foundation_chain: Optional[int] = None
    foundation_is_magic_ring: bool = False  # True when foundation_chain came from "magic ring. N sc in ring"
                                             # rather than "Ch N" -- no turning-chain-skip ambiguity applies
    rows: list = field(default_factory=list)                # list[RoundRow]
    # Per-component foundation info for multi-piece patterns (real sample:
    # sweater, Jul 12 batch -- Back Panel, Front Panel, and Sleeves each
    # have their OWN "Foundation Ch N" line). Keyed by RoundRow.component
    # (None for the single-piece case, mirroring foundation_chain/
    # foundation_is_magic_ring above exactly). Value is (chain_count,
    # is_magic_ring).
    component_foundations: dict = field(default_factory=dict)
    # The design a colourwork pattern was generated FROM, and its palette.
    # Every other check reads pattern text alone; colourwork_orientation needs
    # the intent to compare the instructions against, so the JSON adapter
    # attaches it when the caller supplies one. None for an ordinary pattern.
    design_grid: Optional[list] = None
    design_palette: Optional[list] = None
    # How a V-neck Front's neckline edge treats a design cut down to a sliver:
    # "tidy" folds a too-narrow edge run into its neighbour (loopdreams
    # tidyNeckEdge), "keep" leaves the cut design as it is. None (an older
    # pattern, or one with no V) means keep -- what every earlier pattern did.
    neckline_edge: Optional[str] = None
    # Stripes on a sweater or cardigan: each body panel's own design at its
    # exact stitch x row size (loopdreams garmentStripePanels), keyed by
    # section. When a panel is here it is compared against this, not against a
    # slice of design_grid. None for every photo design.
    design_panels: Optional[dict] = None
    design_rows: Optional[list] = None      # verbatim {stitch_count, instructions}


@dataclass
class Issue:
    category: str     # "stitch_count" | "terminology" | "completeness"
    severity: str      # "error" | "warning" | "info"
    location: str
    message: str

    def to_dict(self):
        return {
            "category": self.category,
            "severity": self.severity,
            "location": self.location,
            "message": self.message,
        }
