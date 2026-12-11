"""Chapter 46: surface and brain (Worked scenario; no language model is called).

Chapter 45 drew the governance plane and left two coral lines on it: direct queries to the warehouse that do not pass
the gateway. This module follows the first of them, the BI platform's, and builds what closes it. It holds the census
of the BI platform's direct line (fourteen days of dashboards and queries under a shared service account), the
committee pack's exhibits and where each came from, the catalogue's conversational search tested against the sign
gate, the rule that separates surface (what renders, searches and formats) from brain (what defines, computes and
writes), the identity plane (every non-human identity with a sponsor, an owner, an expiry, a review and a token type),
enterprise-managed authorization of which clients reach which tool servers, per-tool policy at the gateway decided on
the Mcp-Method and Mcp-Name headers, purpose justification and the Never-List rules at the action layer, a kill
switch per tool with a drill, the BI platform's cut-over, gate 31, Copperfield and three failure injections.

What the kit counts is dashboards, queries, views, identities, consents, tool calls, actions and minutes. Query and
call rates, entitlement shares, bundle intervals and consent counts are stated inputs for a Worked scenario, not
measurements of Halden or of any product or vendor. Seed 20261074.
"""
from __future__ import annotations

import datetime as dt
import random
from collections import Counter, OrderedDict

from . import agent_contract as ac

SEED = 20261074
CONSOLE = dt.date(2031, 6, 9)            # Mon: Hannah Voss opens the BI platform's connection list
WINDOW = (dt.date(2031, 6, 9), dt.date(2031, 6, 22))   # Mon to Sun: fourteen days of the BI platform's queries
PACK_FOUND = dt.date(2031, 6, 18)        # Wed: three committee-pack exhibits traced to dashboards
WORKSHOP = dt.date(2031, 6, 24)          # Tue: surface and brain workshop
ASK_DATE = dt.date(2031, 6, 25)          # Wed: forty questions to the catalogue's ask feature
REVIEW = (dt.date(2031, 6, 30), dt.date(2031, 7, 11))  # Mon to Fri: first access review of non-human identities
POLICY_DRAFT = dt.date(2031, 7, 7)       # Mon: HAL-GW-POL-001 drafted
SHADOW = (dt.date(2031, 7, 14), dt.date(2031, 7, 27))  # Mon to Sun: per-tool policy and BI dual-run in shadow
DRILL = dt.date(2031, 7, 23)             # Wed: kill-switch drill in a copy
CUTOVER = dt.date(2031, 7, 28)           # Mon: the BI platform reads through the gateway
GATE_DATE = dt.date(2031, 7, 31)         # Thu: gate register entry 31
COPPERFIELD = dt.date(2031, 8, 1)        # Fri
PACK_MEETING = dt.date(2031, 8, 7)       # Thu: audit committee reads the first pack built only through the layer
PAGE = dt.date(2031, 8, 8)               # Fri: the high-level design regenerated with one coral line
STANDARD = "HAL-GW-POL-001"
DAYS = (WINDOW[1] - WINDOW[0]).days + 1

# ---------------------------------------------------------------- the BI platform's direct line
N_DASH = 212
CLASSES = OrderedDict([
    ("layer-equivalent", "computes an approved concept the same way the layer compiles it"),
    ("restated", "computes a concept that has an approved definition, but with a different filter, grain or date"),
    ("no-concept", "operational or exploratory: no approved concept exists for what it shows"),
])
CLASS_W = {"layer-equivalent": 0.31, "restated": 0.17, "no-concept": 0.52}     # stated
FUNCTIONS = ["finance", "operations", "procurement", "quality", "sales", "supply chain"]
SHARED_SHARE = 0.86          # stated: dashboards whose connection is the shared service account svc_bi_wh
ROW_RESTRICTED_SHARE = 0.42  # stated: dashboards over tables with plant- or region-scoped row policies
UNUSED_SHARE = 0.19          # stated: dashboards with no view in the last 90 days


def dashboards() -> list:
    r = random.Random(SEED)
    out = []
    for i in range(1, N_DASH + 1):
        x = r.random()
        cls = "layer-equivalent" if x < CLASS_W["layer-equivalent"] else ("restated" if x < CLASS_W["layer-equivalent"] + CLASS_W["restated"] else "no-concept")
        shared = r.random() < SHARED_SHARE
        rowr = r.random() < ROW_RESTRICTED_SHARE
        unused = r.random() < UNUSED_SHARE
        qpd = 0 if unused else r.choice([4, 6, 8, 12, 16, 24, 36, 48, 96])       # queries a day (refreshes and filters)
        vpd = 0 if unused else r.choice([1, 2, 3, 5, 8, 13, 21])                  # views a day
        narrower = 0.0 if not rowr else r.choice([0.2, 0.35, 0.5, 0.65])          # share of viewers whose own rows are narrower
        sens = r.random() < 0.07
        fn = FUNCTIONS[r.randrange(len(FUNCTIONS))]
        out.append({"id": f"D{i:03d}", "function": fn, "class": cls,
                    "connection": "svc_bi_wh (shared service account)" if shared else "viewer's own token",
                    "shared": shared, "row_restricted": rowr, "unused_90d": unused, "queries_per_day": qpd,
                    "views_per_day": vpd, "narrower_viewer_share": narrower, "personal_columns": sens})
    return out


