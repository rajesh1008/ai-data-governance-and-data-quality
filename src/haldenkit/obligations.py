"""Chapter 42: regulation for governed data and AI, mapped from obligations to the evidence the supply side already
produces (Worked scenario; no language model is called).

On Thu 22 Aug 2030 the audit committee asked for one page: every rule that binds Halden's data and AI, and beside each
the paper Halden would hand over if asked. This module holds the regimes Ingrid Solberg's team put on the map with
their applicability (binds, binds by contract, to decide, reference, does not bind), the obligations read from each
regime's text, the evidence artefacts the earlier chapters produce, the mapping between them, the evidence drill
(sampled requests answered against the clock), Copperfield, the gate check and three failure injections.

What the kit counts is rows and their states: which obligation has an artefact, whether that artefact is current,
stale, missing or a policy statement only, and how long it takes to produce. Whether a regulator would accept an
artefact is not modelled; that is counsel's judgement and is labelled as such in the chapter. Stated inputs: the
regime list and applicability, the obligation rows, the artefact states and their days to produce, the drill size and
the two-working-day target. Seed 20261070.
"""
from __future__ import annotations

import datetime as dt
import random
from collections import Counter, OrderedDict

SEED = 20261070
COMMITTEE = dt.date(2030, 8, 22)      # Thu: Dorothy Ellery asks for the one-page map
QUESTIONNAIRE = dt.date(2030, 9, 2)   # Mon: an EU machine builder's supplier questionnaire arrives
WORKSHOP = dt.date(2030, 9, 5)        # Thu: first mapping session (Ingrid, Elena, Patrick, Ravi)
DRILL = dt.date(2030, 9, 19)          # Thu: evidence drill run by Patrick Mulcahy's team
COPPERFIELD = dt.date(2030, 9, 27)    # Fri: Marta's map
SIGNED = dt.date(2030, 10, 3)         # Thu: HAL-STD-REG-001 signed
GATE = dt.date(2030, 10, 17)          # Thu: gate register entry 27
STANDARD = "HAL-STD-REG-001"
DRILL_SIZE = 24                       # stated: requests drawn by internal audit
TARGET_DAYS = 2                       # stated: working days to produce an artefact
AS_OF = "2026-12-04"                  # the day the legal texts were read for the chapter (author's note, not Halden's)

# regime id: (name, applicability, why, owner)
REGIMES = OrderedDict([
    ("SOX-302", ("Disclosure controls and procedures (SOX 302, Rule 13a-15)", "binds", "US-listed issuer", "Steven Kaminski")),
    ("SOX-404", ("Internal control over financial reporting (SOX 404, Item 308)", "binds", "US-listed issuer", "Steven Kaminski")),
    ("US-CA", ("California privacy law and the CPPA regulations", "binds", "sales and engineering office in California (counsel's list)", "Ingrid Solberg")),
    ("US-EAR", ("Export Administration Regulations (deemed export)", "binds", "controlled drawings; engineers of several nationalities", "Ingrid Solberg")),
    ("MX-DP", ("Mexico's private-sector data protection law", "binds", "three plants and their employees in Mexico", "Ingrid Solberg")),
    ("EU-AIA", ("EU AI Act Articles 10, 4a and 14 (consolidated text)", "binds by contract", "EU machine builders pass Article 10 questions to suppliers", "Elena Vasquez")),
    ("EU-DATA", ("EU Data Act (connected-product data)", "binds", "HX hydraulic units with sensor modules sold in the EU", "Ravi Sundaram")),
    ("EU-GPAI", ("GPAI Code of Practice and training-data summary (pass-down to vendors)", "binds by contract", "Halden's own procurement clause for model vendors", "Hannah Voss")),
    ("EU-GDPR", ("EU GDPR", "to decide", "service-portal accounts of EU customers' staff", "Ingrid Solberg")),
    ("UK-GDPR", ("UK GDPR, the 2025 Act and ICO guidance", "reference", "no UK establishment or UK users", "Ingrid Solberg")),
    ("NIST", ("NIST AI RMF 1.0 and the Generative AI Profile", "reference", "used as the risk vocabulary for the map", "Elena Vasquez")),
    ("ISO42001", ("ISO/IEC 42001:2023", "reference", "certification not pursued in 2030", "Elena Vasquez")),
    ("BCBS239", ("BCBS 239 risk data aggregation principles", "reference", "not a bank; the reference standard for aggregation", "Elena Vasquez")),
    ("IN-DPDP", ("India DPDP Act 2023 and DPDP Rules 2025", "does not bind", "no operations, staff or customers' personal data in India", "Ingrid Solberg")),
    ("ASIA-3", ("Korea AI Basic Act; China labelling measures; Singapore agentic framework", "does not bind", "no operations; Singapore read as guidance", "Ingrid Solberg")),
])

