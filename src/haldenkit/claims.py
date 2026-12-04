"""Chapter 7: the Claim-Status Ledger.

Every number offered as evidence of what a tool, a method or the programme does or will do gets one of five
statuses, and the status moves only on a named event: a dated record of who ran what, on whose data, scored by
whom. A status can fall as well as rise. Nothing here calls a language model.

The ledger is a different scale from the evidence grades of Chapters 3 and 6. A grade says how far an amount of
money can be defended; a status says where a claim about a method has been shown to hold. A line can carry both
(Elena's accepted value map is grade 2 money and a Claimed method), and the two are never added or swapped.

All Halden documents, numbers and events are a Worked scenario (fictional company, seeded fixtures).
"""
from __future__ import annotations

import csv
import io
import random
from dataclasses import dataclass, field, replace

STATUSES = (
    "Claimed",
    "Demonstrated on vendor data",
    "Tested on our metadata and lineage",
    "Measured in shadow",
    "Measured in production",
)
SHORT = dict(zip(STATUSES, ("C", "D", "T", "S", "P")))   # the figure dots
HOME = "Halden"
MIN_SHADOW_WEEKS = 4


def rank(status: str) -> int:
    if status not in STATUSES:
        raise ValueError(f"unknown status {status!r}")
    return STATUSES.index(status)


# ---------------------------------------------------------------------------
# 1. Events and the rule that turns an event into a status
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Event:
    """A named event. ``kind`` is one of: assertion, demonstration, test, shadow, production, withdrawal."""
    date: str                    # ISO date
    kind: str
    record: str                  # the document or log a reader can open
    who_ran: str
    site: str = HOME             # whose organisation the data belongs to
    data_owner_chose_sample: bool = False
    scored_by: str = ""          # person or party that scored the result
    scorer_independent_of_seller: bool = False
    key_before_run: bool = False # was the key or baseline written before the run was seen
    weeks: int = 0               # shadow weeks observed
    outputs_used: bool = False   # production: outputs used in live work
    counter_measure: bool = False
    value: str | None = None     # the number the event produced, as the unit below defines it
    unit: str | None = None
    to_status: str | None = None # for a withdrawal: where the claim falls back to
    note: str = ""


def implied_status(e: Event) -> tuple[str | None, list[str]]:
    """The highest status this event can support, with the reasons it could not support more.
    Returns (None, reasons) when the event is not a named event at all."""
    why: list[str] = []
    if not (e.date and e.record and e.record.strip() and e.who_ran and e.who_ran.strip()):
        return None, ["not a named event: a date, a record and the person who ran it are all required"]
    if e.kind == "assertion":
        return "Claimed", []
    if e.kind == "withdrawal":
        if e.to_status is None:
            return None, ["a withdrawal must say which status the claim falls back to"]
        return e.to_status, []
    if e.kind not in ("demonstration", "test", "shadow", "production"):
        return None, [f"unknown event kind {e.kind!r}"]
    if e.site != HOME:
        why.append(f"measured on {e.site}'s data, not Halden's")
        return "Demonstrated on vendor data", why
    if e.kind == "demonstration":
        why.append("a demonstration, not a test: nobody scored it against a key written before the run")
        return "Claimed", why
    # From here the data is Halden's. A test needs Halden's sample, an independent scorer and a key set beforehand.
    test_ok = True
    if not e.data_owner_chose_sample:
        why.append("Halden did not choose the sample")
        test_ok = False
    if not (e.scored_by and e.scorer_independent_of_seller):
        why.append("scored by the seller or by nobody")
        test_ok = False
    if not e.key_before_run:
        why.append("no key or baseline written before the run")
        test_ok = False
    if not test_ok:
        return "Claimed", why
    if e.kind == "test":
        return "Tested on our metadata and lineage", []
    if e.kind == "shadow":
        if e.weeks < MIN_SHADOW_WEEKS:
            why.append(f"shadow run of {e.weeks} weeks is under the {MIN_SHADOW_WEEKS}-week minimum")
            return "Tested on our metadata and lineage", why
        if not e.counter_measure:
            why.append("no counter-measure recorded beside the shadow result")
            return "Tested on our metadata and lineage", why
        return "Measured in shadow", []
    # production
    if not e.outputs_used:
        why.append("outputs were not used in live work, so this is a shadow result")
        return "Measured in shadow", why
    if not e.counter_measure:
        why.append("no counter-measure recorded beside the production result")
        return "Measured in shadow", why
    return "Measured in production", []


@dataclass
class Move:
    claim_id: str
    date: str
    from_status: str
    to_status: str
    accepted: bool
    direction: str               # up | down | none | refused
    value_before: str | None
    value_after: str | None
    record: str
    reasons: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# 2. Claims, appearances and the ledger
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Appearance:
    doc: str
    page: str
    wording: str
    value: str


