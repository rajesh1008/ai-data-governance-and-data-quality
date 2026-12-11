"""Chapter 52: sector adaptations (Worked scenario; no language model is called).

Chapter 51 ended with the credit officer at Copperfield's lender asking whether "the method" was something the bank should
expect from its other borrowers. This module holds what was built to answer her: the eight decisions the method never drops
(K1 to K8), eleven sector case cards that say, for each decision, whether a sector keeps it the same, makes it stricter or asks
for different evidence; the jurisdiction and evidence matrix of the ten texts the cards cite; the drill of 28 questions a
regulator, supervisor or customer in each of seven sectors would ask, marked against the artefacts this book has already
built; the lender's six questions for borrowers, answered by Copperfield and by Halden; the hospital card's week of assistant
requests; the telecom card's record clocks; and three failure injections.

The texts were read on 11 December 2026 (AS_OF); the cards cite each text with that date. The organisations in the worked
examples other than Halden, Copperfield and Copperfield's lender are unnamed and fictional; their counts are stated inputs.
Seed 20261080.
"""
from __future__ import annotations

import datetime as dt
from collections import OrderedDict

from . import copperfield as cf

SEED = 20261080
AS_OF = dt.date(2026, 12, 11)              # the day the texts on the cards were read
CALL = dt.date(2032, 6, 15)                # Tue: Denise Albrecht, the lender's credit officer, rings Marta about the May certificate
LETTER = dt.date(2032, 6, 18)              # Fri: Denise writes to Paul Brenner: should the bank expect the method of other borrowers?
CARDS_START = dt.date(2032, 6, 21)         # Mon: Elena Vasquez lends me to the question; the cards begin
CARDS_DONE = dt.date(2032, 7, 30)          # Fri: eleven cards, the matrix and the drill
WALKTHROUGH = dt.date(2032, 8, 12)         # Thu: the walk-through at the bank (Denise, Owen Gallagher, Paul, Marta and me)
SCHEDULE_ADOPTED = dt.date(2032, 9, 30)    # Thu: the bank's credit committee adopts the borrower schedule LQ1 to LQ6

# ---------------------------------------------------------------- the eight decisions the method never drops
INVARIANTS = OrderedDict([
    ("K1", ("Owner", "every figure and asset has a named owner who is not the person who builds it", "1-2, 9")),
    ("K2", ("Definition", "the meaning is written down and signed by the owner", "15-16")),
    ("K3", ("Lineage", "where the figure came from, with parsed, observed and declared edges kept apart", "13-14")),
    ("K4", ("Readiness", "each input of each workflow is read on six columns before an agent uses it", "18")),
    ("K5", ("Entitlement", "a source says who may see which rows, and it is applied before retrieval", "32-33")),
    ("K6", ("Gates", "five gates, a pack for each and a register a third person can rebuild", "24")),
    ("K7", ("Never-List", "the actions an agent must never take, tested after every update", "44")),
    ("K8", ("Evidence on request", "every claim carries a status, and evidence is produced in a stated time", "6-7, 42")),
])
SAME, STRICTER, DIFFERENT = "same", "stricter", "different evidence"