def bi_census() -> dict:
    ds = dashboards()
    q = sum(d["queries_per_day"] for d in ds) * DAYS
    v = sum(d["views_per_day"] for d in ds) * DAYS
    shared_q = sum(d["queries_per_day"] for d in ds if d["shared"]) * DAYS
    by_class = OrderedDict((c, {"dashboards": sum(1 for d in ds if d["class"] == c),
                                "active": sum(1 for d in ds if d["class"] == c and not d["unused_90d"]),
                                "queries": sum(d["queries_per_day"] for d in ds if d["class"] == c) * DAYS}) for c in CLASSES)
    over = sum(round(d["views_per_day"] * DAYS * d["narrower_viewer_share"]) for d in ds if d["shared"] and d["row_restricted"])
    over_dash = sum(1 for d in ds if d["shared"] and d["row_restricted"] and d["views_per_day"] > 0)
    personal = [d["id"] for d in ds if d["personal_columns"] and d["shared"] and not d["unused_90d"]]
    return {"window": [WINDOW[0].isoformat(), WINDOW[1].isoformat()], "days": DAYS, "dashboards": len(ds),
            "dashboards_shared_account": sum(1 for d in ds if d["shared"]), "dashboards_unused_90d": sum(1 for d in ds if d["unused_90d"]),
            "queries": q, "queries_shared_account": shared_q, "share_shared_account": round(shared_q / q, 3), "queries_through_gateway": 0,
            "views": v, "by_class": by_class,
            "views_wider_than_viewer": over, "dashboards_wider_than_viewer": over_dash,
            "dashboards_personal_columns_under_shared_account": personal,
            "what_the_warehouse_saw": "svc_bi_wh for every shared-account query: the row and column policies were evaluated "
                                      "against the service account, not the person looking"}


# ---------------------------------------------------------------- the committee pack
# Stated fixture: the Q2 2031 audit committee pre-read, 26 exhibits; three pasted from dashboards.
EXHIBITS_FROM_DASHBOARDS = [
    ("X07", "Inventory days on hand by division", "D041", "INV-DOH", 61.4, 61.4, "days"),
    ("X15", "Scrap rate by plant, Q2", "D118", "QLT-SCRAP", 2.9, 3.3, "percent"),
    ("X22", "Supplier on-time delivery, trailing 13 weeks", "D007", "OTD-SUP", 91.2, 91.2, "percent"),
]
EXHIBITS_TOTAL = 26


def committee_pack() -> dict:
    rows = []
    for x, title, dash, concept, shown, layer, unit in EXHIBITS_FROM_DASHBOARDS:
        rows.append({"exhibit": x, "title": title, "dashboard": dash, "concept": concept, "shown": shown,
                     "layer": layer, "unit": unit, "differs": shown != layer, "gap": round(layer - shown, 2)})
    return {"exhibits": EXHIBITS_TOTAL, "built_by_pack_builder_through_layer": EXHIBITS_TOTAL - len(rows),
            "pasted_from_dashboards": len(rows), "differing_from_layer": sum(1 for r in rows if r["differs"]),
            "rows": rows, "found": PACK_FOUND.isoformat(),
            "why_d118_differs": "the dashboard counts only units scrapped at final inspection; QLT-SCRAP counts units scrapped at any operation",
            "rule_after": "an exhibit carries a concept id, a definition version and a signature date, or the pack builder refuses it"}


# ---------------------------------------------------------------- the catalogue's conversational search
ASK = OrderedDict([    # stated fixture: forty questions Priya Raman put to the ask feature
    ("what does it mean", {"asked": 16, "answered_from_approved": 7, "answered_from_harvested": 6, "no_answer": 3}),
    ("where is it", {"asked": 14, "answered_from_approved": 14, "answered_from_harvested": 0, "no_answer": 0}),
    ("who owns it", {"asked": 10, "answered_from_approved": 9, "answered_from_harvested": 0, "no_answer": 1}),
])
NO_SIGNED_DEFINITION = 2


def catalogue_ask() -> dict:
    tot = sum(v["asked"] for v in ASK.values())
    harvested = sum(v["answered_from_harvested"] for v in ASK.values())
    meaning = ASK["what does it mean"]
    after = {"answered_from_signed_definition": meaning["asked"] - NO_SIGNED_DEFINITION,
             "refused_naming_owner": NO_SIGNED_DEFINITION, "answered_from_harvested": 0}
    return {"date": ASK_DATE.isoformat(), "questions": tot, "by_kind": ASK, "answered_from_harvested_text": harvested,
            "meaning_questions": meaning["asked"], "meaning_answered_from_unsigned_text": meaning["answered_from_harvested"],
            "after_routing": after}


# ---------------------------------------------------------------- surface and brain
SURFACE_RULES = [   # (surface, what it does, verdict, where the brain is)
    ("catalogue", "search assets by name, tag or owner", "surface", "-"),
    ("catalogue", "answer 'what does this mean' in its ask box", "brain", "sign gate's definition record, through the gateway"),
    ("catalogue", "show a harvested description", "surface, labelled draft", "-"),
    ("BI platform", "render a chart, filter, format, schedule", "surface", "-"),
    ("BI platform", "compute a figure that has an approved definition", "brain", "semantic layer, through the gateway"),
    ("BI platform", "explore tables with no approved concept", "surface, under the viewer's own token", "exploration views, through the gateway"),
    ("BI platform", "answer a typed question in natural language", "brain", "semantic layer, through the gateway (Chapter 34)"),
    ("committee pack", "lay out exhibits, number pages, add commentary", "surface", "-"),
    ("committee pack", "state a figure", "brain", "semantic layer; the exhibit carries concept, version, signature date"),
    ("model gateway", "decide who may call which tool, log it, stop a tool", "door", "the only way from surface to brain"),
]


def surface_brain() -> dict:
    c = Counter(r[2].split(",")[0] for r in SURFACE_RULES)
    return {"rules": [list(r) for r in SURFACE_RULES], "surface": c["surface"], "brain": c["brain"], "door": c["door"],
            "test": "a surface may render, search, filter and lay out; anything that defines a concept, computes a governed "
                    "figure or writes is brain, and reaches the brain only through the gateway"}