@dataclass
class Claim:
    claim_id: str
    text: str                    # the claim in the words of its first appearance
    value: str                   # as stated first
    unit_as_stated: str = ""     # what the number is a number of, as stated ("" when not stated)
    given_by: str = ""
    party: str = ""              # vendor | sponsor | consultancy | data office
    about: str = ""              # tool | programme | value
    money: bool = False
    evidence_grade: int | None = None   # Chapter 3 scale, money lines only
    appearances: list[Appearance] = field(default_factory=list)
    status: str = "Claimed"
    current_value: str | None = None
    current_unit: str | None = None
    next_event: str = ""
    next_event_owner: str = ""
    moves: list[Move] = field(default_factory=list)
    site_override: str | None = None    # set only by the failure injection: where a measurement really happened

    def __post_init__(self) -> None:
        if self.current_value is None:
            self.current_value = self.value
        if self.current_unit is None:
            self.current_unit = self.unit_as_stated or None

    # kept for compatibility with the Chapter 1 stub
    @property
    def history(self) -> list[tuple[str, str, str]]:
        return [(m.from_status, m.to_status, m.record) for m in self.moves if m.accepted]

    def move(self, to: str, event: str) -> None:
        """Chapter 1 interface: move to a status on a named event (no evidence checks). Prefer ``apply``."""
        rank(to)
        if not event or not event.strip():
            raise ValueError("a status change needs a named event")
        self.moves.append(Move(self.claim_id, "", self.status, to, True,
                               "up" if rank(to) > rank(self.status) else ("down" if rank(to) < rank(self.status) else "none"),
                               self.current_value, self.current_value, event))
        self.status = to


def apply(claim: Claim, e: Event) -> Move:
    """Apply a named event to a claim. The claim takes the status the event supports, up or down, and the
    event's value replaces the claim's value when the event produced one. An event that is not named, or that
    supports less than the current status without being a withdrawal, is refused and changes nothing."""
    target, reasons = implied_status(e)
    before_s, before_v = claim.status, claim.current_value
    if target is None:
        m = Move(claim.claim_id, e.date, before_s, before_s, False, "refused", before_v, before_v, e.record, reasons)
        claim.moves.append(m)
        return m
    if rank(target) < rank(before_s) and e.kind != "withdrawal":
        m = Move(claim.claim_id, e.date, before_s, before_s, False, "refused", before_v, before_v, e.record,
                 reasons + [f"supports only {target!r}; a lower status needs a withdrawal that says why"])
        claim.moves.append(m)
        return m
    claim.status = target
    if e.value is not None:
        claim.current_value = e.value
        claim.current_unit = e.unit
    d = "up" if rank(target) > rank(before_s) else ("down" if rank(target) < rank(before_s) else "none")
    m = Move(claim.claim_id, e.date, before_s, target, True, d, before_v, claim.current_value, e.record, reasons)
    claim.moves.append(m)
    return m


@dataclass(frozen=True)
class Record:
    """A number that is a count or measurement of something that exists, which anyone can recount. Not a claim."""
    rec_id: str
    text: str
    value: str
    appearances: tuple[tuple[str, str], ...]   # (doc, page)


@dataclass(frozen=True)
class Document:
    doc_id: str
    title: str
    date: str
    author: str
    audience: str
    to_board: bool


DOCUMENTS = (
    Document("D01", "Latticework Data proposal to the COO", "2026-09-14", "Latticework Data (Greg Pilling)", "COO", False),
    Document("D02", "Business case for the Latticework contract", "2026-10-09", "Office of the COO", "CFO and steering group", False),
    Document("D03", "October board pack: COO operations update", "2026-10-22", "Carl Henriksen", "Board and audit committee", True),
    Document("D04", "First value map (rejected)", "2026-11-12", "Elena Vasquez", "CFO", False),
    Document("D05", "Second value map (accepted in part)", "2026-11-19", "Elena Vasquez", "CFO", False),
    Document("D06", "Copilot release note", "2026-06-08", "Latticework Data", "All copilot users", False),
    Document("D07", "Halden: The AI-Ready Data Prize (consultancy deck)", "2026-11-18", "Consultancy engaged by the COO", "COO; sent to the audit committee chair", True),
    Document("D08", "Latticework status report, week 49", "2026-12-04", "Latticework Data", "Hannah Voss; COO", False),
    Document("D09", "Memo to the COO: the first workflow", "2026-12-04", "Elena Vasquez", "COO", False),
    Document("D10", "Data Office note for the 9 December call", "2026-12-09", "Elena Vasquez", "Audit committee chair, COO, CFO", True),
    Document("D11", "Data Office status report to the steering group", "2026-12-11", "Elena Vasquez", "Steering group", False),
)
DOC = {d.doc_id: d for d in DOCUMENTS}


