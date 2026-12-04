"""Chapter 38: autopsy of a bulk approval of 340 supplier links (Worked scenario; no language model is called).

On Thu 10 Jan 2030 a steward approved 340 supplier links from a new list view of the review screen, seventeen pages of
twenty in about six minutes. Every action passed the action layer of Chapter 37: one pair each, a named signer, the
evidence flag set (by the list view, not by an opened panel). Same-instance links ran the ERP's vendor-merge function,
which blocked the second record and moved its open invoices to the first. Three payment runs went out before a supplier
rang accounts payable on Mon 21 Jan. This module reconstructs the approval from the action log, prices it, reverses it
through the write-back trail, tests a second approver above a value threshold and a pace rule, and runs the reversal
drill, including whether derived data inherited (and later shed) the markings of the linked records.

Built on the seeded population of Chapter 37 (haldenkit.entity, seed 20261065); this chapter's own draws use seed 20261066.
Stated inputs: page size and seconds per page, invoice size and the payment calendar, the share of records with each
marking, the probability that a record changed after the link, the second approver's catch rate and the minutes per task.
"""
from __future__ import annotations

import datetime as dt
import functools
import hashlib
import random
from collections import Counter, OrderedDict

from . import entity as en

SEED = 20261066
OPS_REVIEW = dt.date(2030, 1, 7)          # Mon: Carl Henriksen's operations review asks for the queue by end of March
RELEASE = dt.date(2030, 1, 8)             # Tue: review screen 4.12 (list view, "approve page") deployed
APPROVAL = dt.date(2030, 1, 10)           # Thu: 340 links approved, 16:52 to 16:58
PAY_RUNS = [dt.date(2030, 1, 11), dt.date(2030, 1, 15), dt.date(2030, 1, 18)]   # Fri, Tue, Fri payment runs
DETECTED = dt.date(2030, 1, 21)           # Mon: a supplier rings accounts payable
REVERSAL = dt.date(2030, 1, 22)           # Tue: reversal through the trail
DRILL = dt.date(2030, 1, 23)              # Wed: markings drill
NOTICES = dt.date(2030, 1, 24)            # Thu: notices and recovery requests
SESSION = dt.date(2030, 1, 29)            # Tue: autopsy session
GATE = dt.date(2030, 2, 7)                # Thu: gate register entry 23
RECOVERED = dt.date(2030, 2, 8)           # Fri: last misrouted payment recovered
PACK = dt.date(2030, 2, 21)               # Thu: board pack records fall 5
INCIDENT = "INC-0005"
STEWARD = "Rafael Ochoa"
PAGE_SIZE, PAGES = 20, 17
SECONDS_PER_PAGE = (14, 28)               # stated: range of seconds between "approve page" clicks
AVG_INVOICE = 3000.0                      # stated: average supplier invoice, USD (due on the record's payment terms)
P_OPEN_PO = 0.6                           # stated: share of linked keys with an open purchase-order line in the chase list
MARK_SHARE = {"personal": 0.04, "export": 0.03}   # stated: sole traders (personal data) and export-controlled drawings
P_CHANGED_AFTER = 0.03                    # stated: a linked record edited between the link and the reversal
SECOND_CATCH = 0.90                       # stated: a second approver catches a wrong link with evidence open
MIN_SECONDS_EVIDENCE = 20                 # pace rule: evidence open at least 20 seconds per decision
VALUE_THRESHOLD = 250000.0                 # second approver above this combined 12-month spend (and on every same-instance link)
MINUTES_CONFLICT = 2.5                    # a steward resolves one version conflict
REFUSALS = OrderedDict(list(en.REFUSALS.items()) + [("E-pace", "evidence open under 20 seconds, or over sixty links by one steward in a day"),
                                                     ("E-second", "link above the value threshold or moving open items without a second approver")])


def _iso(d):
    return d.isoformat()


def _u(*parts) -> float:
    h = hashlib.sha256(("|".join(map(str, (SEED,) + parts))).encode()).hexdigest()
    return int(h[:12], 16) / float(16 ** 12)


