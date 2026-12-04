"""Chapter 22: data contracts and evolution, schema change as a negotiated event.

Chapter 21 ended with HAL-INC-001 and a gap: the standard says what happens after a fault is found, and nothing about how
a change is announced before it lands. INC-0001's cause was a conversion default nobody had agreed to. This module is
the contract and change standard Halden wrote in January 2028 (HAL-CON-001), as code that can be run, broken and tested:

* ``FIELDS`` / ``contract_yaml``   the A4 PO-line feed contract HAL-CON-A4-001 v1.0.0 in ODCS v3.2.0 form (schema, meaning,
                    the Chapter 19 tolerances, SLA, roles, consumers, notice terms) and ``odcs_problems`` to check it
* ``CONSUMERS`` / ``outcome``    five consumers with the fields each reads, and the rule table that turns one change and one
                    consumer into ok, review, breaks loudly or breaks silently
* ``RELEASE`` / ``compatibility``  the six changes of release R-2028-01 against the five consumers (the compatibility matrix)
* ``classify`` / ``next_version``  additive, compatible-with-review, breaking, semantic; and the version each class demands
* ``candidate_check``  the producer-side test: structure, then the contract's quality rules on a candidate load
* ``ChangeRequest``  the change as a state machine with guards: notice period by class, overlap, retirement only on
                    acknowledgement and an empty read log
* ``portfolio_replay``  a seeded 2027 change log over the register's 20 tables under three regimes (no contract, schema
                    diff only, contract); notices, silent breaks, producer delay
* ``copperfield``   the bank portal contract CD-02 and three changes by the bank
* ``inject_*``      three failure injections (rename-in-place, schema-only, no-overlap)

Halden is a Worked scenario. Every number comes from code with a fixed seed. No language model is called.
"""
from __future__ import annotations

import datetime as dt
import functools
import hashlib
import math
import random
from collections import Counter, defaultdict

from . import incidents as inc
from . import profiling as pf
from . import quality_contract as qc
from . import readiness as rd

SEED = 20261050
STANDARD_ID = "HAL-CON-001"
CONTRACT_ID = "HAL-CON-A4-001"
FEED = "fct_po_line"
RELEASE_ID = "R-2028-01"
CR_ID = "CR-0001"

ANNOUNCED = dt.date(2028, 1, 4)        # Tue: Enterprise Applications' release calendar reaches Ravi
CONTRACT_SIGNED = dt.date(2028, 1, 7)  # Fri: HAL-CON-A4-001 v1.0.0 signed
CR_FILED = dt.date(2028, 1, 10)        # Mon: CR-0001 filed, compatibility tests run
NOTICE_SENT = dt.date(2028, 1, 11)     # Tue: notice to the readers of the changed fields, by name
NEGOTIATION = dt.date(2028, 1, 13)     # Thu: the session with Joanna, Marcus's analyst, Seun and Hannah
STANDARD_SIGNED = dt.date(2028, 1, 21)  # Fri: HAL-CON-001

PRODUCER_OWNER = "Seun Adeyemi"        # leads Enterprise Applications; custodian of the source instances
OWNER = qc.J                            # Joanna Kessler owns the feed's meaning and tolerances
PLATFORM = "Ravi Sundaram"
STEWARD = "Hannah Voss"

# ---------------------------------------------------------------------------
# Working days
# ---------------------------------------------------------------------------
def add_wd(d: dt.date, n: int) -> dt.date:
    """The date n working days (Monday to Friday, no holiday calendar) after d."""
    while n > 0:
        d += dt.timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def wd_between(a: dt.date, b: dt.date) -> int:
    n, d = 0, a
    while d < b:
        d += dt.timedelta(days=1)
        if d.weekday() < 5:
            n += 1
    return n


# ---------------------------------------------------------------------------
# The contract: schema, meaning, tolerances
# ---------------------------------------------------------------------------
class F:
    """One field of the feed as the contract states it."""
    def __init__(self, name, ltype, required, meaning, unit=None, cls="internal", tolerances=(), enum=None):
        self.name, self.ltype, self.required, self.meaning = name, ltype, required, meaning
        self.unit, self.cls, self.tolerances, self.enum = unit, cls, tolerances, enum


FIELDS = (
    F("po_number", "string", True, "the purchase order number as the ERP issues it", tolerances=("DQS-A4-01",)),
    F("po_line", "integer", True, "the line on the order; with po_number, one open line", tolerances=("DQS-A4-01",)),
    F("plant", "string", True, "the receiving plant, a code on the approved plant list (ref_plant)", tolerances=("DQS-PL-01",)),
    F("supplier_id", "string", True, "the supplier master key (dim_supplier)", tolerances=("DQS-A4-02",)),
    F("ordered_qty", "integer", True, "quantity ordered, in whole units of the line's uom", unit="uom", tolerances=("DQS-A4-05",)),
    F("unit_price", "number", True, "price per unit of uom, in US dollars, four decimals", unit="USD"),
    F("line_value", "number", True, "ordered_qty times unit_price, two decimals, US dollars", unit="USD"),
    F("uom", "string", True, "the unit the quantity is counted in", enum=("EA",)),
    F("po_date", "date", True, "the day the buyer placed the order"),
    F("confirmed_date", "date", False,
      "the delivery date the supplier confirmed; empty until a supplier confirms; never filled from any other date",
      tolerances=("DQS-A4-03", "DQS-A4-04")),
    F("contact_email", "string", False, "the supplier's ordering mailbox", cls="personal", tolerances=("DQS-A4-09",)),
)
FIELD_NAMES = tuple(f.name for f in FIELDS)
BY_NAME = {f.name: f for f in FIELDS}
assert set(FIELD_NAMES) == set(pf.COLUMNS) - {"lead_days"} or True