def _claims() -> list[Claim]:
    A = Appearance
    return [
        Claim("LW-80", "Automate 80% of lineage and documentation within 90 days", "80%", "", "Latticework Data", "vendor", "tool",
              appearances=[A("D01", "2", "automate 80% of lineage and documentation within 90 days", "80%"),
                           A("D02", "1", "reduces catalogue population effort by 80%", "80%"),
                           A("D03", "33", "Latticework's harvester reduces catalogue population effort by 80% (vendor benchmark)", "80%"),
                           A("D04", "line 4", "80% of lineage automated, saving $900,000 a year in team cost", "80%"),
                           A("D08", "1", "on track for 80% automation", "80%")],
              next_event="Shadow run of the inventory-chain harvester (C01) on live Halden pipelines, eight weeks, with the engineer-question counter-measure",
              next_event_owner="Hannah Voss"),
        Claim("LW-90D", "A populated catalogue within 90 days of connection", "90 days", "", "Latticework Data", "vendor", "tool",
              appearances=[A("D01", "2", "a populated catalogue within 90 days", "90 days"),
                           A("D02", "1", "catalogue populated in one quarter", "90 days"),
                           A("D03", "33", "catalogue complete within a quarter", "90 days")],
              next_event="Define 'populated' as approved descriptions and parsed or verified lineage; time it in the shadow run",
              next_event_owner="Hannah Voss"),
        Claim("LW-95", "Generated descriptions are 95% accurate", "95%", "", "Latticework Data", "vendor", "tool",
              appearances=[A("D01", "2", "descriptions 95% accurate", "95%"),
                           A("D02", "2", "95% accurate descriptions, minimal review", "95%")],
              next_event="Score the product's drafts for the twenty Ch 4 datasets with the field checker against the stewards' keys",
              next_event_owner="Teresa Lund"),
        Claim("LW-62", "Customers report a 62% average reduction in steward effort", "62%", "reduction in steward effort, reported by customers",
              "Latticework Data", "vendor", "tool",
              appearances=[A("D01", "2", "customers report a 62% average reduction in steward effort (2025 customer survey, 48 respondents)", "62%")],
              next_event="None at Halden: a survey of other customers' impressions cannot be moved by Halden; it stays as stated",
              next_event_owner="nobody"),
        Claim("LW-2400", "Lineage for all 2,400 pipelines within two weeks of connection", "2,400 pipelines in two weeks", "pipelines", "Latticework Data",
              "vendor", "tool",
              appearances=[A("D01", "2", "lineage for all 2,400 pipelines within two weeks", "2,400"),
                           A("D02", "2", "full pipeline lineage in two weeks", "2,400")],
              next_event="Count parsed, inferred and unresolved edges on the full repository in the shadow run",
              next_event_owner="Ravi Sundaram"),
        Claim("LW-COV", "100% coverage of columns on twenty Halden datasets", "100%", "columns with a draft", "Latticework Data", "vendor", "tool",
              appearances=[A("D08", "1", "Metadata Assist: 100% coverage, 84 of 84 columns described on 20 datasets", "100%")],
              next_event="Count approved descriptions, not drafts, on the same 84 columns",
              next_event_owner="Teresa Lund"),
        Claim("LW-COP85", "The copilot answers 85% of business questions without an analyst", "85%", "", "Latticework Data", "vendor", "tool",
              appearances=[A("D06", "1", "answers 85% of business questions without an analyst", "85%"),
                           A("D03", "31", "the copilot now answers 85% of questions without an analyst", "85%")],
              next_event="Weekly copilot audit (C10): share of sampled answers that match the approved figure, first reading 4 January 2027",
              next_event_owner="Hannah Voss"),
        Claim("CH-1Y", "Agents working on the ERP data within a year", "12 months", "", "Carl Henriksen", "sponsor", "programme",
              appearances=[A("D02", "4", "agents on ERP data within twelve months", "12 months"),
                           A("D03", "33", "agents working on our ERP data within a year", "12 months")],
              next_event="Monthly agent start check (Ch 3 dependency test): agents able to start, of five",
              next_event_owner="Elena Vasquez"),
        Claim("CH-11.5M", "Five agents worth $11.5M a year", "$11,500,000", "US$ a year", "Carl Henriksen", "sponsor", "value", True, 4,
              appearances=[A("D02", "4", "five agents, $11.5M a year in benefits", "$11.5M"),
                           A("D04", "line 3", "agents on ERP data, $11.5M (COO's list)", "$11.5M")],
              next_event="Owner and baseline per agent before any agent's value is entered", next_event_owner="Carl Henriksen"),
        Claim("CH-900K", "The harvester saves $900,000 a year in team cost", "$900,000", "US$ a year", "Office of the COO", "sponsor", "value", True, 4,
              appearances=[A("D02", "3", "$900,000 a year in data-team cost avoided", "$900,000"),
                           A("D04", "line 4", "saving $900,000 a year in team cost", "$900,000")],
              next_event="Withdraw or rebuild from the tested effort reduction with an owner and a rate", next_event_owner="Steven Kaminski"),
        Claim("DK-TOTAL", "The AI-ready data prize is $1,995,335 a year", "$1,995,335.00", "US$ a year", "Consultancy", "consultancy", "value", True, 4,
              appearances=[A("D07", "4", "AI-ready data prize: $2.0M a year", "$1,995,335.00")],
              next_event="Bridge to the accepted map (done 9 Dec); no event can move a total whose lines have no owner",
              next_event_owner="Elena Vasquez"),
        Claim("DK-D1", "The data assistant saves 40 minutes on each of 400 questions a week", "$1,216,000.00", "US$ a year", "Consultancy", "consultancy", "value", True, 4,
              appearances=[A("D07", "6", "assistant: 12,800 hours, $1.216M a year", "$1,216,000.00")],
              next_event="Copilot audit first reading (share of answers matching the approved figure), then a timed sample of questions",
              next_event_owner="Hannah Voss"),
        Claim("DK-D2", "The engineering question queue halves", "$416,385.00", "US$ a year", "Consultancy", "consultancy", "value", True, 4,
              appearances=[A("D07", "7", "engineering queue halved: 4,383 hours, $416k a year", "$416,385.00")],
              next_event="Measure the C01 target against the like-for-like baseline (265.8 hours in an ordinary month)",
              next_event_owner="Ravi Sundaram"),
        Claim("DK-SHARE", "Top-down prize of $102.4M (share of revenue)", "$102,400,000", "US$ a year", "Consultancy", "consultancy", "value", True, 4,
              appearances=[A("D07", "22", "sector benchmark: $77M to $128M a year", "$102.4M")],
              next_event="None: a share of another sector's revenue cannot be tested at Halden", next_event_owner="nobody"),
        Claim("DK-TEI", "Composite benefit scaled to Halden, $10.5M a year", "$10,531,788.80", "US$ a year", "Consultancy", "consultancy", "value", True, 4,
              appearances=[A("D07", "23", "published composite, scaled: $10.5M a year", "$10.5M")],
              next_event="None at Halden: the composite is four other organisations' reported experience", next_event_owner="nobody"),
        Claim("EV-MAP", "Accepted value map: $489,036.16 a year (range $231,394.22 to $930,549.82)", "$489,036.16", "US$ a year", "Elena Vasquez",
              "data office", "value", True, 2,
              appearances=[A("D05", "1", "headline $489,036.16, range $231,394.22 to $930,549.82", "$489,036.16"),
                           A("D10", "1", "accepted map: $489k a year, range $231k to $931k", "$489,036.16"),
                           A("D11", "2", "value map accepted by the CFO: $489,036.16", "$489,036.16")],
              next_event="M1: count close-process hours in the March 2027 close against the September 2026 log",
              next_event_owner="Walt Brubaker"),
        Claim("EV-M3", "Removing duplicate supplier records is worth $362,950 a year", "$362,950.00", "US$ a year", "Elena Vasquez", "data office", "value", True, 2,
              appearances=[A("D05", "1", "M3 duplicate supplier records $362,950.00 (range, owner)", "$362,950.00"),
                           A("D07", "8", "duplicate suppliers: $363k a year", "$362,950.00")],
              next_event="Second sample of supplier records by the owner of the supplier master, and a measured cost per duplicate",
              next_event_owner="owner of the supplier master (not yet named)"),
        Claim("EV-C01", "A quarter less engineer time on inventory questions by 31 March 2027", "947.5 hours a year", "engineer hours a year",
              "Elena Vasquez", "data office", "programme",
              appearances=[A("D09", "1", "a quarter less: 947.5 hours a year, $90,012.50 of capacity", "947.5 hours"),
                           A("D10", "2", "target: a quarter fewer engineer hours on inventory questions by 31 March", "947.5 hours"),
                           A("D11", "1", "C01 target 947.5 hours a year by 31 March 2027", "947.5 hours")],
              next_event="Shadow run with the DPE-ASK queue as the counter; first monthly reading end of January 2027",
              next_event_owner="Ravi Sundaram"),
    ]