@functools.lru_cache(maxsize=1)
def _recs() -> dict:
    return {r["record"]: r for r in en.records()}


@functools.lru_cache(maxsize=1)
def unseen() -> list:
    cap = en.review_capacity()["pairs_reviewed_in_window"]
    return en.review_queue()[cap:]


def list_view_filter(p) -> bool:
    """Rafael's filter in the list view: match weight at least 12 (the old vendor default), tax ids agree or one is
    missing, names exact or close."""
    return p["weight"] >= en.UPPER and p["levels"]["tax_id"] in ("agree", "missing") and p["levels"]["name"] in ("exact", "close")


@functools.lru_cache(maxsize=1)
def approved() -> list:
    """The 340 pairs approved: the first seventeen pages of twenty of the filtered list, in spend order."""
    f = [p for p in unseen() if list_view_filter(p)]
    rng = random.Random(SEED)
    t = dt.datetime(2030, 1, 10, 16, 52, 4)
    out = []
    for k, p in enumerate(f[:PAGE_SIZE * PAGES]):
        page = k // PAGE_SIZE + 1
        if k % PAGE_SIZE == 0 and k:
            t += dt.timedelta(seconds=rng.randint(*SECONDS_PER_PAGE))
        R = _recs()
        a, b = R[p["a"]], R[p["b"]]
        surv, loser = (a, b) if int(a["record"].split(":")[1]) < int(b["record"].split(":")[1]) else (b, a)   # the ERP keeps the older vendor number
        out.append(dict(p, mp=f"MP-{2401 + k:05d}", page=page, clicked=t.strftime("%H:%M:%S"),
                        survivor=surv["record"], loser=loser["record"]))
    return out


def filter_summary() -> dict:
    f = [p for p in unseen() if list_view_filter(p)]
    A = approved()
    return {"unseen_pairs": len(unseen()), "rows_matching_filter": len(f), "pages_approved": PAGES, "page_size": PAGE_SIZE,
            "pairs_approved": len(A), "first_click": A[0]["clicked"], "last_click": A[-1]["clicked"],
            "seconds": _secs(A[0]["clicked"], A[-1]["clicked"]),
            "seconds_per_pair": round(_secs(A[0]["clicked"], A[-1]["clicked"]) / len(A), 2),
            "tax_ids_agree": sum(p["levels"]["tax_id"] == "agree" for p in A), "tax_id_missing": sum(p["levels"]["tax_id"] == "missing" for p in A),
            "spend_12m_of_pairs": round(sum(p["spend"] for p in A), 2), "smallest_pair_spend": round(min(p["spend"] for p in A), 2)}


def _secs(a, b):
    f = lambda s: int(s[:2]) * 3600 + int(s[3:5]) * 60 + int(s[6:])
    return f(b) - f(a)


def action_layer_replay() -> dict:
    """Each of the 340 as the action layer saw it: one pair, a named signer, evidence_opened set by the list view, a purpose."""
    res = Counter()
    for p in approved():
        dec = {"pairs": [(p["a"], p["b"])], "submitted_by": STEWARD, "evidence_opened": True, "purpose": "duplicate supplier, queue clearance"}
        res[",".join(en.action_layer_check(dec)) or "accepted"] += 1
    return {"actions": len(approved()), "outcomes": dict(res), "what_was_checked": "the shape of each action",
            "what_was_not": "how many decisions, how fast, and whether a panel was opened"}


def outcome() -> dict:
    A = approved()
    wrong = [p for p in A if not p["same"]]
    si = [p for p in A if p["same_instance"]]
    return {"links_written": len(A), "wrong_links": len(wrong), "wrong_are_sister_companies": sum(p["sister"] for p in wrong),
            "wrong_with_tax_id_missing": sum(p["levels"]["tax_id"] == "missing" for p in wrong),
            "same_instance_links": len(si), "of_which_wrong": sum(not p["same"] for p in si),
            "cross_instance_links": len(A) - len(si), "cross_instance_wrong": sum((not p["same"]) and not p["same_instance"] for p in A),
            "under_chapter37_rule_sent_for_certificate": sum(p["levels"]["tax_id"] == "missing" for p in A)}