# evidence id: (artefact, chapter(s), owner, state, working days to produce)
EVIDENCE = OrderedDict([
    ("E01", ("Lineage of board and filing figures (parsed, observed, verified)", "13, 14, 23", "Ravi Sundaram", "current", 1)),
    ("E02", ("Definitions registry with owners", "15, 16", "Elena Vasquez", "current", 1)),
    ("E03", ("Quality specification and contracts (HAL-DQS-001, HAL-CON-001)", "19, 22", "Elena Vasquez", "current", 1)),
    ("E04", ("Incident records with consumer notices", "21", "Ravi Sundaram", "current", 1)),
    ("E05", ("Gate register and claim ledger", "24, 3", "Patrick Mulcahy", "current", 0)),
    ("E06", ("Sensitive classes with owners, export control marked", "17", "Ingrid Solberg", "current", 1)),
    ("E07", ("Entitlement decisions for every agent and copilot", "32", "Ravi Sundaram", "current", 2)),
    ("E08", ("Shadow log, evaluation reports and review-queue records", "28, 29, 30", "Hannah Voss", "current", 2)),
    ("E09", ("Agent contracts, tool-call logs and memory records", "39", "Hannah Voss", "current", 2)),
    ("E10", ("Document-set records, index exclusions for controlled drawings", "40", "Neil Hartmann", "current", 1)),
    ("E11", ("Retention lineage map, holds and deletion certificates", "41", "Ruth Adeyemi", "current", 1)),
    ("E12", ("Automated-decision inventory (people affected, human review)", "26, 30", "Ingrid Solberg", "stale", 6)),
    ("E13", ("Data sheets for test-bench data supplied to customers", "none", "Arjun Mehta", "missing", None)),
    ("E14", ("Model vendors' training-data summaries and documentation", "none", "Hannah Voss", "stale", 5)),
    ("E15", ("Connected-product data inventory for HX units", "none", "Arjun Mehta", "missing", None)),
    ("E16", ("AI use policy (statement)", "2", "Elena Vasquez", "assertion", 0)),
])

# obligation id: (regime, what the text asks, evidence ids)
OBLIGATIONS = OrderedDict([
    ("O01", ("SOX-302", "information for filings recorded, processed and reported within the time periods (13a-15(e))", ["E01", "E02", "E04"])),
    ("O02", ("SOX-302", "quarterly evaluation of disclosure controls with the CEO and CFO (13a-15(b))", ["E05", "E04"])),
    ("O03", ("SOX-302", "figures an assistant states in a filing draft trace to the governed definition", ["E02", "E01", "E08"])),
    ("O04", ("SOX-404", "management's annual assessment of internal control over financial reporting", ["E05", "E03"])),
    ("O05", ("SOX-404", "evidential matter giving reasonable support for the assessment (Item 308, instruction 2)", ["E01", "E03", "E04", "E05"])),
    ("O06", ("SOX-404", "changes to key reports and their inputs controlled and evidenced", ["E03", "E01"])),
    ("O07", ("US-CA", "know which personal information each system and agent holds", ["E06", "E11"])),
    ("O08", ("US-CA", "deletion requests reach every copy, with proof", ["E11"])),
    ("O09", ("US-CA", "risk assessment and notice for automated decision-making about people", ["E12", "E08"])),
    ("O10", ("US-CA", "access by agents limited to purpose", ["E07", "E09"])),
    ("O11", ("US-EAR", "controlled technology not released to a foreign person without authorisation", ["E06", "E10", "E07"])),
    ("O12", ("US-EAR", "assistants cannot quote controlled drawings to users they cannot screen", ["E10", "E07"])),
    ("O13", ("MX-DP", "employee personal data at the Mexican plants inventoried with purposes", ["E06"])),
    ("O14", ("MX-DP", "retention and deletion of Mexican employees' records evidenced", ["E11"])),
    ("O15", ("EU-AIA", "data governance practices for training, validation and testing data (Art 10(2))", ["E13", "E03"])),
    ("O16", ("EU-AIA", "origin of data and, for personal data, the original purpose (Art 10(2)(b))", ["E13", "E01"])),
    ("O17", ("EU-AIA", "data relevant, representative and as far as possible free of errors (Art 10(3))", ["E13", "E03"])),
    ("O18", ("EU-AIA", "data gaps identified and how they are addressed (Art 10(2)(h))", ["E13", "E04"])),
    ("O19", ("EU-AIA", "human oversight aware of automation bias (Art 14(4)(b)), for Halden's own review queues", ["E08"])),
    ("O20", ("EU-DATA", "inventory of data the HX units generate and how a user reaches it", ["E15"])),
    ("O21", ("EU-DATA", "the user's access route to that data, with a named owner", ["E15", "E07"])),
    ("O22", ("EU-GPAI", "each model vendor supplies its training-data summary and model documentation", ["E14"])),
    ("O23", ("EU-GPAI", "the vendor documentation is matched to the systems that use the model", ["E14", "E09"])),
    ("O24", ("SOX-404", "access to financial data by agents is approved and reviewed", ["E07", "E09"])),
    ("O25", ("US-CA", "records of processing kept and their own retention set", ["E11", "E09"])),
    ("O26", ("MX-DP", "transfers of Mexican employee data to US systems recorded", ["E01", "E06"])),
])

