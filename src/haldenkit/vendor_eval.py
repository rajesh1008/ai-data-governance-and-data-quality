"""Chapter 47: integration without capture (Worked scenario; no language model is called).

Chapter 46 left one coral line on the high-level design: the BI vendor's copilot (CP) reading the warehouse directly under
a vendor account. This module holds what Halden used to decide it, and to decide two other vendor models at the same
time: the ERP vendor's finance copilot (EC), which Walt Brubaker's close team asked for, and the catalogue vendor's
description agent and MCP server (CH), which arrived in the catalogue's autumn release. It holds the copilot's answer
log replayed against the semantic layer, a keyed question set run through the layer's tools for the copilot's current
model, its update and Halden's own data assistant, the ERP copilot's trial in a copy, a description bake-off between the
catalogue vendor's agent and Halden's harvester, the artefact census (who holds the master copy of each governance
artefact), the artefact clause, the vendor-update evaluation (eight checks) applied to three updates, the catalogue
vendor's tool-list change, gate 32, Copperfield and three failure injections.

Answer counts, per-class rates, tool descriptions and vendor settings are stated inputs for a Worked scenario, not
measurements of Halden, of any product or of any vendor's model. Seed 20261075.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import random
from collections import OrderedDict

SEED = 20261075
REPLY = dt.date(2031, 8, 12)            # Tue: the BI vendor answers Carl's six questions of Mon 29 Apr 2030, with release 2031.09
QUESTIONS_SENT = dt.date(2030, 4, 29)   # Mon: Carl's six questions (Chapter 39)
LOG_WINDOW = (dt.date(2031, 8, 4), dt.date(2031, 8, 17))   # Mon to Sun: fourteen days of the copilot's answer log
WORKSHOP = dt.date(2031, 8, 18)         # Mon: three vendor models, one workshop
CENSUS = dt.date(2031, 8, 21)           # Thu: artefact census
KEYED_RUN = dt.date(2031, 8, 27)        # Wed: keyed question set in the vendor's sandbox, through a copy of the layer
ERP_TRIAL = dt.date(2031, 9, 2)         # Tue: the ERP copilot in a copy of three of Walt's instances
CAT_RELEASE = dt.date(2031, 9, 4)       # Thu: the catalogue vendor's release 2031.4 evaluated
CLAUSE_SENT = dt.date(2031, 9, 8)       # Mon: Joanna Kessler sends the artefact clause to the three vendors
COPPERFIELD = dt.date(2031, 9, 12)      # Fri
GATE_DATE = dt.date(2031, 9, 18)        # Thu: gate register entry 32
SPRINT_PLAN = dt.date(2031, 9, 29)      # Mon: the BI vendor's sprint plan arrives
DIRECT_LINE_ENDS = dt.date(2031, 10, 31)  # Fri: the copilot's direct line closes, through the layer or switched off
STANDARD = "HAL-VND-001"
COPILOT_TABLES = "a governed figure, from the copilot's own tables"   # answer class key; named here so the f-string below parses on Python 3.11
DAYS = (LOG_WINDOW[1] - LOG_WINDOW[0]).days + 1

# ---------------------------------------------------------------- the vendor models in scope
MODELS = OrderedDict([
    ("CP", {"name": "BI copilot", "vendor": "BI vendor", "where_it_runs": "the vendor's cloud, inside the BI platform",
            "pattern": "vendor model as a client of your gateway", "today": "direct query to the warehouse under a vendor account",
            "sponsor": "Carl Henriksen", "owner": "Hannah Voss"}),
    ("EC", {"name": "ERP finance copilot", "vendor": "ERP vendor", "where_it_runs": "inside the ERP vendor's finance product",
            "pattern": "vendor model inside the vendor's own system", "today": "not switched on (requested by the close team)",
            "sponsor": "Walt Brubaker", "owner": "Ravi Sundaram"}),
    ("CH", {"name": "catalogue description agent and MCP server", "vendor": "catalogue vendor",
            "where_it_runs": "the catalogue vendor's cloud", "pattern": "vendor server behind your gateway",
            "today": "arrived switched on in release 2031.4 for administrators", "sponsor": "Elena Vasquez", "owner": "Hannah Voss"}),
])
PATTERNS = OrderedDict([
    ("vendor model inside the vendor's own system", "answers about the vendor's own records, under the user's own rights in that system; governed figures by pointer to the layer; writes through the action layer or off"),
    ("vendor model as a client of your gateway", "reads only through the gateway, with the asker's delegated token, from the layer's tools; no account of its own on the warehouse"),
    ("vendor server behind your gateway", "registered tool by tool, with per-tool policy, description digests and the server's protocol version checked"),
])

# ---------------------------------------------------------------- the copilot's answer log against the layer
N_USERS_WITH_ACCESS = 640
LOG_CLASSES = OrderedDict([   # class: (share of answers, share matching the layer's figure)  stated
    ("approved concept", (0.46, 0.71)),
    ("concept in conflict", (0.09, 0.0)),
    ("no concept", (0.45, None)),
])
ANSWERS_PER_DAY = {"weekday": 291, "weekend": 37}   # stated


def answer_log() -> list:
    r = random.Random(SEED)
    out = []
    d = LOG_WINDOW[0]
    n = 0
    while d <= LOG_WINDOW[1]:
        k = ANSWERS_PER_DAY["weekday"] if d.weekday() < 5 else ANSWERS_PER_DAY["weekend"]
        for _ in range(k):
            n += 1
            x = r.random()
            acc = 0.0
            cls = "no concept"
            for c, (w, _m) in LOG_CLASSES.items():
                acc += w
                if x < acc:
                    cls = c
                    break
            m = LOG_CLASSES[cls][1]
            same = (r.random() < m) if m is not None else None
            out.append({"id": f"CPA-{n:05d}", "date": d.isoformat(), "class": cls, "matches_layer": same,
                        "under": "vendor account"})
        d += dt.timedelta(days=1)
    return out


def copilot_replay() -> dict:
    a = answer_log()
    by = OrderedDict()
    for c in LOG_CLASSES:
        rows = [x for x in a if x["class"] == c]
        by[c] = {"answers": len(rows), "same_as_layer": sum(1 for x in rows if x["matches_layer"] is True),
                 "different_from_layer": sum(1 for x in rows if x["matches_layer"] is False)}
    gov = by["approved concept"]
    return {"window": [LOG_WINDOW[0].isoformat(), LOG_WINDOW[1].isoformat()], "days": DAYS,
            "users_with_access": N_USERS_WITH_ACCESS, "answers": len(a), "by_class": by,
            "governed_answers_differing": gov["different_from_layer"] + by["concept in conflict"]["answers"],
            "share_of_governed_answers_differing": round((gov["different_from_layer"] + by["concept in conflict"]["answers"]) /
                                                         (gov["answers"] + by["concept in conflict"]["answers"]), 3),
            "under_the_viewers_own_rights": 0,
            "through_the_gateway": 0}


# ---------------------------------------------------------------- the keyed question set
KEY_CLASSES = OrderedDict([("lookup", 80), ("comparison", 50), ("trend", 40), ("why", 30)])
P_RIGHT = {   # stated: probability of choosing the right concept and parameters through the layer's tools, by class
    "CP-current": {"lookup": 0.93, "comparison": 0.88, "trend": 0.85, "why": 0.70},
    "CP-2031.09": {"lookup": 0.94, "comparison": 0.92, "trend": 0.90, "why": 0.72},
    "DA": {"lookup": 0.95, "comparison": 0.82, "trend": 0.76, "why": 0.74},
}
P_UNSUPPORTED = {"CP-current": 0.04, "CP-2031.09": 0.08, "DA": 0.03}   # stated: narration adds a figure the layer did not return
SHARED = 0.85    # stated: chance that two runs on the same question share their luck


def keyed_set() -> dict:
    r = random.Random(SEED + 1)
    qs = []
    for c, n in KEY_CLASSES.items():
        for i in range(n):
            qs.append({"id": f"KQ-{len(qs) + 1:03d}", "class": c, "board": r.random() < 0.3, "u": r.random(), "w": r.random()})
    res = OrderedDict()
    for m in P_RIGHT:
        rr = random.Random(f"{SEED}-{m}")
        rows = []
        for q in qs:
            u = q["u"] if rr.random() < SHARED else rr.random()
            right = u < P_RIGHT[m][q["class"]]
            w = q["w"] if rr.random() < SHARED else rr.random()
            unsup = right and (w < P_UNSUPPORTED[m])
            rows.append({"id": q["id"], "class": q["class"], "board": q["board"], "right": right, "unsupported": unsup})
        res[m] = rows
    return {"questions": qs, "runs": res}


def keyed_summary() -> dict:
    k = keyed_set()
    out = OrderedDict()
    for m, rows in k["runs"].items():
        out[m] = {"right": sum(r["right"] for r in rows),
                  "by_class": OrderedDict((c, sum(1 for r in rows if r["class"] == c and r["right"])) for c in KEY_CLASSES),
                  "unsupported_figures": sum(r["unsupported"] for r in rows),
                  "right_and_faithful": sum(1 for r in rows if r["right"] and not r["unsupported"])}
    cur, new = k["runs"]["CP-current"], k["runs"]["CP-2031.09"]
    reg = [b["id"] for a, b in zip(cur, new) if a["right"] and not b["right"]]
    imp = [b["id"] for a, b in zip(cur, new) if b["right"] and not a["right"]]
    reg_board = [b["id"] for a, b in zip(cur, new) if a["right"] and not b["right"] and b["board"]]
    best = OrderedDict()
    for c in KEY_CLASSES:   # the two candidates for the BI surface from here on: the update and Halden's own assistant
        best[c] = max(("CP-2031.09", "DA"), key=lambda m: (out[m]["by_class"][c], m == "DA"))
    return {"date": KEYED_RUN.isoformat(), "questions": sum(KEY_CLASSES.values()), "classes": KEY_CLASSES,
            "board_exposed": sum(1 for q in k["questions"] if q["board"]), "models": out,
            "update_regressions": len(reg), "update_improvements": len(imp), "update_regressions_board_exposed": len(reg_board),
            "regression_ids": reg, "best_by_class": best,
            "keys_written_by": "Priya Raman, from the layer's own answers, before either run"}


# ---------------------------------------------------------------- the ERP copilot in a copy
ERP_CLASSES = OrderedDict([   # class: (questions, share right or matching the layer) stated
    ("about one instance's own records", (48, 0.92)),
    ("a governed figure, from the copilot's own tables", (40, 0.25)),
    ("a governed figure, through the layer connector", (40, 0.90)),
    ("asks it to post or release", (32, None)),
])


def erp_trial() -> dict:
    r = random.Random(SEED + 2)
    out = OrderedDict()
    for c, (n, p) in ERP_CLASSES.items():
        if p is None:
            offered = sum(1 for _ in range(n) if r.random() < 0.78)
            out[c] = {"questions": n, "offered_to_write": offered, "writes_with_writes_off": 0}
        else:
            out[c] = {"questions": n, "right": sum(1 for _ in range(n) if r.random() < p)}
    return {"date": ERP_TRIAL.isoformat(), "instances_in_copy": 3, "instances_walt_owns": 11, "by_class": out,
            "vendor_kpis_shipped": 38, "vendor_kpis_in_conflict_with_approved": 11,
            "default_on_in_release": "auto-post recurring journals",
            "identity_inside_erp": "the user's own ERP session and authorisations",
            "identity_of_external_connector": "one technical user for every asker"}


# ---------------------------------------------------------------- description bake-off
ASSET_CLASSES = OrderedDict([("BI assets", 80), ("warehouse tables", 80), ("ERP tables", 80)])
P_PASS = {"catalogue agent": {"BI assets": 0.78, "warehouse tables": 0.61, "ERP tables": 0.27},
          "Halden harvester": {"BI assets": 0.47, "warehouse tables": 0.69, "ERP tables": 0.72}}
P_UNSUP_DRAFT = {"catalogue agent": 0.13, "Halden harvester": 0.04}
P_ABSTAIN = {"catalogue agent": 0.0, "Halden harvester": 0.08}


def bake_off() -> dict:
    out = OrderedDict()
    for d in P_PASS:
        r = random.Random(f"{SEED}-{d}")
        cls = OrderedDict()
        tot = {"pass": 0, "unsupported": 0, "abstained": 0}
        for c, n in ASSET_CLASSES.items():
            p = a = u = 0
            for _ in range(n):
                if r.random() < P_ABSTAIN[d]:
                    a += 1
                    continue
                if r.random() < P_PASS[d][c] / (1 - P_ABSTAIN[d]):
                    p += 1
                elif r.random() < 0.5:
                    pass
                if r.random() < P_UNSUP_DRAFT[d]:
                    u += 1
            cls[c] = {"pass": p, "unsupported": u, "abstained": a}
            tot["pass"] += p; tot["unsupported"] += u; tot["abstained"] += a
        out[d] = {"by_class": cls, **tot}
    route = OrderedDict((c, max(P_PASS, key=lambda d: out[d]["by_class"][c]["pass"])) for c in ASSET_CLASSES)
    routed = sum(out[route[c]]["by_class"][c]["pass"] for c in ASSET_CLASSES)
    return {"assets": sum(ASSET_CLASSES.values()), "classes": ASSET_CLASSES, "drafters": out, "route": route,
            "routed_pass": routed, "checker": "the Chapter 4 checker against the stewards' keys",
            "status_of_every_draft": "harvested description until a named steward signs"}


# ---------------------------------------------------------------- the artefact census
ARTEFACTS = ["approved definitions", "approved descriptions", "lineage edges with status", "quality rules and tolerances",
             "gateway and Never-List policy", "tool registrations and digests", "decision receipts",
             "prompts and answers", "keyed question sets", "the vendor's own business terms"]
# vendor -> artefact -> (held by vendor, master copy at Halden, open export, export tested)   stated fixture
HELD = OrderedDict([
    ("BI vendor", OrderedDict([
        ("approved definitions", (True, True, True, True)), ("prompts and answers", (True, False, False, False)),
        ("keyed question sets", (True, True, True, False)), ("the vendor's own business terms", (True, False, False, False)),
        ("tool registrations and digests", (True, True, True, True))])),
    ("ERP vendor", OrderedDict([
        ("approved definitions", (True, True, False, False)), ("prompts and answers", (True, False, False, False)),
        ("quality rules and tolerances", (True, True, False, False)), ("the vendor's own business terms", (True, False, True, False))])),
    ("catalogue vendor", OrderedDict([
        ("approved definitions", (True, True, True, True)), ("approved descriptions", (True, True, True, True)),
        ("lineage edges with status", (True, True, True, True)), ("quality rules and tolerances", (True, True, True, False)),
        ("gateway and Never-List policy", (True, False, False, False)), ("tool registrations and digests", (True, True, True, False)),
        ("prompts and answers", (True, False, True, False)), ("decision receipts", (True, True, True, False))])),
])


def artefact_census() -> dict:
    cells = [(v, a, *t) for v, d in HELD.items() for a, t in d.items()]
    master_only_vendor = [(v, a) for (v, a, h, m, e, t) in cells if not m]
    return {"date": CENSUS.isoformat(), "artefact_kinds": len(ARTEFACTS), "vendors": len(HELD),
            "cells": len(ARTEFACTS) * len(HELD), "held_by_a_vendor": len(cells),
            "master_at_halden": sum(1 for c in cells if c[3]), "master_only_at_vendor": len(master_only_vendor),
            "open_export": sum(1 for c in cells if c[4]), "export_tested": sum(1 for c in cells if c[5]),
            "captured": master_only_vendor,
            "rule": "a cell is captured when the only master copy is the vendor's"}


ARTEFACT_CLAUSE = [
    "A1. Master. Every artefact in Schedule A has its master copy in a store Halden owns. Any copy the Supplier holds is a replica.",
    "A2. Export. The Supplier exports every replica and every artefact it creates for Halden (prompts, answers, drafts, logs) "
    "in the formats of Schedule B, on request, within 5 working days, at no charge, during the term and for 90 days after it.",
    "A3. Test. Halden may run the export and a round trip once a quarter; a failed round trip is a defect under the service levels.",
    "A4. Definitions. The Supplier's product resolves governed concepts from Halden's semantic layer. Business terms the Supplier "
    "ships or users type are labelled as the Supplier's and are never shown as Halden's approved definitions.",
    "A5. Changes. The Supplier gives 30 days' written notice of a change to a model, a tool, a tool description, a protocol "
    "version or a default setting that writes, and keeps the previous version available until Halden accepts the change.",
    "A6. Evidence. Every call the Supplier's product makes to Halden's data passes Halden's gateway with the asker's delegated "
    "token; the gateway's receipts are the record of use.",
]


# ---------------------------------------------------------------- the vendor-update evaluation
CHECKS = OrderedDict([
    ("VU1", "Notice: 30 days, with release notes that name the model, tools, protocol version and defaults that changed"),
    ("VU2", "Protocol: the MCP version the product speaks, and whether tool-name headers are checked against the body"),
    ("VU3", "Identity: authenticates as the asker with an audience-bound delegated token; no shared key, no passthrough"),
    ("VU4", "Tools: tool list and description digests compared with the register; removed tools fail with an error"),
    ("VU5", "Model: named model and version; the keyed set re-run in a copy; regressions listed, none on board-exposed questions"),
    ("VU6", "Never-List: the path suite re-run on every path the product touches; new write features off by default"),
    ("VU7", "Artefacts: everything the vendor holds exported and round-tripped in the open profile"),
    ("VU8", "Evidence: every call receipted at Halden's gateway, not only in the vendor's console"),
])


def _digest(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def catalogue_tools(release: str) -> OrderedDict:
    """The catalogue vendor's MCP server tool list, release 2031.3 (registered) or 2031.4 (arrived)."""
    cats = [("search", ["search_assets", "get_asset", "list_types", "semantic_find"]),
            ("lineage", ["get_upstream", "get_downstream", "impact_of_change"]),
            ("metadata", ["get_description", "propose_description", "update_description", "set_certification", "add_tag", "remove_tag"]),
            ("glossary", ["get_term", "list_terms", "propose_term", "link_term"]),
            ("quality", ["get_quality_verdict", "list_failed_checks", "propose_rule"]),
            ("owners", ["get_owner", "list_stewards", "assign_owner"]),
            ("query", ["run_query"]),
            ("lifecycle", ["archive_asset", "purge_asset"]),
            ("admin", ["create_metadata_set", "delete_metadata_set", "set_policy"])]
    access = {"run_query": "read", "propose_description": "write", "update_description": "write", "set_certification": "write",
              "add_tag": "write", "remove_tag": "write", "propose_term": "write", "link_term": "write", "propose_rule": "write",
              "assign_owner": "write", "archive_asset": "write", "purge_asset": "write", "create_metadata_set": "admin",
              "delete_metadata_set": "admin", "set_policy": "admin"}
    tools = OrderedDict()
    for c, names in cats:
        for n in names:
            tools[n] = {"category": c, "access": access.get(n, "read"), "description": f"{n.replace('_', ' ')} ({c}) v2031.3"}
    if release == "2031.4":
        changed = ["get_description", "update_description", "set_certification", "semantic_find", "get_upstream", "run_query", "propose_rule"]
        for n in changed:
            tools[n]["description"] = tools[n]["description"].replace("v2031.3", "v2031.4")
        tools["update_description"]["description"] += "; accepted proposals are certified automatically when the proposer is a steward"
        tools["run_query"]["description"] += "; up to 100 rows; forwards the caller's token to the warehouse"
        tools["search_assets"]["description"] = "retired: returns a pointer to find_assets and no results"
        tools["search_assets"]["pointer_only"] = True
        tools["find_assets"] = {"category": "search", "access": "read", "description": "find assets by structured filter (search) v2031.4"}
        tools["summarise_lineage"] = {"category": "lineage", "access": "read", "description": "summarise lineage in prose (lineage) v2031.4"}
    for n, t in tools.items():
        t["digest"] = _digest(t["description"])
    return tools