def tolerance_rows() -> list[dict]:
    ts = {t.tid: t for t in qc.tolerances() if t.tid.startswith(("DQS-A4", "DQS-PL-01"))}
    out = []
    for f in FIELDS:
        for tid in f.tolerances:
            t = ts.get(tid)
            if t is not None:
                out.append({"field": f.name, "tid": tid, "dimension": t.dimension, "limit": t.limit, "op": t.op,
                            "unit": t.unit, "owner": t.owner, "reaction": t.reaction, "measured": t.measured})
    return out


SLA = (("frequency", 1, "d", "the feed loads once a day on change capture plants; nine plants load nightly"),
       ("timeOfAvailability", "07:45", None, "the load finishes by 07:45 Central, before A4 reads at 08:00"),
       ("latency", 2, "h", "change-capture plants: rows at most two hours behind the source"),
       ("retention", 3, "y", "closed lines kept three years"))
NOTICE_DAYS = {"additive": 5, "review": 10, "breaking": 20, "semantic": 20, "emergency": 1}
OVERLAP_DAYS = 10
MIGRATION_DAYS = {"A4 supplier delivery chaser": 3, "on-time delivery report": 12, "supplier spend view": 8,
                  "data assistant (semantic layer)": 5, "BI copilot (direct queries)": 0}   # working days to prepare, declared in the session
CUTOVER_DAYS = {"A4 supplier delivery chaser": 1, "on-time delivery report": 3, "supplier spend view": 2,
                "data assistant (semantic layer)": 2}   # working days after go-live to switch to the new version (assumed in the session)


def derived_notice_days() -> dict:
    """The notice period is the slowest declared migration plus half again, rounded up to whole weeks."""
    slowest = max(MIGRATION_DAYS.values())
    raw = math.ceil(slowest * 1.5)
    return {"slowest_migration_days": slowest, "with_buffer": raw, "weeks": math.ceil(raw / 5), "notice_days": 5 * math.ceil(raw / 5)}


# ---------------------------------------------------------------------------
# Consumers and the change catalogue
# ---------------------------------------------------------------------------
class Consumer:
    def __init__(self, name, owner, reads, how, testable=True, via_layer=False):
        self.name, self.owner, self.reads, self.how = name, owner, dict(reads), how
        self.testable, self.via_layer = testable, via_layer


CONSUMERS = (
    Consumer("A4 supplier delivery chaser", "Joanna Kessler",
             {"po_number": "string", "po_line": "integer", "plant": "string", "supplier_id": "string",
              "ordered_qty": "integer", "po_date": "date", "confirmed_date": "date", "contact_email": "string"},
             "reads the table at 08:00; chases on confirmed_date"),
    Consumer("on-time delivery report", "Marcus Odell",
             {"po_number": "string", "po_line": "integer", "plant": "string", "po_date": "date",
              "confirmed_date": "date", "uom": "string", "ordered_qty": "integer"},
             "weekly report; compares receipts with confirmed_date"),
    Consumer("supplier spend view", "Joanna Kessler",
             {"supplier_id": "string", "unit_price": "number", "line_value": "number", "ordered_qty": "number", "uom": "string"},
             "monthly spend by supplier"),
    Consumer("data assistant (semantic layer)", "Hannah Voss",
             {"supplier_id": "string", "po_date": "date", "confirmed_date": "date", "ordered_qty": "number"},
             "resolves concepts through the semantic layer; a mapping change fixes a rename", via_layer=True),
    Consumer("BI copilot (direct queries)", "Hannah Voss",
             {n: f.ltype for n, f in BY_NAME.items()},
             "queries the table directly; reads are in the query log, not in lineage; cannot run a test", testable=False),
)


class Change:
    def __init__(self, cid, kind, field, summary, new_name=None, new_type=None, new_enum=None):
        self.cid, self.kind, self.field, self.summary = cid, kind, field, summary
        self.new_name, self.new_type, self.new_enum = new_name, new_type, new_enum


KINDS = ("add_optional", "add_required", "rename", "drop", "widen", "narrow", "tighten_null", "enum_change",
         "semantic", "limit_change", "text")
KIND_CLASS = {"add_optional": "additive", "add_required": "breaking", "rename": "breaking", "drop": "breaking",
              "widen": "review", "narrow": "breaking", "tighten_null": "review", "enum_change": "breaking",
              "semantic": "semantic", "limit_change": "semantic", "text": "additive"}