# ---------------------------------------------------------------- the eleven sector cards
# id: (sector, texts on the card (R-numbers), worked example, {K: (mark, why)} for every decision that is not the same)
CARDS = OrderedDict([
    ("BANK", ("Banks", ["BCBS239", "BCBS-2023", "BCBS-NL36"], "a regional lender's credit-risk exposure figure in its board report", {
        "K1": (STRICTER, "boards take full responsibility for overseeing the data governance framework (2023 progress report)"),
        "K3": (STRICTER, "traceability from origin to final use; still the hardest part for banks (Newsletter 36)"),
        "K4": (DIFFERENT, "aggregation at each entity, then up to the consolidated parent"),
        "K8": (STRICTER, "an accurate ad hoc report in time during stress; rehearsed in good times (Newsletter 36)"),
    })),
    ("INSURER", ("Insurers", ["NAIC-AI"], "a rating model and a claims triage assistant", {
        "K1": (DIFFERENT, "senior management accountable to the board for the written AI programme (bulletin 1.3)"),
        "K3": (DIFFERENT, "due diligence on third-party data and AI systems, with audit rights (bulletin section 4)"),
        "K4": (STRICTER, "data currency, lineage, quality, integrity, bias analysis and suitability (bulletin 3.2)"),
        "K6": (DIFFERENT, "gate depth set by the degree of potential harm to consumers (bulletin 1.4)"),
        "K8": (STRICTER, "the written programme and the documents a department may request in an examination"),
    })),
    ("HOSPITAL", ("Hospitals and health research", ["HIPAA-MN"], "an administrative assistant and a clinical summary assistant", {
        "K4": (DIFFERENT, "the entitlement column carries the purpose: treatment, routine operations or non-routine"),
        "K5": (STRICTER, "classes of persons, categories of information and conditions for each use; non-routine requests reviewed one by one"),
        "K7": (STRICTER, "never the whole record outside treatment without a written justification"),
    })),
    ("RETAILER", ("Retailers", ["PCI-DSS"], "a store-operations assistant and a loyalty-offer agent", {
        "K4": (DIFFERENT, "payment account data kept apart from loyalty and sales data in every readiness row"),
        "K7": (STRICTER, "never retrieve, store or repeat payment account data; the assistant stays out of the payment environment"),
    })),
    ("TELECOM", ("Telecoms", ["CPNI", "EU-DATA"], "a customer-channel assistant and a retention-offer agent", {
        "K1": (DIFFERENT, "an officer signs an annual certificate on personal knowledge of the operating procedures"),
        "K5": (STRICTER, "the customer's approval status established before customer network information is used"),
        "K7": (STRICTER, "never disclose call detail on a customer-initiated call without the password"),
        "K8": (STRICTER, "records kept for one, two or three years by kind; the certificate filed by 1 March"),
    })),
    ("PUBLIC", ("Public bodies", ["ATRS", "SG-MGF", "DCAT3"], "a benefits-enquiry assistant at a body with a statutory data duty", {
        "K2": (DIFFERENT, "the datasets the body holds published in a catalogue a citizen can search"),
        "K6": (DIFFERENT, "the Intent pack bounds the agent's autonomy, tools and data access before deployment"),
        "K7": (STRICTER, "human approval at significant checkpoints, audited for whether it works"),
        "K8": (STRICTER, "a public record of each algorithmic tool that supports decisions"),
    })),
    ("MANUFACTURER", ("Manufacturers", ["EU-DATA"], "Halden's HX units with sensor modules sold in the EU (Chapter 42)", {
        "K4": (DIFFERENT, "an inventory of the data each connected product generates, and a route by which its user reaches it"),
        "K5": (DIFFERENT, "the product's user, outside the company, is an entitlement holder for its data"),
    })),
    ("LOGISTICS", ("Logistics", [], "an on-time delivery figure across carriers (Chapters 15 and 23)", {
        "K4": (DIFFERENT, "freshness by event time, not load time, for every carrier feed"),
    })),
    ("EDUCATION", ("Education", ["FERPA"], "a student-services assistant at a college", {
        "K5": (STRICTER, "school officials see only the records in which they have a legitimate educational interest"),
        "K8": (DIFFERENT, "the criteria for who is a school official are published in the annual notification"),
    })),
    ("PROFSERV", ("Professional services", [], "a research assistant across client matters", {
        "K5": (STRICTER, "entitlement by client matter; a person cleared for one client is not cleared for another"),
        "K7": (STRICTER, "never answer one client's question from another client's documents"),
    })),
    ("SME", ("Companies that grow by acquisition", [], "the first ninety days after buying a company with its own ERP", {
        "K1": (STRICTER, "each acquired figure arrives without an owner and is named before it is merged"),
        "K3": (DIFFERENT, "declared edges first, parsed and observed as the acquired estate is read (Chapter 14)"),
    })),
])
MAIN = ["BANK", "INSURER", "HOSPITAL", "RETAILER", "TELECOM", "PUBLIC", "MANUFACTURER"]


def card(cid: str) -> dict:
    sector, texts, example, marks = CARDS[cid]
    rows = []
    for k, (name, what, ch) in INVARIANTS.items():
        m, why = marks.get(k, (SAME, ""))
        rows.append({"k": k, "decision": name, "mark": m, "why": why})
    counts = {m: sum(1 for r in rows if r["mark"] == m) for m in (SAME, STRICTER, DIFFERENT)}
    return {"id": cid, "sector": sector, "texts": texts, "example": example, "rows": rows, "counts": counts,
            "dropped": 0, "holds": len(rows)}