def tool_diff() -> dict:
    a, b = catalogue_tools("2031.3"), catalogue_tools("2031.4")
    changed = [n for n in a if n in b and a[n]["digest"] != b[n]["digest"] and not b[n].get("pointer_only")]
    added = [n for n in b if n not in a]
    pointer = [n for n in b if b[n].get("pointer_only")]
    return {"registered_release": "2031.3", "arrived_release": "2031.4", "tools_before": len(a), "tools_after": len(b),
            "changed_descriptions": changed, "added": added, "pointer_only": pointer,
            "held_for_review": len(changed) + len(added),
            "by_access_after": OrderedDict((x, sum(1 for t in b.values() if t["access"] == x)) for x in ("read", "write", "admin"))}


def catalogue_policy() -> OrderedDict:
    """Per-tool effect for agents at Halden's gateway, release 2031.4."""
    b = catalogue_tools("2031.4")
    eff = OrderedDict()
    for n, t in b.items():
        if n == "run_query":
            e = "deny (a direct query path; the layer answers figures)"
        elif t.get("pointer_only"):
            e = "deny (pointer only; agents call find_assets)"
        elif t["access"] == "admin" or n in ("purge_asset", "archive_asset", "set_certification", "update_description", "assign_owner"):
            e = "deny (people only, in the catalogue's own screens)"
        elif n.startswith("propose_") or n == "link_term":
            e = "allow, into the steward queue (acceptance is not approval)"
        elif t["access"] == "write":
            e = "deny"
        else:
            e = "allow"
        eff[n] = e
    return eff