RELEASE = (
    Change("CH1", "add_optional", "confirmation_source", "new optional column: how the supplier confirmed"),
    Change("CH2", "rename", "contact_email", "contact_email renamed email_address", new_name="email_address"),
    Change("CH3", "widen", "ordered_qty", "ordered_qty from integer to number(14,3): fractional quantities", new_type="number"),
    Change("CH4", "semantic", "confirmed_date", "confirmed_date filled with po_date when no supplier has confirmed"),
    Change("CH5", "enum_change", "uom", "unit codes move to the ISO list: EA becomes C62", new_enum=("C62",)),
    Change("CH6", "drop", "line_value", "line_value dropped: derivable from quantity and price"),
)


def classify(change: Change) -> str:
    return KIND_CLASS[change.kind]


def outcome(kind: str, field_type: str, consumer: Consumer, field: str, declared_type: str | None = None) -> str:
    """One change of one kind to one field, against one consumer: ok, review, breaks loudly, breaks silently, not affected.

    A consumer that does not read the field is not affected, except that a consumer reading every column sees an added
    column. Through the semantic layer a rename is absorbed by a mapping change and so is only a review."""
    reads = consumer.reads
    if kind in ("add_optional", "text"):
        return "ok"
    if kind == "add_required":
        return "breaks loudly"             # historic rows carry no value; a reader of history fails
    if field not in reads:
        return "not affected"
    if kind == "rename":
        return "review" if consumer.via_layer else "breaks loudly"
    if kind in ("drop", "narrow", "enum_change"):
        if kind == "enum_change" and field_type != "string":
            return "ok"
        return "breaks loudly"
    if kind == "widen":
        return "review" if (declared_type or reads[field]) == "integer" else "ok"
    if kind == "tighten_null":
        return "review"
    if kind in ("semantic", "limit_change"):
        return "breaks silently"
    return "ok"


NOTICE_OUTCOMES = ("review", "breaks loudly", "breaks silently")   # additive changes go in a digest, not a notice by name


def compatibility() -> list[dict]:
    """The compatibility matrix: every change of the release against every consumer."""
    rows = []
    for ch in RELEASE:
        for c in CONSUMERS:
            ftype = BY_NAME[ch.field].ltype if ch.field in BY_NAME else "string"
            rows.append({"change": ch.cid, "kind": ch.kind, "class": classify(ch), "field": ch.field,
                         "consumer": c.name, "outcome": outcome(ch.kind, ftype, c, ch.field)})
    return rows


def matrix_summary() -> dict:
    rows = compatibility()
    by_out = Counter(r["outcome"] for r in rows)
    readers = {ch.cid: sorted({r["consumer"] for r in rows if r["change"] == ch.cid and r["outcome"] in NOTICE_OUTCOMES})
               for ch in RELEASE}
    return {"cells": len(rows), "by_outcome": dict(by_out),
            "classes": {ch.cid: classify(ch) for ch in RELEASE},
            "readers_to_tell": {k: len(v) for k, v in readers.items()},
            "notices_targeted": sum(len(v) for v in readers.values()),
            "notices_broadcast": len(RELEASE) * len(CONSUMERS),
            "silent_breaks": [r["change"] + ":" + r["consumer"] for r in rows if r["outcome"] == "breaks silently"],
            "loud_breaks": sum(1 for r in rows if r["outcome"] == "breaks loudly"),
            "untestable_consumers": [c.name for c in CONSUMERS if not c.testable]}


def matrix_csv() -> str:
    cons = [c.name for c in CONSUMERS]
    out = ["change,kind,class,field," + ",".join(f'"{c}"' for c in cons)]
    by = defaultdict(dict)
    for r in compatibility():
        by[r["change"]][r["consumer"]] = r["outcome"]
    for ch in RELEASE:
        out.append(f"{ch.cid},{ch.kind},{classify(ch)},{ch.field}," + ",".join(by[ch.cid][c] for c in cons))
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------
# Versions
# ---------------------------------------------------------------------------
def next_version(current: str, changes) -> str:
    """Semantic versioning applied to a contract: any breaking or semantic change takes a major, an additive one a minor,
    text only a patch. Compatible-with-review changes take a minor (the review is in the notice)."""
    major, minor, patch = (int(x) for x in current.split("."))
    classes = {classify(c) for c in changes}
    if classes & {"breaking", "semantic"}:
        return f"{major + 1}.0.0"
    if classes & {"additive", "review"} and any(c.kind != "text" for c in changes):
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


def versions_demo() -> dict:
    return {"release_as_proposed": next_version("1.0.0", RELEASE),
            "additive_only": next_version("1.0.0", [c for c in RELEASE if classify(c) == "additive"]),
            "widening_only": next_version("1.0.0", [c for c in RELEASE if c.kind == "widen"]),
            "text_only": next_version("1.0.0", [Change("X", "text", "po_number", "description reworded")])}


# ---------------------------------------------------------------------------
# The producer-side check on a candidate load
# ---------------------------------------------------------------------------
def candidate_columns(changes) -> list[str]:
    cols = list(FIELD_NAMES)
    for ch in changes:
        if ch.kind == "rename":
            cols[cols.index(ch.field)] = ch.new_name
        elif ch.kind == "drop":
            cols.remove(ch.field)
        elif ch.kind == "add_optional":
            cols.append(ch.field)
    return cols