def adaptation_grid() -> dict:
    cards = [card(c) for c in CARDS]
    tot = {m: sum(c["counts"][m] for c in cards) for m in (SAME, STRICTER, DIFFERENT)}
    per_k = {k: {m: sum(1 for c in cards for r in c["rows"] if r["k"] == k and r["mark"] == m) for m in (SAME, STRICTER, DIFFERENT)}
             for k in INVARIANTS}
    most_changed = max(per_k, key=lambda k: per_k[k][SAME] * -1)
    return {"cards": len(cards), "invariants": len(INVARIANTS), "cells": len(cards) * len(INVARIANTS), "counts": tot,
            "dropped": 0, "by_invariant": per_k, "most_changed": most_changed,
            "never_changed": [k for k in INVARIANTS if per_k[k][SAME] == len(cards)],
            "by_card": {c["id"]: c["counts"] for c in cards}}


# ---------------------------------------------------------------- the jurisdiction and evidence matrix
# code: (text, issuer, where, kind, date (ISO), R-number, the artefact it asks for)
TEXTS = OrderedDict([
    ("BCBS239", ("Principles for effective risk data aggregation and risk reporting", "Basel Committee", "international (applied by national supervisors)",
                 "supervisory principles", "2013-01-09", "R429", "lineage of each risk figure; aggregation by entity; board oversight")),
    ("BCBS-2023", ("Progress in adopting the Principles (31 G-SIBs)", "Basel Committee", "international", "progress report", "2023-11-28", "R506, R507",
                   "the same; boards responsible for the data governance framework")),
    ("BCBS-NL36", ("Newsletter 36 on implementation", "Basel Committee", "international", "informational newsletter", "2026-01-06", "R508",
                   "ad hoc reports rehearsed; compensating controls where shortcomings are known")),
    ("NAIC-AI", ("Model Bulletin: Use of AI Systems by Insurers", "NAIC", "US states that issue it", "model bulletin", "2023-12-04", "R510",
                 "a written AI programme; model inventory; data lineage, quality and bias analysis; third-party diligence")),
    ("HIPAA-MN", ("Privacy Rule: minimum necessary", "HHS (OCR)", "US federal", "regulation and guidance", "2003-04-04", "R509",
                  "policies naming classes of persons, categories of information and conditions; review of non-routine requests")),
    ("PCI-DSS", ("PCI Data Security Standard", "PCI Security Standards Council", "global, for entities that handle payment card data", "industry standard", None, "R512",
                 "scope of the cardholder data environment; account data protected")),
    ("CPNI", ("47 CFR Part 64 Subpart U (customer proprietary network information)", "FCC", "US federal", "regulation", "2026-12-09", "R511",
              "approval status before use; records of approval, campaigns and breaches; annual officer certificate")),
    ("EU-DATA", ("Data Act", "European Union", "EU market", "regulation", "2025-09-12", "R477",
                 "an inventory of connected-product data and a route for the user")),
    ("FERPA", ("34 CFR Part 99 (FERPA)", "US Department of Education", "US federal", "regulation", None, "R514",
               "criteria for school officials and legitimate educational interest; access limited to those records")),
    ("ATRS", ("Algorithmic Transparency Recording Standard", "UK Government Digital Service", "UK central government", "mandatory standard (in scope)", "2025-05-08", "R513",
              "a published record of each algorithmic tool in scope")),
    ("SG-MGF", ("Model AI Governance Framework for Agentic AI", "IMDA, Singapore", "Singapore", "model framework", "2026-01-22", "R425, R426",
                "risks bounded up front; humans meaningfully accountable; technical controls; end-user responsibility")),
    ("DCAT3", ("Data Catalog Vocabulary (DCAT) Version 3", "W3C", "global", "Recommendation", "2024-08-22", "R046",
               "datasets described in a shared vocabulary")),
])
APPLIES, WHERE, REFERENCE = "applies", "where", "reference"
# (text, card): status; everything not listed is blank
MATRIX = {
    ("BCBS239", "BANK"): APPLIES, ("BCBS-2023", "BANK"): APPLIES, ("BCBS-NL36", "BANK"): REFERENCE,
    ("BCBS239", "INSURER"): REFERENCE, ("BCBS239", "SME"): REFERENCE, ("BCBS239", "MANUFACTURER"): REFERENCE,
    ("NAIC-AI", "INSURER"): WHERE,
    ("HIPAA-MN", "HOSPITAL"): APPLIES,
    ("PCI-DSS", "RETAILER"): APPLIES, ("PCI-DSS", "TELECOM"): WHERE, ("PCI-DSS", "HOSPITAL"): WHERE, ("PCI-DSS", "EDUCATION"): WHERE, ("PCI-DSS", "PUBLIC"): WHERE,
    ("CPNI", "TELECOM"): APPLIES,
    ("EU-DATA", "MANUFACTURER"): APPLIES, ("EU-DATA", "TELECOM"): WHERE, ("EU-DATA", "RETAILER"): WHERE, ("EU-DATA", "LOGISTICS"): WHERE,
    ("FERPA", "EDUCATION"): APPLIES,
    ("ATRS", "PUBLIC"): WHERE,
    ("SG-MGF", "PUBLIC"): REFERENCE, ("SG-MGF", "BANK"): REFERENCE, ("SG-MGF", "INSURER"): REFERENCE, ("SG-MGF", "HOSPITAL"): REFERENCE,
    ("SG-MGF", "TELECOM"): REFERENCE, ("SG-MGF", "PROFSERV"): REFERENCE,
    ("DCAT3", "PUBLIC"): REFERENCE,
}