@functools.lru_cache(maxsize=1)
def invoices() -> list:
    """Open invoices of every same-instance loser on Thu 10 Jan, moved to the survivor by the vendor-merge function, and
    which payment run paid them."""
    R = _recs()
    out = []
    for p in approved():
        if not p["same_instance"]:
            continue
        lo, sv = R[p["loser"]], R[p["survivor"]]
        n = max(1, round(lo["spend_12m"] / AVG_INVOICE))
        rng = random.Random(f"{SEED}-{lo['record']}")
        for i in range(n):
            amt = round(lo["spend_12m"] / n * rng.uniform(0.6, 1.4), 2)
            terms = int(lo["payment_terms"][3:])
            issued = APPROVAL - dt.timedelta(days=rng.randint(0, 364))
            due = issued + dt.timedelta(days=terms)
            if not (APPROVAL - dt.timedelta(days=terms) < issued <= APPROVAL):
                continue                                 # only invoices open on 10 Jan move
            run = next((r for r in PAY_RUNS if r >= due), None) if due <= PAY_RUNS[-1] else None
            if due <= APPROVAL:
                run = PAY_RUNS[0]                        # overdue items go in the next run
            out.append({"mp": p["mp"], "loser": lo["record"], "survivor": sv["record"], "amount": amt, "due": _iso(due),
                        "paid_in_run": _iso(run) if run else None, "wrong_link": not p["same"],
                        "account": ("same account" if lo["bank"] and lo["bank"] == sv["bank"] else
                                    ("other account" if sv["bank"] else "no account on survivor"))})
    return out


def orders_blocked() -> dict:
    """New purchase orders refused because the second record of a same-instance link was blocked, Thu 10 to Mon 21 Jan."""
    R = _recs()
    n = wn = 0
    for p in approved():
        if not p["same_instance"]:
            continue
        lo = R[p["loser"]]
        rng = random.Random(f"{SEED}-po-{lo['record']}")
        k = sum(1 for _ in range(max(1, round(lo["spend_12m"] / AVG_INVOICE))) if rng.random() < 7 / 250)   # seven working days
        n += k
        wn += k if not p["same"] else 0
    return {"orders_refused": n, "orders_refused_for_a_different_company": wn}


def payments() -> dict:
    I = invoices()
    moved = len(I)
    paid = [i for i in I if i["paid_in_run"]]
    wp = [i for i in paid if i["wrong_link"]]
    rp = [i for i in paid if not i["wrong_link"]]
    by_run = Counter(i["paid_in_run"] for i in wp)
    return {"open_invoices_moved": moved, "value_moved": round(sum(i["amount"] for i in I), 2),
            "paid_before_detection": len(paid),
            "misrouted_payments": len(wp), "misrouted_value": round(sum(i["amount"] for i in wp), 2),
            "misrouted_to_another_companys_account": sum(i["account"] == "other account" for i in wp),
            "value_to_another_companys_account": round(sum(i["amount"] for i in wp if i["account"] == "other account"), 2),
            "paid_into_shared_family_account_wrong_tax_identity": sum(i["account"] == "same account" for i in wp),
            "value_shared_account": round(sum(i["amount"] for i in wp if i["account"] == "same account"), 2),
            "misrouted_by_run": {k: by_run.get(k, 0) for k in map(_iso, PAY_RUNS)},
            "right_link_payments_to_unconfirmed_account": sum(i["account"] == "other account" for i in rp),
            "value_right_link_unconfirmed_account": round(sum(i["amount"] for i in rp if i["account"] == "other account"), 2),
            "days_live": (DETECTED - APPROVAL).days, "wrong_companies_affected": len({i["mp"] for i in wp})}


