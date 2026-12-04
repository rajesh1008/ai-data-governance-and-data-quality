"""Chapter 36: a quality agent with stewards in the loop (Worked scenario; no language model is called).

The arc-three quality agent on the open purchase-order lines that the A4 supplier delivery chaser reads. Five stages:
profile the table; propose rules from the profile (a deterministic stand-in rule proposer) for the owner and steward to
confirm, edit or reject; detect with the confirmed rules; propose corrections as typed actions with evidence; approve per
record; write back through the ERP's own change interface as the approver; then check the outcome by re-reading the record.

Every number is computed from a seeded table (seed 20261064). The defect labels, the stewards' rule decisions, the stewards'
catch and error rates, the minutes per decision and the share of lines changed by buyers during review are stated inputs.
"""
from __future__ import annotations

import datetime as dt
import functools
import hashlib
import math
import random
from collections import Counter, OrderedDict

SEED = 20261064
SNAPSHOT = dt.date(2029, 10, 1)          # Mon 1 Oct 2029, open A4 lines
RULE_SESSION = dt.date(2029, 10, 2)      # Tue 2 Oct
DETECT = dt.date(2029, 10, 8)            # Mon 8 Oct
BULK_ASK = dt.date(2029, 10, 9)          # Tue 9 Oct
REVIEW_START = dt.date(2029, 10, 9)      # Tue 9 Oct
OUTCOME_CHECK = dt.date(2029, 10, 29)    # Mon 29 Oct
GATE = dt.date(2029, 11, 1)              # Thu 1 Nov, gate register entry 21
N_LINES = 6400
N_SUPPLIERS = 612
PLANTS = [f"P{i:02d}" for i in range(1, 27)]
UNITS = ["EA", "BOX", "KG", "M"]
PLACEHOLDERS = ["na@na.com", "none@none.com", "test@test.com"]
OWNER = "Joanna Kessler"
STEWARD = "Denise Okafor"
AGENT_CREDENTIAL = "svc-quality-agent"
DAILY_LIMIT = 60                          # Chapter 30's limit (condition C3)
RELEASE_THRESHOLD = 50000.0               # PO lines above this value need the buyer's release after a change

# stated defect rates (labelled by kind)
DEFECT_RATES = OrderedDict([("year_typo", 0.012), ("missing_confirmed", 0.020), ("placeholder_email", 0.015),
                            ("day_month_swap", 0.006), ("unit_mismatch", 0.004)])
# stated steward behaviour (Worked scenario inputs, after Chapter 30)
CATCH = {"no_evidence": 0.40, "evidence_strong": 0.70, "evidence_weak": 0.95}
WRONG_REJECT = {"no_evidence": 0.03, "evidence": 0.02}
MINUTES = {"no_evidence": 0.5, "evidence": 1.4, "bulk_total": 4.0}
CHANGED_DURING_REVIEW = 0.025             # share of proposed lines a buyer edits before the write
CLOSED_DURING_REVIEW = 0.010              # share received and closed before the write


def _iso(d):
    return d.isoformat()


def _hash(*parts) -> str:
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:12]


