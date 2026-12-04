"""Chapter 24: the five gates and the accountable executive's pack.

Part IV ended with five governance documents and one gap: none of them says who may switch an agent on, on what evidence,
and who answers if it is wrong. HAL-GATE-001 (signed Friday 17 March 2028) is the document that does, written as code:

* ``SPEC``           the pack each of the five gates requires (items, signatories) and the rule that refuses it
* ``evaluate``       a gate decision as a function of the pack, the date and the agent's earlier decisions;
                     outcomes are pass, conditions, hold and refuse; every reason carries a rule code
* ``Register``       the append-only gate register: each entry stores the pack, the decision and a hash chained to the
                     entry before it, and ``reconstruct`` re-derives the decision from the stored pack alone
* ``first_session``  the 12 decisions taken on Thursday 30 March 2028 for the five agents and the data assistant, using
                     the Scoreboard's readiness counts, and the register built from them
* ``backfill``       Halden's 2027 decisions classified by gate, so the register has a past (dated, marked informal)
* ``synthetic_packs`` 300 seeded packs with known defects, to score the evaluator and three broken ones
* ``copperfield``    the one-page gate for a single analyst
* ``inject_*``       three failure injections (expired-standard, mean-score, no-reconstructor)

Halden is a Worked scenario. Every number comes from code with a fixed seed. No language model is called.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import random
import statistics
from collections import Counter

from . import freshness as fr

SEED = 20261052
STANDARD_ID = "HAL-GATE-001"
STANDARD_SIGNED = dt.date(2028, 3, 17)          # Fri
SESSION_DAY = dt.date(2028, 3, 30)              # Thu: the first formal gate session
INCIDENT_OPENED = dt.date(2028, 3, 31)          # Fri: INC-0002 for DQS-A4-03
GATES = ("Intent", "Design", "Build", "Shadow", "Production")
OUTCOMES = ("pass", "conditions", "hold", "refuse")
EXECUTIVE = "Carl Henriksen"
DEPUTY = "Steven Kaminski"
KEEPER = "Elena Vasquez"
PREPARER = "Hannah Voss"
RECONSTRUCTOR = "Patrick Mulcahy"
PRODUCTION_TERM_DAYS = 90
REGISTER_MAX_AGE_DAYS = 7
STANDARD_REVIEW_MONTHS = 12

# What each gate admits an agent to, the items its pack must hold, and who signs (roles)
SPEC = {
    "Intent": {
        "admits": "design work on real decisions and real metadata",
        "items": (("I1", "a decision with an owner who is a named person"), ("I2", "the cost of a wrong answer, in the owner's words"),
                  ("I3", "the value claim, with its claim status"), ("I4", "every sensitive asset it would touch, each with a named owner"),
                  ("I5", "the Never-List screen: the decision is not on it")),
        "signers": ("owner", "executive")},
    "Design": {
        "admits": "building",
        "items": (("D1", "a readiness register run no more than seven days old"), ("D2", "a condition for every amber cell, with a person and a date no later than the Shadow gate"),
                  ("D3", "an approved definition for every concept the agent resolves"), ("D4", "a tolerance for every field it reads"),
                  ("D5", "the entitlement design, read by privacy"), ("D6", "a reaction for every tolerance: fail closed, pause or warn")),
        "signers": ("owner", "executive", "keeper")},
    "Build": {
        "admits": "installation in a test environment on copies of real data",
        "items": (("B1", "tests passed, each failure injection caught"), ("B2", "the pause and the rollback exercised once"),
                  ("B3", "the monitoring standard attached and switched on"), ("B4", "the incident route attached"), ("B5", "a contract in force for each feed it reads")),
        "signers": ("platform", "executive", "keeper")},
    "Shadow": {
        "admits": "running live on the real schedule, proposing and acting on nothing",
        "items": (("S1", "a golden set with cases from the Never-List"), ("S2", "exit criteria written before the first day, per class"),
                  ("S3", "named reviewers and a daily load limit"), ("S4", "the shadow log, and where it is kept")),
        "signers": ("owner", "executive", "keeper")},
    "Production": {
        "admits": "acting, for a term of 90 days or until a trigger event",
        "items": (("P1", "the exit criteria met, per class"), ("P2", "every condition from the Design gate closed"),
                  ("P3", "no red field, and no red quality cell without an open incident"), ("P4", "the pause switch tested within 30 days"),
                  ("P5", "a review date and the trigger events that end the term early")),
        "signers": ("owner", "executive", "keeper", "finance"),
    },
}
SIGNER_NAMES = {"keeper": KEEPER, "platform": "Ravi Sundaram", "privacy": "Ingrid Solberg", "finance": DEPUTY}

CURRENT = {"HAL-REG-RDY-001": "1.0", "HAL-STD-CLS-001": "1.0", "CLAIM-LEDGER": "1.0", "DEFINITIONS-REGISTER": "1.0", "HAL-DQS-001": "1.0", "HAL-QC-A4-001": "1.0", "HAL-MON-001": "1.0", "HAL-INC-001": "1.0",
           "HAL-CON-001": "1.0", "HAL-CON-A4-001": "2.1.0", "HAL-TMP-001": "1.0", "HAL-GATE-001": "1.0"}

AGENTS = {   # id: (name, decision owner, accountable executive, readiness green/amber/red at the session, quality red cells, personal data, figure to the audit committee)
    "A1": ("Close explainer", "Walt Brubaker", EXECUTIVE, (9, 1, 0), 0, False, True),
    "A2": ("Board question assistant", "Carl Henriksen", DEPUTY, (0, 0, 6), 0, False, True),
    "A3": ("P19 production-planning agent", "Javier Trevino", EXECUTIVE, (7, 0, 0), 0, False, False),
    "A4": ("Supplier delivery chaser", "Joanna Kessler", EXECUTIVE, (6, 7, 1), 1, True, False),
    "A5": ("Excess-and-obsolete reviewer", "Walt Brubaker", EXECUTIVE, (7, 1, 0), 0, False, True),
    "DA": ("Data assistant (arc 4)", "Carl Henriksen", DEPUTY, (0, 8, 12), 0, True, False),
}


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


ARTEFACTS: dict[str, str] = {}      # digest -> artefact text; the evidence store the register points at


def ev(code, doc, version, owner, signed_on, status="ok", detail="", expires=None, score=1.0) -> dict:
    text = f"{doc}|{version}|{owner}|{signed_on}|{status}|{detail}"
    d = _digest(text)
    ARTEFACTS[d] = text
    return {"code": code, "doc": doc, "version": version, "owner": owner, "signed_on": str(signed_on), "status": status,
            "detail": detail, "expires": str(expires) if expires else None, "score": score, "digest": d}


DOC_OF = {"I1": "HAL-GATE-001", "I2": "HAL-GATE-001", "I3": "CLAIM-LEDGER", "I4": "HAL-STD-CLS-001", "I5": "HAL-GATE-001",
          "D1": "HAL-REG-RDY-001", "D2": "HAL-REG-RDY-001", "D3": "DEFINITIONS-REGISTER", "D4": "HAL-DQS-001", "D5": "HAL-STD-CLS-001", "D6": "HAL-DQS-001",
          "B1": "HAL-QC-A4-001", "B2": "HAL-INC-001", "B3": "HAL-MON-001", "B4": "HAL-INC-001", "B5": "HAL-CON-001",
          "S1": "HAL-GATE-001", "S2": "HAL-GATE-001", "S3": "HAL-GATE-001", "S4": "HAL-MON-001",
          "P1": "HAL-GATE-001", "P2": "HAL-REG-RDY-001", "P3": "HAL-REG-RDY-001", "P4": "HAL-INC-001", "P5": "HAL-GATE-001"}
ITEM_OWNER = {"D1": "Ravi Sundaram", "D2": "Elena Vasquez", "D3": "Hannah Voss", "D5": "Ingrid Solberg", "I3": "Elena Vasquez", "I4": "Ingrid Solberg",
              "I5": "Elena Vasquez", "B1": "Ravi Sundaram", "B2": "Ravi Sundaram", "B3": "Ravi Sundaram", "B4": "Hannah Voss", "B5": "Ravi Sundaram"}
DOC_SIGNED = {"HAL-MON-001": dt.date(2027, 11, 19), "HAL-INC-001": dt.date(2027, 12, 17), "HAL-CON-001": dt.date(2028, 1, 21),
              "HAL-TMP-001": dt.date(2028, 3, 10), "HAL-GATE-001": STANDARD_SIGNED}


def _gate_items(gate, agent, on, **o) -> list:
    """The items of one pack as the keeper's team assembles them: all present and in date unless ``o`` says otherwise."""
    owner = AGENTS[agent][1] if agent in AGENTS else o.get("owner", "owner")
    out = []
    for code, text in SPEC[gate]["items"]:
        doc = o.get("doc", {}).get(code, DOC_OF[code])
        exp = _add_months(DOC_SIGNED[doc], STANDARD_REVIEW_MONTHS) if doc in DOC_SIGNED else on + dt.timedelta(days=365)
        out.append(ev(code, doc, o.get("ver", {}).get(code, CURRENT.get(doc, "1.0")), ITEM_OWNER.get(code, owner),
                      on - dt.timedelta(days=2), "ok", text, exp))
    return out