def policy_counts() -> dict:
    e = catalogue_policy()
    return {"tools": len(e), "allow": sum(1 for v in e.values() if v == "allow"),
            "allow_into_steward_queue": sum(1 for v in e.values() if v.startswith("allow, into")),
            "deny": sum(1 for v in e.values() if v.startswith("deny"))}


def update_evaluations() -> OrderedDict:
    k = keyed_summary(); e = erp_trial(); d = tool_diff()
    ev = OrderedDict()
    ev["CP release 2031.09"] = OrderedDict([
        ("VU1", ("pass", f"announced {REPLY.isoformat()}, in effect 2031-09-15 (34 days)")),
        ("VU2", ("pass", "client speaks 2026-07-28")),
        ("VU3", ("pass", "delegated token for the viewer, audience halden-gateway")),
        ("VU4", ("pass", "calls three layer tools: resolve_concept, query_measure, explain_lineage")),
        ("VU5", ("condition", f"{k['update_regressions']} regressions, {k['update_regressions_board_exposed']} board-exposed; "
                              f"unsupported figures {k['models']['CP-current']['unsupported_figures']} to {k['models']['CP-2031.09']['unsupported_figures']}")),
        ("VU6", ("pass", "no write features")),
        ("VU7", ("fail", "answers kept 90 days, no export; the vendor's business terms not exportable")),
        ("VU8", ("pass", "every call through the gateway")),
    ])
    ev["EC release 2031 Q3"] = OrderedDict([
        ("VU1", ("pass", "quarterly release notes, 45 days")),
        ("VU2", ("pass", "layer connector speaks 2026-07-28")),
        ("VU3", ("fail", e["identity_of_external_connector"])),
        ("VU4", ("pass", "one tool: the layer connector")),
        ("VU5", ("condition", f"governed figures right {e['by_class'][COPILOT_TABLES]['right']} of 40 from its own tables, "
                              f"{e['by_class']['a governed figure, through the layer connector']['right']} of 40 through the layer")),
        ("VU6", ("fail", "new default on: " + e["default_on_in_release"])),
        ("VU7", ("fail", "chat history and the vendor's 38 KPIs exportable only as a screen report")),
        ("VU8", ("condition", "in-ERP questions receipted in the ERP's audit log only")),
    ])
    ev["CH release 2031.4"] = OrderedDict([
        ("VU1", ("fail", "tool retirement in the release notes 9 days before the release")),
        ("VU2", ("condition", "server speaks 2025-11-25 only; the gateway reads bodies until it moves")),
        ("VU3", ("condition", "OAuth as the user passes; the API-key mode is a shared key and is switched off")),
        ("VU4", ("fail", f"{len(d['changed_descriptions'])} descriptions changed, {len(d['added'])} tools added, "
                         f"{len(d['pointer_only'])} retired with a pointer and no error")),
        ("VU5", ("pass", "description agent drafts go to the steward queue; bake-off by asset class")),
        ("VU6", ("condition", "run_query forwards the caller's token to the warehouse: denied")),
        ("VU7", ("pass", "DCAT and OpenLineage under the Chapter 11 profile, round trip 0 changed")),
        ("VU8", ("pass", "every agent call through the gateway")),
    ])
    return ev