def matrix(reference_as_binding: bool = False) -> dict:
    rows = []
    for t, v in TEXTS.items():
        cells = {c: MATRIX.get((t, c), "") for c in CARDS}
        if reference_as_binding:
            cells = {c: (APPLIES if s == REFERENCE else s) for c, s in cells.items()}
        rows.append({"text": t, "title": v[0], "issuer": v[1], "where": v[2], "kind": v[3], "date": v[4], "r": v[5], "evidence": v[6], "cells": cells})
    cnt = {s: sum(1 for r in rows for x in r["cells"].values() if x == s) for s in (APPLIES, WHERE, REFERENCE)}
    by_card = {c: sum(1 for r in rows if r["cells"][c] in (APPLIES, WHERE)) for c in CARDS}
    return {"texts": len(rows), "cards": len(CARDS), "rows": rows, "counts": cnt, "binding_cells": cnt[APPLIES] + cnt[WHERE],
            "obligation_cells_by_card": by_card, "rule": "read the status before the text: applies, applies where a condition holds, or reference only"}


# ---------------------------------------------------------------- the drill: 28 questions, four for each main card
AS_IT_IS, ADAPT, NEW = "as it is", "adapt", "new"
DRILL = [
    ("BANK", "Show the lineage of the exposure figure in the board report, from origin to final use.", "lineage with uncertainty bands", "14", ADAPT,
     "add the path from each entity up to the consolidated figure"),
    ("BANK", "Produce an ad hoc exposure report by counterparty within the supervisor's deadline.", "the evidence drill", "42", ADAPT,
     "rehearse an ad hoc report twice a year, not only the standing ones"),
    ("BANK", "Show the board's oversight of data governance.", "the gate register and the committee minutes", "24", AS_IT_IS, ""),
    ("BANK", "Where an AI step touches risk data, show the controls on known shortcomings.", "amber readiness cells with conditions", "18", AS_IT_IS, ""),
    ("INSURER", "Provide the written AI programme and its scope, including systems it does not cover.", "the gate standard and the register", "24", ADAPT,
     "add a list of systems out of scope, with the reason for each"),
    ("INSURER", "Show currency, lineage, quality, integrity, bias analysis and suitability for the rating model's inputs.", "the readiness register", "18", ADAPT,
     "carry the responsible-AI tests of Chapter 43 as a seventh column"),
    ("INSURER", "Show the inventory of predictive models.", "the automated-decision inventory", "42", AS_IT_IS, ""),
    ("INSURER", "Show due diligence on third-party data and AI systems.", "vendor evaluation and acceptance records", "47-48", AS_IT_IS, ""),
    ("HOSPITAL", "Show the policy naming the classes of persons, categories of information and conditions for each assistant use.", "the permission matrix", "32-33", ADAPT,
     "add the purpose and the conditions to each cell"),
    ("HOSPITAL", "Show that non-routine requests are reviewed one by one.", "none", "", NEW, "a review queue with the reviewer's daily limit of Chapter 30"),
    ("HOSPITAL", "Where the assistant used a whole record outside treatment, show the justification.", "none", "", NEW, "a justification field on the gateway's log"),
    ("HOSPITAL", "Show which documents the assistant could retrieve on a given day.", "entitlement before retrieval and the gateway's log", "33, 46", AS_IT_IS, ""),
    ("RETAILER", "Show that the assistant and its index sit outside the payment environment, or are in scope and assessed.", "the sensitive-asset census and the gateway", "17, 46", ADAPT,
     "add the payment environment's boundary to the gateway's policy"),
    ("RETAILER", "Show that no payment account data is in any index or prompt log.", "the sensitive-asset census and a Never-List test", "17, 44", AS_IT_IS, ""),
    ("RETAILER", "Which definition of comparable sales did the assistant use?", "the semantic layer", "31", AS_IT_IS, ""),
    ("RETAILER", "Show the owner and the lineage of the promotions figure.", "the owner, the definition and the lineage", "1-2, 14", AS_IT_IS, ""),
    ("TELECOM", "Show that each customer's approval status is established before the assistant uses network information.", "the entitlement source", "32", ADAPT,
     "carry the approval status as a column the gateway reads"),
    ("TELECOM", "Produce the record of every campaign that used customer network information in the past year.", "none", "", NEW, "a campaign register kept beside the gate register"),
    ("TELECOM", "Produce the officer's annual certificate and the statement of operating procedures.", "the gate standard and the register", "24", ADAPT,
     "a certificate page the officer signs, citing the register"),
    ("TELECOM", "Show that the customer-channel assistant never discloses call detail without the password.", "a Never-List test", "44", AS_IT_IS, ""),
    ("PUBLIC", "Publish a record of each algorithmic tool that supports decisions.", "the Intent pack", "24", ADAPT, "write the public record from the Intent pack"),
    ("PUBLIC", "Show the limits set on the agent's autonomy, tools and data access before deployment.", "the Intent and Design packs and the Never-List", "24, 44", AS_IT_IS, ""),
    ("PUBLIC", "Show that human approvals at significant checkpoints are audited for whether they work.", "the reviewer's limit and the approval-rate test", "30, 43", AS_IT_IS, ""),
    ("PUBLIC", "Publish the datasets the body holds in a catalogue a citizen can search.", "the catalogue", "10", ADAPT, "describe each dataset in DCAT"),
    ("MANUFACTURER", "Show the inventory of the data each connected product generates.", "none in 2030 (E15 a gap)", "42", NEW, "the connected-product data inventory"),
    ("MANUFACTURER", "Show the route by which a user reaches the data from their product.", "none in 2030 (O21 a gap)", "42", NEW, "a user access route with an owner"),
    ("MANUFACTURER", "Show the contract terms on which product data is shared.", "the data contracts", "11, 22", ADAPT, "add data-sharing terms to the contract record"),
    ("MANUFACTURER", "Name the owner of the product data.", "the owner", "1-2", AS_IT_IS, ""),
]


