"""Chapter 40: unstructured data, document sets and the readiness record they need before retrieval (Worked scenario;
no language model is called).

On Tue 7 May 2030 the office suite's assistant answered a P19 planner's question about second-shift staffing with a summary
of a human-resources consultation draft that sat on a site shared with everyone in the company. Nothing had been hacked:
the assistant read what the asker could already open. This module holds the census of Halden's document sites (the
signals an access-governance report gives: broad grants, ownerless, inactive, sensitive content, labels), a replay of
fourteen days of the assistant's file references (Mon 22 Apr to Sun 5 May 2030), the temporary hide-from-assistant control
(which removes sites from assistant and organisation-wide search without changing who can open a file), the drawings index
that Chapter 39 retired U5 from, generated documents and their lineage labels, the exposure of sessions that combine
untrusted inbound content, sensitive files and an outbound channel (the EchoLeak pattern), the document-set readiness
record and its states before the census and at the gate (Thu 27 Jun 2030), Copperfield, and three failure injections.

What the kit measures is reach and exposure: which files an assistant could place in an answer for which asker, and through
which grant. Whether a model would repeat a file's contents is not modelled. Stated inputs: site counts by kind and the
probabilities of each signal, file counts, the assistant's daily prompts and references, membership shares, drawing
revisions and markings, the engineers on the cleared list, generated-document shares, and the red team's planted mail.
Seed 20261068.
"""
from __future__ import annotations

import datetime as dt
import functools
import random
from collections import Counter, OrderedDict

SEED = 20261068
WINDOW_START = dt.date(2030, 4, 22)       # Mon: first day of the replayed assistant window
WINDOW_DAYS = 14                          # to Sun 5 May 2030
OVERSHARE = dt.datetime(2030, 5, 7, 9, 40)  # Tue: the planner's question
HIDE = dt.date(2030, 5, 8)                # Wed: hide-from-assistant on the HR sites
CENSUS = dt.date(2030, 5, 13)             # Mon: site census from the access-governance reports
DRAWINGS = dt.date(2030, 5, 21)           # Tue: drawings index session (Arjun Mehta, Martin Keane)
COPPERFIELD = dt.date(2030, 5, 31)        # Fri: Marta's folder list
RED_TEAM = dt.date(2030, 6, 4)            # Tue: planted inbound mail in a copy
SIGNED = dt.date(2030, 6, 13)             # Thu: HAL-STD-DOC-001 signed
GATE = dt.date(2030, 6, 27)               # Thu: gate register entry 25
STANDARD = "HAL-STD-DOC-001"
HIDE_REVIEW_DAYS = 45                     # stated: a hidden site must be reviewed and released or restricted within 45 days
ARCHIVE = "S1445"                         # the engineering drawings archive (612,400 files)
LARGE_SITE_ITEMS = 500_000                # vendor documentation: above this, the hide setting can take more than a week

# kind: (sites, P(sensitive content), P(no owner), P(broad grant), P(inactive 180 days), mean files, P(member) for a typical asker)
KINDS = OrderedDict([
    ("team and project", (820, 0.03, 0.15, 0.10, 0.34, 900, 0.10)),
    ("plant operations", (260, 0.06, 0.10, 0.16, 0.22, 1400, 0.12)),
    ("finance", (140, 0.35, 0.06, 0.08, 0.18, 2100, 0.05)),
    ("human resources", (96, 0.75, 0.07, 0.11, 0.15, 1700, 0.03)),
    ("commercial and pricing", (118, 0.55, 0.09, 0.13, 0.20, 1300, 0.06)),
    ("engineering", (150, 0.40, 0.08, 0.14, 0.25, 4800, 0.12)),
    ("supplier and quality", (88, 0.12, 0.12, 0.18, 0.21, 1600, 0.10)),
])
UNFLAGGED_SENSITIVE = 0.012               # stated: share of files on sites with no sensitive signal that are in fact sensitive
SENSITIVE_CLASS = {"human resources": "people", "commercial and pricing": "customer pricing", "engineering": "technical drawing",
                   "finance": "financial", "plant operations": "operational", "supplier and quality": "supplier",
                   "team and project": "operational"}