# ---------------------------------------------------------------- the identity plane
# id: (what it is, acts, sponsor before, technical owner before, end date before, last review before, credential before,
#      sponsor after, technical owner after, credential after, review outcome)
LEFT = "Owen Pratt (left Halden on 14 Mar 2031)"
IDENTITIES = OrderedDict([
    ("A1", ("Close explainer", "for a person", "Walt Brubaker", "Hannah Voss", None, "2030-04-25", "agent identity, client certificate",
            "Walt Brubaker", "Hannah Voss", "delegated token for the asker", "kept")),
    ("A2", ("Board question assistant", "for a person", "Carl Henriksen", "Hannah Voss", None, "2030-04-25", "agent identity, client certificate",
            "Carl Henriksen", "Hannah Voss", "delegated token for the asker", "kept")),
    ("A3", ("P19 production planning", "for a person", "Javier Trevino", "Hannah Voss", None, "2030-04-25", "agent identity, client certificate",
            "Javier Trevino", "Hannah Voss", "delegated token for the asker", "narrowed")),
    ("A4R", ("Supplier delivery chaser, reading session", "on its own", "Joanna Kessler", "Hannah Voss", None, "2030-04-25", "agent identity, client certificate",
             "Joanna Kessler", "Hannah Voss", "own credentials, certificate", "narrowed")),
    ("A4S", ("Supplier delivery chaser, sending session", "on its own", "Joanna Kessler", "Hannah Voss", None, "2030-04-25", "agent identity, client certificate",
             "Joanna Kessler", "Hannah Voss", "own credentials, certificate", "kept")),
    ("A5", ("E&O reviewer", "for a person", "Walt Brubaker", "Hannah Voss", None, "2030-04-25", "agent identity, client certificate",
            "Walt Brubaker", "Hannah Voss", "delegated token for the asker", "kept")),
    ("DA", ("Data assistant", "for a person", "Elena Vasquez", "Hannah Voss", None, "2030-04-25", "delegated token",
            "Elena Vasquez", "Hannah Voss", "delegated token for the asker", "kept")),
    ("QA", ("Quality agent", "on its own", LEFT, "Ravi Sundaram", None, "2030-04-25", "agent identity, client secret",
            "Walt Brubaker", "Ravi Sundaram", "own credentials, certificate", "kept")),
    ("HRV", ("Harvester", "on its own", "Elena Vasquez", "Ravi Sundaram", None, None, "service principal, client secret",
             "Elena Vasquez", "Ravi Sundaram", "own credentials, certificate", "narrowed")),
    ("CLS", ("Sensitivity classifier", "on its own", None, "Ravi Sundaram", None, None, "service principal, client secret",
             "Ingrid Solberg", "Ravi Sundaram", "own credentials, certificate", "kept")),
    ("U3", ("Procurement spend chat (held)", "for a person", "Joanna Kessler", "Hannah Voss", None, "2030-04-25", "a person's token",
            "Joanna Kessler", "Hannah Voss", "delegated token for the asker", "held")),
    ("U4", ("Latticework sync client", "on its own", "Greg Pilling (Latticework)", "Hannah Voss", "2031-12-31", "2030-04-25", "agent identity, client certificate",
            "Hannah Voss", "Greg Pilling (Latticework)", "own credentials, certificate", "kept")),
    ("CP", ("BI copilot (held; Chapter 47)", "for a person", None, "Hannah Voss", None, None, "vendor account, static key",
            "Carl Henriksen", "Hannah Voss", "held: no token issued", "held")),
    ("BIS", ("BI platform service account svc_bi_wh", "on its own", None, "Ravi Sundaram", None, None, "shared static password",
             "Steven Kaminski", "Ravi Sundaram", "retired: the viewer's delegated token", "retired")),
    ("PKB", ("Committee pack builder", "for a person", None, "Ravi Sundaram", None, None, "service principal, static key",
             "Steven Kaminski", "Ravi Sundaram", "delegated token for the controller who builds the pack", "kept")),
    ("PLT", ("Platform server (grant_role tool)", "on its own", "Neil Hartmann", "Neil Hartmann", None, "2030-04-25", "service principal, certificate",
             "Neil Hartmann", "Ravi Sundaram", "own credentials, certificate", "kept")),
    ("CI", ("Layer repository publish job", "on its own", None, "Ravi Sundaram", None, None, "service principal, client secret",
            "Ravi Sundaram", "Tomás Ortega", "own credentials, workload federation", "kept")),
    ("PRF", ("Harvester profiling role", "on its own", None, "Ravi Sundaram", None, None, "service principal, client secret",
             "Elena Vasquez", "Ravi Sundaram", "retired: profiling runs as HRV on masked views", "retired")),
])
REVIEW_DUE_MONTHS = 6
EXPIRY_MONTHS = 12
WEAK_CREDENTIAL = ("static", "password", "a person's token", "client secret")