def drill() -> dict:
    rows = [{"card": c, "question": q, "artefact": a, "chapters": ch, "status": s, "change": w} for c, q, a, ch, s, w in DRILL]
    cnt = {s: sum(1 for r in rows if r["status"] == s) for s in (AS_IT_IS, ADAPT, NEW)}
    by_card = OrderedDict((c, {s: sum(1 for r in rows if r["card"] == c and r["status"] == s) for s in (AS_IT_IS, ADAPT, NEW)}) for c in MAIN)
    return {"questions": len(rows), "rows": rows, "counts": cnt, "answered_by_existing": cnt[AS_IT_IS] + cnt[ADAPT],
            "share_existing_pct": round(100 * (cnt[AS_IT_IS] + cnt[ADAPT]) / len(rows), 1), "by_card": by_card}


# ---------------------------------------------------------------- the lender's six questions for borrowers
LENDER_QUESTIONS = OrderedDict([
    ("LQ1", ("Who owns each covenant figure, and is it someone other than the person who builds it?", "CF-STD-001 L1")),
    ("LQ2", ("Which definition does the figure use, and does it cite our agreement's clauses?", "Chapters 15 and 22 (CD-02)")),
    ("LQ3", ("What is each number's known-on date, and by what day is a restatement filed?", "Chapter 23")),
    ("LQ4", ("Which bought features can write to the data behind the figure, and when did the tests last run after a supplier update?", "CF-STD-001 L3")),
    ("LQ5", ("Who reads your method register, and when did they last sign it?", "CF-STD-001 L5")),
    ("LQ6", ("Who runs the figure when the person who builds it is away?", "Chapter 51, the duties table")),
])
EVIDENCED, PARTLY, NOT_YET = "evidenced", "partly", "not yet"
BORROWER_ANSWERS = {
    "Copperfield": {"LQ1": (EVIDENCED, "Paul Brenner owns it; Marta builds it"), "LQ2": (EVIDENCED, "CD-02 cites the facility agreement"),
                    "LQ3": (EVIDENCED, "known-on column; restatement by day 6"), "LQ4": (EVIDENCED, "switch page; CF1 to CF5 after each update"),
                    "LQ5": (EVIDENCED, "Dana Whitfield, Fri 2 Jul 2032"), "LQ6": (PARTLY, "Dana reads and decides; nobody else runs the method")},
    "Halden": {"LQ1": (EVIDENCED, "named owners in the register; the board figure's owner signs it"), "LQ2": (EVIDENCED, "approved definitions in the semantic layer"),
               "LQ3": (EVIDENCED, "bitemporal lineage; known-on dates"), "LQ4": (EVIDENCED, "vendor-update evaluation and the Never-List tests"),
               "LQ5": (EVIDENCED, "the gate register, rebuilt by Patrick Mulcahy"), "LQ6": (EVIDENCED, "a rota of four and the runbook")},
}