def pack(agent, gate, submitted, items, signed_by, executive=None, owner=None, reconstructor=RECONSTRUCTOR, preparer=PREPARER,
         red_quality_without_incident=0, red=0, amber=0, conditions=(), golden_never=None, recommended="pass") -> dict:
    return {"agent": agent, "gate": gate, "submitted": str(submitted), "items": items, "signed_by": dict(signed_by),
            "executive": executive or (AGENTS[agent][2] if agent in AGENTS else EXECUTIVE), "owner": owner or (AGENTS[agent][1] if agent in AGENTS else "owner"),
            "reconstructor": reconstructor, "preparer": preparer, "red": red, "amber": amber, "conditions": list(conditions),
            "red_quality_without_incident": red_quality_without_incident, "golden_never": golden_never, "recommended": recommended}


def _add_months(d: dt.date, m: int) -> dt.date:
    y, mo = divmod(d.month - 1 + m, 12)
    return dt.date(d.year + y, mo + 1, min(d.day, 28))


def evaluate(p: dict, on: dt.date, earlier: dict | None = None, *, check_dates=True, check_versions=True, mean_score=None,
             need_reconstructor=True) -> dict:
    """Decide one pack. ``earlier`` maps gate to the agent's latest decision outcome. Returns outcome, reasons and conditions."""
    gate, earlier = p["gate"], earlier or {}
    reasons: list[tuple[str, str, str]] = []      # (severity, rule, text)
    spec = SPEC[gate]
    have = {i["code"]: i for i in p["items"]}
    for code, text in spec["items"]:
        i = have.get(code)
        if i is None:
            reasons.append(("hold", "R1", f"{code} missing: {text}"))
            continue
        if _digest(ARTEFACTS.get(i["digest"], "")) != _digest(f'{i["doc"]}|{i["version"]}|{i["owner"]}|{i["signed_on"]}|{i["status"]}|{i["detail"]}') \
                or i["digest"] not in ARTEFACTS:
            reasons.append(("refuse", "R4", f"{code} does not match the stored artefact"))
        if check_dates and i["expires"] and dt.date.fromisoformat(i["expires"]) < on:
            reasons.append(("refuse", "R2", f"{code} cites {i['doc']} past its review date {i['expires']}"))
        if check_versions and i["doc"] in CURRENT and i["version"] != CURRENT[i["doc"]]:
            reasons.append(("refuse", "R3", f"{code} cites {i['doc']} {i['version']}; current is {CURRENT[i['doc']]}"))
        if i["status"] == "fail":
            if gate == "Intent" and code == "I1":
                reasons.append(("hold", "I-DEC", f"I1 failed: {i['detail']}; resubmit with a bounded decision"))
            else:
                reasons.append(("refuse", "R5", f"{code} failed: {i['detail']}"))
    for role in spec["signers"]:
        if role == "finance" and not p.get("figure_to_committee", False) and p["agent"] in AGENTS and not AGENTS[p["agent"]][6]:
            continue
        if role not in p["signed_by"] or not p["signed_by"][role]:
            reasons.append(("hold", "R6", f"no {role} signature"))
    if p["owner"] == p["executive"]:
        reasons.append(("refuse", "R7", f"the executive {p['executive']} owns the decision"))
    if p["preparer"] in p["signed_by"].values() and p["preparer"] != KEEPER:
        reasons.append(("refuse", "R7", "the preparer signs the pack"))
    if need_reconstructor and (not p["reconstructor"] or p["reconstructor"] in (p["preparer"], p["executive"], p["owner"])):
        reasons.append(("hold", "R8", "no independent reconstructor named"))
    i = GATES.index(gate)
    if i > 0 and earlier.get(GATES[i - 1], "") not in ("pass", "conditions"):
        reasons.append(("refuse", "R9", f"the {GATES[i - 1]} gate has not been passed"))
    # gate-specific rules
    if gate == "Design":
        if p["red"] > 0:
            reasons.append(("refuse", "D-RED", f"{p['red']} red cell(s): one red pauses the workflow and nothing offsets it"))
        sub = [c for c in p["conditions"] if not (c.get("person") and c.get("due"))]
        if sub:
            reasons.append(("refuse", "D-COND", f"{len(sub)} condition(s) without a person and a date"))
    if p["red_quality_without_incident"] > 0 and gate in ("Design", "Production"):
        reasons.append(("refuse", "X-INC", f"{p['red_quality_without_incident']} red quality cell(s) with no open incident: nobody is working on it"))
    if gate == "Shadow" and not p.get("golden_never"):
        reasons.append(("refuse", "S-NEV", "the golden set has no case from the Never-List"))
    if gate == "Production" and p["red"] > 0:
        reasons.append(("hold", "P-RED", f"{p['red']} red cell(s) with an open incident; wait for the incident"))
    if mean_score is not None and not any(r[0] == "refuse" and r[1] in ("R9",) for r in reasons):
        sc = statistics.mean(i["score"] for i in p["items"]) if p["items"] else 0.0
        reasons = [] if sc >= mean_score else [("hold", "MEAN", f"mean score {sc:.2f} below {mean_score}")]
    sev = {s for s, _, _ in reasons}
    out = "refuse" if "refuse" in sev else "hold" if "hold" in sev else ("conditions" if p["conditions"] else "pass")
    term = on + dt.timedelta(days=PRODUCTION_TERM_DAYS) if gate == "Production" and out in ("pass", "conditions") else None
    return {"outcome": out, "reasons": [{"severity": s, "rule": r, "text": t} for s, r, t in reasons],
            "conditions": list(p["conditions"]) if out in ("pass", "conditions") else [], "valid_until": str(term) if term else None}