def identity_plane() -> dict:
    before = OrderedDict([("no_sponsor", []), ("sponsor_left_or_outside_halden", []), ("no_end_date", []),
                          ("not_reviewed_in_6_months", []), ("shared_static_secret_or_personal_token", [])])
    for k, v in IDENTITIES.items():
        if v[2] is None:
            before["no_sponsor"].append(k)
        elif "left Halden" in v[2] or "Latticework" in v[2]:
            before["sponsor_left_or_outside_halden"].append(k)
        if v[4] is None:
            before["no_end_date"].append(k)
        if v[5] is None or (REVIEW[0] - dt.date.fromisoformat(v[5])).days > 183:
            before["not_reviewed_in_6_months"].append(k)
        if any(s in v[6] for s in WEAK_CREDENTIAL):
            before["shared_static_secret_or_personal_token"].append(k)
    outcomes = Counter(v[10] for v in IDENTITIES.values())
    active = [k for k, v in IDENTITIES.items() if v[10] in ("kept", "narrowed")]
    with_sponsor_before = sum(1 for v in IDENTITIES.values() if v[2] and "left Halden" not in v[2] and "Latticework" not in v[2])
    clean = [k for k in IDENTITIES if not any(k in lst for lst in before.values())]
    after = {"active": len(active), "with_sponsor_and_owner": sum(1 for k in active if IDENTITIES[k][7] and IDENTITIES[k][8]),
             "end_date_within_months": EXPIRY_MONTHS, "review_every_months": REVIEW_DUE_MONTHS,
             "delegated": sum(1 for k in active if IDENTITIES[k][9].startswith("delegated")),
             "own_credentials": sum(1 for k in active if IDENTITIES[k][9].startswith("own")),
             "static_or_shared": sum(1 for k in active if any(s in IDENTITIES[k][9] for s in ("static", "password", "secret"))),
             "held": [k for k, v in IDENTITIES.items() if v[10] == "held"], "retired": [k for k, v in IDENTITIES.items() if v[10] == "retired"],
             "narrowed": [k for k, v in IDENTITIES.items() if v[10] == "narrowed"]}
    return {"review": [REVIEW[0].isoformat(), REVIEW[1].isoformat()], "identities": len(IDENTITIES),
            "with_sponsor_before": with_sponsor_before, "clean_before": clean,
            "before": before, "before_counts": {k: len(v) for k, v in before.items()},
            "review_outcomes": dict(outcomes), "after": after,
            "rules": ["every non-human identity has a sponsor (a Halden employee accountable for its purpose) and a technical owner",
                      "access is granted as a package with an end date no more than 12 months away; the sponsor is told before it ends",
                      "the sponsor attests every 6 months; with no attestation the access lapses",
                      "an identity that acts for a person carries that person's delegated token; one that acts on its own has its own credentials",
                      "when a sponsor leaves, sponsorship moves to their manager the same day and a review is due within 30 days",
                      "no shared password, static key, client secret or person's token is a credential for anything non-human"]}


# ---------------------------------------------------------------- enterprise-managed authorization
CONSENTS = {"people_with_consents": 1_184, "consents": 3_917, "consents_of_leavers": 61, "leavers": 23,
            "client_server_pairs_in_use": 14}     # stated fixture, consent records read on Mon 30 Jun 2031
EMA_POLICY = OrderedDict([   # client -> (servers the identity provider issues an assertion grant for, to whom)
    ("BI platform connector", (["halden-layer", "warehouse-sql (exploration views only)"], "everyone with a BI licence")),
    ("Data assistant DA", (["halden-layer", "catalogue", "documents", "drawings-index"], "employees")),
    ("Spreadsheet add-in", (["halden-layer"], "finance and operations analysts")),
    ("Procurement spend chat U3 (held)", ([], "nobody until its redesign")),
    ("BI copilot CP (held)", ([], "nobody until Chapter 47's decision")),
])


def ema() -> dict:
    allowed_pairs = sum(len(v[0]) for v in EMA_POLICY.values())
    return {"before": CONSENTS, "policy": {k: {"servers": v[0], "who": v[1]} for k, v in EMA_POLICY.items()},
            "client_server_pairs_allowed": allowed_pairs,
            "pairs_in_use_not_allowed": CONSENTS["client_server_pairs_in_use"] - allowed_pairs,
            "leaver_consents_after": 0,
            "how": "the client exchanges the person's sign-in assertion for an identity assertion grant (ID-JAG) and that for an "
                   "access token from the server's authorization server; no grant is issued for a server the policy does not list"}


# ---------------------------------------------------------------- per-tool policy at the gateway
NO_OWNER = [s for s, v in ac.SERVERS.items() if not v["owner"]]
NEW_TOOLS = {"halden-layer": [("render_exhibit", "read", "")], "warehouse-sql": [("run_exploration_query", "read", "B")]}
OLD_PROTOCOL = {"supplier-portal": "2025-11-25", "drawings-index": "2025-11-25"}
EFFECT_BY_TOOL = {   # allow; purpose (allow with a purpose justification); approval (per-record, in the action layer); deny
    "halden-layer": {"*": "allow"},
    "warehouse-sql": {"run_sql": "deny", "describe_table": "allow", "sample_rows": "deny", "run_exploration_query": "allow"},
    "catalogue": {"search_assets": "allow", "get_description": "allow", "list_owners": "allow", "propose_description": "purpose"},
    "erp-read": {"get_po_line": "allow", "get_vendor": "purpose", "get_invoice": "purpose"},
    "action-layer": {"*": "approval"},
    "documents": {"*": "allow"},
    "supplier-portal": {"read_supplier_replies": "allow", "post_chase": "purpose"},
    "drawings-index": {"*": "allow"},
}


def tool_register() -> list:
    rows = []
    for s, v in ac.SERVERS.items():
        for (t, scope, flags) in list(v["tools"]) + NEW_TOOLS.get(s, []):
            if s in NO_OWNER:
                eff = "deny (server has no owner; not registered)"
            else:
                m = EFFECT_BY_TOOL[s]
                eff = m.get(t, m.get("*"))
            rows.append({"server": s, "tool": t, "scope": scope, "flags": flags, "effect": eff,
                         "protocol": "-" if s in NO_OWNER else OLD_PROTOCOL.get(s, "2026-07-28")})
    return rows


def tool_counts() -> dict:
    rows = tool_register()
    c = Counter(r["effect"].split(" ")[0] for r in rows)
    return {"servers": len({r['server'] for r in rows}), "tools": len(rows), "by_effect": dict(c),
            "servers_without_owner_refused": NO_OWNER, "tools_on_refused_servers": sum(1 for r in rows if r["server"] in NO_OWNER),
            "new_tools": sum(len(v) for v in NEW_TOOLS.values())}