def lender_schedule() -> dict:
    out = {}
    for b, ans in BORROWER_ANSWERS.items():
        rows = [{"q": q, "question": LENDER_QUESTIONS[q][0], "status": ans[q][0], "note": ans[q][1]} for q in LENDER_QUESTIONS]
        out[b] = {"rows": rows, "counts": {s: sum(1 for r in rows if r["status"] == s) for s in (EVIDENCED, PARTLY, NOT_YET)}}
    return {"questions": len(LENDER_QUESTIONS), "source": [{"q": q, "from": v[1]} for q, v in LENDER_QUESTIONS.items()], "borrowers": out,
            "rule": "ask for the evidence behind the figure you lend against, never for a certification or a named tool"}


# ---------------------------------------------------------------- the hospital card's week of assistant requests (fictional hospital)
HOSPITAL_WEEK = OrderedDict([   # kind: (requests, of which asked for the whole record)
    ("treatment", (132, 11)),
    ("routine operations", (78, 4)),
    ("non-routine", (30, 3)),
])


def hospital_week(entitlement: str = "card") -> dict:
    """card: purpose, class of person and conditions decide; non-routine requests go to a review queue; a whole record outside
    treatment needs a justification. job_title: the requester's job title alone decides."""
    total = sum(v[0] for v in HOSPITAL_WEEK.values())
    nonroutine = HOSPITAL_WEEK["non-routine"][0]
    whole_outside = sum(v[1] for k, v in HOSPITAL_WEEK.items() if k != "treatment")
    if entitlement == "card":
        return {"entitlement": "card", "requests": total, "answered_without_review": total - nonroutine, "queued_for_review": nonroutine,
                "whole_record_outside_treatment": whole_outside, "whole_record_without_justification": 0,
                "reviewer_minutes_a_week": nonroutine * 6, "passes": True}
    return {"entitlement": "job_title", "requests": total, "answered_without_review": total, "queued_for_review": 0,
            "whole_record_outside_treatment": whole_outside, "whole_record_without_justification": whole_outside,
            "nonroutine_answered_without_review": nonroutine, "passes": False}


# ---------------------------------------------------------------- the telecom card's record clocks (47 CFR Part 64 Subpart U)
CLOCKS = [  # (record, section, minimum years)
    ("Records of customer approval", "64.2007(a)(3)", 1),
    ("Records of notification", "64.2008(a)(2)", 1),
    ("Records of campaigns that used the information", "64.2009(c)", 1),
    ("Supervisory review records for outbound marketing", "64.2009(d)", 1),
    ("Records of breaches and notifications", "64.2011(d)", 2),
    ("SIM change counts", "64.2010(h)(8)", 3),
]
CERTIFICATE_DUE = "1 March each year, for the previous calendar year (64.2009(e))"


def telecom_clocks(one_clock_years: int | None = None) -> dict:
    rows = []
    for rec, sec, yrs in CLOCKS:
        kept = one_clock_years if one_clock_years is not None else yrs
        rows.append({"record": rec, "section": sec, "minimum_years": yrs, "kept_years": kept, "short_by_years": max(0, yrs - kept)})
    short = [r for r in rows if r["short_by_years"]]
    return {"records": len(rows), "rows": rows, "short": len(short), "short_records": [r["record"] for r in short],
            "certificate_due": CERTIFICATE_DUE, "passes": not short}