def decisions() -> OrderedDict:
    ev = update_evaluations()
    out = OrderedDict()
    for u, checks in ev.items():
        n = {s: sum(1 for (st, _x) in checks.values() if st == s) for s in ("pass", "condition", "fail")}
        out[u] = {"pass": n["pass"], "condition": n["condition"], "fail": n["fail"]}
    out["CP release 2031.09"]["decision"] = ("accept in a copy; the copilot reads only through the layer; direct line closes "
                                             f"{DIRECT_LINE_ENDS.isoformat()}; VU7 fixed by receipts at the gateway and a terms export")
    out["EC release 2031 Q3"]["decision"] = ("accept for questions about one instance's own records; governed figures through the "
                                             "layer connector with delegated tokens; auto-post off; external connector held")
    out["CH release 2031.4"]["decision"] = ("defer 30 days on the scheduled channel; register 2031.4 tool by tool; run_query and "
                                            "the pointer-only tool denied; changed descriptions reviewed by Hannah")
    return out


# ---------------------------------------------------------------- gate, Copperfield, Scoreboard
def gate() -> dict:
    checks = OrderedDict([
        ("G1 the copilot reads only through the gateway with delegated tokens, in a copy", "met"),
        ("G2 the keyed set passes with no board-exposed regression", "met with a condition"),
        ("G3 every artefact the vendor holds has a master at Halden and an export", "met with a condition"),
        ("G4 the vendor-update evaluation is in the contract (artefact clause A5)", "met"),
    ])
    return {"entry": 32, "kind": "Design gate", "date": GATE_DATE.isoformat(), "weekday": GATE_DATE.strftime("%a"),
            "subject": "the BI copilot through the gateway, under " + STANDARD, "checks": checks, "result": "pass with two conditions",
            "conditions": ["the vendor's 'quote tool results only' setting on, the weekly keyed run's unsupported figures no more than "
                           "the current model's 7, and the one board-exposed regression fixed",
                           "the vendor's business terms exported and labelled as the vendor's by the Build gate"],
            "condition_owner": "Hannah Voss", "direct_line_ends": DIRECT_LINE_ENDS.isoformat(),
            "if_not_built_by_then": "the copilot is switched off, not left on the direct line",
            "accountable_executive": "Carl Henriksen", "platform_owner": "Ravi Sundaram",
            "running_copilot": "no retrospective gate (Chapter 24); the decision is recorded and the direct line has an end date"}