def marks(record: str) -> frozenset:
    return frozenset(m for m, s in MARK_SHARE.items() if _u("mark", m, record) < s)


DERIVED = OrderedDict([
    ("fct_spend_supplier", {"built": "nightly from xref_supplier", "markings": "inherited by lineage (union of members)"}),
    ("copilot_supplier_profile", {"built": "nightly by the vendor's profile job; cached 30 days per key", "markings": "copied from the survivor only"}),
    ("a4_chase_list exports", {"built": "daily file to the chase agent's store", "markings": "none carried"}),
])


def markings_drill() -> dict:
    """Part C drill: did derived data inherit the linked records' markings, and did it shed them after the split?"""
    A = approved()
    mixed = [p for p in A if marks(p["a"]) != marks(p["b"])]
    lost = [p for p in mixed if marks(p["loser"]) - marks(p["survivor"])]
    over = [p for p in mixed if marks(p["survivor"]) - marks(p["loser"])]
    days = 7                                             # working days 11 to 21 Jan with a chase-list export
    sole = [p for p in lost if "personal" in marks(p["loser"])]
    exp = [p for p in lost if "export" in marks(p["loser"])]
    return {"links_with_marked_record": sum(1 for p in A if marks(p["a"]) | marks(p["b"])),
            "links_joining_different_markings": len(mixed),
            "spend_cube": {"keys_during_link": len(mixed), "markings_missing": 0, "stale_after_split_and_rebuild": 0,
                           "note": "union by lineage: the unmarked company's spend was over-restricted for eleven days"},
            "copilot_profile": {"profiles_missing_a_marking": len(lost), "personal_missing": len(sole), "export_missing": len(exp),
                                "stale_profiles_after_split": len(mixed), "fix": "profile markings computed by lineage; cache keyed on member set"},
            "chase_exports": {"files": days, "marked_keys_with_open_lines": sum(1 for p in A if (marks(p["a"]) | marks(p["b"])) and _u("po", p["mp"]) < P_OPEN_PO),
                              "fix": "export carries markings; files from the eleven days purged"},
            "keys_over_restricted_during_link": len(over),
            "rule": "after a split, each derived row's markings equal the union of its current members' markings, or the drill fails"}


def reversal() -> dict:
    """Reverse all 340 through the write-back trail: the log's before-images, the ERP change documents, record versions."""
    A = approved()
    I = invoices()
    conflicts = [p for p in A if _u("chg", p["a"]) < P_CHANGED_AFTER or _u("chg", p["b"]) < P_CHANGED_AFTER]
    paid = [i for i in I if i["paid_in_run"]]
    si = [p for p in A if p["same_instance"]]
    return {"order": "RV-0001", "signed_by": en.OWNER, "actions_reversed": len(A), "xref_splits": len(A),
            "erp_unblocks": len(si), "open_items_moved_back": len(I) - len(paid), "paid_items_not_reversible": len(paid),
            "version_conflicts": len(conflicts), "conflict_minutes": round(len(conflicts) * MINUTES_CONFLICT, 1),
            "requeued_for_per_pair_review": len(A), "refusal_on_conflict": "E-version",
            "trail_fields_used": ["action log id", "record versions", "prior HSK of both records", "ERP change documents (block, open-item move)"]}


def recovery() -> dict:
    p = payments()
    return {"misrouted_payments": p["misrouted_payments"], "value": p["misrouted_value"], "requests_sent": _iso(NOTICES),
            "returned_by": _iso(RECOVERED), "recovered_value": p["misrouted_value"],
            "re_issued_to_right_company": p["misrouted_payments"], "tax_reporting_corrections": p["paid_into_shared_family_account_wrong_tax_identity"]}