# ---------------------------------------------------------------- the bank card copied unchanged onto Copperfield
BANK_CONTROLS = [  # (control, Copperfield already holds it in a smaller form, has an object at Copperfield, minutes a month if added)
    ("Owners named for every risk figure", True, True, 0),
    ("A readiness check before every AI or digitalisation project", True, True, 0),
    ("A register of compensating controls for known shortcomings", True, True, 0),
    ("A quarterly board report on data governance", False, True, 45),
    ("Lineage from origin to final use for every reported figure, refreshed monthly", False, True, 300),
    ("Data quality against tolerances reported to the board monthly", False, True, 90),
    ("Ad hoc report rehearsals twice a year", False, False, 120),
    ("Aggregation by entity, then to the consolidated parent", False, False, 60),
]


def bank_card_on_copperfield() -> dict:
    added = sum(m for _, held, _, m in BANK_CONTROLS if not held)
    no_object = [c for c, held, obj, _ in BANK_CONTROLS if not obj]
    base = cf.method_register()["upkeep_min_a_month_recorded"]
    total = base + added
    return {"controls": len(BANK_CONTROLS), "already_held": sum(1 for _, h, _, _ in BANK_CONTROLS if h), "added_minutes_a_month": added,
            "no_object_at_copperfield": no_object, "minutes_on_controls_with_no_object": sum(m for c, h, o, m in BANK_CONTROLS if not o),
            "upkeep_before": base, "upkeep_after": total, "spare_hours_a_month": cf.SPARE_HOURS_A_MONTH,
            "share_of_spare_before_pct": round(100 * base / 60 / cf.SPARE_HOURS_A_MONTH, 1),
            "share_of_spare_after_pct": round(100 * total / 60 / cf.SPARE_HOURS_A_MONTH, 1), "times_the_upkeep": round(total / base, 1),
            "passes": not no_object}


# ---------------------------------------------------------------- failure injections
def inject_bank_rulebook_copied() -> dict:
    return {"inject": "bank-rulebook-copied", "effect": bank_card_on_copperfield(),
            "lesson": "a banking card copied unchanged onto a dairy costs nearly four times the upkeep, and two of its eight controls have nothing to act on"}


def inject_role_equals_job_title() -> dict:
    return {"inject": "role-equals-job-title", "card": hospital_week("card"), "job_title": hospital_week("job_title"),
            "lesson": "a job title says who someone is, not why they are asking; the 30 non-routine requests lose their review and 7 whole records leave treatment without a reason"}


def inject_one_retention_clock() -> dict:
    return {"inject": "one-retention-clock", "clocks": telecom_clocks(one_clock_years=1),
            "lesson": "one clock of a year satisfies four of the six records and fails the two that matter after an incident"}


def injections() -> dict:
    return {"bank-rulebook-copied": inject_bank_rulebook_copied(), "role-equals-job-title": inject_role_equals_job_title(),
            "one-retention-clock": inject_one_retention_clock()}


# ---------------------------------------------------------------- scoreboard, timeline, narrative
def scoreboard() -> dict:
    g = adaptation_grid()
    d = drill()
    ls = lender_schedule()["borrowers"]
    return {"falls_recorded": 6, "gate_register_entries": 37, "governed_products": 35,
            "sector_cards": g["cards"], "decisions_held_on_every_card": f"{g['invariants']} of {g['invariants']}",
            "cells_same_stricter_different": [g["counts"][SAME], g["counts"][STRICTER], g["counts"][DIFFERENT]],
            "drill_questions": d["questions"], "drill_as_it_is_adapt_new": [d["counts"][AS_IT_IS], d["counts"][ADAPT], d["counts"][NEW]],
            "lender_questions_copperfield_evidenced": ls["Copperfield"]["counts"][EVIDENCED],
            "lender_questions_halden_evidenced": ls["Halden"]["counts"][EVIDENCED]}


def timeline() -> list:
    rows = [(CALL, "Denise Albrecht, the lender's credit officer, rings Marta about the May certificate"),
            (LETTER, "Denise writes to Paul Brenner: should the bank expect the method of its other borrowers?"),
            (CARDS_START, "Elena Vasquez agrees; the sector cards begin"),
            (CARDS_DONE, "Eleven cards, the jurisdiction and evidence matrix and the drill of 28 questions"),
            (WALKTHROUGH, "Walk-through at the bank: Denise Albrecht, Owen Gallagher, Paul Brenner, Marta Kowalczyk"),
            (SCHEDULE_ADOPTED, "The bank's credit committee adopts the borrower schedule, LQ1 to LQ6")]
    return [{"date": d.isoformat(), "weekday": d.strftime("%a"), "event": e} for d, e in sorted(rows)]