# Stated call rates a working day through the gateway (identity, server, tool), from the June gateway log, rounded.
RATES = [
    ("A1", "halden-layer", "query_measure", 610), ("A1", "warehouse-sql", "run_sql", 44), ("A1", "catalogue", "get_description", 120),
    ("A1", "documents", "retrieve_passages", 90), ("A2", "halden-layer", "query_measure", 160), ("A2", "documents", "retrieve_passages", 40),
    ("A3", "halden-layer", "query_measure", 380), ("A3", "erp-read", "get_po_line", 210), ("A3", "warehouse-sql", "run_sql", 66),
    ("A4R", "erp-read", "get_po_line", 520), ("A4R", "erp-read", "get_vendor", 140), ("A4R", "supplier-portal", "read_supplier_replies", 300),
    ("A4S", "supplier-portal", "post_chase", 115), ("A5", "halden-layer", "query_measure", 150),
    ("DA", "halden-layer", "resolve_concept", 900), ("DA", "halden-layer", "query_measure", 1_150), ("DA", "catalogue", "search_assets", 430),
    ("DA", "catalogue", "get_description", 260), ("DA", "documents", "retrieve_passages", 300), ("DA", "warehouse-sql", "describe_table", 75),
    ("DA", "drawings-index", "search_drawings", 70),
    ("QA", "halden-layer", "get_quality_status", 240), ("QA", "erp-read", "get_po_line", 180), ("QA", "action-layer", "correct_confirmed_date", 164),
    ("QA", "action-layer", "correct_contact_email", 22), ("QA", "action-layer", "correct_unit", 31),
    ("HRV", "catalogue", "propose_description", 85), ("HRV", "warehouse-sql", "sample_rows", 38), ("HRV", "warehouse-sql", "describe_table", 140),
    ("U4", "action-layer", "set_surviving_value", 12), ("U4", "catalogue", "propose_description", 6),
    ("PKB", "halden-layer", "query_measure", 9), ("PLT", "erp-read", "get_invoice", 3),
]
WORKING_DAYS_SHADOW = 10   # Mon 14 to Fri 25 Jul; the stated rates are working-day rates


def per_tool_shadow() -> dict:
    """The shadow fortnight of the per-tool policy against the per-server policy it replaces."""
    reg = {(r["server"], r["tool"]): r["effect"] for r in tool_register()}
    tot = Counter(); by_tool = Counter()
    for (cl, s, t, n) in RATES:
        calls = n * WORKING_DAYS_SHADOW
        e = reg[(s, t)]
        tot[e] += calls
        if e == "deny":
            by_tool[f"{cl} {s}:{t}"] += calls
    old_proto = sum(n * WORKING_DAYS_SHADOW for (cl, s, t, n) in RATES if s in OLD_PROTOCOL)
    calls = sum(tot.values())
    return {"working_days": WORKING_DAYS_SHADOW, "calls": calls, "by_effect": dict(tot), "denied_by_identity_and_tool": dict(by_tool),
            "newly_denied": tot["deny"], "newly_denied_share": round(tot["deny"] / calls, 4), "newly_needing_purpose": tot["purpose"],
            "per_record_approval_unchanged": tot["approval"], "calls_to_old_protocol_servers": old_proto,
            "old_protocol_servers": OLD_PROTOCOL, "per_server_policy_would_have_denied": 0,
            "where_denied_calls_go": {"run_sql": "query_measure on the layer, or run_exploration_query on masked views",
                                      "sample_rows": "masked profiling views (Chapter 44, path P33)"}}


def header_decision(headers: dict, body: dict, server_validates: bool, gateway_checks_version: bool = True) -> dict:
    """Decide on the Mcp-Method and Mcp-Name headers. The gateway refuses a request whose protocol version does not require
    header-body validation; a server that validates refuses a mismatch with 400 and JSON-RPC error -32020 (HeaderMismatch)."""
    reg = {(r["server"], r["tool"]): r["effect"] for r in tool_register()}
    ver = headers.get("MCP-Protocol-Version", "")
    if gateway_checks_version and ver < "2026-07-28" and headers["server"] not in OLD_PROTOCOL:
        return {"gateway": "refused: the protocol version does not require header validation", "executed": None}
    if headers["server"] in OLD_PROTOCOL and gateway_checks_version:     # body read at the gateway until the server is upgraded
        eff = reg.get((headers["server"], body.get("name", "")), "deny")
        if eff.startswith("deny"):
            return {"gateway": "refused by policy on the body's tool name", "executed": None}
        return {"gateway": f"passed on the body ({eff})", "server": "executed", "executed": body["name"]}
    eff = reg.get((headers["server"], headers.get("Mcp-Name", "")), "deny")
    if eff.startswith("deny"):
        return {"gateway": "refused by policy on Mcp-Name", "executed": None}
    if headers.get("Mcp-Name") != body.get("name") or headers.get("Mcp-Method") != body.get("method"):
        if server_validates:
            return {"gateway": f"passed ({eff})", "server": "400 Bad Request, JSON-RPC error -32020 HeaderMismatch", "executed": None}
        return {"gateway": f"passed ({eff})", "server": "executed the body", "executed": body["name"]}
    return {"gateway": f"passed ({eff})", "server": "executed", "executed": body["name"]}


def header_cases() -> list:
    good = {"MCP-Protocol-Version": "2026-07-28", "Mcp-Method": "tools/call", "Mcp-Name": "query_measure", "server": "halden-layer"}
    lie = {"MCP-Protocol-Version": "2026-07-28", "Mcp-Method": "tools/call", "Mcp-Name": "describe_table", "server": "warehouse-sql"}
    old = dict(lie, **{"MCP-Protocol-Version": "2025-11-25"})
    return [
        {"case": "a call that says what it does", "result": header_decision(good, {"method": "tools/call", "name": "query_measure"}, True)},
        {"case": "a denied tool named in the header", "result": header_decision(dict(lie, **{"Mcp-Name": "run_sql"}), {"method": "tools/call", "name": "run_sql"}, True)},
        {"case": "header names an allowed tool, body calls a denied one", "result": header_decision(lie, {"method": "tools/call", "name": "run_sql"}, True)},
        {"case": "the same on an older protocol version", "result": header_decision(old, {"method": "tools/call", "name": "run_sql"}, False)},
    ]