RECORDS = (
    Record("R-REV", "Halden revenue", "$6.4B", (("D02", "1"), ("D07", "3"), ("D03", "2"))),
    Record("R-USERS", "Copilot available to about 600 people", "600", (("D06", "1"), ("D03", "31"))),
    Record("R-4PCT", "Catalogue assets with any description", "4%", (("D01", "1"), ("D02", "1"), ("D04", "1"), ("D11", "1"))),
    Record("R-GAP", "Gap between the two inventory figures, fully reconciled", "$55,533,473.46", (("D04", "1"),)),
    Record("R-400Q", "Copilot questions a week (log)", "400", (("D07", "6"), ("D10", "2"))),
    Record("R-DPE", "DPE-ASK inventory questions, Dec 2025 to Nov 2026", "1,326", (("D09", "1"), ("D11", "1"))),
    Record("R-BASE", "Ordinary-month engineer hours on inventory questions (median)", "265.8", (("D09", "1"), ("D10", "2"), ("D11", "1"))),
    Record("R-PIPES", "Pipelines feeding the warehouse", "2,400", (("D01", "1"), ("D02", "2"), ("D03", "33"))),
    Record("R-INST", "ERP instances", "40", (("D01", "1"), ("D02", "1"), ("D07", "3"))),
    Record("R-OWNERS", "Board-chain tables without a named owner", "0 of 7", (("D11", "1"),)),
    Record("R-DUP7", "Duplicate supplier records in a sample of 100", "7", (("D05", "1"),)),
)


def ledger_at(as_of: str, with_events: bool = True) -> dict[str, Claim]:
    """The full ledger with every event up to and including ``as_of`` applied, in date order."""
    led = {c.claim_id: c for c in _claims()}
    if with_events:
        for cid, e in sorted(EVENTS, key=lambda t: (t[1].date, t[0])):
            if e.date <= as_of:
                apply(led[cid], e)
    return led