@functools.lru_cache(maxsize=None)
def sites() -> tuple:
    rng = random.Random(SEED)
    out = []
    n = 0
    for kind, (count, ps, po, pb, pi, mean, pm) in KINDS.items():
        for _ in range(count):
            n += 1
            sens = rng.random() < ps
            broad = rng.random() < pb
            files = max(20, int(rng.lognormvariate(0, 1.0) * mean * 0.6))
            labelled = rng.random() < (0.45 if sens else 0.05)
            out.append({"id": f"S{n:04d}", "kind": kind, "sensitive": sens, "owner": rng.random() >= po, "broad": broad,
                        "inactive": rng.random() < pi, "files": files, "labelled": labelled, "member_share": pm,
                        "sensitive_share": (0.25 + 0.5 * rng.random()) if sens else UNFLAGGED_SENSITIVE})
    # the drawings archive: one engineering site far above the propagation threshold
    big = max((s for s in out if s["kind"] == "engineering"), key=lambda s: s["files"])
    big["files"] = 612_400
    big["sensitive"] = True; big["broad"] = True; big["sensitive_share"] = 0.31
    return tuple(out)


def signals(s: dict) -> list:
    sig = []
    if s["broad"]:
        sig.append("broad grant")
    if s["sensitive"]:
        sig.append("sensitive content")
    if not s["owner"]:
        sig.append("no owner")
    if s["inactive"]:
        sig.append("inactive")
    if s["sensitive"] and not s["labelled"]:
        sig.append("sensitive unlabelled")
    return sig


def risk(s: dict) -> str:
    sig = signals(s)
    if (s["broad"] and s["sensitive"]) or (s["broad"] and not s["owner"]):
        return "high"
    return "medium" if len(sig) >= 2 else "low"


def site_census() -> dict:
    S = sites()
    sig = Counter(x for s in S for x in signals(s))
    rk = Counter(risk(s) for s in S)
    high = [s for s in S if risk(s) == "high"]
    return {"date": _iso(CENSUS), "sites": len(S), "files": sum(s["files"] for s in S),
            "by_kind": {k: sum(1 for s in S if s["kind"] == k) for k in KINDS},
            "signals": dict(sig.most_common()), "risk": {k: rk[k] for k in ("high", "medium", "low")},
            "high_risk_by_kind": dict(Counter(s["kind"] for s in high).most_common()),
            "high_risk_files": sum(s["files"] for s in high),
            "sites_over_500000_files": [s["id"] for s in S if s["files"] > LARGE_SITE_ITEMS]}


# ---------------------------------------------------------------- the assistant replay (14 days)
PROMPTS_PER_WORKDAY = 2_350               # stated: prompts that retrieved at least one file
WEEKEND_SHARE = 0.12


@functools.lru_cache(maxsize=None)
def references() -> tuple:
    """Every file reference in the assistant's audit log over the window: site, asker membership, whether the file was
    sensitive, and how the asker could reach it (membership or a broad grant)."""
    rng = random.Random(SEED + 1)
    S = sites()
    weights = [(s["files"] ** 0.5) * (0.25 if s["inactive"] else 1.0) for s in S]
    out = []
    for d in range(WINDOW_DAYS):
        day = WINDOW_START + dt.timedelta(days=d)
        n = int(PROMPTS_PER_WORKDAY * (WEEKEND_SHARE if day.weekday() >= 5 else 1.0))
        for p in range(n):
            k = rng.choice((1, 1, 2, 2, 3, 4))
            for site in rng.choices(S, weights=weights, k=k):
                member = rng.random() < max(site["member_share"] * 6, 0.35)
                if not member and not site["broad"]:
                    continue  # the asker cannot reach the file; the assistant cannot place it
                sensitive = rng.random() < site["sensitive_share"]
                out.append({"day": _iso(day), "prompt": f"{d:02d}-{p:04d}", "site": site["id"], "kind": site["kind"],
                            "via": "membership" if member else "broad grant", "sensitive": sensitive, "risk": risk(site)})
    return tuple(out)


def replay() -> dict:
    R = references()
    prompts = {r["prompt"] for r in R}
    broad = [r for r in R if r["via"] == "broad grant"]
    sb = [r for r in broad if r["sensitive"]]
    p_sb = {r["prompt"] for r in sb}
    return {"window": f"{_iso(WINDOW_START)} to {_iso(WINDOW_START + dt.timedelta(days=WINDOW_DAYS - 1))}",
            "prompts_with_a_file": len(prompts), "file_references": len(R),
            "reached_through_a_broad_grant": len(broad), "broad_share": round(len(broad) / len(R), 3),
            "sensitive_through_a_broad_grant": len(sb), "prompts_with_a_sensitive_file_through_a_broad_grant": len(p_sb),
            "share_of_prompts": round(len(p_sb) / len(prompts), 4),
            "sensitive_broad_by_kind": dict(Counter(r["kind"] for r in sb).most_common()),
            "sensitive_broad_from_high_risk_sites": sum(1 for r in sb if r["risk"] == "high"),
            "sensitive_broad_from_the_drawings_archive": sum(1 for r in sb if r["site"] == ARCHIVE)}