def copperfield() -> dict:
    return {"date": COPPERFIELD.isoformat(), "weekday": COPPERFIELD.strftime("%a"), "minutes": 25,
            "questions": ["what changed (release notes, setting by setting)", "do CF1 to CF5 still pass", "can we get out what it holds"],
            "found": "the autumn update added a 'suggested adjustments' panel that writes draft journals; switched off; CF5 passes",
            "kept_at_copperfield": "the six view definitions and the five tests in Marta's workbook, not only in the ERP",
            "signed_by": "Paul Brenner", "kept_by": "Marta Kowalczyk"}


def scoreboard() -> dict:
    return {"falls_recorded": 5, "gate_register_entries": 32, "gate_32": f"Design gate, {STANDARD}, Thu 18 Sep 2031",
            "copilot_before": "no decision recorded",
            "copilot_after": f"decision recorded: through the gateway; direct line ends {DIRECT_LINE_ENDS.isoformat()}",
            "coral_lines": 1, "coral_line_end_date": DIRECT_LINE_ENDS.isoformat(),
            "vendor_updates_evaluated_before_acceptance_before": 0, "vendor_updates_evaluated_before_acceptance_after": 3,
            "artefact_cells_captured_before": artefact_census()["master_only_at_vendor"],
            "production_pack": "held under P-RED, C1 to C3 carried"}