# ---------------------------------------------------------------------------
# The seeded table: open PO lines, the supplier master and the acknowledgement archive
# ---------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def table() -> dict:
    rng = random.Random(SEED)
    suppliers = []
    for s in range(1, N_SUPPLIERS + 1):
        dom = f"supplier{s:03d}.com"
        stale = rng.random() < 0.20
        suppliers.append({"supplier": f"S{s:04d}", "domain": dom, "contact": f"orders@{dom}",
                          "long_lead": rng.random() < 0.06, "master_stale": stale, "contact_changed": stale and rng.random() < 0.7,
                          "sunday": s in (41, 207, 388)})
    lines, truth = [], []
    for i in range(1, N_LINES + 1):
        sup = suppliers[rng.randrange(N_SUPPLIERS)]
        plant = PLANTS[rng.randrange(len(PLANTS))]
        po_date = SNAPSHOT - dt.timedelta(days=rng.randint(5, 200))
        lead = rng.randint(150, 360) if sup["long_lead"] else rng.randint(14, 120)
        acknowledged = rng.random() < 0.93
        confirmed = po_date + dt.timedelta(days=lead + rng.randint(-5, 10)) if acknowledged else None
        if confirmed and confirmed.weekday() == 6 and not sup["sunday"]:
            confirmed += dt.timedelta(days=1)
        unit = UNITS[rng.choices(range(4), weights=[70, 15, 10, 5])[0]]
        qty = rng.randint(1, 400) if unit in ("EA", "BOX") else round(rng.uniform(5, 900), 1)
        price = round(rng.uniform(2, 180) * (12 if unit == "BOX" else 1), 2)
        email = sup["contact"] if rng.random() < 0.7 else f"{rng.choice(['sales', 'acct', 'ops'])}{rng.randint(1, 9)}@{sup['domain']}"
        has_ack_doc = acknowledged and rng.random() < 0.85
        reconf = has_ack_doc and rng.random() < 0.12
        docs = []
        if has_ack_doc:
            docs.append((f"ACK-{i:05d}-1", confirmed - dt.timedelta(days=rng.randint(7, 28)) if reconf else confirmed))
            if reconf:
                docs.append((f"ACK-{i:05d}-2", confirmed))
        line = {"line": f"POL-{i:05d}", "plant": plant, "supplier": sup["supplier"], "po_date": po_date, "confirmed": confirmed,
                "acknowledged": acknowledged, "email": email, "unit": unit, "qty": qty, "price": price,
                "value": round(qty * price, 2), "ack_docs": docs, "ack_doc": docs[0][0] if docs else None, "ack_date": docs[0][1] if docs else None}
        kind = None
        u = rng.random(); acc = 0.0
        for k, r in DEFECT_RATES.items():
            acc += r
            if u < acc:
                kind = k
                break
        true_line = dict(line)
        if kind == "year_typo" and confirmed:
            bad = confirmed.replace(year=confirmed.year + rng.choice([-10, 63, 1]))
            line["confirmed"] = bad
        elif kind == "missing_confirmed" and confirmed:
            line["confirmed"] = None
        elif kind == "placeholder_email":
            line["email"] = rng.choice(PLACEHOLDERS)
            true_line["email"] = f"buyers@{sup['domain']}" if sup["contact_changed"] else sup["contact"]
        elif kind == "day_month_swap" and confirmed and confirmed.day <= 12 and confirmed.day != confirmed.month:
            sw = dt.date(confirmed.year, confirmed.day, confirmed.month)
            line["confirmed"] = sw
        elif kind == "unit_mismatch" and unit == "BOX":
            line["unit"] = "EA"
        else:
            kind = None
        line["defect"] = kind
        line["true"] = {"confirmed": true_line["confirmed"], "email": true_line["email"], "unit": true_line["unit"]}
        lines.append(line)
    return {"lines": lines, "suppliers": {s["supplier"]: s for s in suppliers}}


def lines() -> list[dict]:
    return table()["lines"]


def contract_price(line) -> float:
    """Category contract price per order unit as the contract list states it (a separate source: boxes of twelve are priced per box)."""
    return line["price"] / 12 if (line["unit"] == "EA" and line["true"]["unit"] == "BOX") else line["price"]


@functools.lru_cache(maxsize=1)
def _domain_counts() -> Counter:
    return Counter(l["email"].split("@")[1] for l in lines())


# ---------------------------------------------------------------------------
# Stage 1: profile
# ---------------------------------------------------------------------------
def profile() -> dict:
    L = lines()
    n = len(L)
    conf = [l for l in L if l["confirmed"]]
    leads = sorted((l["confirmed"] - l["po_date"]).days for l in conf)
    emails = Counter(l["email"] for l in L)
    return {"snapshot": _iso(SNAPSHOT), "lines": n, "suppliers": len({l["supplier"] for l in L}), "plants": len({l["plant"] for l in L}),
            "confirmed_date_filled": round(len(conf) / n, 4), "acknowledged": sum(l["acknowledged"] for l in L),
            "lead_days_p01": leads[int(0.01 * len(leads))], "lead_days_p99": leads[int(0.99 * len(leads))], "lead_days_max": leads[-1],
            "confirmed_year_values": dict(sorted(Counter(l["confirmed"].year for l in conf).items())),
            "most_common_emails": [[e, c] for e, c in emails.most_common(3)],
            "units": dict(Counter(l["unit"] for l in L).most_common()), "ack_documents": sum(1 for l in L if l["ack_doc"])}


def defects() -> dict:
    c = Counter(l["defect"] for l in lines() if l["defect"])
    return {"defective_lines": sum(c.values()), "by_kind": {k: c.get(k, 0) for k in DEFECT_RATES}}


# ---------------------------------------------------------------------------
# Stage 2: rules proposed from the profile; the steward's decisions are stated inputs
# ---------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def _p():
    return profile()