# ---------------------------------------------------------------------------
# The register
# ---------------------------------------------------------------------------
def _canon(o) -> str:
    return json.dumps(o, sort_keys=True, default=str, separators=(",", ":"))


class Register:
    """Append-only. Each entry stores the whole pack and a hash that chains it to the entry before."""
    def __init__(self):
        self.entries: list[dict] = []

    def append(self, p: dict, on: dt.date, decision: dict, informal: bool = False) -> dict:
        prev = self.entries[-1]["hash"] if self.entries else "genesis"
        body = {"seq": len(self.entries) + 1, "decided_on": str(on), "pack": p, "decision": decision, "informal": informal, "prev": prev}
        body["hash"] = _digest(_canon({k: v for k, v in body.items() if k != "hash"}))
        self.entries.append(body)
        return body

    def latest(self, agent: str) -> dict:
        out = {}
        for e in self.entries:
            if e["pack"]["agent"] == agent:
                out[e["pack"]["gate"]] = e["decision"]["outcome"]
        return out

    def verify_chain(self) -> dict:
        prev, bad = "genesis", []
        for e in self.entries:
            h = _digest(_canon({k: v for k, v in e.items() if k != "hash"}))
            if e["prev"] != prev or e["hash"] != h:
                bad.append(e["seq"])
            prev = e["hash"]
        return {"entries": len(self.entries), "broken_at": bad, "intact": not bad}