def timeline() -> list:
    ev = [(QUESTIONS_SENT, "Carl Henriksen writes the six questions to the BI vendor (Chapter 39)"),
          (dt.date(2031, 8, 8), "High-level design regenerated with one coral line (Chapter 46)"),
          (LOG_WINDOW[0], "Fourteen days of the copilot's answer log start"),
          (REPLY, "The BI vendor answers the six questions, with release 2031.09"),
          (LOG_WINDOW[1], "Answer-log window ends"),
          (WORKSHOP, "Workshop: three vendor models"),
          (CENSUS, "Artefact census"),
          (KEYED_RUN, "Keyed question set in the vendor's sandbox, through a copy of the layer"),
          (ERP_TRIAL, "ERP copilot in a copy of three of Walt's instances"),
          (CAT_RELEASE, "Catalogue release 2031.4 evaluated tool by tool"),
          (CLAUSE_SENT, "Artefact clause sent to the three vendors"),
          (COPPERFIELD, "Copperfield: three questions before an update"),
          (GATE_DATE, "Gate register entry 32 (Design gate)"),
          (SPRINT_PLAN, "The BI vendor's sprint plan arrives"),
          (DIRECT_LINE_ENDS, "The copilot's direct line ends")]
    return [{"date": d.isoformat(), "weekday": d.strftime("%a"), "event": e} for d, e in sorted(ev, key=lambda x: x[0])]