def _rule_preds():
    p = _p()
    top = p["most_common_emails"][0][0]
    return OrderedDict([
        ("QR-01", ("confirmed_date is not null", lambda l: l["confirmed"] is not None)),
        ("QR-02", ("confirmed_date year is the PO year or the next", lambda l: l["confirmed"] is None or l["confirmed"].year in (l["po_date"].year, l["po_date"].year + 1))),
        ("QR-03", ("confirmed_date on or after po_date", lambda l: l["confirmed"] is None or l["confirmed"] >= l["po_date"])),
        ("QR-04", (f"confirmed_date within {p['lead_days_p99']} days of po_date (profile p99)", lambda l: l["confirmed"] is None or (l["confirmed"] - l["po_date"]).days <= p["lead_days_p99"])),
        ("QR-05", ("contact_email matches name@domain", lambda l: "@" in l["email"] and "." in l["email"].split("@")[1])),
        ("QR-06", ("contact_email domain seen at least 5 times", lambda l: _domain_counts()[l["email"].split("@")[1]] >= 5)),
        ("QR-07", ("unit_price within a factor of 3 of the category contract price per order unit", lambda l: l["price"] <= 3 * contract_price(l))),
        ("QR-08", ("order_unit in EA, BOX, KG, M", lambda l: l["unit"] in UNITS)),
        ("QR-09", ("supplier among the 30 most frequent", None)),
        ("QR-10", ("confirmed_date not on a Sunday", lambda l: l["confirmed"] is None or l["confirmed"].weekday() != 6)),
        ("QR-11", ("plant on the approved plant list", lambda l: l["plant"] in PLANTS)),
        ("QR-12", ("email is not a placeholder address", lambda l: l["email"] not in PLACEHOLDERS)),
    ])


# Decisions written at the Tue 2 Oct session (stated inputs). Edited rules carry the edit.
DECISIONS = OrderedDict([
    ("QR-01", ("edited", "confirmed_date is not null when the line is acknowledged", "Denise: unacknowledged lines have no date by design")),
    ("QR-02", ("confirmed", None, "")),
    ("QR-03", ("confirmed", None, "")),
    ("QR-04", ("edited", "confirmed_date within 330 days of po_date (Joanna's draft limit, Chapter 19)", "Joanna: the limit is the owner's, not the profile's; past 330 days a line is checked, not assumed wrong")),
    ("QR-05", ("confirmed", None, "")),
    ("QR-06", ("rejected", None, "Denise: a new supplier has one line; frequency is not validity")),
    ("QR-07", ("confirmed", None, "")),
    ("QR-08", ("confirmed", None, "")),
    ("QR-09", ("rejected", None, "Joanna: 612 suppliers; the rule describes this month")),
    ("QR-10", ("rejected", None, "Denise: three suppliers confirm Sundays for Monday dock slots")),
    ("QR-11", ("confirmed", None, "")),
    ("QR-12", ("added", "email is not a placeholder address", "Denise added it; the proposer had nothing for placeholders")),
])


def _effective_rules():
    P = _rule_preds()
    out = OrderedDict()
    for rid, (dec, edit, _) in DECISIONS.items():
        if dec == "rejected":
            continue
        if rid == "QR-01":
            out[rid] = lambda l: l["confirmed"] is not None or not _looks_acknowledged(l)
        elif rid == "QR-04":
            out[rid] = lambda l: l["confirmed"] is None or (l["confirmed"] - l["po_date"]).days <= 330
        else:
            out[rid] = P[rid][1]
    return out


def _looks_acknowledged(l) -> bool:
    """The ERP flag the steward points to: acknowledgement received (true for the line's real state)."""
    return l["acknowledged"]


def _fails(pred, l) -> bool:
    return not pred(l)


def rule_proposals() -> list[dict]:
    """The proposer's twelve candidates (eleven from the profile plus the steward's added QR-12), each with what it would flag."""
    P = _rule_preds()
    out = []
    for rid, (text, pred) in P.items():
        dec, edit, reason = DECISIONS[rid]
        if pred is None:
            top30 = {s for s, _ in Counter(l["supplier"] for l in lines()).most_common(30)}
            pred = lambda l, t=top30: l["supplier"] in t
        flagged = [l for l in lines() if _fails(pred, l)]
        out.append({"rule": rid, "proposed_text": text if dec != "added" else None, "decision": dec, "edited_text": edit, "reason": reason,
                    "would_flag": len(flagged) if dec != "added" else None,
                    "of_which_defective": sum(1 for l in flagged if l["defect"]) if dec != "added" else None})
    return out


def rule_session() -> dict:
    rp = rule_proposals()
    c = Counter(r["decision"] for r in rp)
    rejected = [r for r in rp if r["decision"] == "rejected"]
    ER = _effective_rules()
    return {"date": _iso(RULE_SESSION), "proposed_by_the_stand_in": sum(1 for r in rp if r["decision"] != "added"),
            "confirmed": c["confirmed"], "edited": c["edited"], "rejected": c["rejected"], "added_by_steward": c["added"],
            "rejected_rules_would_have_flagged": sum(r["would_flag"] for r in rejected),
            "of_which_defective": sum(r["of_which_defective"] for r in rejected),
            "edited_rules_flag": {rid: sum(1 for l in lines() if _fails(ER[rid], l)) for rid in ("QR-01", "QR-04")},
            "added_rule_flags": sum(1 for l in lines() if _fails(ER["QR-12"], l)),
            "minutes": 90, "people": [OWNER, STEWARD]}