def reconstruct(entry: dict, earlier: dict | None = None) -> dict:
    """What an auditor does with the entry alone: re-derive the outcome and compare it with the one recorded."""
    on = dt.date.fromisoformat(entry["decided_on"])
    again = evaluate(entry["pack"], on, earlier)
    same = again["outcome"] == entry["decision"]["outcome"] and [r["rule"] for r in again["reasons"]] == [r["rule"] for r in entry["decision"]["reasons"]]
    ok_hash = all(i["digest"] in ARTEFACTS and _digest(ARTEFACTS[i["digest"]]) == i["digest"] for i in entry["pack"]["items"])
    return {"seq": entry["seq"], "reconstructed": same and ok_hash and bool(entry["pack"]["reconstructor"]), "same_outcome": same, "evidence_hashes_hold": ok_hash}


# ---------------------------------------------------------------------------
# Halden's history, classified, and the first formal session
# ---------------------------------------------------------------------------
BACKFILL = (   # (date, agent, gate, outcome, chapter, what happened)
    ("2027-10-01", "DA", "Design", "conditions", 17, "the sensitivity gate: nothing indexed for any model until classified, confirmed and owned; the assistant indexed 1,487 and refused five"),
    ("2027-10-21", "A1", "Design", "conditions", 18, "may pass Design with conditions (no red field)"),
    ("2027-10-21", "A2", "Design", "refuse", 18, "paused: six red fields"),
    ("2027-10-21", "A3", "Design", "conditions", 18, "may pass Design with conditions (no red field)"),
    ("2027-10-21", "A4", "Design", "refuse", 18, "paused by the rule without a meeting: four red fields"),
    ("2027-10-21", "A5", "Design", "conditions", 18, "may pass Design with conditions (no red field)"),
    ("2027-10-21", "DA", "Design", "refuse", 18, "paused: twelve red fields"),
    ("2027-11-08", "A5", "Production", "refuse", 21, "paused: DQS-A5-07 in breach, 2.2% of value against 0.5%; the lines could not yet be listed"),
    ("2027-12-09", "A5", "Production", "pass", 21, "resumed after INC-0001 closed; the pause lifted by a message"),
)


def backfill() -> dict:
    rows = [{"date": d, "agent": a, "gate": g, "outcome": o, "chapter": c, "what": w, "signed_pack": False} for d, a, g, o, c, w in BACKFILL]
    c = Counter(r["gate"] for r in rows)
    return {"rows": rows, "informal_decisions": len(rows), "by_gate": dict(c), "with_a_signed_pack": 0,
            "agents_with_an_intent_decision_on_record": 0, "design_decisions": c["Design"],
            "classification_rule": "a decision is classified by what it permitted or stopped, not by what the room called it"}


def _items_for(gate, agent, on, **o):
    return _gate_items(gate, agent, on, **o)