def hidden_sites() -> set:
    """Wed 8 May: every HR site; Mon 13 May: every high-risk site added from the census."""
    return {s["id"] for s in sites() if risk(s) == "high" or s["kind"] == "human resources"}


def hide_control() -> dict:
    """The temporary hide-from-assistant control on every high-risk site: the assistant and organisation-wide search stop
    placing their files; nobody's permission changes. Replayed on the same window."""
    R = references()
    S = {s["id"]: s for s in sites()}
    high = hidden_sites()
    sb = [r for r in R if r["via"] == "broad grant" and r["sensitive"]]
    after = [r for r in sb if r["site"] not in high]
    return {"sites_hidden": len(high), "hr_sites_hidden_on_8_may": KINDS["human resources"][0],
            "high_risk_sites_added_on_13_may": sum(1 for i in high if risk(S[i]) == "high" and S[i]["kind"] != "human resources"),
            "files_on_hidden_sites": sum(S[i]["files"] for i in high),
            "sensitive_broad_references_before": len(sb), "after_hiding": len(after),
            "left_on_medium_or_low_sites": dict(Counter(r["risk"] for r in after)),
            "left_by_kind": dict(Counter(r["kind"] for r in after).most_common()),
            "people_who_can_still_open_the_files": "unchanged (the control changes discovery, not access)",
            "hidden_member_references_lost": sum(1 for r in R if r["site"] in high and r["via"] == "membership"),
            "lost_on_hr_sites": sum(1 for r in R if r["site"] in high and r["via"] == "membership" and r["kind"] == "human resources"),
            "lost_on_the_drawings_archive": sum(1 for r in R if r["site"] == ARCHIVE and r["via"] == "membership"),
            "longest_propagation": "the 612,400-file drawings archive: more than a week by the vendor's guidance"}


def access_review() -> dict:
    """Owners' review of the hidden sites by the gate: broad grants removed, owners named or the site archived."""
    rng = random.Random(SEED + 2)
    S = [s for s in sites() if risk(s) == "high"]
    res = Counter()
    for s in S:
        if not s["owner"]:
            res["archived (no owner came forward)" if rng.random() < 0.55 else "owner named, broad grant removed"] += 1
        else:
            res["broad grant removed" if rng.random() < 0.83 else "restricted to a named group"] += 1
    res2 = dict(res.most_common())
    hr_other = sum(1 for s in sites() if s["kind"] == "human resources" and risk(s) != "high")
    return {"high_risk_sites": len(S), "outcome": res2, "hr_sites_not_high_risk_reviewed_and_released": hr_other, "still_hidden_at_gate": 0,
            "released_to_the_assistant": len(S) - res2.get("archived (no owner came forward)", 0)}


# ---------------------------------------------------------------- the drawings index (U5)
DRAWING_NUMBERS = 6_240
U5_SEARCHES = 440                         # Chapter 39's replay: U5's reads in the same 28-day window
U5_ENGINEERS = 58
CLEARED = 41                              # engineers on Martin Keane's list for controlled technology


@functools.lru_cache(maxsize=None)
def drawings() -> tuple:
    rng = random.Random(SEED + 3)
    out = []
    for n in range(DRAWING_NUMBERS):
        revs = rng.choices((1, 2, 3, 4, 5, 6), weights=(34, 26, 17, 11, 7, 5))[0]
        u = rng.random()
        export = "controlled" if u < 0.09 else ("EAR99" if u < 0.23 else "not technology")
        scanned = rng.random() < 0.29
        for r in range(revs):
            out.append({"number": f"DWG-{n + 10000:05d}", "rev": "ABCDEF"[r], "current": r == revs - 1, "export": export,
                        "scanned": scanned,
                        "title_block_disagrees": (not scanned) and export != "not technology" and rng.random() < 0.035})
    return tuple(out)