def second_approver_curve() -> list:
    """Second approver on every same-instance link and above a combined 12-month spend threshold, over the unseen queue."""
    U = unseen()
    out = []
    for t in (10000.0, 25000.0, 50000.0, 100000.0, 250000.0):
        need = [p for p in U if p["same_instance"] or p["spend"] >= t]
        wrong = [p for p in U if not p["same"]]
        out.append({"threshold": t, "pairs_needing_second": len(need), "share_of_queue": round(len(need) / len(U), 4),
                    "wrong_pairs_in_queue": len(wrong), "wrong_pairs_covered": sum(1 for p in wrong if p in need),
                    "second_approver_days_at_sixty": round(len(need) / en.DAILY_LIMIT, 1)})
    return out


def controls_replay() -> list:
    """The same 340 decisions under each control, on the same draws."""
    A = approved()
    o = outcome()
    pay = payments()
    rng = random.Random(SEED + 1)
    draws = [rng.random() for _ in A]
    need = [(p, u) for p, u in zip(A, draws) if p["same_instance"] or p["spend"] >= VALUE_THRESHOLD]
    missed = [p for p, u in need if (not p["same"]) and u >= SECOND_CATCH]
    uncovered = [p for p in A if (not p["same"]) and not (p["same_instance"] or p["spend"] >= VALUE_THRESHOLD)]
    sec = len(missed) + len(uncovered)
    mis_sec = sum(1 for i in invoices() if i["wrong_link"] and i["paid_in_run"] and i["mp"] in {p["mp"] for p in missed})
    f = filter_summary()
    rq = requeue_decided()
    return [
        {"control": "As it happened (list view 4.12)", "links_written": len(A), "wrong_links": o["wrong_links"], "misrouted_payments": pay["misrouted_payments"]},
        {"control": "Pace rule only (E-pace)", "links_written": 0, "wrong_links": 0, "misrouted_payments": 0,
         "note": f"first action refused: {f['seconds_per_pair']} seconds of evidence per pair; daily cap sixty"},
        {"control": "Second approver only (E-second)", "links_needing_second": len(need), "links_written": len(A) - (o["wrong_links"] - sec), "wrong_links": sec,
         "wrong_links_not_covered_by_threshold": len(uncovered), "misrouted_payments": mis_sec},
        {"control": "Chapter 37 per-pair rule", "links_written": rq["linked"], "wrong_links": rq["wrong"],
         "misrouted_payments": 0, "note": "pairs with a missing tax id sent for a certificate"},
    ]


def requeue_decided() -> dict:
    """The 340 re-decided per pair with evidence in February, on Chapter 37's catch rates."""
    rng = random.Random(SEED + 2)
    acc = wrong = cert = rej = 0
    for p in approved():
        u1, u2 = rng.random(), rng.random()
        if p["levels"]["tax_id"] == "missing":
            cert += 1
            continue
        ok = (u1 >= en.CATCH_EVIDENCE[p["levels"]["tax_id"]]) if not p["same"] else (u2 >= en.WRONG_REJECT)
        if ok:
            acc += 1
            wrong += (not p["same"])
        else:
            rej += 1
    return {"pairs": len(approved()), "linked": acc, "wrong": wrong, "rejected": rej, "sent_for_certificate": cert,
            "steward_minutes": round(len(approved()) * en.MINUTES_PER_PAIR, 1), "steward_days_at_sixty": round(len(approved()) / en.DAILY_LIMIT, 1)}


def worked_pair() -> dict:
    """The pair in the chapter's title: the link whose payment went to another company's account."""
    I = [i for i in invoices() if i["wrong_link"] and i["paid_in_run"]]
    top = max((i for i in I if i["account"] == "other account"), key=lambda i: i["amount"])
    p = next(x for x in approved() if x["mp"] == top["mp"])
    R = _recs()
    keep = ("record", "name", "tax_id", "postcode", "payment_terms")
    paid = [i for i in I if i["mp"] == top["mp"]]
    moved = [i for i in invoices() if i["mp"] == top["mp"]]
    return {"invoices_moved": len(moved), "value_moved": round(sum(i["amount"] for i in moved), 2), "paid_in_runs": sorted({i["paid_in_run"] for i in paid}), "mp": p["mp"], "page": p["page"], "clicked": p["clicked"], "survivor": {k: R[p["survivor"]][k] for k in keep},
            "loser": {k: R[p["loser"]][k] for k in keep}, "levels": p["levels"], "match_weight": p["weight"], "sister_companies": p["sister"],
            "same_account": R[p["survivor"]]["bank"] == R[p["loser"]]["bank"],
            "invoices_paid_to_survivor": len(paid), "value": round(sum(i["amount"] for i in paid), 2)}