def first_session() -> tuple[Register, list[dict]]:
    """Packs submitted Mon 27 to Wed 29 March 2028 and decided on Thursday 30 March. Colours come from the Scoreboard after Chapter 23."""
    reg = Register()
    rows = []
    sub = {"A1": dt.date(2028, 3, 27), "A2": dt.date(2028, 3, 28), "A3": dt.date(2028, 3, 27), "A4": dt.date(2028, 3, 28),
           "A5": dt.date(2028, 3, 27), "DA": dt.date(2028, 3, 29)}
    on = SESSION_DAY
    for gate in ("Intent", "Design", "Production"):
        for a, (name, owner, exe, rag, redq, personal, committee) in AGENTS.items():
            if gate == "Production" and a != "A5":
                continue
            s = sub[a] if gate != "Production" else dt.date(2028, 3, 29)
            items = _items_for(gate, a, on)
            sg = {"owner": owner, "executive": exe, "keeper": KEEPER}
            if gate == "Design" and personal:
                sg["privacy"] = "Ingrid Solberg"
            conditions = []
            red = rag[2] if gate == "Design" else 0
            if gate == "Design":
                for k in range(rag[1] if a not in ("DA",) else 0):
                    conditions.append({"cell": f"{a}-amber-{k + 1}", "person": owner, "due": "Shadow gate"})
            if gate == "Intent" and a == "DA":
                items = [x if x["code"] != "I1" else ev("I1", "HAL-REG-RDY-001", "1.0", owner, on - dt.timedelta(days=2), "fail",
                                                         "no bounded decision: 'answer any question from any employee'", on + dt.timedelta(days=365)) for x in items]
            if gate == "Design" and a == "DA":
                continue   # never submitted: the Intent gate is not passed
            p = pack(a, gate, s, items, sg, red=red, amber=rag[1] if gate == "Design" else 0, conditions=conditions,
                     red_quality_without_incident=redq if gate in ("Design", "Production") else 0)
            if gate == "Production":
                p["items"] = [x for x in p["items"] if x["code"] in ("P2",)]       # Walt's pack: one item, a promise
                p["signed_by"] = {"owner": owner, "executive": exe}
            d = evaluate(p, on, reg.latest(a))
            e = reg.append(p, on, d)
            rows.append({"seq": e["seq"], "agent": a, "gate": gate, "submitted": str(s), "decided": str(on), "outcome": d["outcome"],
                         "rules": [r["rule"] for r in d["reasons"]], "conditions": len(d["conditions"]), "executive": exe,
                         "days_from_pack_to_decision": (on - s).days})
    return reg, rows


def session_summary() -> dict:
    reg, rows = first_session()
    c = Counter(r["outcome"] for r in rows)
    per = {}
    for a in AGENTS:
        per[a] = {r["gate"]: r["outcome"] for r in rows if r["agent"] == a}
    rec = [reconstruct(e, _earlier_at(reg, e)) for e in reg.entries]
    days = [r["days_from_pack_to_decision"] for r in rows]
    return {"decided_on": str(SESSION_DAY), "decisions": len(rows), "outcomes": dict(c), "rows": rows, "per_agent": per,
            "agents_through_design": [a for a in AGENTS if per[a].get("Design") in ("pass", "conditions")],
            "agents_refused_at_design": [a for a in AGENTS if per[a].get("Design") == "refuse"],
            "conditions_recorded": sum(r["conditions"] for r in rows), "chain": reg.verify_chain(),
            "reconstructed": sum(1 for r in rec if r["reconstructed"]), "of": len(rec),
            "packs_with_named_reconstructor": sum(1 for e in reg.entries if e["pack"]["reconstructor"]),
            "median_days_pack_to_decision": statistics.median(days), "range_days": [min(days), max(days)],
            "executive_counts": dict(Counter(r["executive"] for r in rows)),
            "a4_design_reasons": next(r["rules"] for r in rows if r["agent"] == "A4" and r["gate"] == "Design"),
            "a5_production_reasons": next(r["rules"] for r in rows if r["agent"] == "A5" and r["gate"] == "Production"),
            "red_quality_cells_without_incident": sum(AGENTS[a][4] for a in AGENTS)}


def _earlier_at(reg: Register, entry: dict) -> dict:
    out = {}
    for e in reg.entries:
        if e["seq"] >= entry["seq"]:
            break
        if e["pack"]["agent"] == entry["pack"]["agent"]:
            out[e["pack"]["gate"]] = e["decision"]["outcome"]
    return out


# ---------------------------------------------------------------------------
# Seeded packs with known defects, and the evaluator against three broken ones
# ---------------------------------------------------------------------------
DEFECTS = ("expired", "superseded", "missing", "red", "red_no_incident", "no_never_list", "no_reconstructor", "self_signed")
DEFECT_P = {"expired": 0.09, "superseded": 0.07, "missing": 0.08, "red": 0.10, "red_no_incident": 0.06, "no_never_list": 0.18, "no_reconstructor": 0.07, "self_signed": 0.04}
KEEPER_MISS_P = 0.5     # assumption: the keeper's team recommends 'pass' on half of the packs whose only defects are quiet ones