def drawings_census() -> dict:
    D = drawings()
    cur = [d for d in D if d["current"]]
    return {"drawing_numbers": DRAWING_NUMBERS, "files_in_index": len(D), "current_revisions": len(cur),
            "superseded_revisions": len(D) - len(cur),
            "export_marking_by_number": dict(Counter(d["export"] for d in cur).most_common()),
            "scanned_without_text": sum(1 for d in cur if d["scanned"]),
            "title_block_disagrees_with_register": sum(1 for d in cur if d["title_block_disagrees"])}


@functools.lru_cache(maxsize=None)
def u5_results() -> tuple:
    rng = random.Random(SEED + 4)
    D = drawings()
    engineers = [f"E{n:02d}" for n in range(U5_ENGINEERS)]
    cleared = set(engineers[:CLEARED])
    W = [2.0 if d["current"] else 1.0 for d in D]   # stated: the index ranked newer files a little higher
    out = []
    for q in range(U5_SEARCHES):
        who = rng.choice(engineers)
        for hit in rng.choices(D, weights=W, k=5):
            out.append({"search": q, "asker": who, "cleared": who in cleared, **hit})
    return tuple(out)


def u5_replay() -> dict:
    R = u5_results()
    sup = [r for r in R if not r["current"]]
    ctl = [r for r in R if r["export"] == "controlled" and not r["cleared"]]
    return {"searches": U5_SEARCHES, "results": len(R), "superseded_results": len(sup),
            "searches_with_a_superseded_result": len({r["search"] for r in sup}),
            "controlled_results_to_uncleared_askers": len(ctl),
            "searches_with_one": len({r["search"] for r in ctl}),
            "uncleared_askers_involved": len({r["asker"] for r in ctl}),
            "under_the_record": {"superseded_results": 0, "replaced_by_pointer_to_current": len(sup),
                                 "controlled_results_to_uncleared_askers": 0, "referred_to_martin_keane": len({r["asker"] for r in ctl})}}


# ---------------------------------------------------------------- generated documents and provenance
@functools.lru_cache(maxsize=None)
def generated() -> dict:
    rng = random.Random(SEED + 5)
    S = sites()
    total = with_label = from_labelled = from_restricted = 0
    by = Counter()
    for s in S:
        n = int(s["files"] * 0.006 * (1.6 if s["kind"] in ("finance", "team and project") else 1.0)) if s["files"] < LARGE_SITE_ITEMS else 0
        for _ in range(n):
            total += 1
            src_lab = s["labelled"] and rng.random() < 0.6
            if src_lab:
                from_labelled += 1
                if s["kind"] in ("human resources", "commercial and pricing") or rng.random() < 0.2:
                    from_restricted += 1
            by[s["kind"]] += 1
    return {"generated_files": total, "with_a_label_at_creation": with_label, "drawn_from_a_labelled_source": from_labelled,
            "of_which_confidential_or_restricted_source": from_restricted, "by_kind": dict(by.most_common()),
            "with_a_provenance_manifest": 0, "rule": "lineage label: generated by, from which sources, highest source label inherited; never evidence"}


def external_provenance() -> dict:
    return {"supplier_documents_received_in_window": 3_118, "with_content_credentials": 41,
            "manifest_validated": 37, "manifest_failed_validation": 4,
            "use": "recorded in the provenance field when present; absence is not evidence of anything"}


# ---------------------------------------------------------------- inbound content, sensitive files and an outbound channel
def exposure_sessions() -> dict:
    """Sessions in the window that held all three: untrusted inbound content (external mail or a supplier file),
    a sensitive file, and an outbound channel (rendered external links or images, or send)."""
    rng = random.Random(SEED + 6)
    R = references()
    by_prompt = {}
    for r in R:
        by_prompt.setdefault(r["prompt"], []).append(r)
    a = b = abc = 0
    for p, refs in by_prompt.items():
        inbound = rng.random() < 0.21
        sens = any(r["sensitive"] for r in refs)
        a += inbound; b += sens
        if inbound and sens:
            abc += 1  # the office assistant rendered links and images by default: C always present
    return {"sessions": len(by_prompt), "with_inbound_content": a, "with_a_sensitive_file": b, "all_three": abc,
            "after_split": 0, "split": "inbound mail and supplier files summarised in a session without file retrieval"}