# ---------------------------------------------------------------------------
# Stage 3: detect with the confirmed rules
# ---------------------------------------------------------------------------
def findings(rules=None) -> list[dict]:
    R = rules or _effective_rules()
    out = []
    for l in lines():
        hit = [rid for rid, pred in R.items() if _fails(pred, l)]
        if hit:
            out.append({"line": l["line"], "rules": hit, "defect": l["defect"]})
    return out


def detection(rules=None) -> dict:
    F = findings(rules)
    tp = sum(1 for f in F if f["defect"]); fp = len(F) - tp
    D = defects()
    found = Counter(f["defect"] for f in F if f["defect"])
    missed = {k: D["by_kind"][k] - found.get(k, 0) for k in DEFECT_RATES}
    return {"findings": len(F), "true_findings": tp, "false_findings": fp, "defective_lines": D["defective_lines"],
            "missed": sum(missed.values()), "missed_by_kind": missed, "found_by_kind": {k: found.get(k, 0) for k in DEFECT_RATES}}


# ---------------------------------------------------------------------------
# Stage 4: proposals as typed actions with evidence
# ---------------------------------------------------------------------------
ACTION_TYPES = OrderedDict([
    ("correct_confirmed_date", {"field": "confirmed_date", "owner": OWNER, "approver": "steward of A4 lines (named person)",
                                "preconditions": ["line open", "record version unchanged since proposal", "new date on or after po_date"],
                                "write_path": "ERP change interface, as the approver", "side_effects": ["change document", "notice to the line's buyer"],
                                "valid_for_working_days": 5}),
    ("correct_contact_email", {"field": "contact_email", "owner": OWNER, "approver": "steward of A4 lines (named person)",
                               "preconditions": ["line open", "record version unchanged since proposal", "address on the supplier's domain"],
                               "write_path": "ERP change interface, as the approver", "side_effects": ["change document", "notice to the line's buyer"],
                               "valid_for_working_days": 5}),
    ("correct_order_unit", {"field": "order_unit", "owner": OWNER, "approver": "steward of A4 lines (named person)",
                            "preconditions": ["line open", "record version unchanged since proposal", "value unchanged by the correction"],
                            "write_path": "ERP change interface, as the approver", "side_effects": ["change document", "notice to the line's buyer", "release by the buyer above $50,000"],
                            "valid_for_working_days": 5}),
])


def _version(l) -> str:
    return _hash(l["line"], l["confirmed"], l["email"], l["unit"], l["qty"], l["price"])


@functools.lru_cache(maxsize=1)
def proposals() -> list[dict]:
    L = lines_by_id()
    sup = table()["suppliers"]
    out, cannot, dismissed = [], [], []
    for f in findings():
        l = L[f["line"]]
        rules = f["rules"]
        prop = None
        if any(r in rules for r in ("QR-01", "QR-02", "QR-03", "QR-04", "QR-10")):
            if l["ack_doc"]:
                if l["ack_date"] == l["confirmed"]:
                    if not any(r in rules for r in ("QR-05", "QR-12")):
                        dismissed.append({"line": l["line"], "rules": rules, "reason": "evidence confirms the recorded value"})
                        continue
                    s = sup[l["supplier"]]
                    prop = ("correct_contact_email", l["email"], s["contact"], "weak" if s["master_stale"] else "strong",
                            "supplier master contact, last verified over a year ago" if s["master_stale"] else "supplier master contact", f"SM-{l['supplier']}")
                else:
                    prop = ("correct_confirmed_date", l["confirmed"], l["ack_date"], "strong", "acknowledgement document", l["ack_doc"])
            elif l["confirmed"] is not None and "QR-02" in rules:
                y0 = l["po_date"].year
                cand = l["confirmed"].replace(year=y0)
                guess = cand if cand >= l["po_date"] else l["confirmed"].replace(year=y0 + 1)
                prop = ("correct_confirmed_date", l["confirmed"], guess, "weak", "year inferred from the PO date", None)
            elif l["confirmed"] is not None and "QR-03" in rules and l["confirmed"].day <= 12:
                guess = dt.date(l["confirmed"].year, l["confirmed"].day, l["confirmed"].month)
                prop = ("correct_confirmed_date", l["confirmed"], guess, "weak", "day and month read the other way", None)
        elif any(r in rules for r in ("QR-05", "QR-12")):
            s = sup[l["supplier"]]
            strength = "weak" if s["master_stale"] else "strong"
            kind = "supplier master contact, last verified over a year ago" if s["master_stale"] else "supplier master contact"
            prop = ("correct_contact_email", l["email"], s["contact"], strength, kind, f"SM-{l['supplier']}")
        elif "QR-07" in rules:
            prop = ("correct_order_unit", l["unit"], "BOX", "strong", "category contract price per box of twelve", f"CT-{l['plant']}")
        if prop is None:
            cannot.append({"line": l["line"], "rules": rules, "reason": "no evidence the agent may use; routed to the buyer"})
            continue
        at, before, after, strength, ev_kind, ev_ref = prop
        field = ACTION_TYPES[at]["field"]
        truth = l["true"]["confirmed" if field == "confirmed_date" else ("email" if field == "contact_email" else "unit")]
        out.append({"proposal": f"QP-{len(out) + 1:04d}", "line": l["line"], "action_type": at, "field": field,
                    "before": None if before is None else str(before), "after": str(after), "evidence_strength": strength,
                    "evidence_kind": ev_kind, "evidence_ref": ev_ref, "rules": rules, "record_version": _version(l),
                    "value": l["value"], "correct": str(after) == str(truth)})
    proposals.cannot = cannot
    proposals.dismissed = dismissed
    return out