# obligations drawn from reference regimes: used to judge whether evidence is good enough, never counted as binding
REFERENCE_CHECKS = OrderedDict([
    ("BCBS239", "aggregate fully, quickly and accurately; reconcile to the books; adapt to ad hoc requests"),
    ("NIST", "map, measure and manage risks of generative systems, including provenance of content"),
    ("ISO42001", "a management system with policy, objectives and continual improvement"),
    ("UK-GDPR", "safeguards for significant decisions taken solely by automated processing; accuracy"),
])

# the dates the map carries, read from the consolidated text on the day (AS_OF)
DATES = OrderedDict([
    ("AI Act general application", "2026-08-02"),
    ("AI Act high-risk, Annex III", "2027-12-02"),
    ("AI Act high-risk, Annex I (product legislation, machinery through the Machinery Regulation)", "2028-08-02"),
    ("GPAI obligations", "2025-08-02"),
    ("Data Act application", "2025-09-12"),
    ("DPDP Rules main obligations", "2027-05-13"),
    ("Korea AI Basic Act in force", "2026-01-22"),
    ("China labelling measures in force", "2025-09-01"),
    ("UK DUAA s.80 (Articles 22A to 22D) fully in force", "2026-02-05"),
])
PRE_OMNIBUS = {"AI Act high-risk, Annex III": "2026-08-02",
               "AI Act high-risk, Annex I (product legislation, machinery through the Machinery Regulation)": "2027-08-02"}

BINDING = ("binds", "binds by contract")

# stated details behind the questionnaire and the stale artefacts
DETAILS = {"questionnaire_pages": 40, "questionnaire_article_10_section": 7, "days_after_committee": (QUESTIONNAIRE - COMMITTEE).days,
           "model_vendors": 4, "vendors_with_current_documents": 2,
           "automated_decision_uses_listed_2029": 4, "automated_decision_uses_2030": 7,
           "hx_units_in_the_eu_since": 2028,
           "data_sheet_first_working_days": 9, "data_sheet_second_working_days": 2, "bench_firmware_change_year": 2029,
           "o05_tolerance_breaches_in_the_quarter": 2, "o05_edge_last_observed_days_before_quarter_end": 11}


def _iso(d: dt.date) -> str:
    return d.isoformat()


def regimes() -> dict:
    by = Counter(v[1] for v in REGIMES.values())
    return {"regimes": len(REGIMES), "by_applicability": dict(by),
            "binding_or_contract": [k for k, v in REGIMES.items() if v[1] in BINDING],
            "to_decide": [k for k, v in REGIMES.items() if v[1] == "to decide"]}


def _row_state(evs: list) -> str:
    states = [EVIDENCE[e][3] for e in evs]
    if all(s == "current" for s in states):
        return "evidenced"
    if any(s == "missing" for s in states):
        return "gap"
    if any(s == "stale" for s in states):
        return "stale"
    return "assertion only"


def obligation_map(regs=None, count_assertion=False) -> dict:
    regs = regs or REGIMES
    rows = []
    for oid, (rg, text, evs) in OBLIGATIONS.items():
        if rg not in regs or regs[rg][1] not in BINDING:
            continue
        evs2 = evs + (["E16"] if count_assertion else [])
        st = _row_state(evs) if not count_assertion else ("evidenced" if _row_state(evs) != "evidenced" else "evidenced")
        rows.append({"id": oid, "regime": rg, "obligation": text, "evidence": evs2, "state": st})
    c = Counter(r["state"] for r in rows)
    use = Counter(e for r in rows for e in r["evidence"] if e != "E16")
    return {"obligations": len(rows), "states": dict(c), "artefacts_used": len(use),
            "most_reused": use.most_common(4), "rows": rows,
            "evidenced_share": round(c.get("evidenced", 0) / len(rows), 3)}