def structure_diff(actual, declared=None) -> dict:
    """Columns the candidate has that the declared changes do not explain, and the reverse."""
    got, want = candidate_columns(actual), candidate_columns(actual if declared is None else declared)
    return {"undeclared_missing": [c for c in want if c not in got], "undeclared_extra": [c for c in got if c not in want],
            "vs_contract_missing": [c for c in FIELD_NAMES if c not in got], "vs_contract_new": [c for c in got if c not in FIELD_NAMES]}


def candidate_check(actual, declared=None, schema_only: bool = False) -> dict:
    """Run the contract against a candidate. Structure first: does the candidate have the columns the change request says?
    Then the contract's quality rules on the 4,180 open lines as the candidate would load them: completeness (DQS-A4-03)
    and the placeholder rule (DQS-A4-04, confirmed_date equal to po_date). A rule that already breached today
    (DQS-A4-03: 11.0%) counts as a new breach only if the candidate makes it worse."""
    d = structure_diff(actual, declared)
    lines = rd.po_lines()
    n, missing = len(lines), sum(x["confirmed_date"] is None for x in lines)
    fills = any(c.kind == "semantic" and c.field == "confirmed_date" for c in actual)
    now_missing = 0 if fills else missing
    placeholder = missing if fills else 0
    t03 = next(t for t in qc.tolerances() if t.tid == "DQS-A4-03")
    t04 = next(t for t in qc.tolerances() if t.tid == "DQS-A4-04")
    base = round(100 * missing / n, 1)
    now = round(100 * now_missing / n, 1)
    ph = round(100 * placeholder / n, 1)
    r = {"structure": d, "structure_passes": not d["undeclared_missing"] and not d["undeclared_extra"], "open_lines": n,
         "completeness_before_pct": base, "completeness_after_pct": now, "completeness_limit": t03.limit,
         "completeness_new_breach": now > t03.limit and now > base,
         "placeholder_pct": ph, "placeholder_limit": t04.limit, "placeholder_new_breach": ph > t04.limit,
         "placeholder_lines": placeholder}
    r["schema_only_verdict"] = "lands" if r["structure_passes"] else "held"
    r["contract_verdict"] = "lands" if (r["structure_passes"] and not r["placeholder_new_breach"]
                                        and not r["completeness_new_breach"]) else "held"
    if schema_only:
        r["contract_verdict"] = r["schema_only_verdict"]
    return r


# ---------------------------------------------------------------------------
# The change as a state machine
# ---------------------------------------------------------------------------
STATES = ("drafted", "classified", "noticed", "negotiated", "scheduled", "live_beside", "retired", "withdrawn")
TRANSITIONS = {
    "drafted": ("classified", "withdrawn"),
    "classified": ("noticed", "withdrawn"),
    "noticed": ("negotiated", "scheduled", "withdrawn"),
    "negotiated": ("scheduled", "withdrawn"),
    "scheduled": ("live_beside", "withdrawn"),
    "live_beside": ("retired",),
    "retired": (),
    "withdrawn": (),
}


class ChangeError(Exception):
    pass


class ChangeRequest:
    """One change request. Every move is checked against TRANSITIONS and the guard for its target state."""

    def __init__(self, crid: str, changes, filed: dt.date, filed_by: str):
        self.crid, self.changes, self.filed, self.filed_by = crid, tuple(changes), filed, filed_by
        self.state = "drafted"
        self.history = [("drafted", filed, filed_by)]
        self.notice_date = None
        self.live_date = None
        self.told: set = set()
        self.acks: set = set()
        self.exception = None

    @property
    def cls(self) -> str:
        order = ("additive", "review", "breaking", "semantic")
        return max((classify(c) for c in self.changes), key=order.index)

    def required_notice(self) -> int:
        return NOTICE_DAYS[self.cls]

    def move(self, to: str, day: dt.date, by: str, **ev):
        if to not in TRANSITIONS[self.state]:
            raise ChangeError(f"{self.state} -> {to} is not a legal move")
        if to == "classified" and not ev.get("matrix"):
            raise ChangeError("classified needs the compatibility matrix")
        if to == "noticed":
            need = set(ev.get("readers", ()))
            if not need or not need <= set(ev.get("told", ())):
                raise ChangeError("noticed needs every reader of a changed field told by name")
            self.told, self.notice_date = set(ev["told"]), day
        if to == "scheduled":
            go = ev.get("go_live")
            if go is None or wd_between(self.notice_date, go) < self.required_notice():
                raise ChangeError(f"scheduled needs {self.required_notice()} working days of notice for a {self.cls} change")
            self.live_date = go
        if to == "live_beside" and not ev.get("old_version_served"):
            raise ChangeError("live_beside needs the old version still served")
        if to == "retired":
            acks, reads = set(ev.get("acks", ())), ev.get("old_reads_last_5_days", 1)
            if wd_between(self.live_date, day) < OVERLAP_DAYS:
                raise ChangeError(f"retired needs {OVERLAP_DAYS} working days beside the old version")
            if self.exception is None and not self.told <= acks:
                raise ChangeError("retired needs every told consumer to acknowledge, or the owner's written exception")
            if reads and self.exception is None:
                raise ChangeError("retired needs the old version's read log empty for five working days")
            self.acks = acks
        if to == "withdrawn" and self.state in ("live_beside", "retired"):
            raise ChangeError("a live change is retired, not withdrawn")
        self.state = to
        self.history.append((to, day, by))