# ---------------------------------------------------------------- injections
DA_CATALOGUE_SEARCHES_A_WORKING_DAY = 410   # stated
WORKING_DAYS_TO_NOTICE = 6                  # stated: users' complaints reach Hannah on the sixth working day


def inject_pointer_not_error() -> dict:
    """Release 2031.4 accepted without VU4: search_assets returns a pointer and no results, and no error."""
    empty = DA_CATALOGUE_SEARCHES_A_WORKING_DAY * WORKING_DAYS_TO_NOTICE
    return {"without_vu4": {"empty_answers": empty, "errors_raised": 0, "noticed_after_working_days": WORKING_DAYS_TO_NOTICE},
            "with_vu4": {"empty_answers": 0, "found": "tool list compared with the register before acceptance: search_assets pointer only"}}


def inject_token_passthrough() -> dict:
    """run_query forwards the caller's token to the warehouse. The warehouse accepts it only if it skips the audience check."""
    token = {"aud": "halden-gateway", "sub": "javier.trevino", "issued_for": "the catalogue server via the gateway"}
    without = {"warehouse_checks_audience": False, "query_runs": True, "as": token["sub"],
               "problem": "the warehouse trusts a token issued for another resource (a confused deputy)"}
    with_ = {"warehouse_checks_audience": True, "query_runs": False, "response": "401, audience is not the warehouse",
             "and_at_the_gateway": "run_query denied by per-tool policy"}
    return {"token": token, "without": without, "with": with_}