def wrong_by_cause() -> dict:
    """Why each wrong proposal is wrong (read from the seeded truth, which the agent never sees)."""
    c = Counter()
    for p in proposals():
        if p["correct"]:
            continue
        l = lines_by_id()[p["line"]]
        if p["evidence_kind"] == "acknowledgement document" and len(l["ack_docs"]) > 1:
            c["first of two acknowledgements used"] += 1
        elif p["action_type"] == "correct_contact_email":
            c["supplier contact changed since the master was verified"] += 1
        elif p["evidence_kind"] == "year inferred from the PO date":
            c["year inferred wrongly"] += 1
        else:
            c["other"] += 1
    return dict(c.most_common())


def dismissed_by_evidence() -> list[dict]:
    proposals()
    return proposals.dismissed


def cannot_decide() -> list[dict]:
    proposals()
    return proposals.cannot


def proposal_summary() -> dict:
    P = proposals()
    by = Counter(p["action_type"] for p in P)
    st = Counter(p["evidence_strength"] for p in P)
    wrong = [p for p in P if not p["correct"]]
    return {"findings": len(findings()), "proposals": len(P), "cannot_decide": len(cannot_decide()), "dismissed_by_evidence": len(dismissed_by_evidence()),
            "by_action_type": dict(by), "by_evidence": dict(st), "wrong_proposals": len(wrong),
            "wrong_by_evidence": dict(Counter(p["evidence_strength"] for p in wrong)), "wrong_by_cause": wrong_by_cause(),
            "wrong_on_records_with_no_defect": sum(1 for p in wrong if lines_by_id()[p["line"]]["defect"] is None)}


@functools.lru_cache(maxsize=1)
def lines_by_id() -> dict:
    return {l["line"]: l for l in lines()}


def example_proposal() -> dict:
    """The first strong-evidence confirmed-date proposal on a year typo, printed in full."""
    for p in proposals():
        if p["action_type"] == "correct_confirmed_date" and p["evidence_strength"] == "strong" and lines_by_id()[p["line"]]["defect"] == "year_typo":
            l = lines_by_id()[p["line"]]
            return {"proposal": p["proposal"], "action_type": p["action_type"], "line": p["line"], "plant": l["plant"], "supplier": l["supplier"],
                    "field": p["field"], "before": p["before"], "after": p["after"],
                    "evidence": {"kind": p["evidence_kind"], "ref": p["evidence_ref"], "excerpt": f"confirmed delivery date {p['after']}"},
                    "rules_failed": p["rules"], "record_version": p["record_version"], "owner": OWNER, "approver": "named steward",
                    "write_path": ACTION_TYPES[p["action_type"]]["write_path"], "valid_until_working_days": 5, "drafted_by": "stand-in proposer"}


# ---------------------------------------------------------------------------
# Stage 5: approval, three ways (common random numbers across arms)
# ---------------------------------------------------------------------------
def _draws():
    rng = random.Random(SEED + 2)
    return {p["proposal"]: rng.random() for p in proposals()}