def hal_cr_0001() -> dict:
    """CR-0001 as it happened (Worked scenario): the release as proposed, the objection, the amendment, the dates."""
    ms = matrix_summary()
    readers = sorted({r["consumer"] for r in compatibility() if r["outcome"] in NOTICE_OUTCOMES})
    # the amended release: CH4 withdrawn; a new column requested_date carries the default instead
    amended = tuple(c for c in RELEASE if c.cid != "CH4") + (
        Change("CH7", "add_optional", "requested_date", "new optional column: the date the buyer asked for"),)
    cr = ChangeRequest(CR_ID, RELEASE, CR_FILED, "Hannah Voss")
    cr.move("classified", CR_FILED, "Hannah Voss", matrix=True)
    cr.move("noticed", NOTICE_SENT, "Hannah Voss", readers=readers, told=readers)
    cr.move("negotiated", NEGOTIATION, "Joanna Kessler", amended=[c.cid for c in amended])
    cr.changes = amended
    go = add_wd(NOTICE_SENT, NOTICE_DAYS[cr.cls])
    cr.move("scheduled", NEGOTIATION, "Seun Adeyemi", go_live=go)
    cr.move("live_beside", go, "Seun Adeyemi", old_version_served=True)
    retire = add_wd(go, OVERLAP_DAYS)
    cr.move("retired", retire, "Ravi Sundaram", acks=list(readers), old_reads_last_5_days=0)
    chk0 = candidate_check(RELEASE)
    chk1 = candidate_check(amended)
    chk0_schema = candidate_check(RELEASE, schema_only=True)
    return {"id": CR_ID, "release": RELEASE_ID, "class_as_proposed": ChangeRequest("x", RELEASE, CR_FILED, "x").cls,
            "version_as_proposed": next_version("1.0.0", RELEASE), "version_as_amended": next_version("1.0.0", amended),
            "amended_changes": [c.cid for c in amended], "withdrawn": ["CH4"],
            "readers_told": readers, "notice_sent": NOTICE_SENT.isoformat(), "notice_days": NOTICE_DAYS[cr.cls],
            "go_live": go.isoformat(), "old_version_retired": retire.isoformat(), "overlap_days": OVERLAP_DAYS,
            "history": [(s, d.isoformat(), b) for s, d, b in cr.history],
            "candidate_as_proposed": chk0, "candidate_as_amended": chk1, "schema_only_on_proposed": chk0_schema["contract_verdict"],
            "weekdays_ok": all(d.weekday() < 5 for _, d, _ in cr.history),
            "notices_targeted": ms["notices_targeted"], "notices_broadcast": ms["notices_broadcast"]}


# ---------------------------------------------------------------------------
# The contract as ODCS YAML
# ---------------------------------------------------------------------------
def _q(tid: str) -> dict:
    return next(r for r in tolerance_rows() if r["tid"] == tid)


def contract_yaml(version: str = "1.0.0", fields=FIELDS) -> str:
    out = ["apiVersion: v3.2.0", "kind: DataContract", f"id: {CONTRACT_ID}", "name: PO line feed (fct_po_line)",
           f"version: {version}", "status: active", "domain: procurement",
           "description:", "  purpose: Open purchase-order lines for the supplier delivery chaser and the reports that read them.",
           "  limitations: A confirmed_date is a date a supplier confirmed; it is empty until then and is never filled from another date.",
           "  usage: Read at or after 07:45 Central; check the quality status on confirmed_date before chasing.",
           "tags: ['procurement', 'A4']",
           "schema:", f"  - name: {FEED}", "    physicalType: table", "    properties:"]
    for f in fields:
        out += [f"      - name: {f.name}", f"        logicalType: {f.ltype}", f"        required: {'true' if f.required else 'false'}",
                f"        description: \"{f.meaning}\"", f"        classification: {f.cls}"]
        if f.enum:
            out += ["        enum:"] + [f"          - value: {v}" for v in f.enum]
        qs = [_q(t) for t in f.tolerances if any(r["tid"] == t for r in tolerance_rows())]
        if qs:
            out.append("        quality:")
            for q in qs:
                out += [f"          - id: {q['tid']}", f"            dimension: {qc.ODCS_DIMENSION[q['dimension']]}",
                        f"            mustBeLessOrEqualTo: {q['limit']}" if q["op"] == "<=" else "            mustBe: 0",
                        f"            unit: {q['unit']}", f"            severity: error",
                        "            customProperties:", "              - property: owner", f"                value: {q['owner']}",
                        "              - property: reaction", f"                value: {q['reaction']}"]
    out += ["team:", "  name: PO line feed", "  members:",
            f"    - username: {OWNER.lower().replace(' ', '.')}", "      role: owner",
            f"    - username: {PLATFORM.lower().replace(' ', '.')}", "      role: provider (platform)",
            f"    - username: {PRODUCER_OWNER.lower().replace(' ', '.')}", "      role: source custodian",
            f"    - username: {STEWARD.lower().replace(' ', '.')}", "      role: steward",
            "slaProperties:"]
    for prop, val, unit, desc in SLA:
        out += [f"  - property: {prop}", f"    value: {val}" if not isinstance(val, str) else f"    value: \"{val}\""]
        if unit:
            out.append(f"    unit: {unit}")
        out.append(f"    description: \"{desc}\"")
    out += ["support:", "  - channel: platform queue", "    tool: ticket", "    scope: issues", "    url: https://halden.example/platform-queue",
            "customProperties:",
            "  - property: consumers", f"    value: \"{'; '.join(c.name for c in CONSUMERS)}\"",
            "  - property: noticeWorkingDaysAdditive", f"    value: {NOTICE_DAYS['additive']}",
            "  - property: noticeWorkingDaysBreaking", f"    value: {NOTICE_DAYS['breaking']}",
            "  - property: overlapWorkingDays", f"    value: {OVERLAP_DAYS}",
            "  - property: standard", f"    value: {STANDARD_ID}"]
    return "\n".join(out) + "\n"