def text_dates() -> list:
    rows = [("2003-04-04", "HIPAA minimum necessary guidance revised (first issued 3 Dec 2002)"),
            ("2013-01-09", "BCBS 239 published"),
            ("2023-01-05", "ATRS hub first published"),
            ("2023-11-28", "BCBS 239 progress report: 31 G-SIBs"),
            ("2023-12-04", "NAIC Model Bulletin adopted"),
            ("2024-01-11", "Data Act enters into force"),
            ("2024-08-22", "DCAT 3 a W3C Recommendation"),
            ("2024-12-17", "ATRS scope and exemptions policy added"),
            ("2025-09-12", "Data Act applies"),
            ("2026-01-06", "BCBS Newsletter 36"),
            ("2026-01-22", "Singapore's agentic AI framework launched"),
            ("2026-12-11", "Texts read for the cards"),
            ("2026-12-17", "CPNI SIM-change rules: compliance date")]
    return [{"date": d, "event": e} for d, e in rows]


NARRATIVE = {
    "card_weeks": 6,                         # Mon 21 Jun to Fri 30 Jul 2032
    "walkthrough_minutes": 120,
    "elena_wrote": "LOGISTICS",
    "reviewer_minutes_a_request": 6,
    # Story details stated in the chapter's prose (traced here, not computed).
    "letter_borrowers": "dairies, hospitals, a regional telecom, two school districts, a dozen retailers and many manufacturers",
    "call_days_before_letter": 3,            # Tue 15 Jun to Fri 18 Jun 2032
    "bank_example_counterparties": 20,       # exposure to the twenty largest counterparties
    "sme_card_first_days": 90,               # the acquisition card's worked example
    "logistics_feed_arrives": "06:00",       # illustrative carrier feed time
    "elena_previous_otd_definitions": 9,     # Elena's note: Chapter 15's seven would have been nine
    "public_intent_limits": 3,               # the benefits-enquiry example's Intent limits
    "drill_questions_per_card": 4,
}


def narrative() -> dict:
    n = dict(NARRATIVE)
    n["card_weeks_check"] = ((CARDS_DONE - CARDS_START).days + 3) // 7
    n["call_days_check"] = (LETTER - CALL).days
    return n


def run_chapter() -> dict:
    return {"seed": SEED, "as_of": AS_OF.isoformat(), "adaptation_grid": adaptation_grid(),
            "matrix": {k: v for k, v in matrix().items() if k != "rows"}, "drill": {k: v for k, v in drill().items() if k != "rows"},
            "lender_schedule": {b: v["counts"] for b, v in lender_schedule()["borrowers"].items()},
            "hospital_week": hospital_week(), "telecom_clocks": {k: v for k, v in telecom_clocks().items() if k != "rows"},
            "bank_card_on_copperfield": bank_card_on_copperfield(), "scoreboard": scoreboard(), "timeline": timeline(), "narrative": narrative()}


def report_markdown() -> str:
    g = adaptation_grid()
    L = ["# Sector cards (halden-kit ch52, Worked scenario)", "", f"Seed {SEED}. Texts read {AS_OF.isoformat()}. No language model is called.", "",
         f"- Cards: {g['cards']}; decisions: {g['invariants']}; cells {g['cells']}: same {g['counts'][SAME]}, stricter {g['counts'][STRICTER]}, different evidence {g['counts'][DIFFERENT]}; dropped 0.", "",
         "| Card | Sector | " + " | ".join(INVARIANTS) + " |", "|---|---|" + "---|" * len(INVARIANTS)]
    for c in CARDS:
        k = card(c)
        L.append(f"| {c} | {k['sector']} | " + " | ".join(r["mark"] for r in k["rows"]) + " |")
    return "\n".join(L) + "\n"


def log_csv() -> str:
    L = ["card,sector,k,decision,mark,why"]
    for c in CARDS:
        k = card(c)
        for r in k["rows"]:
            L.append(f'{c},"{k["sector"]}",{r["k"]},"{r["decision"]}",{r["mark"]},"{r["why"]}"')
    return "\n".join(L) + "\n"