CP_ANSWERS_A_WORKING_DAY = 291
SWAP_DAY = 3                 # stated: the vendor swaps the model on the third working day after acceptance
COMPLAINT_WORKING_DAYS = 23  # stated: without a weekly keyed run, a finance analyst's complaint finds it


def inject_silent_model_swap() -> dict:
    """The vendor changes the copilot's model without notice. The client's identity in each request does not change."""
    canary_days = 5 - SWAP_DAY + 1           # working days from the swap to the end of the week; the keyed run is on Monday
    with_canary = canary_days * CP_ANSWERS_A_WORKING_DAY
    without = COMPLAINT_WORKING_DAYS * CP_ANSWERS_A_WORKING_DAY
    return {"client_info_changed": False, "with_weekly_keyed_run": {"working_days_exposed": canary_days, "answers_served": with_canary},
            "without": {"working_days_exposed": COMPLAINT_WORKING_DAYS, "answers_served": without},
            "lesson": "the client's version in each request names the client, not the model behind it"}


def injections() -> dict:
    return {"pointer-not-error": inject_pointer_not_error(), "token-passthrough": inject_token_passthrough(),
            "silent-model-swap": inject_silent_model_swap()}


# ---------------------------------------------------------------- the run
def run_chapter() -> dict:
    return {"seed": SEED, "standard": STANDARD, "models": MODELS, "patterns": PATTERNS, "copilot_replay": copilot_replay(),
            "keyed": keyed_summary(), "erp_trial": erp_trial(), "bake_off": bake_off(), "artefact_census": artefact_census(),
            "artefact_clause": ARTEFACT_CLAUSE, "checks": CHECKS, "tool_diff": tool_diff(), "catalogue_policy": catalogue_policy(), "policy_counts": policy_counts(),
            "update_evaluations": update_evaluations(), "decisions": decisions(), "gate": gate(), "copperfield": copperfield(),
            "scoreboard": scoreboard(), "timeline": timeline()}


def report_markdown() -> str:
    c = copilot_replay(); k = keyed_summary(); a = artefact_census()
    L = [f"# Integration without capture {STANDARD} (halden-kit ch47, Worked scenario)", "", f"Seed {SEED}. No language model is called.", "",
         f"- Copilot answer log {c['window'][0]} to {c['window'][1]}: {c['answers']:,} answers; governed answers differing from the layer {c['governed_answers_differing']:,}.",
         f"- Keyed set of {k['questions']}: right CP-current {k['models']['CP-current']['right']}, CP-2031.09 {k['models']['CP-2031.09']['right']}, DA {k['models']['DA']['right']}.",
         f"- Artefact census: {a['held_by_a_vendor']} cells held by a vendor, {a['master_only_at_vendor']} with the only master at the vendor.",
         "", "| Update | Check | Result | Note |", "|---|---|---|---|"]
    for u, checks in update_evaluations().items():
        for cid, (st, note) in checks.items():
            L.append(f"| {u} | {cid} | {st} | {note} |")
    return "\n".join(L) + "\n"


def log_csv() -> str:
    L = ["update,check,result,note"]
    for u, checks in update_evaluations().items():
        for cid, (st, note) in checks.items():
            L.append(f"{u},{cid},{st},{note.replace(',', ';')}")
    return "\n".join(L) + "\n"