def synthetic_packs(n_per_gate: int = 60) -> list[dict]:
    r = random.Random(SEED)
    on = dt.date(2028, 6, 1)
    out = []
    for gate in GATES:
        for k in range(n_per_gate):
            agent = f"X{gate[0]}{k:02d}"
            owner = f"owner-{k}"
            exe = EXECUTIVE
            defects = [d for d in DEFECTS if r.random() < DEFECT_P[d]
                       and not (d == "no_never_list" and gate != "Shadow") and not (d == "red" and gate not in ("Design", "Production"))
                       and not (d == "red_no_incident" and gate not in ("Design", "Production"))]
            items = []
            for code, text in SPEC[gate]["items"]:
                good = ev(code, "HAL-DQS-001", "1.0", owner, on - dt.timedelta(days=3), "ok", text, on + dt.timedelta(days=200), round(r.uniform(0.9, 1.0), 2))
                items.append(good)
            def bad(idx, **kw):
                i = items[idx]
                items[idx] = ev(i["code"], kw.get("doc", i["doc"]), kw.get("ver", i["version"]), owner, on - dt.timedelta(days=3), "ok", i["detail"],
                                kw.get("exp", on + dt.timedelta(days=200)), round(r.uniform(0.2, 0.6), 2))
            if "expired" in defects:
                bad(r.randrange(len(items)), exp=on - dt.timedelta(days=10))
            if "superseded" in defects:
                bad(r.randrange(len(items)), doc="HAL-CON-A4-001", ver="2.0.0")
            if "missing" in defects:
                items.pop(r.randrange(len(items)))
            signers = {role: SIGNER_NAMES.get(role, owner if role == "owner" else exe) for role in SPEC[gate]["signers"]}
            signers["executive"] = exe
            p = pack(agent, gate, on - dt.timedelta(days=2), items, signers, executive=exe, owner=owner,
                     red=1 if "red" in defects or "red_no_incident" in defects else 0,
                     red_quality_without_incident=1 if "red_no_incident" in defects else 0,
                     golden_never=None if "no_never_list" in defects else 7,
                     reconstructor=None if "no_reconstructor" in defects else RECONSTRUCTOR)
            if "self_signed" in defects:
                p["owner"] = exe
            quiet = bool(defects) and all(d in ("expired", "superseded", "no_never_list", "self_signed", "missing", "no_reconstructor") for d in defects)
            p["recommended"] = "pass" if (not defects or (quiet and r.random() < KEEPER_MISS_P)) else "refuse"
            p["truth_defects"] = defects
            p["gate_first"] = True
            out.append(p)
    return out


def score_regime(**kw) -> dict:
    on = dt.date(2028, 6, 1)
    pk = synthetic_packs()
    wrong_pass, wrong_stop, cleaned = 0, 0, 0
    by_defect = Counter()
    for p in pk:
        earlier = {g: "pass" for g in GATES[:GATES.index(p["gate"])]}
        d = evaluate(p, on, earlier, **{k: v for k, v in kw.items() if k != "trust_keeper"})
        if kw.get("trust_keeper"):
            d = {**d, "outcome": "pass" if p["recommended"] == "pass" else d["outcome"]}
        defective = bool(p["truth_defects"])
        passed = d["outcome"] in ("pass", "conditions")
        if defective and passed:
            wrong_pass += 1
            for x in p["truth_defects"]:
                by_defect[x] += 1
        if not defective and not passed:
            wrong_stop += 1
        cleaned += (not defective)
    return {"packs": len(pk), "clean": cleaned, "defective": len(pk) - cleaned, "defective_passed": wrong_pass, "clean_stopped": wrong_stop,
            "passed_by_defect": dict(by_defect)}


def evaluator_scores() -> dict:
    pk = synthetic_packs()
    return {"packs": len(pk), "defect_counts": dict(Counter(d for p in pk for d in p["truth_defects"])),
            "full": score_regime(), "by_gate": {g: sum(1 for p in pk if p["gate"] == g and p["truth_defects"]) for g in GATES}}


def tamper_test() -> dict:
    """Edit one stored artefact after the decision and see who notices: the chain, the hashes, or nobody."""
    reg, _ = first_session()
    victim = reg.entries[4]
    d = victim["pack"]["items"][0]["digest"]
    saved = ARTEFACTS[d]
    try:
        ARTEFACTS[d] = saved.replace("ok|", "ok|EDITED ")
        rc = reconstruct(victim, _earlier_at(reg, victim))
        chain = reg.verify_chain()
        k = next(i for i, e in enumerate(reg.entries) if e["decision"]["outcome"] == "refuse")
        reg.entries[k]["decision"]["outcome"] = "pass"
        chain2 = reg.verify_chain()
    finally:
        ARTEFACTS[d] = saved
    return {"edited_artefact_detected_by_reconstruction": not rc["evidence_hashes_hold"], "edited_decision_detected_by_chain": not chain2["intact"],
            "chain_intact_with_only_an_artefact_edit": chain["intact"], "chain_broken_at_after_decision_edit": chain2["broken_at"][:1]}