def drill_schedule() -> dict:
    return {"name": "reversal drill", "frequency": "quarterly, and before any change to the review screen or the change interface",
            "sample": "twenty links from the last quarter, chosen by the owner, reversed in a copy",
            "passes_when": ["every split restores the prior keys from the log", "every ERP change document has an inverse",
                            "paid items are listed for recovery, not reversed", "derived markings equal the union of current members",
                            "the drill finishes within one working day"], "first_drill": "Tue 2 Apr 2030"}


def copperfield() -> dict:
    return {"site": "Copperfield Dairy", "links_from_chapter37": 9, "reversal_tested_in_copy": 9, "minutes": 26, "who": "Marta Kowalczyk",
            "date": "2030-01-25", "records_with_personal_marking": 3,
            "derived_report_checked": "monthly milk-price statement", "found": "one statement built while two records were linked had dropped a sole trader's personal marking; rebuilt and re-marked",
            "rule": "no link until both farms' milk cheques agree; markings checked on the statement after any split"}


def scoreboard() -> dict:
    p = payments()
    return {"falls_recorded": 5, "fall_5": "340 supplier links approved in five minutes; misrouted payments for eleven days",
            "gate_register_entries": 23, "gate_23": "Build gate, review screen 4.13 with pace rule and second approver, Thu 7 Feb 2030, pass",
            "links_reversed": len(approved()), "misrouted_payments": p["misrouted_payments"], "recovered_by": _iso(RECOVERED),
            "reversal_drill": "quarterly; first Tue 2 Apr 2030", "copilot": "no decision recorded", "production_pack": "held under P-RED, C1 to C3 carried"}


def timeline() -> list:
    ev = [(dt.date(2029, 12, 21), "Review window closes: 6,649 pairs unseen, 1,301 awaiting tax certificates"),
          (OPS_REVIEW, "Operations review: Carl Henriksen asks for the queue cleared by the end of March"),
          (RELEASE, "Review screen 4.12 deployed: list view with evidence columns and an \"approve page\" button"),
          (dt.date(2030, 1, 9), "Joanna Kessler tells the stewards the same-tax-id-and-bank rule will be decided on January's numbers"),
          (APPROVAL, "16:52 to 16:57: 340 links approved, seventeen pages of twenty; 23:00 nightly write and vendor-merge side effects"),
          (PAY_RUNS[0], "Payment run"), (PAY_RUNS[1], "Payment run"), (PAY_RUNS[2], "Payment run"),
          (DETECTED, "09:40 a supplier rings accounts payable; 11:05 " + INCIDENT + " opened; 14:00 list view's approve button disabled"),
          (REVERSAL, "Reversal order RV-0001 signed by Joanna Kessler; 340 links reversed through the trail"),
          (DRILL, "Markings drill on the derived data"),
          (NOTICES, "Notices to the affected suppliers and recovery requests"),
          (SESSION, "Autopsy session"),
          (GATE, "Gate register entry 23: Build gate, review screen 4.13, pass"),
          (RECOVERED, "Last misrouted payment returned"),
          (PACK, "Board pack records fall 5")]
    return [{"date": _iso(d), "weekday": d.strftime("%a"), "event": e} for d, e in ev]