# ---------------------------------------------------------------------------
# 3. The eleven-instance test (Worked scenario, seeded)
# ---------------------------------------------------------------------------
SEED = 20261028
INSTANCES = ("HAL-ERP-02", "HAL-ERP-05", "HAL-ERP-07", "HAL-ERP-09", "HAL-ERP-12", "HAL-ERP-14",
             "HAL-ERP-16", "HAL-ERP-19", "HAL-ERP-20", "HAL-ERP-23", "HAL-ERP-24")
ASSETS_PER_INSTANCE = 12
# Asset classes: what makes an asset easy or hard to populate. Means in person-hours, per asset (Worked scenario inputs).
CLASSES = {
    "clean": dict(label="Clean SQL, self-evident columns", n=70, manual=3.0,
                  review=0.70, correct=0.10, resolve=0.00, residual=0.00, fields=14, populated=0.86),
    "dynamic": dict(label="Stored procedures with dynamic SQL", n=22, manual=6.0,
                    review=0.55, correct=0.15, resolve=0.00, residual=3.60, fields=16, populated=0.44),
    "cross_plant": dict(label="Columns whose meaning differs by plant", n=30, manual=4.0,
                        review=0.95, correct=0.35, resolve=1.25, residual=0.00, fields=15, populated=0.80),
    "opaque": dict(label="Opaque legacy names", n=10, manual=5.0,
                   review=0.80, correct=0.00, resolve=0.00, residual=4.00, fields=12, populated=0.58),
}
ACTIVITIES = ("review", "correct", "resolve", "residual")
ACTIVITY_LABEL = {"review": "Reviewing harvested descriptions", "correct": "Correcting lineage edges",
                  "resolve": "Resolving definitions that differ across plants",
                  "residual": "Work the tool could not do (unresolved lineage, rewrites)"}
REFERENCE_WAREHOUSE = dict(assets=312, fields=4_368, populated=3_494, scored_by="Latticework Data",
                           record="Latticework reference-warehouse report, 11 December 2026")


def _class_plan() -> list[str]:
    """Deterministic class for each of the 132 assets (12 per instance)."""
    order = (["dynamic"] * 2 + ["cross_plant"] * 3 + ["opaque"] * 1 + ["clean"] * 6)
    plan: list[str] = []
    for i, _ in enumerate(INSTANCES):
        cls = list(order)
        if i == 0:                      # HAL-ERP-02 has no opaque legacy tables
            cls[5] = "clean"
        if i in (3, 7, 10):             # three instances have two cross-plant assets, not three
            cls[4] = "clean"
        plan.extend(cls)
    return plan


@dataclass(frozen=True)
class TestAsset:
    asset_id: str
    instance: str
    cls: str
    arm: str                       # manual | tool
    hours: float                   # total person-hours to an approved description and parsed or verified lineage
    parts: dict                    # tool arm: hours by activity
    fields: int
    populated: int                 # tool arm: fields the tool filled without anyone typing