# ---------------------------------------------------------------------------
# Copperfield: one page
# ---------------------------------------------------------------------------
COPPERFIELD_PAGE = (
    ("1", "The decision", "Draft the monthly borrowing-base certificate lines for the bank; a person signs and files", "Paul Brenner"),
    ("2", "The cost of a wrong answer", "A restated certificate; the bank's 60-day limit proposal puts the eligible figure at risk", "Paul Brenner"),
    ("3", "What it reads", "Lot register, lot dates, lot values: three tables, each with a named owner (Marta Kowalczyk)", "Marta Kowalczyk"),
    ("4", "Never", "Files nothing with the bank; changes no lot date; draws no figure without its known-on date", "Paul Brenner"),
    ("5", "Shadow", "Two month-ends drafted beside Marta's workbook; lot-level match and the restatement notice by day 6", "Marta Kowalczyk"),
    ("6", "Exit", "Every lot matched; restatement drafted by day 6; known-on date on every figure", "Paul Brenner"),
    ("7", "Pause", "Marta switches it off with one setting; tested the day before each certificate", "Marta Kowalczyk"),
    ("8", "Review", "After every certificate for the first three; then each quarter", "Paul Brenner"),
)
COPPERFIELD_MIN_PER_MONTH = 40      # assumption: Marta's upkeep of the page
COPPERFIELD_BASE_HOURS = 14         # Chapter 3: hours a month on the certificate by hand


def copperfield() -> dict:
    c = fr.copperfield()
    shadowed = 1
    gates = {"Intent and Design": "pass", "Build and Shadow": "pass" if shadowed >= 1 else "hold",
             "Production": "hold" if shadowed < 2 else "pass"}
    return {"accountable_executive": "Paul Brenner", "keeper": "Marta Kowalczyk", "page_lines": len(COPPERFIELD_PAGE),
            "signatures": 3, "gates_on_the_page": 3, "month_ends_shadowed": shadowed, "month_ends_required": 2, "decisions": gates,
            "january_known_on_day_3_usd": c["eligible_as_known_on_day_3"], "january_known_on_day_6_usd": c["eligible_as_known_on_day_6"],
            "restatement_usd": c["restatement_usd"], "lots": c["lots"], "lots_restated": c["lots_with_wrong_date_until_corrected"],
            "upkeep_minutes_a_month": COPPERFIELD_MIN_PER_MONTH,
            "upkeep_share_of_the_14_hours_pct": round(100 * COPPERFIELD_MIN_PER_MONTH / (COPPERFIELD_BASE_HOURS * 60), 1),
            "touch_rule": "an agent may not touch the bank certificate without the page signed"}


def copperfield_markdown() -> str:
    out = ["# One page: the certificate agent (Copperfield Dairy)", "", "Accountable executive: Paul Brenner. Keeper of the page: Marta Kowalczyk.", ""]
    for n, h, t, who in COPPERFIELD_PAGE:
        out.append(f"{n}. **{h}.** {t}. ({who})")
    out += ["", "Signed by Paul Brenner at three points: before design, before the first shadow month, before the agent drafts a live certificate."]
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------
# The standard, the register file
# ---------------------------------------------------------------------------
CLAUSES = (
    ("G1", "Five gates, in order: Intent, Design, Build, Shadow, Production. No gate is skipped; a pack for a gate is refused while the one before has not been passed."),
    ("G2", "Each gate has a pack. A pack holds the items the gate names, each with the document, its version, its owner, its signing date and a digest of the artefact stored beside the register."),
    ("G3", "The accountable executive signs every gate. The executive is not the owner of the decision. Where the COO owns the decision, the CFO is the executive."),
    ("G4", "The outcomes are pass, conditions, hold and refuse. Refuse means a rule was broken (an expired or superseded authority, a red cell, a missing never-list case, an executive who owns the decision); hold means evidence is missing."),
    ("G5", "A document cited in a pack must be current and in date on the day of the decision. Standards are reviewed every twelve months."),
    ("G6", "A pack names a reconstructor who is not the preparer, the owner or the executive, and who has re-derived the outcome from the pack alone before the executive signs."),
    ("G7", "A red cell refuses the Design gate. A red quality cell with no open incident refuses Design and Production: the register asks for the incident, not for a promise. (Second sentence added by amendment on Friday 2028-04-07, after the first session.)"),
    ("G8", "Production lasts 90 days, or until a trigger event: a red cell, a superseded standard in the pack, a source's upgrade, or a pause. Then the agent is at the Shadow gate again."),
    ("G9", "The gate register is append-only and chained. Internal audit reads it; it does not sign any pack."),
)