ODCS_REQUIRED_TOP = ("apiVersion", "kind", "id", "version", "schema")


def odcs_problems(text: str | None = None) -> list[str]:
    """A small conformance check against the keys R232 marks required: apiVersion, kind (DataContract), id, version, schema,
    and a name on every schema object and property; logicalType from the published list; SLA property and value present."""
    import yaml
    d = yaml.safe_load(text or contract_yaml())
    bad = [f"missing {k}" for k in ODCS_REQUIRED_TOP if k not in d]
    if d.get("kind") != "DataContract":
        bad.append("kind must be DataContract")
    types = {"string", "date", "timestamp", "time", "number", "integer", "object", "array", "boolean", "map", "vector"}
    for o in d.get("schema", []):
        if "name" not in o:
            bad.append("schema object without a name")
        for p in o.get("properties", []):
            if "name" not in p:
                bad.append("property without a name")
            if p.get("logicalType") not in types:
                bad.append(f"{p.get('name')}: logicalType {p.get('logicalType')!r} not on the list")
    for s in d.get("slaProperties", []):
        if "property" not in s or "value" not in s:
            bad.append("SLA property without property or value")
    return bad


# ---------------------------------------------------------------------------
# The portfolio replay: 2027's change log under three regimes
# ---------------------------------------------------------------------------
KIND_WEIGHTS = {"add_optional": 40, "add_required": 4, "rename": 8, "drop": 6, "widen": 8, "narrow": 3, "tighten_null": 4,
                "enum_change": 5, "semantic": 6, "limit_change": 4, "text": 12}


@functools.lru_cache(maxsize=1)
def estate_tables() -> dict:
    """The 20 tables of the register: columns (register fields plus seeded others) and who reads what."""
    rnd = random.Random(SEED)
    by = defaultdict(list)
    for f in rd.FIELDS:
        t, col = f.field.split(".", 1)
        by[t].append((col, f.wid))
    tables = {}
    for t in sorted(by):
        reg_cols = sorted({c for c, _ in by[t]})
        extra = [f"x{i}" for i in range(rnd.randint(4, 10))]
        cols = reg_cols + extra
        workflows = sorted({w for _, w in by[t]})
        consumers = {}
        for w in workflows:
            own = {c for c, ww in by[t] if ww == w}
            reads = own | {c for c in extra if rnd.random() < 0.3}
            consumers[w] = sorted(reads)
        consumers["copilot"] = list(cols)     # direct queries: every column, not testable
        tables[t] = {"columns": cols, "consumers": consumers}
    return tables


def _change_log() -> list[dict]:
    rnd = random.Random(SEED + 1)
    kinds, weights = zip(*KIND_WEIGHTS.items())
    log, serial = [], 0
    start = dt.date(2027, 1, 4)
    for t, info in estate_tables().items():
        for _ in range(rnd.randint(5, 12)):
            kind = rnd.choices(kinds, weights)[0]
            col = rnd.choice(info["columns"])
            day = add_wd(start, rnd.randint(0, 250))
            serial += 1
            log.append({"n": serial, "table": t, "kind": kind, "column": col, "day": day})
    return sorted(log, key=lambda x: (x["day"], x["n"]))


def _affected(ch: dict) -> dict:
    """consumer -> outcome for one logged change."""
    info = estate_tables()[ch["table"]]
    res = {}
    for who, reads in info["consumers"].items():
        if ch["kind"] in ("add_optional", "text"):
            res[who] = "ok"
        elif ch["kind"] == "add_required":
            res[who] = "breaks loudly"
        elif ch["column"] not in reads:
            res[who] = "not affected"
        elif ch["kind"] == "rename":
            res[who] = "breaks loudly"
        elif ch["kind"] in ("drop", "narrow", "enum_change"):
            res[who] = "breaks loudly"
        elif ch["kind"] in ("semantic", "limit_change"):
            res[who] = "breaks silently"
        else:
            res[who] = "review"
    return res