def by_regime() -> dict:
    m = obligation_map()["rows"]
    out = OrderedDict()
    for rg in REGIMES:
        rr = [r for r in m if r["regime"] == rg]
        if rr:
            c = Counter(r["state"] for r in rr)
            out[rg] = {"rows": len(rr), "evidenced": c.get("evidenced", 0), "stale": c.get("stale", 0), "gap": c.get("gap", 0)}
    return out


def gaps() -> list:
    m = obligation_map()["rows"]
    out = []
    for e, v in EVIDENCE.items():
        if v[3] in ("missing", "stale"):
            rows = [r["id"] for r in m if e in r["evidence"]]
            out.append({"artefact": e, "what": v[0], "state": v[3], "owner": v[2], "rows": rows})
    return out


def drill() -> dict:
    """Patrick's team draws DRILL_SIZE requests from the binding rows and asks for the artefact; the clock runs in
    working days. A request whose row needs a missing artefact cannot be answered; a stale one is late."""
    rnd = random.Random(SEED)
    rows = obligation_map()["rows"]
    picks = [rnd.choice(rows) for _ in range(DRILL_SIZE)]
    res = []
    for r in picks:
        days = []
        for e in r["evidence"]:
            d = EVIDENCE[e][4]
            days.append(None if d is None else d + (1 if rnd.random() < 0.15 else 0))
        if any(d is None for d in days):
            out = "not produced"
            t = None
        else:
            t = max(days)
            out = "on time" if t <= TARGET_DAYS else "late"
        res.append({"row": r["id"], "regime": r["regime"], "days": t, "result": out})
    c = Counter(x["result"] for x in res)
    return {"date": _iso(DRILL), "weekday": DRILL.strftime("%a"), "requests": DRILL_SIZE, "target_working_days": TARGET_DAYS,
            "results": dict(c), "distinct_rows": len({x["row"] for x in res}),
            "late_rows": sorted({x["row"] for x in res if x["result"] == "late"}),
            "not_produced_rows": sorted({x["row"] for x in res if x["result"] == "not produced"}), "requests_detail": res}


def dates_check(dates=None) -> dict:
    """Every date on the map is compared with the consolidated text as read on AS_OF."""
    dates = dates or DATES
    differ = sorted(k for k in DATES if dates.get(k) != DATES[k])
    return {"dates": dict(dates), "as_of_text_read": AS_OF, "dates_on_the_map": len(dates),
            "matching_the_text_read": len(dates) - len(differ), "differing": differ}


def inject_evidence_by_assertion() -> dict:
    base = obligation_map()
    bad = obligation_map(count_assertion=True)
    return {"evidenced_share_honest": base["evidenced_share"], "evidenced_share_with_policy_as_evidence": bad["evidenced_share"],
            "rows_that_flip": base["obligations"] - base["states"].get("evidenced", 0),
            "gate_check": "fails: E16 is a statement of intent, not a record of anything done"}


def inject_pre_omnibus_dates() -> dict:
    """The map copies its AI Act dates from a summary written before Regulation (EU) 2026/1744."""
    d = dict(DATES)
    d.update(PRE_OMNIBUS)
    bad = dates_check(d)
    a3 = "AI Act high-risk, Annex III"
    a1 = "AI Act high-risk, Annex I (product legislation, machinery through the Machinery Regulation)"
    early = lambda k: (dt.date.fromisoformat(DATES[k]) - dt.date.fromisoformat(PRE_OMNIBUS[k])).days
    return {"dates_differing": len(bad["differing"]), "annex_iii_old": PRE_OMNIBUS[a3], "annex_iii_text": DATES[a3],
            "annex_i_old": PRE_OMNIBUS[a1], "annex_i_text": DATES[a1],
            "days_too_early_annex_iii": early(a3), "days_too_early_annex_i": early(a1),
            "gate_check": "fails: every date must cite the consolidated text and the day it was read"}


def inject_headquarters_only() -> dict:
    regs = OrderedDict((k, v) for k, v in REGIMES.items() if k.startswith(("SOX", "US-")))
    a, b = obligation_map(), obligation_map(regs)
    dropped = [r["id"] for r in a["rows"] if r["id"] not in {x["id"] for x in b["rows"]}]
    return {"rows_honest": a["obligations"], "rows_by_headquarters": b["obligations"], "rows_dropped": len(dropped),
            "regimes_dropped": sorted({r["regime"] for r in a["rows"] if r["id"] in dropped}),
            "gaps_hidden": sum(1 for r in a["rows"] if r["id"] in dropped and r["state"] != "evidenced")}