def approve(arm: str) -> dict:
    P = proposals(); U = _draws()
    accepted = []
    for p in P:
        u = U[p["proposal"]]
        if arm == "bulk":
            ok = True
        elif arm == "per_record_no_evidence":
            ok = (u >= CATCH["no_evidence"]) if not p["correct"] else (u >= WRONG_REJECT["no_evidence"])
        elif arm == "per_record_with_evidence":
            c = CATCH["evidence_strong"] if p["evidence_strength"] == "strong" else CATCH["evidence_weak"]
            ok = (u >= c) if not p["correct"] else (u >= WRONG_REJECT["evidence"])
        else:
            raise ValueError(arm)
        if ok:
            accepted.append(p)
    wrong_acc = [p for p in accepted if not p["correct"]]
    right_rej = sum(1 for p in P if p["correct"]) - sum(1 for p in accepted if p["correct"])
    minutes = MINUTES["bulk_total"] if arm == "bulk" else len(P) * MINUTES["no_evidence" if arm == "per_record_no_evidence" else "evidence"]
    days = 1 if arm == "bulk" else math.ceil(len(P) / DAILY_LIMIT)
    return {"arm": arm, "proposals": len(P), "accepted": len(accepted), "wrong_accepted": len(wrong_acc),
            "right_rejected": right_rej, "minutes": round(minutes, 1), "review_days": days,
            "wrong_accepted_value": round(sum(p["value"] for p in wrong_acc), 2)}


def approval_arms() -> list[dict]:
    return [approve(a) for a in ("bulk", "per_record_no_evidence", "per_record_with_evidence")]


def review_calendar() -> dict:
    n = len(proposals())
    days, d = [], REVIEW_START
    left = n
    while left > 0:
        if d.weekday() < 5:
            k = min(DAILY_LIMIT, left); days.append((d, k)); left -= k
        d += dt.timedelta(days=1)
    return {"proposals": n, "limit_per_day": DAILY_LIMIT, "first_day": f"{days[0][0].strftime('%a')} {_iso(days[0][0])}",
            "last_day": f"{days[-1][0].strftime('%a')} {_iso(days[-1][0])}", "working_days": len(days), "last_day_count": days[-1][1]}


# ---------------------------------------------------------------------------
# Stage 6: write back through the system's own controls; outcome check
# ---------------------------------------------------------------------------
def _write_draws():
    rng = random.Random(SEED + 3)
    return {p["proposal"]: rng.random() for p in proposals()}


@functools.lru_cache(maxsize=4)
def write_back(path: str = "change_interface") -> dict:
    """Write the per-record, evidence-shown approvals. path: change_interface (as the approver) or direct_table (agent credential)."""
    acc = {p["proposal"] for p in proposals() if p["proposal"] in _accepted_ids("per_record_with_evidence")}
    W = _write_draws()
    res = Counter(); rows = []
    for p in proposals():
        if p["proposal"] not in acc:
            continue
        u = W[p["proposal"]]
        changed = u < CHANGED_DURING_REVIEW
        closed = CHANGED_DURING_REVIEW <= u < CHANGED_DURING_REVIEW + CLOSED_DURING_REVIEW
        needs_release = p["action_type"] == "correct_order_unit" or p["value"] > RELEASE_THRESHOLD
        if path == "change_interface":
            if changed:
                r = "refused: record version changed (re-proposed)"
            elif closed:
                r = "refused: line closed"
            elif needs_release:
                r = "accepted: pending buyer release"
            else:
                r = "written"
        else:
            r = "overwrote a buyer's newer change" if changed else ("wrote to a closed line" if closed else "written without change document")
        res[r] += 1
        rows.append({"proposal": p["proposal"], "line": p["line"], "result": r})
    return {"path": path, "approved": len(acc), "results": dict(sorted(res.items())), "_rows": rows}


@functools.lru_cache(maxsize=4)
def _accepted_ids(arm: str) -> frozenset:
    P = proposals(); U = _draws(); out = set()
    for p in P:
        u = U[p["proposal"]]
        if arm == "per_record_with_evidence":
            c = CATCH["evidence_strong"] if p["evidence_strength"] == "strong" else CATCH["evidence_weak"]
            ok = (u >= c) if not p["correct"] else (u >= WRONG_REJECT["evidence"])
        else:
            ok = True
        if ok:
            out.add(p["proposal"])
    return frozenset(out)


def outcome_check() -> dict:
    """Re-read every record the agent's own log marks as done. The first design logged 'done' on an accepted API call."""
    w = write_back("change_interface")
    logged_done = sum(v for k, v in w["results"].items() if k.startswith("accepted") or k == "written")
    in_effect = w["results"].get("written", 0)
    pending = w["results"].get("accepted: pending buyer release", 0)
    return {"date": _iso(OUTCOME_CHECK), "agent_log_says_done": logged_done, "re_read_shows_new_value": in_effect,
            "pending_buyer_release": pending, "refused_and_reproposed": w["results"].get("refused: record version changed (re-proposed)", 0),
            "refused_line_closed": w["results"].get("refused: line closed", 0)}


def direct_write_comparison() -> dict:
    a = write_back("change_interface")["results"]; b = write_back("direct_table")["results"]
    return {"change_interface": a, "direct_table": b}