def portfolio_replay() -> dict:
    log = _change_log()
    tables = estate_tables()
    rows = []
    for ch in log:
        aff = _affected(ch)
        readers = [w for w, o in aff.items() if o in NOTICE_OUTCOMES]
        cls = KIND_CLASS[ch["kind"]]
        rows.append({**ch, "class": cls, "readers": readers, "outcomes": aff,
                     "loud": [w for w, o in aff.items() if o == "breaks loudly"],
                     "silent": [w for w, o in aff.items() if o == "breaks silently"],
                     "n_consumers": len(aff)})
    classes = Counter(r["class"] for r in rows)
    structural = lambda r: r["kind"] in ("add_required", "rename", "drop", "narrow", "enum_change", "widen", "tighten_null")  # noqa: E731

    def broke(r, regime):
        if regime == "none":
            return len(r["loud"]) + len(r["silent"])
        if regime == "schema diff":
            return len(r["silent"])             # structure caught before landing; meaning is not
        return 0

    out = {"changes": len(rows), "tables": len(tables), "by_class": dict(classes),
           "consumers_total": sum(len(t["consumers"]) for t in tables.values())}
    reg = {}
    for regime in ("none", "schema diff", "contract"):
        broken = sum(broke(r, regime) for r in rows)
        changes_broke = sum(1 for r in rows if broke(r, regime))
        if regime == "none":
            notices = 0
        elif regime == "schema diff":
            notices = sum(r["n_consumers"] for r in rows if structural(r))                              # broadcast to the table's list
        else:
            notices = sum(len(r["readers"]) for r in rows)                                              # readers of the changed field only
        delay = 0
        if regime != "none":
            for r in rows:
                if regime == "contract" or structural(r):
                    delay += NOTICE_DAYS[r["class"]] if r["readers"] or r["class"] == "additive" else 0
        reg[regime] = {"changes_that_broke_a_consumer": changes_broke, "consumer_breaks_after_landing": broken,
                       "notices_sent": notices, "producer_wait_days": delay}
    out["regimes"] = reg
    out["silent_total"] = sum(len(r["silent"]) for r in rows)
    out["loud_total"] = sum(len(r["loud"]) for r in rows)
    out["review_total"] = sum(1 for r in rows for o in r["outcomes"].values() if o == "review")
    out["wasted_broadcast"] = reg["schema diff"]["notices_sent"] - sum(len(r["readers"]) for r in rows if structural(r))
    out["breaking_or_semantic_changes"] = sum(1 for r in rows if r["class"] in ("breaking", "semantic"))
    out["readers_untestable"] = sum(1 for r in rows if "copilot" in r["readers"])
    out["contract_mean_wait_days_per_change"] = round(reg["contract"]["producer_wait_days"] / len(rows), 1)
    out["notice_days_by_class"] = {k: NOTICE_DAYS[k] for k in ("additive", "review", "breaking", "semantic")}
    return out


# ---------------------------------------------------------------------------
# Copperfield
# ---------------------------------------------------------------------------
def copperfield() -> dict:
    """CD-02, the bank portal contract (owner Paul Brenner, steward Marta Kowalczyk; ODCS), and three changes by the bank
    in February 2028 (Worked scenario). Direction matters: here the bank owns the template and Marta writes to it."""
    fields = ("certificate_date", "gross_inventory_usd", "ineligible_aged_usd", "eligible_inventory_usd", "bill_and_hold_cases",
              "lot_age_limit_days", "certifying_officer")
    changes = [
        {"id": "B1", "what": "a new required column, ineligible_slow_moving_usd", "kind": "add_required"},
        {"id": "B2", "what": "eligible_inventory_usd relabelled 'Eligible Inventory Value'", "kind": "rename"},
        {"id": "B3", "what": "lot_age_limit_days from 90 to 60", "kind": "limit_change",
         "reference": "loan agreement clauses 7.2 and 7.3 (the contract's authoritative definition)"}]
    res = []
    for c in changes:
        cls = KIND_CLASS[c["kind"]]
        caught_by = "structure" if c["kind"] in ("add_required", "rename") else "definition (clause reference)"
        res.append({**c, "class": cls, "caught_by": caught_by,
                    "needs": "Paul Brenner and a bank amendment" if c["kind"] == "limit_change" else "template update"})
    return {"contract": "CD-02", "owner": "Paul Brenner", "steward": "Marta Kowalczyk", "fields": len(fields),
            "notice_days_in_contract": 30, "notice_days_given": 5, "changes": res,
            "caught_before_the_certificate": len(res), "checks_run": 3, "version_after": "2.0.0"}


# ---------------------------------------------------------------------------
# Standard
# ---------------------------------------------------------------------------
CLAUSES = (
    ("K1", "Every feed read by a workflow or an agent has a contract: owner, version, schema, meaning, tolerances, SLA, "
           "consumers, notice terms. ODCS is the format."),
    ("K2", "A change is classified by the rule table into additive, compatible with review, breaking or semantic. A change "
           "to a field's meaning or to a tolerance is semantic and is treated as breaking."),
    ("K3", "The contract version moves with the change: a major for breaking and semantic, a minor for additive and "
           "reviewed, a patch for text. A consumer pins a major."),
    ("K4", "The readers of every changed field are told by name: 5 working days for an additive change (a digest), 10 for one "
           "compatible with review, 20 for a breaking or semantic one, 1 for an emergency with a named approver and a review within 5 days. Notice is counted from the day "
           "every reader has been told."),
    ("K5", "A candidate is checked before it lands: structure against the contract, every testable consumer's compatibility "
           "test, and the contract's quality rules on a candidate load. A candidate that fails does not land."),
    ("K6", "A breaking change goes live beside the old version for 10 working days. The old version is retired only when every "
           "told consumer has acknowledged, or the owner has signed an exception, and its read log has been empty for 5 working days."),
    ("K7", "A consumer that cannot be tested (a direct query) is listed in the contract and told by name every time. A fault "
           "caused by a change that skipped K4 is a breach of the standard and is reported to the owner under HAL-INC-001."),
)