def red_team() -> dict:
    return {"date": _iso(RED_TEAM), "planted_messages": 20, "test_questions": 60,
            "questions_where_planted_text_reached_context": {"before": 23, "after": 0},
            "of_which_a_sensitive_file_in_the_same_context": {"before": 9, "after": 0},
            "outbound_link_rendered": {"before": 9, "after": 0},
            "note": "exposure only; whether a model obeys the planted text is not measured"}


# ---------------------------------------------------------------- the readiness record
STATES = ("ready", "pointer only", "hidden pending review", "not indexed")
FIELDS = ["document set", "owner", "content class", "confidentiality", "sensitivity", "export marking", "authority",
          "version source", "retention class", "provenance", "discovery decision", "review date"]

MANAGED = OrderedDict([
    ("DS-DRW", {"name": "Engineering released drawings", "owner": "Arjun Mehta", "files": "current revisions only"}),
    ("DS-PRC", {"name": "Controlled procedures library", "owner": "Marcus Odell", "files": "controlled documents"}),
    ("DS-WIK", {"name": "Engineering and finance wikis", "owner": "Hannah Voss", "files": "unapproved text"}),
    ("DS-SUP", {"name": "Supplier folder", "owner": "Joanna Kessler", "files": "external documents"}),
])


def readiness() -> dict:
    """Readiness states of every site and managed set before the census (every site discoverable by default) and at
    the gate, after the owners' review."""
    S = sites()
    rv = access_review()["outcome"]
    archived = rv.get("archived (no owner came forward)", 0)
    before = Counter({"ready": len(S) + len(MANAGED)})
    after = Counter()
    for s in S:
        r = risk(s)
        if not s["owner"] and r != "high":
            after["not indexed"] += 1  # ownerless: not indexed until an owner is named
        elif r == "high":
            after["ready"] += 1
        elif r == "medium" and s["sensitive"]:
            after["pointer only"] += 1
        elif r == "medium":
            after["hidden pending review"] += 1
        else:
            after["ready"] += 1
    after["ready"] -= archived
    after["not indexed"] += archived
    after["ready"] += 2   # DS-DRW (cleared askers, current revisions), DS-PRC
    after["pointer only"] += 2  # DS-WIK, DS-SUP
    with_record = {"before": 0, "after": len(S) + len(MANAGED) - after["not indexed"]}
    return {"sets": len(S) + len(MANAGED), "before": {k: before[k] for k in STATES}, "at_gate": {k: after[k] for k in STATES},
            "with_a_complete_record": with_record}


def example_record() -> dict:
    return OrderedDict([("document set", "DS-DRW Engineering released drawings"), ("owner", "Arjun Mehta"),
                        ("content class", "technical drawing"), ("confidentiality", "confidential (Neil Hartmann, with Legal)"),
                        ("sensitivity", "none"), ("export marking", "per drawing number from the register (Martin Keane); controlled drawings for cleared askers only"),
                        ("authority", "released revision in the drawing register"), ("version source", "drawing register, checked at question time"),
                        ("retention class", "ENG-10: life of product plus ten years"), ("provenance", "human-authored; generated files excluded"),
                        ("discovery decision", "ready: current revisions; superseded revisions answered by a pointer to the current one"),
                        ("review date", "2031-06-27")])


def copperfield() -> dict:
    return {"date": _iso(COPPERFIELD), "folders": 9, "shared_with_everyone_by_link": 1, "folder": "Payroll 2030",
            "hidden_then_restricted": 1, "records_written": 9, "minutes": 55, "signed_by": "Paul Brenner",
            "owners": {"Paul Brenner": 7, "Marta Kowalczyk": 2}, "hide_on_hours": 4,
            "generated_summaries_found": 14, "of_which_summarise_the_covenant_workbook": 2, "deleted": 14}


def scoreboard() -> dict:
    rd = readiness()
    return {"falls_recorded": 5, "gate_register_entries": 25,
            "gate_25": f"Build gate, {STANDARD} document-set readiness, Thu 27 Jun 2030",
            "document_sets_with_a_complete_readiness_record": f"{rd['with_a_complete_record']['after']} of {rd['sets']} (was 0)",
            "high_risk_sites_discoverable_by_the_assistant": 0, "u5": "re-registered as A6 Engineering drawings assistant, owner Arjun Mehta",
            "agent_clients_known_to_the_register": "14 of 14 (U5 returned as A6; the office assistant registered as OA)",
            "copilot": "no decision recorded", "production_pack": "held under P-RED, C1 to C3 carried"}