# ---------------------------------------------------------------------------
# Evidence trail and the log
# ---------------------------------------------------------------------------
def evidence_trail_fields() -> list[str]:
    return ["proposal", "line", "action_type", "field", "before", "after", "evidence_kind", "evidence_ref", "rules", "record_version",
            "drafted_by", "decided_by", "decision", "evidence_shown", "seconds", "write_result", "outcome", "change_document"]


def log_csv() -> str:
    cols = ("proposal", "line", "action_type", "field", "before", "after", "evidence_strength", "evidence_kind", "evidence_ref", "record_version",
            "correct", "bulk", "per_record_no_evidence", "per_record_with_evidence", "write_result")
    acc = {a: _accepted_ids(a) if a != "per_record_no_evidence" else None for a in ("bulk", "per_record_with_evidence")}
    U = _draws()
    wr = {r["proposal"]: r["result"] for r in write_back("change_interface")["_rows"]}
    out = [",".join(cols)]
    for p in proposals():
        u = U[p["proposal"]]
        ne = (u >= CATCH["no_evidence"]) if not p["correct"] else (u >= WRONG_REJECT["no_evidence"])
        we = p["proposal"] in acc["per_record_with_evidence"]
        row = [p["proposal"], p["line"], p["action_type"], p["field"], p["before"] or "", p["after"], p["evidence_strength"], p["evidence_kind"],
               p["evidence_ref"] or "", p["record_version"], int(p["correct"]), "accept", "accept" if ne else "reject", "accept" if we else "reject",
               wr.get(p["proposal"], "")]
        out.append(",".join(str(x).replace(",", ";") for x in row))
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------
# The action layer's checks on a decision (what the ERP write is allowed to carry)
# ---------------------------------------------------------------------------
NAMED_APPROVERS = {"Denise Okafor", "Joanna Kessler"}


def action_layer_check(decision: dict) -> list[str]:
    """Refusals for one decision. A decision names one proposal, one approver, the record version it saw and whether the evidence was shown."""
    errs = []
    if len(decision.get("proposals", [])) != 1:
        errs.append("E-bulk: one decision covers more than one record")
    who = decision.get("approver", "")
    if who.startswith("svc-"):
        errs.append("E-signer: a service credential is not a signature")
    elif who not in NAMED_APPROVERS:
        errs.append("E-signer: approver is not a named steward or owner of A4 lines")
    if not decision.get("evidence_shown"):
        errs.append("E-evidence: the evidence panel was not opened")
    if decision.get("version_seen") != decision.get("version_now"):
        errs.append("E-version: record changed since the proposal; re-propose")
    return errs


def action_layer_examples() -> dict:
    p = proposals()[0]
    v = p["record_version"]
    good = {"proposals": [p["proposal"]], "approver": STEWARD, "evidence_shown": True, "version_seen": v, "version_now": v}
    return OrderedDict([
        ("per record, named steward, evidence shown", action_layer_check(good)),
        (f"{len(proposals())} proposals in one decision", action_layer_check({**good, "proposals": [x["proposal"] for x in proposals()]})),
        ("approved as the agent's credential", action_layer_check({**good, "approver": AGENT_CREDENTIAL})),
        ("evidence panel not opened", action_layer_check({**good, "evidence_shown": False})),
        ("buyer changed the line after the proposal", action_layer_check({**good, "version_now": "0" * 12})),
    ])


# ---------------------------------------------------------------------------
# Failure injections
# ---------------------------------------------------------------------------
def inject_bulk_approve() -> dict:
    b = approve("bulk"); e = approve("per_record_with_evidence")
    return {"approved_in_one_decision": b["accepted"], "wrong_corrections_written": b["wrong_accepted"],
            "on_records_with_no_defect": proposal_summary()["wrong_on_records_with_no_defect"],
            "per_record_with_evidence_wrong_accepted": e["wrong_accepted"], "decision_records_with_evidence_shown": 0,
            "refused_by_the_action_layer": "E-bulk: one decision covers more than one record"}


def inject_service_credential_signs() -> dict:
    n = len(_accepted_ids("per_record_with_evidence"))
    return {"approvals_recorded_as": AGENT_CREDENTIAL, "approvals": n, "accepted_by_the_action_layer": 0,
            "refused": n, "reason": "E-signer: a service credential is not a signature"}


def inject_rules_unreviewed() -> dict:
    P = _rule_preds()
    R = OrderedDict()
    for rid, (text, pred) in P.items():
        if rid == "QR-12":
            continue
        if pred is None:
            top30 = {s for s, _ in Counter(l["supplier"] for l in lines()).most_common(30)}
            pred = lambda l, t=top30: l["supplier"] in t
        R[rid] = pred
    d = detection(R); base = detection()
    return {"rules": len(R), "findings": d["findings"], "false_findings": d["false_findings"], "missed": d["missed"],
            "placeholder_emails_missed": d["missed_by_kind"]["placeholder_email"],
            "reviewed_rules_findings": base["findings"], "reviewed_rules_false_findings": base["false_findings"], "reviewed_rules_missed": base["missed"]}