def test_assets(seed: int = SEED) -> list[TestAsset]:
    rng = random.Random(seed)
    plan = _class_plan()
    counts = {c: plan.count(c) for c in CLASSES}
    assert counts == {c: CLASSES[c]["n"] for c in CLASSES}, counts
    # Matched split: within each class, half the assets by hand and half with the tool (seeded shuffle).
    idx_by_class: dict[str, list[int]] = {c: [i for i, k in enumerate(plan) if k == c] for c in CLASSES}
    arm_of: dict[int, str] = {}
    for c, idx in idx_by_class.items():
        shuffled = idx[:]
        rng.shuffle(shuffled)
        for j, i in enumerate(shuffled):
            arm_of[i] = "manual" if j % 2 == 0 else "tool"
    out = []
    for i, c in enumerate(plan):
        p = CLASSES[c]
        inst = INSTANCES[i // ASSETS_PER_INSTANCE]
        noise = lambda: rng.lognormvariate(0, 0.18) / 1.0163  # mean-one multiplicative noise  # noqa: E731
        if arm_of[i] == "manual":
            out.append(TestAsset(f"T{i+1:03d}", inst, c, "manual", round(p["manual"] * noise(), 2), {}, p["fields"], 0))
        else:
            parts = {a: round(p[a] * noise(), 2) if p[a] else 0.0 for a in ACTIVITIES}
            populated = sum(1 for _ in range(p["fields"]) if rng.random() < p["populated"])
            out.append(TestAsset(f"T{i+1:03d}", inst, c, "tool", round(sum(parts.values()), 2), parts, p["fields"], populated))
    return out


def _arm_means(assets: list[TestAsset]) -> dict:
    m: dict[str, dict] = {}
    for c in CLASSES:
        man = [a.hours for a in assets if a.cls == c and a.arm == "manual"]
        tool = [a for a in assets if a.cls == c and a.arm == "tool"]
        m[c] = dict(n=CLASSES[c]["n"], manual_mean=sum(man) / len(man), tool_mean=sum(a.hours for a in tool) / len(tool),
                    parts={k: sum(a.parts[k] for a in tool) / len(tool) for k in ACTIVITIES})
    return m


def effort_reduction(assets: list[TestAsset], count_review: bool = True) -> float:
    """Stratified estimate over the 132 assets: 1 - (tool hours / manual hours), class means weighted by class size.
    With ``count_review=False`` only the work the tool could not do is counted, which is how the vendor's
    reference report counted (review, correction and resolution left out)."""
    m = _arm_means(assets)
    manual = sum(v["n"] * v["manual_mean"] for v in m.values())
    if count_review:
        tool = sum(v["n"] * v["tool_mean"] for v in m.values())
    else:
        tool = sum(v["n"] * v["parts"]["residual"] for v in m.values())
    return 1 - tool / manual


def field_population_share(assets: list[TestAsset]) -> float:
    tool = [a for a in assets if a.arm == "tool"]
    return sum(a.populated for a in tool) / sum(a.fields for a in tool)


def bootstrap_interval(assets: list[TestAsset], reps: int = 2000, seed: int = SEED) -> tuple[float, float]:
    """Percentile interval for the stratified effort reduction, resampling assets within class and arm."""
    rng = random.Random(seed + 7)
    groups: dict[tuple[str, str], list[TestAsset]] = {}
    for a in assets:
        groups.setdefault((a.cls, a.arm), []).append(a)
    vals = []
    for _ in range(reps):
        sample = []
        for g in groups.values():
            sample.extend(rng.choice(g) for _ in g)
        vals.append(effort_reduction(sample))
    vals.sort()
    return vals[int(0.025 * reps)], vals[int(0.975 * reps) - 1]


def test_summary(seed: int = SEED) -> dict:
    assets = test_assets(seed)
    m = _arm_means(assets)
    manual_total = sum(v["n"] * v["manual_mean"] for v in m.values())
    tool_total = sum(v["n"] * v["tool_mean"] for v in m.values())
    lo, hi = bootstrap_interval(assets)
    by_class = []
    for c, v in m.items():
        by_class.append(dict(cls=c, label=CLASSES[c]["label"], n=v["n"],
                             manual_mean_h=round(v["manual_mean"], 2), tool_mean_h=round(v["tool_mean"], 2),
                             reduction=round(1 - v["tool_mean"] / v["manual_mean"], 4),
                             parts_mean_h={k: round(x, 2) for k, x in v["parts"].items()},
                             manual_total_h=round(v["n"] * v["manual_mean"], 1), tool_total_h=round(v["n"] * v["tool_mean"], 1)))
    tool_parts_total = {k: round(sum(v["n"] * v["parts"][k] for v in m.values()), 1) for k in ACTIVITIES}
    hours_logged = round(sum(a.hours for a in assets), 1)
    return {
        "design": dict(instances=len(INSTANCES), assets=len(assets), per_arm=len(assets) // 2,
                       chosen_by="Ravi Sundaram and Walt Brubaker", scored_by="Teresa Lund (descriptions) and two Data Platform engineers (lineage)",
                       key_before_run=True, window="14 to 22 December 2026",
                       unit="net reduction in person-hours to bring an asset to an approved description and parsed or verified lineage"),
        "by_class": by_class,
        "projected_manual_hours_132": round(manual_total, 1),
        "projected_tool_hours_132": round(tool_total, 1),
        "tool_hours_by_activity_132": tool_parts_total,
        "hours_logged_in_test": hours_logged,
        "effort_reduction": round(effort_reduction(assets), 4),
        "effort_reduction_pct": round(100 * effort_reduction(assets), 1),
        "interval_95_bootstrap": [round(lo, 4), round(hi, 4)],
        "counted_the_vendor_way": round(effort_reduction(assets, count_review=False), 4),
        "field_population_share_halden": round(field_population_share(assets), 4),
        "field_population_share_reference": round(REFERENCE_WAREHOUSE["populated"] / REFERENCE_WAREHOUSE["fields"], 4),
        "share_of_tool_hours_review_correct_resolve": round(
            (tool_parts_total["review"] + tool_parts_total["correct"] + tool_parts_total["resolve"]) / sum(tool_parts_total.values()), 4),
    }


# ---------------------------------------------------------------------------
# 4. The events of the quarter (Worked scenario)
# ---------------------------------------------------------------------------
def _test_value() -> str:
    return f"{round(100 * effort_reduction(test_assets()))}%"


def _events() -> list[tuple[str, Event]]:
    E = Event
    ref = REFERENCE_WAREHOUSE
    ref_share = f"{round(100 * ref['populated'] / ref['fields'])}%"
    ev: list[tuple[str, Event]] = []
    for c in _claims():
        first = DOC[c.appearances[0].doc]
        ev.append((c.claim_id, E(first.date, "assertion", f"{first.title}, p. {c.appearances[0].page}", first.author,
                                 note="first appearance recorded as Claimed")))
    ev += [
        ("LW-95", E("2026-11-17", "demonstration", "Metadata Assist session, the Anvil, 17 November 2026", "Greg Pilling",
                       note="a demo on Halden datasets; not scored against a key")),
        ("LW-80", E("2026-12-11", "demonstration", ref["record"], "Latticework Data", site="Latticework's reference warehouse",
                    scored_by=ref["scored_by"], value=ref_share, unit="share of catalogue fields filled without anyone typing")),
        ("LW-95", E("2026-12-11", "demonstration", ref["record"], "Latticework Data", site="Latticework's reference warehouse",
                    scored_by=ref["scored_by"], value="95%", unit="descriptions judged accurate by Latticework's reviewers")),
        ("LW-80", E("2026-12-23", "test", "Eleven-instance test log, 14 to 22 December 2026 (Data Office)", "Elena Vasquez",
                    site=HOME, data_owner_chose_sample=True, scored_by="Teresa Lund and Data Platform Engineering",
                    scorer_independent_of_seller=True, key_before_run=True, value=_test_value(),
                    unit="net reduction in person-hours to an approved description and parsed or verified lineage",
                    note="the fall: 80% on the vendor's data and unit, 47% on Halden's")),
        ("LW-COV", E("2026-12-15", "test", "Latticework status report, week 49 (the vendor's own count of drafts)", "Latticework Data",
                     site=HOME, data_owner_chose_sample=True, scored_by="Latticework Data", scorer_independent_of_seller=False,
                     key_before_run=False, note="recount by the seller's own report: refused as a test")),
    ]
    return ev


EVENTS = _events()


def quarter_events(start: str = "2026-10-01", end: str = "2026-12-31") -> list[dict]:
    led = {c.claim_id: c for c in _claims()}
    rows = []
    for cid, e in sorted(EVENTS, key=lambda t: (t[1].date, t[0])):
        m = apply(led[cid], e)
        if start <= e.date <= end and e.kind != "assertion":
            rows.append(dict(date=e.date, claim=cid, kind=e.kind, from_status=m.from_status, to_status=m.to_status,
                             direction=m.direction, accepted=m.accepted, value_before=m.value_before, value_after=m.value_after,
                             record=e.record, reasons=m.reasons))
    return rows


# ---------------------------------------------------------------------------
# 5. The claim audit and Dorothy's page
# ---------------------------------------------------------------------------
def audit(ledger: dict[str, Claim]) -> dict[str, list[str]]:
    """Problems per claim. A clean ledger returns empty lists."""
    out: dict[str, list[str]] = {}
    for cid, c in ledger.items():
        p: list[str] = []
        if not c.unit_as_stated and not c.current_unit:
            p.append("unit not stated: what is the number a number of?")
        wordings = {a.wording for a in c.appearances}
        if len(c.appearances) > 1 and len(wordings) > 1:
            p.append(f"reworded across {len(c.appearances)} appearances in {len({a.doc for a in c.appearances})} documents")
        for m in c.moves:
            if not m.accepted:
                p.append(f"event refused on {m.date}: " + "; ".join(m.reasons))
            elif m.direction == "none" and m.reasons:
                p.append(f"event on {m.date} did not move it: " + "; ".join(m.reasons))
        if c.site_override:
            p.append(f"presented as {c.status!r} but measured at {c.site_override}: cap at 'Demonstrated on vendor data'")
        if not c.next_event or c.next_event_owner in ("", "nobody"):
            p.append("no event at Halden can move it")
        if c.money and c.evidence_grade and c.evidence_grade > 2 and rank(c.status) < rank("Tested on our metadata and lineage"):
            p.append(f"money line at grade {c.evidence_grade}: may be shown, not added to a headline")
        out[cid] = p
    return out


def inject_foreign_measurement(ledger: dict[str, Claim]) -> dict[str, Claim]:
    """Failure injection: the business case carries a steward-review time measured in production at another
    Latticework customer, presented as if measured at Halden."""
    led = dict(ledger)
    c = Claim("BC-6MIN", "Stewards review a harvested asset in six minutes (measured in production)", "6 minutes",
              "minutes of steward review per asset", "Office of the COO", "sponsor", "tool",
              appearances=[Appearance("D02", "2", "steward review averages six minutes an asset (measured in production)", "6 minutes")],
              status="Measured in production",
              next_event="Time steward review in the shadow run", next_event_owner="Teresa Lund")
    c.site_override = "a Latticework customer (a food manufacturer), per the vendor's case study"
    led[c.claim_id] = c
    return led


def downgrade_foreign(ledger: dict[str, Claim]) -> dict[str, Claim]:
    """Apply the rule: a measurement on someone else's data caps at Demonstrated on vendor data."""
    led = dict(ledger)
    for cid, c in led.items():
        site = c.site_override
        if site and rank(c.status) > rank("Demonstrated on vendor data"):
            c2 = replace(c)
            c2.moves = list(c.moves)
            e = Event("2026-12-28", "withdrawal", "Claim audit: case study shows the measurement was at another customer",
                      "Elena Vasquez", to_status="Demonstrated on vendor data")
            apply(c2, e)
            c2.site_override = None
            c2.next_event = c.next_event
            led[cid] = c2
    return led


def status_counts(ledger: dict[str, Claim]) -> dict[str, int]:
    counts = {s: 0 for s in STATUSES}
    for c in ledger.values():
        counts[c.status] += 1
    return counts


def board_page(ledger: dict[str, Claim]) -> list[dict]:
    """Dorothy's page: every claim that appeared in a paper the board was given, with who gave it and its status."""
    rows = []
    for cid, c in ledger.items():
        board_docs = [a for a in c.appearances if DOC[a.doc].to_board]
        if not board_docs:
            continue
        rows.append(dict(claim=cid, as_given=board_docs[0].wording, given_by=c.given_by, first_board_paper=DOC[board_docs[0].doc].title,
                         status=c.status, value_now=c.current_value, unit_now=c.current_unit or "not stated",
                         grade=c.evidence_grade, next_event=c.next_event, owner=c.next_event_owner))
    order = {"LW-80": 0}
    rows.sort(key=lambda r: (order.get(r["claim"], 1), -rank(r["status"]), r["claim"]))
    return rows


def claim_audit(ledger: dict[str, Claim]) -> dict:
    appearances = sum(len(c.appearances) for c in ledger.values())
    rec_app = sum(len(r.appearances) for r in RECORDS)
    reworded = [cid for cid, c in ledger.items() if len({a.wording for a in c.appearances}) > 1]
    docs_with_claims = {a.doc for c in ledger.values() for a in c.appearances}
    by_party: dict[str, int] = {}
    for c in ledger.values():
        by_party[c.party] = by_party.get(c.party, 0) + 1
    data_office_claimed = [cid for cid, c in ledger.items() if c.party == "data office" and c.status == "Claimed"]
    return dict(documents=len(DOCUMENTS), documents_with_claims=len(docs_with_claims),
                documents_to_board=sum(1 for d in DOCUMENTS if d.to_board),
                numbers_found=appearances + rec_app, claim_appearances=appearances, record_appearances=rec_app,
                distinct_claims=len(ledger), distinct_records=len(RECORDS), reworded_claims=reworded,
                claims_by_party=by_party, data_office_claims_still_claimed=data_office_claimed,
                most_repeated=max(ledger.values(), key=lambda c: len(c.appearances)).claim_id)


def chain_of(claim: Claim) -> list[dict]:
    """The provenance chain of one claim through Halden's own papers, oldest first."""
    rows = []
    for a in sorted(claim.appearances, key=lambda a: DOC[a.doc].date):
        d = DOC[a.doc]
        rows.append(dict(date=d.date, doc=d.title, page=a.page, author=d.author, to_board=d.to_board, wording=a.wording))
    return rows


def to_csv(ledger: dict[str, Claim]) -> str:
    """The ledger as CSV (open in any spreadsheet; save as claim-status-ledger.xlsx if you need that format)."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["claim_id", "claim", "value_now", "unit_now", "given_by", "party", "status", "evidence_grade_if_money",
                "first_document", "appearances", "next_event", "next_event_owner", "last_event"])
    for cid, c in ledger.items():
        acc = [m for m in c.moves if m.accepted]
        w.writerow([cid, c.text, c.current_value, c.current_unit or "", c.given_by, c.party, c.status,
                    c.evidence_grade or "", DOC[c.appearances[0].doc].title, len(c.appearances), c.next_event,
                    c.next_event_owner, (acc[-1].record if acc else "")])
    return buf.getvalue()


def three_questions(claim: Claim) -> dict:
    """For the Decision-Maker: of what, on whose data, and what event would move it."""
    return {"of_what": claim.current_unit or "not stated",
            "on_whose_data": ("Halden's" if rank(claim.status) >= rank("Tested on our metadata and lineage") else
                              ("the vendor's" if claim.status == "Demonstrated on vendor data" else "nobody's yet")),
            "next_event": claim.next_event or "none named"}


def run_chapter() -> dict:
    before = ledger_at("2026-12-10")
    after = ledger_at("2026-12-31")
    t = test_summary()
    injected = inject_foreign_measurement(after)
    lw = after["LW-80"]
    return {
        "note": "Worked scenario. Halden's documents, claims and the eleven-instance test are fictional and seeded; no model is called.",
        "statuses": list(STATUSES),
        "claim_audit": claim_audit(after),
        "status_counts_10_dec": status_counts(before),
        "status_counts_31_dec": status_counts(after),
        "lw80_chain": chain_of(lw),
        "lw80_moves": [dict(date=m.date, from_status=m.from_status, to_status=m.to_status, direction=m.direction,
                            value_before=m.value_before, value_after=m.value_after, record=m.record) for m in lw.moves if m.accepted],
        "lw80_now": dict(status=lw.status, value=lw.current_value, unit=lw.current_unit, three_questions=three_questions(lw)),
        "test": t,
        "quarter_events": quarter_events(),
        "board_page": board_page(after),
        "audit_problem_counts": {cid: len(p) for cid, p in audit(after).items()},
        "audit": audit(after),
        "injection": {"flag": audit(injected)["BC-6MIN"],
                      "after_downgrade": downgrade_foreign(injected)["BC-6MIN"].status},
        "scoreboard": {
            "vendor_effort_claim": f"80% Claimed (Ch 1) -> {lw.current_value} {lw.status}",
            "claims_on_ledger": len(after), "claims_on_board_page": len(board_page(after)),
            "claims_by_status": status_counts(after),
            "claims_tested_on_halden_or_better": sum(1 for c in after.values() if rank(c.status) >= 2),
        },
    }