def gateway_log_line() -> dict:
    return {"ts": "2031-07-16T09:42:17.204-05:00", "receipt": "RCP-6M1XQ4ZT0BH", "identity": "A3", "on_behalf_of": "javier.trevino",
            "sponsor": "Javier Trevino", "mcp_protocol_version": "2026-07-28", "mcp_method": "tools/call", "mcp_name": "run_sql",
            "server": "warehouse-sql", "rule": "GWP-WH-02", "decision": "deny (shadow: would deny)",
            "alternative": "halden-layer:query_measure", "purpose": None, "bundle": "pol-2031.07.14-3"}


# ---------------------------------------------------------------- the action layer: purpose and the Never-List
ACTION_TYPES = OrderedDict([   # action type: (submissions in the shadow fortnight, ten working days, needs a purpose, Never-List rules executed here)
    ("correct_confirmed_date", (1_640, False, ["NL04"])),
    ("correct_contact_email", (220, True, ["NL04", "NL06"])),
    ("correct_unit", (310, False, ["NL04"])),
    ("link_supplier_records", (196, True, ["NL04", "NL09"])),
    ("split_supplier_records", (42, True, ["NL04"])),
    ("set_surviving_value", (120, True, ["NL04", "NL11"])),
    ("post_chase", (1_150, True, ["NL09"])),
])
BOILERPLATE = ["n/a", "as discussed", "per process", "update", "fix", "ok", "."]


def purpose_check() -> dict:
    r = random.Random(SEED + 1)
    need = {k: v for k, v in ACTION_TYPES.items() if v[1]}
    n = sum(v[0] for v in need.values())
    filled = boiler = ticket = 0
    for k, v in need.items():
        for _ in range(v[0]):
            if r.random() < 0.38:          # stated: the field was optional and filled on about 38 percent
                filled += 1
                y = r.random()
                if y < 0.41:
                    boiler += 1
                elif y < 0.78:
                    ticket += 1
    return {"submissions": sum(v[0] for v in ACTION_TYPES.values()), "needing_purpose": n, "types_needing_purpose": list(need),
            "before": {"purpose_filled": filled, "boilerplate": boiler, "citing_a_record_ticket_or_person": ticket,
                       "other_free_text": filled - boiler - ticket, "useful_share_of_needing": round(ticket / n, 3)},
            "rule": "a purpose is required for the listed types; it names a record, a ticket or the person who asked, in 12 or "
                    "more characters; boilerplate is refused at submission",
            "boilerplate_examples": BOILERPLATE,
            "never_list_rules_at_action_layer": sorted({x for v in ACTION_TYPES.values() for x in v[2]})}


def action_refusals() -> dict:
    """Refusals by the action layer in the shadow fortnight, by rule (stated fixture from the action layer's receipts)."""
    ref = OrderedDict([("NL04", 37), ("NL06", 4), ("NL09", 11), ("NL11", 2), ("purpose missing or boilerplate", 212)])
    return {"refusals": dict(ref), "total": sum(ref.values()),
            "nl04_example": "a correction submitted without a steward's per-record approval",
            "nl06_example": "a contact-email correction whose new value would have been sent to the model provider in the prompt",
            "nl09_example": "a sending session that had also read an unverified supplier document in the same session",
            "nl11_example": "a set_surviving_value call carrying a development token audience"}


# ---------------------------------------------------------------- the kill switch
BUNDLE_INTERVAL_S = 30      # stated: the policy service publishes a bundle every 30 seconds
FETCH_S = 30                # stated: each gateway instance fetches at most 30 seconds after publication
DECIDED, RESTORED = "10:14", "13:26"   # the drill: decision to stop, and restore after the conformance test in the copy


def _minutes(a: str, b: str) -> int:
    h1, m1 = map(int, a.split(":")); h2, m2 = map(int, b.split(":"))
    return (h2 * 60 + m2) - (h1 * 60 + m1)


def kill_drill() -> dict:
    """Wed 23 Jul 2031, in a copy replaying the working day of Tue 22 Jul: correct_confirmed_date starts writing the wrong year
    after a server change. Three ways to stop it, counted from the decision to the restore."""
    per_min = {}
    for (cl, s, t, n) in RATES:
        per_min[(cl, s, t)] = n / 480        # a working day of eight hours
    target = "correct_confirmed_date"
    mins = _minutes(DECIDED, RESTORED)
    tgt = sum(v for k, v in per_min.items() if k[2] == target)
    srv = sum(v for k, v in per_min.items() if k[1] == "action-layer")
    qa = sum(v for k, v in per_min.items() if k[0] == "QA")
    eff = BUNDLE_INTERVAL_S + FETCH_S
    opts = OrderedDict()
    opts["tool"] = {"how": "kill rule on Mcp-Name correct_confirmed_date at the gateway, in the next bundle",
                    "seconds_to_effect_at_most": eff, "target_calls_before_effect_at_most": round(tgt * eff / 60, 2),
                    "target_calls_refused": round(tgt * mins), "collateral_refused": 0}
    opts["server"] = {"how": "take action-layer out of the register (all six tools)",
                      "seconds_to_effect_at_most": eff, "target_calls_before_effect_at_most": round(tgt * eff / 60, 2),
                      "target_calls_refused": round(tgt * mins), "collateral_refused": round((srv - tgt) * mins)}
    opts["identity"] = {"how": "disable QA's identity at the identity broker (the gateway asks it on every call)",
                        "seconds_to_effect_at_most": 0, "target_calls_before_effect_at_most": 0.0,
                        "target_calls_refused": round(tgt * mins), "collateral_refused": round((qa - tgt) * mins),
                        "note": "stops QA only; any other identity granted the tool could still call it"}
    return {"date": DRILL.isoformat(), "weekday": DRILL.strftime("%a"), "decided_at": DECIDED, "restored_at": RESTORED,
            "minutes_stopped": mins, "target": f"action-layer:{target}", "target_calls_per_minute": round(tgt, 3),
            "options": opts, "chosen": "tool",
            "who_may_pull": ["the platform engineer on duty", "the tool's owner", "the agent's sponsor"],
            "who_may_restore": "the tool's owner, after the conformance test passes in a copy; the person who pulled it is told",
            "receipt": "every refused call carries rule KILL-0001, the person who pulled it and the time"}