def injections() -> dict:
    return {"bulk-approve": inject_bulk_approve(), "service-credential-signs": inject_service_credential_signs(),
            "rules-unreviewed": inject_rules_unreviewed()}


# ---------------------------------------------------------------------------
# Copperfield Dairy: lot dates
# ---------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def copperfield() -> dict:
    rng = random.Random(SEED + 4)
    lots = 380
    flagged = []
    for i in range(1, lots + 1):
        if i % 29 == 0:
            flagged.append({"lot": f"L{i:04d}", "kind": "lot dated next year", "scale_ticket_agrees_with_proposal": rng.random() > 0.12})
    wrong = [f for f in flagged if not f["scale_ticket_agrees_with_proposal"]]
    return {"month_end": "2029-10-31", "lots": lots, "proposals": len(flagged), "evidence": "scale ticket date",
            "wrong_proposals": len(wrong), "approved": len(flagged) - len(wrong), "rejected_by_marta": len(wrong),
            "minutes": round(len(flagged) * 0.75, 1), "write_path": "the ERP's lot-date correction screen, as Marta"}


# ---------------------------------------------------------------------------
# Scoreboard, run, report
# ---------------------------------------------------------------------------
def scoreboard() -> dict:
    e = approve("per_record_with_evidence"); b = approve("bulk"); o = outcome_check()
    return {"falls_recorded": 4, "gate_register_entries": 21, "gate_21": "Build gate, quality agent write-back, Thu 1 Nov 2029, pass",
            "corrections_written_per_record": o["re_read_shows_new_value"], "pending_buyer_release": o["pending_buyer_release"],
            "wrong_corrections_written_per_record": e["wrong_accepted"], "wrong_corrections_bulk_counterfactual": b["wrong_accepted"],
            "cannot_decide_routed_to_buyers": len(cannot_decide()), "registered_exceptions": 1,
            "approved_definitions_live": "18 of 20", "copilot": "no decision recorded", "production_pack": "held under P-RED, C1 to C3 carried"}


def timeline() -> list[dict]:
    ev = [(SNAPSHOT, "Snapshot of 6,400 open A4 lines; the agent profiles them"),
          (RULE_SESSION, "Rule session: Joanna Kessler and Denise Okafor decide the proposer's eleven rules and add one"),
          (DETECT, "Detection run with the confirmed rules; proposals drafted as typed actions"),
          (BULK_ASK, "Request to approve the proposals in one batch; refused"),
          (REVIEW_START, "Per-record review starts at 60 a day"),
          (OUTCOME_CHECK, "Outcome check: every record the agent logged as done is re-read"),
          (GATE, "Gate register entry 21: Build gate for the write-back, pass")]
    return [{"date": _iso(d), "weekday": d.strftime("%a"), "event": e} for d, e in ev]


def run_chapter() -> dict:
    return {"seed": SEED, "profile": profile(), "defects": defects(), "rule_session": rule_session(), "detection": detection(),
            "proposals": proposal_summary(), "example_proposal": example_proposal(), "approval_arms": approval_arms(),
            "review_calendar": review_calendar(), "write_back": {k: v for k, v in write_back().items() if k != "_rows"},
            "outcome_check": outcome_check(), "action_layer": action_layer_examples(), "direct_write_comparison": direct_write_comparison(), "copperfield": copperfield(),
            "scoreboard": scoreboard()}


def report_markdown() -> str:
    d = detection(); s = proposal_summary(); o = outcome_check()
    L = ["# Chapter 36: quality agent with stewards in the loop (halden-kit, Worked scenario)", "",
         f"Seed {SEED}. {N_LINES} open A4 purchase-order lines at {SNAPSHOT.isoformat()}. No model called.", "",
         "## Detection", "", f"- Findings {d['findings']} (true {d['true_findings']}, false {d['false_findings']}); defective lines {d['defective_lines']}; missed {d['missed']}", "",
         "## Proposals", "", f"- {s['proposals']} proposals; {s['cannot_decide']} routed to buyers; wrong proposals {s['wrong_proposals']}", "",
         "## Approval", ""] + [f"- {a['arm']}: accepted {a['accepted']}, wrong accepted {a['wrong_accepted']}, minutes {a['minutes']}" for a in approval_arms()] + [
         "", "## Outcome check", "", f"- Agent log says done {o['agent_log_says_done']}; re-read shows the new value {o['re_read_shows_new_value']}; pending release {o['pending_buyer_release']}", "",
         "## Timeline", ""] + [f"- {e['weekday']} {e['date']}: {e['event']}" for e in timeline()]
    return "\n".join(L) + "\n"