def copperfield() -> dict:
    return {"date": _iso(COPPERFIELD), "weekday": COPPERFIELD.strftime("%a"),
            "rows": [("bank covenant: monthly borrowing-base certificate", "contract", "inventory figure lineage and the bill-and-hold rule"),
                     ("grocery distributor's supplier code: traceability on request", "contract", "lot records and the ERP export"),
                     ("payroll tax filings", "law", "payroll system and the accountant's export"),
                     ("ERP supplier's assistant terms: no customer personal data in prompts", "contract", "none yet")],
            "binding_rows": 4, "by_contract": 3, "with_evidence": 3, "minutes": 45, "signed_by": "Paul Brenner", "signed": "Mon 30 Sep 2030"}


def gate() -> dict:
    m = obligation_map()
    return {"entry": 27, "kind": "Build gate", "date": _iso(GATE), "weekday": GATE.strftime("%a"), "standard": STANDARD,
            "checks": ["every binding or contract row names an owner and either a current artefact or a dated gap",
                       "every date on the map cites the text read and the day it was read",
                       "no row is evidenced by a policy statement alone",
                       "the regime marked 'to decide' has a decision owner and a date"],
            "checks_passed": 4, "rows": m["obligations"], "gaps_dated": len(gaps()),
            "gdpr_decision_due": "2030-12-16"}


def scoreboard() -> dict:
    m = obligation_map()
    return {"falls_recorded": 5, "gate_register_entries": 27,
            "gate_27": f"Build gate, {STANDARD} obligation-to-evidence map, Thu 17 Oct 2030",
            "binding_rows_evidenced": f"{m['states'].get('evidenced', 0)} of {m['obligations']}",
            "artefacts_serving_the_map": m["artefacts_used"],
            "copilot": "no decision recorded", "production_pack": "held under P-RED, C1 to C3 carried"}


def timeline() -> list:
    ev = [(COMMITTEE, "Audit committee: Dorothy Ellery asks for every binding rule and the paper beside it"),
          (QUESTIONNAIRE, "An EU machine builder's supplier questionnaire asks Article 10 questions about test-bench data"),
          (WORKSHOP, "First mapping session: Ingrid, Elena, Patrick and Ravi"),
          (DRILL, f"Evidence drill: {DRILL_SIZE} requests drawn by internal audit"),
          (COPPERFIELD, "Copperfield: Marta's four-row map"),
          (SIGNED, f"{STANDARD} signed by Ingrid Solberg, Steven Kaminski and Elena Vasquez"),
          (GATE, "Gate register entry 27 (Build gate)")]
    return [{"date": _iso(d), "weekday": d.strftime("%a"), "event": e} for d, e in ev]


def run_chapter() -> dict:
    m = obligation_map()
    return {"seed": SEED, "standard": STANDARD, "regimes": regimes(),
            "map": {k: v for k, v in m.items() if k != "rows"}, "by_regime": by_regime(), "gaps": gaps(),
            "details": DETAILS, "drill": {k: v for k, v in drill().items() if k != "requests_detail"}, "dates": dates_check(),
            "copperfield": copperfield(), "gate": gate(), "scoreboard": scoreboard()}


def report_markdown() -> str:
    m, d = obligation_map(), drill()
    L = ["# Obligation-to-evidence map (halden-kit ch42, Worked scenario)", "",
         f"Seed {SEED}. No language model is called. Standard {STANDARD}. Legal texts read on {AS_OF}.", "",
         "| Row | Regime | Obligation | Evidence | State |", "|---|---|---|---|---|"]
    for r in m["rows"]:
        L.append(f"| {r['id']} | {r['regime']} | {r['obligation']} | {', '.join(r['evidence'])} | {r['state']} |")
    L += ["", f"- Rows {m['obligations']}; states {m['states']}; artefacts used {m['artefacts_used']}.",
          f"- Drill {d['requests']} requests: {d['results']}.", ""]
    return "\n".join(L) + "\n"


def log_csv() -> str:
    L = ["row,regime,applicability,evidence,state,owner"]
    for r in obligation_map()["rows"]:
        L.append(f"{r['id']},{r['regime']},{REGIMES[r['regime']][1]},{'|'.join(r['evidence'])},{r['state']},{REGIMES[r['regime']][3]}")
    return "\n".join(L) + "\n"


def injections() -> dict:
    return {"evidence-by-assertion": inject_evidence_by_assertion(), "pre-omnibus-dates": inject_pre_omnibus_dates(),
            "headquarters-only": inject_headquarters_only()}