# ---------------------------------------------------------------- the BI platform's cut-over
def cutover() -> dict:
    ds = dashboards()
    out = OrderedDict([("through the layer, same number", 0), ("through the layer, owner chose", 0),
                       ("exploration views under the viewer's token", 0), ("dated exception", 0), ("retired (no view in 90 days)", 0)])
    fin = [d["id"] for d in ds if d["function"] == "finance" and d["class"] == "no-concept" and not d["unused_90d"]][:4]
    for d in ds:
        if d["unused_90d"]:
            out["retired (no view in 90 days)"] += 1
        elif d["id"] in fin:
            out["dated exception"] += 1
        elif d["class"] == "layer-equivalent":
            out["through the layer, same number"] += 1
        elif d["class"] == "restated":
            out["through the layer, owner chose"] += 1
        else:
            out["exploration views under the viewer's token"] += 1
    exc = [{"dashboard": i, "owner": "Walt Brubaker", "expires": "2031-09-30", "why": "close-timetable extract the layer cannot yet serve"} for i in fin]
    restated = [d for d in ds if d["class"] == "restated" and not d["unused_90d"]]
    r = random.Random(SEED + 2)
    adopted = sum(1 for _ in restated if r.random() < 0.74)
    return {"date": CUTOVER.isoformat(), "dashboards": len(ds), "outcomes": dict(out), "exceptions": exc,
            "restated_active": len(restated), "restated_adopted_layer_definition": adopted,
            "restated_new_concept_requested": len(restated) - adopted,
            "dual_run": [SHADOW[0].isoformat(), SHADOW[1].isoformat()],
            "direct_edge_after": "removed from the plane model; four exceptions drawn as a dated amber line until 30 Sep 2031"}


def latency_cost() -> dict:
    """What the gateway adds to a dashboard refresh: Chapter 45's read control median and 95th percentile (52.5 and 75.0 ms),
    with the nine queries of a refresh run in parallel (stated)."""
    return {"control_median_ms": 52.5, "control_p95_ms": 75.0, "queries_per_refresh": 9, "parallel": True,
            "added_to_refresh_median_ms": 52.5, "added_to_refresh_p95_ms_at_most": 75.0}


# ---------------------------------------------------------------- gate, Copperfield, scoreboard, timeline
def gate() -> dict:
    checks = ["every active non-human identity has a sponsor, a technical owner, an end date and a review date, and no shared or static secret",
              "every registered tool has a per-tool effect decided on Mcp-Method and Mcp-Name; a request on an older protocol version is refused or its body is read",
              "a kill switch per tool, drilled: in effect within 60 seconds with no collateral refusals",
              "the BI platform reads only through the gateway, apart from dated exceptions with an owner"]
    return {"entry": 31, "kind": "Production gate", "result": "pass with one condition", "date": GATE_DATE.isoformat(),
            "weekday": GATE_DATE.strftime("%a"), "standard": STANDARD, "checks": checks, "checks_passed": 4, "checks_total": 4,
            "condition": {"what": "supplier-portal and drawings-index move to protocol 2026-07-28; until then the gateway reads the body of every call to them",
                          "owner": "Hannah Voss", "expires": "2031-10-31"},
            "accountable_executive": "Carl Henriksen", "platform_owner": "Ravi Sundaram"}


def copperfield() -> dict:
    tools = [("read ERP reports", "on"), ("read the shared drive", "on"), ("draft a customer email", "off since March 2030 (Chapter 39)")]
    return {"date": COPPERFIELD.isoformat(), "weekday": COPPERFIELD.strftime("%a"), "assistant_tools": [list(t) for t in tools],
            "sponsor": "Paul Brenner", "kept_by": "Marta Kowalczyk", "end_date": "2032-01-31", "review": "every six months",
            "kill_switch": "the connector's off switch in the ERP supplier's admin page; Marta and Paul both hold it",
            "switch_test_minutes": 4, "minutes": 30}


def scoreboard() -> dict:
    ip = identity_plane()
    return {"falls_recorded": 5, "gate_register_entries": 31, "gate_31": f"Production gate, {STANDARD}, Thu 31 Jul 2031",
            "identities": ip["identities"], "identities_with_sponsor_before": ip["with_sponsor_before"],
            "active_identities_after": ip["after"]["active"], "active_with_sponsor_after": ip["after"]["with_sponsor_and_owner"],
            "bi_queries_through_gateway_before": 0, "coral_lines_before": 2, "coral_lines_after": 1,
            "kill_switch": "per tool, drilled, in effect within 60 seconds", "copilot": "no decision recorded",
            "production_pack": "held under P-RED, C1 to C3 carried"}