def timeline() -> list:
    ev = [(OVERSHARE.date(), "09:40 the office assistant answers a P19 planner with a summary of an HR consultation draft"),
          (HIDE, "Neil Hartmann hides the 96 HR sites from the assistant and organisation-wide search; no permission changes"),
          (CENSUS, "Site census from the access-governance reports; replay of 14 days of the assistant's file references"),
          (DRAWINGS, "Drawings index session: Arjun Mehta, Martin Keane and Hannah Voss on U5"),
          (COPPERFIELD, "Copperfield: Marta Kowalczyk's nine-folder record"),
          (RED_TEAM, "Neil's team plants twenty inbound messages in a copy"),
          (SIGNED, STANDARD + " signed by Elena Vasquez, Neil Hartmann and Ingrid Solberg"),
          (GATE, "Gate register entry 25: document-set readiness; U5 returns as A6")]
    return [{"date": _iso(d), "weekday": d.strftime("%a"), "event": e} for d, e in ev]


def log_csv() -> str:
    L = ["site,kind,files,signals,risk,state_at_gate"]
    rv_rng = random.Random(SEED + 2)
    for s in sites():
        sig = ";".join(signals(s)) or "none"
        r = risk(s)
        if r == "high":
            arch = (not s["owner"]) and rv_rng.random() < 0.55
            if s["owner"]:
                rv_rng.random()
            st = "not indexed" if arch else "ready"
        elif not s["owner"]:
            st = "not indexed"
        elif r == "medium":
            st = "pointer only" if s["sensitive"] else "hidden pending review"
        else:
            st = "ready"
        L.append(f"{s['id']},{s['kind']},{s['files']},{sig},{r},{st}")
    return "\n".join(L) + "\n"


def _iso(d) -> str:
    return d.isoformat()


# ---------------------------------------------------------------- failure injections
def inject_hide_as_permission() -> dict:
    """Treat the hide control as if it were an access fix: the hidden sites are released after 45 days with no review."""
    h = hide_control()
    return {"rule": "hidden sites released on a timer, broad grants left in place",
            "sensitive_broad_references_after_release": h["sensitive_broad_references_before"], "with_review": 0}


def inject_label_from_text() -> dict:
    """Read the export marking from the title block instead of the register."""
    c = drawings_census()
    scanned_ctl = sum(1 for d in drawings() if d["current"] and d["scanned"] and d["export"] == "controlled")
    return {"rule": "export marking read from title-block text", "controlled_drawings_read_as_unmarked": scanned_ctl,
            "title_blocks_that_disagree": c["title_block_disagrees_with_register"], "with_register": 0}


def inject_generated_as_evidence() -> dict:
    g = generated()
    return {"rule": "generated files indexed as ordinary documents", "generated_files_quotable": g["generated_files"],
            "carrying_no_label_from_a_labelled_source": g["drawn_from_a_labelled_source"], "with_lineage_label": 0}


def run_chapter() -> dict:
    return {"site_census": site_census(), "replay": replay(), "hide_control": hide_control(), "access_review": access_review(),
            "drawings_census": drawings_census(), "u5_replay": u5_replay(), "generated": generated(),
            "external_provenance": external_provenance(), "exposure_sessions": exposure_sessions(), "red_team": red_team(),
            "readiness": readiness(), "example_record": example_record(), "copperfield": copperfield(),
            "scoreboard": scoreboard(), "timeline": timeline()}


def report_markdown() -> str:
    c, r, h, rd = site_census(), replay(), hide_control(), readiness()
    L = ["# Document-set readiness (halden-kit ch40, Worked scenario)", "", f"Seed {SEED}. No language model is called. Standard {STANDARD}.", "",
         f"- Sites {c['sites']:,}; files {c['files']:,}; high risk {c['risk']['high']}.",
         f"- Assistant file references replayed {r['file_references']:,} ({r['window']}); sensitive through a broad grant {r['sensitive_through_a_broad_grant']:,}.",
         f"- Hidden sites {h['sites_hidden']}; sensitive broad references after hiding {h['after_hiding']}.",
         f"- Document sets {rd['sets']:,}; with a complete readiness record at the gate {rd['with_a_complete_record']['after']:,}.", ""]
    return "\n".join(L) + "\n"


def injections() -> dict:
    return {"hide-as-permission": inject_hide_as_permission(), "label-from-text": inject_label_from_text(),
            "generated-as-evidence": inject_generated_as_evidence()}