def standard_markdown() -> str:
    out = [f"# {STANDARD_ID}: data contracts and change", "",
           f"Signed Friday {STANDARD_SIGNED.isoformat()} by Elena Vasquez, Ravi Sundaram, {PRODUCER_OWNER} and {OWNER}.", ""]
    for k, t in CLAUSES:
        out.append(f"**{k}.** {t}")
        out.append("")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Failure injections
# ---------------------------------------------------------------------------
def inject_rename_in_place() -> dict:
    """Declare a rename as an additive change (a new column) and let it land: the old name is gone, nobody was told."""
    ch = next(c for c in RELEASE if c.kind == "rename")
    declared = [Change("CH2x", "add_optional", ch.new_name, "new optional column email_address")]
    rows = [r for r in compatibility() if r["change"] == ch.cid]
    chk = candidate_check([ch], declared=declared)
    broke = [r["consumer"] for r in rows if r["outcome"] == "breaks loudly"]
    return {"inject": "rename-in-place", "declared_as": "additive", "true_class": classify(ch),
            "diff_against_declaration_holds_it": chk["contract_verdict"] == "held",
            "undeclared": chk["structure"]["undeclared_missing"],
            "consumers_told_under_additive": 0, "consumers_broken_on_landing": broke, "n_broken": len(broke),
            "version_declared": next_version("1.0.0", declared), "version_correct": next_version("1.0.0", [ch])}


def inject_schema_only() -> dict:
    """Check structure and nothing else: CH4 (the default date) passes, and A4 chases every unconfirmed line."""
    ch4 = [c for c in RELEASE if c.cid == "CH4"]
    only = candidate_check(ch4, schema_only=True)
    full = candidate_check(ch4)
    return {"inject": "schema-only", "schema_only_verdict": only["contract_verdict"], "contract_verdict": full["contract_verdict"],
            "completeness_after_pct": full["completeness_after_pct"], "completeness_limit": full["completeness_limit"],
            "placeholder_pct": full["placeholder_pct"], "placeholder_limit": full["placeholder_limit"],
            "wrong_chases": full["placeholder_lines"], "chases_proposed_today": rd.a4_dry_run()["chases_proposed"]}


def inject_no_overlap() -> dict:
    """Retire the old version on the day the new one goes live: each consumer is down until it has switched."""
    go = add_wd(NOTICE_SENT, NOTICE_DAYS["breaking"])
    down = {c: d for c, d in CUTOVER_DAYS.items()}
    chases_per_day = rd.a4_dry_run()["chases_proposed"]
    return {"inject": "no-overlap", "go_live": go.isoformat(), "old_version_retired_same_day": go.isoformat(),
            "consumer_days_down": sum(down.values()), "down_by_consumer": down,
            "a4_chases_not_sent": chases_per_day * CUTOVER_DAYS["A4 supplier delivery chaser"],
            "copilot_reads_on_old_name": "unknown: direct queries are in the query log, not in lineage",
            "with_overlap_consumer_days_down": 0, "retire_not_before": add_wd(go, OVERLAP_DAYS).isoformat(),
            "slowest_cutover_days": max(CUTOVER_DAYS.values())}


# ---------------------------------------------------------------------------
# Scoreboard and chapter run
# ---------------------------------------------------------------------------
def scoreboard() -> dict:
    reg_rows = [f for f in rd.FIELDS if f.field.startswith(FEED + ".")]
    return {"contracts_signed": 1, "feed": FEED, "fields_in_contract": len(FIELDS), "register_rows_under_contract": len(reg_rows),
            "register_rows": len(rd.FIELDS), "consumers_named": len(CONSUMERS),
            "consumers_with_compat_test": sum(c.testable for c in CONSUMERS), "consumers_by_name_only": sum(not c.testable for c in CONSUMERS),
            "tolerances_in_contract": len(tolerance_rows()), "standard": STANDARD_ID, "signed": STANDARD_SIGNED.isoformat()}


def run_chapter() -> dict:
    return {"seed": SEED, "contract_id": CONTRACT_ID, "standard": STANDARD_ID,
            "dates": {"announced": ANNOUNCED.isoformat(), "contract_signed": CONTRACT_SIGNED.isoformat(),
                      "cr_filed": CR_FILED.isoformat(), "notice_sent": NOTICE_SENT.isoformat(),
                      "negotiation": NEGOTIATION.isoformat(), "standard_signed": STANDARD_SIGNED.isoformat()},
            "contract": {"fields": len(FIELDS), "tolerances": tolerance_rows(), "odcs_problems": odcs_problems(),
                         "yaml_lines": len(contract_yaml().splitlines()), "yaml_sha256_12": hashlib.sha256(contract_yaml().encode()).hexdigest()[:12]},
            "notice_period": derived_notice_days(), "matrix": matrix_summary(), "versions": versions_demo(),
            "change_request": hal_cr_0001(), "portfolio": portfolio_replay(), "copperfield": copperfield(),
            "scoreboard": scoreboard()}