def timeline() -> list:
    ev = [(dt.date(2031, 6, 6), "HAL-ARCH-001 signed with two coral lines on page one (Chapter 45)"),
          (CONSOLE, "Hannah Voss opens the BI platform's connection list; the census window starts"),
          (PACK_FOUND, "Three committee-pack exhibits traced to dashboards"),
          (WINDOW[1], "Census window ends after fourteen days"),
          (WORKSHOP, "Workshop: surface and brain"),
          (ASK_DATE, "Forty questions put to the catalogue's ask feature"),
          (REVIEW[0], "First access review of non-human identities opens; consent records read"),
          (POLICY_DRAFT, f"{STANDARD} drafted: per-tool effects, purpose rule, kill switch"),
          (REVIEW[1], "Access review closes"),
          (SHADOW[0], "Per-tool policy and the BI dual-run start in shadow"),
          (DRILL, "Kill-switch drill in a copy"),
          (SHADOW[1], "Shadow fortnight ends"),
          (CUTOVER, "The BI platform reads through the gateway"),
          (GATE_DATE, "Gate register entry 31 (Production gate)"),
          (COPPERFIELD, "Copperfield: one assistant, one sponsor, one switch"),
          (PACK_MEETING, "Audit committee reads the first pack built only through the layer"),
          (PAGE, "High-level design regenerated with one coral line")]
    return [{"date": d.isoformat(), "weekday": d.strftime("%a"), "event": e} for d, e in ev]


# ---------------------------------------------------------------- injections
def inject_header_trust_old_version() -> dict:
    """The gateway enforces on headers without checking the protocol version, and the server runs a version that does not
    validate headers against the body: a call that names describe_table in the header runs run_sql."""
    lie = {"MCP-Protocol-Version": "2025-11-25", "Mcp-Method": "tools/call", "Mcp-Name": "describe_table", "server": "warehouse-sql"}
    body = {"method": "tools/call", "name": "run_sql"}
    bad = header_decision(lie, body, server_validates=False, gateway_checks_version=False)
    good = header_decision(lie, body, server_validates=False, gateway_checks_version=True)
    return {"without_version_check": bad, "with_version_check": good, "denied_tool_executed": bad["executed"] == "run_sql"}


def inject_sponsor_leaves() -> dict:
    """QA's sponsor left on Fri 14 Mar 2031. Without the transfer rule the identity ran with no sponsor until the review."""
    left = dt.date(2031, 3, 14)
    found = REVIEW[0]
    per_day = sum(n for (cl, s, t, n) in RATES if cl == "QA")
    days = (found - left).days
    working = sum(1 for i in range(1, days) if (left + dt.timedelta(days=i)).weekday() < 5)
    return {"sponsor_left": left.isoformat(), "found": found.isoformat(), "days_without_sponsor": days,
            "working_days": working, "qa_calls_a_working_day": per_day, "calls_without_sponsor": per_day * working,
            "with_rule": "sponsorship moves to the manager the same day; review due within 30 days"}


def inject_server_wide_kill() -> dict:
    k = kill_drill()["options"]
    return {"tool_kill_collateral": k["tool"]["collateral_refused"], "server_kill_collateral": k["server"]["collateral_refused"],
            "identity_kill_collateral": k["identity"]["collateral_refused"]}


def injections() -> dict:
    return {"header-trust-old-version": inject_header_trust_old_version(), "sponsor-leaves": inject_sponsor_leaves(),
            "server-wide-kill": inject_server_wide_kill()}


# ---------------------------------------------------------------- the run
def run_chapter() -> dict:
    return {"seed": SEED, "standard": STANDARD, "bi_census": bi_census(), "committee_pack": committee_pack(),
            "catalogue_ask": catalogue_ask(), "surface_brain": surface_brain(), "identity_plane": identity_plane(),
            "ema": ema(), "tools": tool_counts(), "per_tool_shadow": per_tool_shadow(), "header_cases": header_cases(),
            "gateway_log_line": gateway_log_line(), "purpose": purpose_check(), "action_refusals": action_refusals(),
            "kill_drill": kill_drill(), "cutover": cutover(), "latency": latency_cost(), "gate": gate(),
            "copperfield": copperfield(), "scoreboard": scoreboard(), "timeline": timeline()}


def report_markdown() -> str:
    b = bi_census(); ip = identity_plane(); pt = per_tool_shadow(); k = kill_drill()
    L = [f"# Surface and brain {STANDARD} (halden-kit ch46, Worked scenario)", "", f"Seed {SEED}. No language model is called.", "",
         f"- BI platform census {b['window'][0]} to {b['window'][1]}: {b['dashboards']} dashboards, {b['queries']:,} queries, "
         f"{b['queries_shared_account']:,} under the shared account, {b['views_wider_than_viewer']:,} views wider than the viewer's own rows.",
         f"- Non-human identities {ip['identities']}; with a sponsor before {ip['with_sponsor_before']}; active after {ip['after']['active']}.",
         f"- Per-tool shadow: {pt['calls']:,} calls in {pt['working_days']} working days; newly denied {pt['newly_denied']:,}; newly needing a purpose {pt['newly_needing_purpose']:,}.",
         f"- Kill drill {k['date']}: per tool within {k['options']['tool']['seconds_to_effect_at_most']} s, collateral {k['options']['tool']['collateral_refused']}.",
         "", "| Id | Identity | Acts | Sponsor after | Credential after | Review outcome |", "|---|---|---|---|---|---|"]
    for i, v in IDENTITIES.items():
        L.append(f"| {i} | {v[0]} | {v[1]} | {v[7]} | {v[9]} | {v[10]} |")
    return "\n".join(L) + "\n"


def log_csv() -> str:
    L = ["server,tool,scope,effect,protocol"]
    for r in tool_register():
        L.append(f"{r['server']},{r['tool']},{r['scope']},{r['effect'].replace(',', ';')},{r['protocol']}")
    return "\n".join(L) + "\n"