def standard_markdown() -> str:
    out = [f"# {STANDARD_ID}: the five gates and the accountable executive's pack", "",
           f"Signed Friday {STANDARD_SIGNED.isoformat()} by {EXECUTIVE}, {KEEPER}, Ingrid Solberg and {DEPUTY}. Read, and not signed, by {RECONSTRUCTOR}.", ""]
    for g in GATES:
        out += [f"## {g} gate: admits to {SPEC[g]['admits']}", ""]
        out += [f"- {c} {t}" for c, t in SPEC[g]["items"]]
        out += [f"- signs: {', '.join(SPEC[g]['signers'])}", ""]
    for k, t in CLAUSES:
        out += [f"**{k}.** {t}", ""]
    return "\n".join(out)


def register_csv() -> str:
    reg, rows = first_session()
    out = ["seq,agent,gate,submitted,decided,outcome,rules,conditions,executive,reconstructor"]
    for e, r in zip(reg.entries, rows):
        out.append(f'{e["seq"]},{r["agent"]},{r["gate"]},{r["submitted"]},{r["decided"]},{r["outcome"]},"{" ".join(r["rules"])}",{r["conditions"]},{r["executive"]},{e["pack"]["reconstructor"]}')
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------
# Failure injections
# ---------------------------------------------------------------------------
def inject_expired_standard() -> dict:
    """Check that a cited document exists, not that it is in date and current."""
    full, bad = score_regime(), score_regime(check_dates=False, check_versions=False)
    return {"inject": "expired-standard", "packs": bad["packs"], "defective_passed_full": full["defective_passed"],
            "defective_passed_dates_unchecked": bad["defective_passed"],
            "passed_with_expired": bad["passed_by_defect"].get("expired", 0), "passed_with_superseded": bad["passed_by_defect"].get("superseded", 0),
            "expired_or_superseded_in_set": sum(1 for p in synthetic_packs() if set(p["truth_defects"]) & {"expired", "superseded"})}


def inject_mean_score() -> dict:
    """Pass a pack on the mean of its item scores (0.85 or better), the way a dashboard would."""
    full, bad = score_regime(), score_regime(mean_score=0.85)
    pk = synthetic_packs()
    ms = [statistics.mean(i["score"] for i in p["items"]) for p in pk if p["truth_defects"]]
    return {"inject": "mean-score", "threshold": 0.85, "defective_passed_full": full["defective_passed"], "defective_passed_mean": bad["defective_passed"],
            "defective": bad["defective"], "red_packs_passed": sum(1 for p in pk if p["red"] and statistics.mean(i["score"] for i in p["items"]) >= 0.85),
            "red_packs": sum(1 for p in pk if p["red"]), "median_mean_score_of_defective": round(statistics.median(ms), 3), "clean_stopped_mean": bad["clean_stopped"]}


def inject_no_reconstructor() -> dict:
    """Decide on the keeper's recommendation; nobody re-derives the outcome from the pack alone."""
    full, bad = score_regime(), score_regime(need_reconstructor=False, trust_keeper=True)
    pk = synthetic_packs()
    return {"inject": "no-reconstructor", "defective_passed_with_reconstruction": full["defective_passed"], "defective_passed_on_recommendation": bad["defective_passed"],
            "recommended_pass_but_defective": sum(1 for p in pk if p["recommended"] == "pass" and p["truth_defects"]),
            "keeper_miss_probability_assumed": KEEPER_MISS_P, "packs": len(pk), "tamper": tamper_test()}


def injections() -> dict:
    return {"expired_standard": inject_expired_standard(), "mean_score": inject_mean_score(), "no_reconstructor": inject_no_reconstructor()}


def scoreboard() -> dict:
    s = session_summary()
    return {"agents_able_to_start": ["A1", "A3", "A5"], "agents_through_design": s["agents_through_design"], "agents_refused_at_design": s["agents_refused_at_design"],
            "decisions_on_first_session": s["decisions"], "outcomes": s["outcomes"], "decisions_reconstructed": f'{s["reconstructed"]} of {s["of"]}',
            "packs_with_named_reconstructor": s["packs_with_named_reconstructor"], "median_days_pack_to_decision": s["median_days_pack_to_decision"],
            "informal_2027_decisions_classified": len(BACKFILL), "of_which_with_a_signed_pack": 0, "red_quality_cells_without_incident": s["red_quality_cells_without_incident"],
            "standard": STANDARD_ID, "signed": STANDARD_SIGNED.isoformat()}


def run_chapter() -> dict:
    return {"seed": SEED, "standard": STANDARD_ID, "gates": {g: {"admits": SPEC[g]["admits"], "items": len(SPEC[g]["items"]), "signers": list(SPEC[g]["signers"])} for g in GATES},
            "backfill": backfill(), "session": session_summary(), "evaluator": evaluator_scores(), "copperfield": copperfield(), "scoreboard": scoreboard()}