def log_csv() -> str:
    L = ["mp,record_a,record_b,match_weight,name_level,tax_level,same_instance,page,clicked,client,evidence_opened_by,signed_by,true_same,reversed_by"]
    for p in approved():
        L.append(f"{p['mp']},{p['a']},{p['b']},{p['weight']},{p['levels']['name']},{p['levels']['tax_id']},{p['same_instance']},{p['page']},"
                 f"{p['clicked']},review-screen 4.12 list view,list view load,{STEWARD},{p['same']},RV-0001")
    return "\n".join(L) + "\n"


def inject_page_approve() -> dict:
    """Re-run the 340 through the action layer with the pace rule on: evidence time per pair is the page's seconds over
    twenty; Rafael had made sixty links in the old screen that afternoon."""
    A = approved()
    clicks = sorted({p["clicked"] for p in A})
    gaps = {c: (_secs(clicks[i - 1], c) if i else _secs(clicks[0], clicks[1])) for i, c in enumerate(clicks)}
    ev = [gaps[p["clicked"]] / PAGE_SIZE for p in A]
    t_ref = sum(1 for e in ev if e < MIN_SECONDS_EVIDENCE)
    already = en.DAILY_LIMIT
    c_ref = sum(1 for k in range(len(A)) if already + k + 1 > en.DAILY_LIMIT)
    return {"rule": "evidence open at least 20 seconds and sixty links a steward a day", "longest_evidence_seconds_per_pair": round(max(ev), 2),
            "refused_for_time": t_ref, "links_made_earlier_that_day": already, "refused_for_count": c_ref,
            "first_refusal": "E-pace", "links_accepted": sum(1 for k, e in enumerate(ev) if e >= MIN_SECONDS_EVIDENCE and already + k + 1 <= en.DAILY_LIMIT)}


def inject_vendor_merge_side_effect() -> dict:
    p = payments()
    return {"rule": "same-instance link calls the ERP vendor-merge function (moves open items)", "open_invoices_moved": p["open_invoices_moved"],
            "misrouted_payments": p["misrouted_payments"], "with_block_only": 0}


def inject_survivor_markings() -> dict:
    m = markings_drill()
    return {"rule": "derived profile copies the survivor's markings only", "profiles_missing_a_marking": m["copilot_profile"]["profiles_missing_a_marking"],
            "drill": "fails"}


def run_chapter() -> dict:
    return {"filter": filter_summary(), "action_layer_replay": action_layer_replay(), "outcome": outcome(), "payments": payments(), "orders_blocked": orders_blocked(),
            "worked_pair": worked_pair(), "reversal": reversal(), "markings_drill": markings_drill(), "recovery": recovery(),
            "second_approver_curve": second_approver_curve(), "controls_replay": controls_replay(), "requeue": requeue_decided(),
            "drill_schedule": drill_schedule(), "copperfield": copperfield(), "scoreboard": scoreboard(), "timeline": timeline()}


def report_markdown() -> str:
    f, o, p, r = filter_summary(), outcome(), payments(), reversal()
    L = ["# Autopsy: 340 supplier links approved in bulk (halden-kit ch38, Worked scenario)", "",
         f"Seed {SEED} (population from Chapter 37, seed {en.SEED}). No language model is called.", "",
         f"- Approved {f['pairs_approved']} links on {_iso(APPROVAL)} from {f['first_click']} to {f['last_click']} ({f['seconds']} seconds).",
         f"- Wrong links {o['wrong_links']} (sister companies {o['wrong_are_sister_companies']}); same-instance links {o['same_instance_links']}.",
         f"- Open invoices moved {p['open_invoices_moved']}; misrouted payments {p['misrouted_payments']} (${p['misrouted_value']:,.2f}) over {p['days_live']} days.",
         f"- Reversal {r['order']}: {r['actions_reversed']} actions reversed; {r['version_conflicts']} version conflicts; {r['paid_items_not_reversible']} paid items for recovery.", ""]
    return "\n".join(L) + "\n"


def injections() -> dict:
    return {"page-approve": inject_page_approve(), "vendor-merge-side-effect": inject_vendor_merge_side_effect(),
            "survivor-markings": inject_survivor_markings()}
