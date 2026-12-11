"""Chapter 45: the architecture of the governance plane (Worked scenario; no language model is called).

After Carl Henriksen's operations review of Mon 7 Apr 2031 (Chapter 44) Halden drew its governance plane. This module
holds the one model the five views are generated from (components, flows, zones, instances), the census of the
thirty-one diagrams that existed before it, the five views (high-level design, deployment topology, runtime
sequences, lineage, recovery and state transitions), the consistency check that makes the views agree with each
other and with Chapter 44's ten enforcement points and 44 paths, and the low-level design: identifiers with a check
character, event schemas with versions, a permission matrix, idempotency keys, retries with jittered backoff,
hash-chained receipts, reconciliation, and capacity and cost arithmetic. Three failure injections.

What the kit counts is components, edges, hops, events, retries, writes and bytes. Latencies, volumes, rates, event
sizes and unit prices are stated inputs for a Worked scenario, not measurements of Halden or of any product or
vendor. Seed 20261073.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import random
from collections import Counter, OrderedDict

from . import never_list as nl

SEED = 20261073
DRAWINGS_ASKED = dt.date(2031, 4, 22)   # Tue: Elena asks Hannah Voss and Tomás Ortega for every diagram
DRAWINGS_COUNTED = dt.date(2031, 5, 2) # Fri: 31 diagrams in 9 places
WORKSHOP = dt.date(2031, 5, 6)         # Tue: the component list and the zones
FIRST_VIEWS = dt.date(2031, 5, 15)       # Thu: first generated views and the consistency findings
LLD_REVIEW = dt.date(2031, 5, 20)       # Tue: low-level design review
DRILL = dt.date(2031, 5, 23)            # Fri: recovery drill in a copy
GATE_DATE = dt.date(2031, 5, 29)        # Thu: gate register entry 30
COPPERFIELD = dt.date(2031, 5, 30)      # Fri
SIGNED = dt.date(2031, 6, 6)           # Fri: HAL-ARCH-001 signed
STANDARD = "HAL-ARCH-001"
OL_SPEC = "2-0-2"                       # OpenLineage specification version pinned (Chapter 11's profile)

# ---------------------------------------------------------------- the thirty-one diagrams before the model
# type: (count, enforcement points drawn, what the diagram is of)
DIAGRAM_TYPES = OrderedDict([
    ("semantic layer request flow", (3, ["LAYER", "WH", "GW"])),
    ("gateway and identity", (4, ["GW", "IDP", "REG"])),
    ("catalogue and sign flow", (3, ["SIGN", "LIN"])),
    ("warehouse security model", (3, ["WH", "IDP"])),
    ("lineage capture", (4, ["LIN"])),
    ("ERP integration and change interface", (4, ["ACTION", "ENV"])),
    ("merge review", (2, ["MDM", "ACTION"])),
    ("agent platform overview", (3, ["GW", "REG", "IDP", "LAYER"])),
    ("environments", (3, ["ENV", "WH"])),
    ("vendor integration", (2, ["IDP", "GW", "ACTION"])),
])
DIAGRAM_PLACES = 9

# ---------------------------------------------------------------- the model: components
ZONES = OrderedDict([
    ("dc", "Milwaukee data centre (ERP, action layer)"),
    ("ca", "Cloud region A (the plane, the warehouse)"),
    ("cb", "Cloud region B (recovery)"),
    ("corp", "Halden corporate network (people's tools)"),
    ("out", "Outside Halden (model providers, the sync vendor)"),
])
PLANES = OrderedDict([("surface", "Surface: who asks"), ("control", "Control: who decides"),
                      ("data", "Data and metadata: what answers"), ("evidence", "Evidence: what is kept")])
# id: (name, plane, owner, enforcement point or "", zones now, zones in plan, state held, stateless)
C = OrderedDict([
    ("CL1", ("Halden-built agents (A1 to A5, DA, QA, harvester)", "surface", "Hannah Voss", "", ["ca"], ["ca"], False)),
    ("CL2", ("Vendor clients (copilot CP, sync client U4)", "surface", "Hannah Voss", "", ["out"], ["out"], False)),
    ("CL3", ("People's tools (U1 to U3, U5, BI platform, pack builder)", "surface", "Hannah Voss", "", ["corp"], ["corp"], False)),
    ("GW", ("Model and tool gateway", "control", "Ravi Sundaram", "GW", ["ca", "ca"], ["ca", "cb"], False)),
    ("IDP", ("Identity broker", "control", "Neil Hartmann", "IDP", ["ca", "ca"], ["ca", "cb"], True)),
    ("REG", ("Tool registry and agent register", "control", "Hannah Voss", "REG", ["ca"], ["ca", "cb"], True)),
    ("POL", ("Policy bundle service", "control", "Neil Hartmann", "", ["ca"], ["ca", "cb"], True)),
    ("ENV", ("Environment boundary (network policy, token audience)", "control", "Ravi Sundaram", "ENV", [], [], False)),
    ("LAYER", ("Semantic layer", "data", "Ravi Sundaram", "LAYER", ["ca", "ca"], ["ca", "cb"], False)),
    ("WH", ("Warehouse with row and column policies", "data", "Ravi Sundaram", "WH", ["ca"], ["ca", "cb"], True)),
    ("ERP", ("ERP instances HAL-ERP-01 to HAL-ERP-40", "data", "Walt Brubaker", "", ["dc"], ["dc"], True)),
    ("PIPE", ("Pipelines, scheduler and CI", "data", "Ravi Sundaram", "", ["ca"], ["ca"], False)),
    ("ACTION", ("Action layer and ERP change interface", "data", "Walt Brubaker", "ACTION", ["dc"], ["dc"], False)),
    ("MDM", ("Merge review screen", "data", "Walt Brubaker", "MDM", ["ca"], ["ca"], False)),
    ("CAT", ("Catalogue", "data", "Hannah Voss", "", ["ca"], ["ca"], True)),
    ("SIGN", ("Sign gate (definitions, descriptions, approvals)", "data", "Elena Vasquez", "SIGN", ["ca"], ["ca", "cb"], True)),
    ("LIN", ("Lineage store", "data", "Ravi Sundaram", "LIN", ["ca"], ["ca", "cb"], True)),
    ("QRE", ("Quality rule engine", "data", "Ravi Sundaram", "", ["ca"], ["ca", "cb"], True)),
    ("BUS", ("Event bus", "evidence", "Ravi Sundaram", "", ["ca", "ca", "ca"], ["ca", "cb", "cb"], True)),
    ("EVID", ("Evidence store (receipts, decisions, transcripts)", "evidence", "Ingrid Solberg", "", ["ca"], ["ca", "cb"], True)),
    ("MON", ("Monthly line and observability", "evidence", "Hannah Voss", "", ["ca"], ["ca"], False)),
    ("BKP", ("Backup and restore service", "evidence", "Ravi Sundaram", "", ["ca"], ["cb"], False)),
    ("PROV", ("Model providers (external)", "data", "Neil Hartmann", "", ["out"], ["out"], False)),
])
PEP = OrderedDict((v[3], k) for k, v in C.items() if v[3])           # enforcement point -> component id

# edges: (src, dst, kind, hard, how it is carried)
E = [
    ("CL1", "GW", "call", True, "tool call over MCP; agent-to-agent messages over A2A"),
    ("CL2", "GW", "call", True, "tool call over MCP"),
    ("CL3", "GW", "call", True, "tool call over MCP"),
    ("CL2", "WH", "direct", True, "direct query under a vendor account (row and column policies only)"),
    ("CL3", "WH", "direct", True, "direct query from the BI platform (row and column policies only)"),
    ("GW", "IDP", "call", True, "token validation, identity intersected with the asker"),
    ("GW", "REG", "call", True, "tool, version and description digest"),
    ("GW", "LAYER", "call", True, "semantic request"),
    ("GW", "ACTION", "call", True, "action tool call"),
    ("GW", "SIGN", "call", True, "propose and sign tool calls"),
    ("GW", "PROV", "call", False, "model call after the context filter"),
    ("GW", "BUS", "event", False, "decision event"),
    ("POL", "GW", "policy", False, "signed policy bundle"),
    ("POL", "LAYER", "policy", False, "signed policy bundle"),
    ("POL", "ACTION", "policy", False, "signed policy bundle"),
    ("POL", "REG", "policy", False, "signed policy bundle"),
    ("POL", "SIGN", "policy", False, "signed policy bundle"),
    ("POL", "MDM", "policy", False, "signed policy bundle"),
    ("POL", "LIN", "policy", False, "signed policy bundle"),
    ("LAYER", "WH", "read", True, "compiled query under row and column policies"),
    ("LAYER", "SIGN", "read", True, "definition in force and approval check"),
    ("LAYER", "QRE", "read", True, "quality status"),
    ("LAYER", "LIN", "read", False, "lineage caveat"),
    ("LAYER", "CAT", "read", False, "descriptions and owners"),
    ("LAYER", "BUS", "event", False, "decision and compile events"),
    ("ACTION", "ERP", "write", True, "change interface call with an idempotency key"),
    ("ACTION", "SIGN", "read", True, "per-record approval token"),
    ("ACTION", "EVID", "write", True, "synchronous receipt"),
    ("ACTION", "BUS", "event", False, "action event"),
    ("MDM", "ACTION", "call", True, "link, split and set-value actions"),
    ("ERP", "PIPE", "read", True, "extracts"),
    ("PIPE", "WH", "write", True, "loads"),
    ("PIPE", "LAYER", "write", False, "publish job"),
    ("PIPE", "BUS", "event", False, "OpenLineage run events"),
    ("SIGN", "CAT", "write", False, "signed definitions and descriptions"),
    ("SIGN", "LAYER", "write", False, "definitions in force"),
    ("SIGN", "BUS", "event", False, "signature events"),
    ("BUS", "LIN", "event", False, "lineage ingestion"),
    ("BUS", "EVID", "event", False, "receipts"),
    ("BUS", "MON", "event", False, "counts for the monthly line"),
    ("QRE", "BUS", "event", False, "rule run events"),
    ("REG", "BUS", "event", False, "registration and digest-change events"),
    ("LIN", "BUS", "event", False, "edge status events"),
    ("MDM", "BUS", "event", False, "merge events"),
    ("IDP", "BUS", "event", False, "token and grant events, shipped from the broker's log by an adapter"),
    ("WH", "BUS", "event", False, "policy decisions, shipped from the warehouse's audit log by an adapter"),
    ("ENV", "BUS", "event", False, "network and token-audience denials, shipped by an adapter"),
    ("CAT", "LIN", "read", False, "asset identity"),
    ("EVID", "BKP", "backup", False, "nightly snapshot"),
    ("WH", "BKP", "backup", False, "nightly snapshot"),
    ("LIN", "BKP", "backup", False, "nightly snapshot"),
    ("REG", "BKP", "backup", False, "nightly snapshot"),
    ("SIGN", "BKP", "backup", False, "nightly snapshot"),
]
EDGES = {(s, d): (k, h, how) for s, d, k, h, how in E}

# the ten enforcement points are policy enforcement points: seven take a signed bundle, three are configured
# from the same repository by CI and report by log adapter
BUNDLE_FED = [c for (s, c), (k, h, w) in EDGES.items() if k == "policy" and s == "POL"]
ADAPTER_FED = [k for k, v in C.items() if v[3] and k not in BUNDLE_FED]

CLIENT_NODE = {"DA": "CL1", "QA": "CL1", "A1": "CL1", "A2": "CL1", "A3": "CL1", "A4": "CL1", "harvester": "CL1",
               "classifier": "CL1", "CP": "CL2", "U4": "CL2", "U3": "CL3", "MDM queue": "MDM", "CI": "PIPE",
               "pack builder": "CL3"}
CHAIN = {"GW": ["GW"], "IDP": ["GW", "IDP"], "REG": ["GW", "REG"], "LAYER": ["GW", "LAYER"], "WH": ["GW", "LAYER", "WH"],
         "ACTION": ["GW", "ACTION"], "SIGN": ["GW", "SIGN"], "MDM": ["MDM"], "ENV": ["ENV"], "LIN": ["BUS", "LIN"]}
CHAIN_BY_CLIENT = {("CP", "WH"): ["WH"], ("U3", "WH"): ["WH"], ("harvester", "WH"): ["PIPE", "WH"],
                   ("CI", "LAYER"): ["PIPE", "LAYER"], ("harvester", "LIN"): ["PIPE", "BUS", "LIN"],
                   ("MDM queue", "MDM"): ["MDM"]}


def route(pid: str) -> list:
    entry, client, _r, point, *_ = nl.PATHS[pid]
    return CHAIN_BY_CLIENT.get((client, point), CHAIN[point])


# ---------------------------------------------------------------- the census of drawings
def diagrams() -> list:
    out, n = [], 0
    for t, (cnt, pts) in DIAGRAM_TYPES.items():
        for _ in range(cnt):
            n += 1
            out.append({"id": f"D{n:02d}", "type": t, "points": pts})
    return out


def drawings_census() -> dict:
    ds = diagrams()
    pts = list(nl.ENFORCEMENT)
    shown = Counter(p for d in ds for p in d["points"])
    pairs = {tuple(sorted((a, b))) for d in ds for a in d["points"] for b in d["points"] if a < b}
    allpairs = len(pts) * (len(pts) - 1) // 2
    return {"diagrams": len(ds), "places": DIAGRAM_PLACES, "types": len(DIAGRAM_TYPES),
            "most_points_on_one": max(len(d["points"]) for d in ds),
            "diagrams_with_all_ten": sum(1 for d in ds if len(set(d["points"])) == 10),
            "points_by_diagrams": {p: shown[p] for p in pts},
            "point_pairs_total": allpairs, "point_pairs_ever_together": len(pairs),
            "point_pairs_never_together": allpairs - len(pairs),
            "points_never_drawn": [p for p in pts if shown[p] == 0]}


# ---------------------------------------------------------------- the five views, generated from the model
def instances(plan: bool = False) -> dict:
    return {k: list(v[5] if plan else v[4]) for k, v in C.items()}


def view_hld() -> dict:
    return {"planes": {p: [k for k, v in C.items() if v[1] == p] for p in PLANES},
            "components": list(C), "edges": [[s, d] for s, d in EDGES],
            "enforcement_points": dict(PEP), "direct_edges": [[s, d] for (s, d), v in EDGES.items() if v[0] == "direct"]}


def view_deployment(plan: bool = False) -> dict:
    return {"zones": list(ZONES), "instances": instances(plan)}


def _runtime_hops(kind: str) -> list:
    # (src, dst, what, class: data|control|evidence, median ms, sigma, on the critical path)
    if kind == "read":
        return [("CL1", "GW", "request in, headers name the method and the tool", "data", 18, .35, True),
                ("GW", "IDP", "validate the token; identity intersected with the asker", "control", 11, .40, True),
                ("GW", "REG", "tool, version and description digest (cached)", "control", 5, .50, True),
                ("GW", "GW", "decide with the local policy bundle", "control", 2, .30, True),
                ("GW", "LAYER", "forward the semantic request", "data", 6, .30, True),
                ("LAYER", "SIGN", "definition in force and approval check", "control", 9, .40, True),
                ("LAYER", "QRE", "quality status of the concept", "control", 8, .40, True),
                ("LAYER", "LIN", "lineage caveat", "control", 14, .50, True),
                ("LAYER", "WH", "compiled query under row and column policies", "data", 380, .70, True),
                ("LAYER", "GW", "answer with caveats", "data", 6, .30, True),
                ("GW", "BUS", "decision event (asynchronous)", "evidence", 1, .30, True),
                ("GW", "CL1", "response out", "data", 18, .35, True),
                ("BUS", "EVID", "receipt stored (off the critical path)", "evidence", 60, .50, False)]
    if kind == "write":
        return [("CL1", "GW", "request in", "data", 18, .35, True),
                ("GW", "IDP", "validate the token", "control", 11, .40, True),
                ("GW", "REG", "tool, version and digest", "control", 5, .50, True),
                ("GW", "GW", "decide with the local policy bundle", "control", 2, .30, True),
                ("GW", "ACTION", "forward the action call", "data", 6, .30, True),
                ("ACTION", "SIGN", "verify the per-record approval token", "control", 12, .40, True),
                ("ACTION", "ERP", "write through the change interface with an idempotency key", "data", 140, .60, True),
                ("ACTION", "EVID", "receipt written before the answer is returned", "evidence", 22, .40, True),
                ("ACTION", "GW", "result", "data", 6, .30, True),
                ("GW", "CL1", "response out", "data", 18, .35, True)]
    raise ValueError(kind)


def view_sequences() -> dict:
    return {"read": _runtime_hops("read"), "write": _runtime_hops("write")}


def _pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(math.ceil(q * len(xs))) - 1)]


def latency(kind: str = "read", n: int = 20000) -> dict:
    rnd = random.Random(SEED + (1 if kind == "read" else 2))
    hops = [h for h in _runtime_hops(kind) if h[6]]
    tot, ctl, evd = [], [], []
    for _ in range(n):
        t = c = e = 0.0
        for (_s, _d, _w, cls, med, sg, _crit) in hops:
            x = rnd.lognormvariate(math.log(med), sg)
            t += x
            c += x if cls == "control" else 0
            e += x if cls == "evidence" else 0
        tot.append(t); ctl.append(c); evd.append(e)
    r = lambda v: round(v, 1)
    return {"requests": n, "hops_on_critical_path": len(hops),
            "control_hops": sum(1 for h in hops if h[3] == "control"),
            "total_ms": {"p50": r(_pct(tot, .5)), "p95": r(_pct(tot, .95)), "p99": r(_pct(tot, .99))},
            "control_ms": {"p50": r(_pct(ctl, .5)), "p95": r(_pct(ctl, .95)), "p99": r(_pct(ctl, .99))},
            "control_share_of_median": round(_pct(ctl, .5) / _pct(tot, .5), 3),
            "budget_ms": {"total_p95": 2000, "control_p95": 150},
            "within_budget": _pct(tot, .95) <= 2000 and _pct(ctl, .95) <= 150}


DELEGATION = [("CL1", "GW", "A2A message from the reading session; the agent card is read and its signature checked"),
              ("GW", "IDP", "identity of the sending session intersected with the original asker"),
              ("GW", "REG", "the receiving agent's card matches its register entry and version"),
              ("GW", "GW", "Rule of Two checked across the pair of sessions (NL09), not for each alone"),
              ("GW", "CL1", "message delivered to the sending session; task state SUBMITTED then WORKING")]


# ---------------------------------------------------------------- the lineage view
EMITTERS = OrderedDict([
    ("PIPE", {"jobs": "2,400 pipelines", "events_per_day": 6720, "facets": {"schema": "1-2-0", "columnLineage": "1-2-0", "sql": "1-0-0"}}),
    ("LAYER", {"jobs": "definition compile", "events_per_day": 240, "facets": {"schema": "1-2-0", "columnLineage": "1-2-0", "documentation": "1-1-0"}}),
    ("SIGN", {"jobs": "signature", "events_per_day": 36, "facets": {"ownership": "1-0-1", "documentation": "1-1-0"}}),
    ("ACTION", {"jobs": "ERP write", "events_per_day": 640, "facets": {"schema": "1-2-0"}}),
    ("QRE", {"jobs": "rule run", "events_per_day": 520, "facets": {"dataQualityMetrics": "1-0-0"}}),
    ("MDM", {"jobs": "merge", "events_per_day": 18, "facets": {"schema": "1-2-0"}}),
])
HAL_FACET = {"name": "halPlane", "version": "1-0-0", "fields": ["receipt", "enforcement_point", "decision", "policy_bundle"]}
CONSUMERS = OrderedDict([("LIN", {"accepts": OL_SPEC, "facets": {"schema": "1-2-0", "columnLineage": "1-2-0", "sql": "1-0-0",
                                                                  "documentation": "1-1-0", "ownership": "1-0-1",
                                                                  "dataQualityMetrics": "1-0-0", "halPlane": "1-0-0"}}),
                         ("CAT", {"accepts": OL_SPEC, "facets": {"schema": "1-2-0", "documentation": "1-1-0", "ownership": "1-0-1"}}),
                         ("MON", {"accepts": OL_SPEC, "facets": {"halPlane": "1-0-0"}})])


def lineage_pins(producer_spec: str = OL_SPEC, drift: dict | None = None) -> dict:
    """Compare every emitter's declared facet versions with the pin each consumer accepts."""
    mismatches = []
    for e, v in EMITTERS.items():
        facets = dict(v["facets"]); facets.update((drift or {}).get(e, {}))
        for c, cv in CONSUMERS.items():
            if cv["accepts"] != producer_spec:
                mismatches.append((e, c, "spec", producer_spec, cv["accepts"]))
            for f, ver in facets.items():
                if f in cv["facets"] and cv["facets"][f] != ver:
                    mismatches.append((e, c, f, ver, cv["facets"][f]))
    return {"spec_pinned": OL_SPEC, "emitters": len(EMITTERS), "consumers": len(CONSUMERS), "mismatches": len(mismatches),
            "detail": [list(m) for m in mismatches][:6],
            "events_per_day": sum(v["events_per_day"] for v in EMITTERS.values())}


# ---------------------------------------------------------------- recovery and state transitions
STATES = OrderedDict([
    ("definition", {"start": "draft", "transitions": [("draft", "proposed"), ("proposed", "signed"), ("proposed", "draft"),
                                                        ("signed", "in force"), ("in force", "superseded"), ("in force", "revoked"),
                                                        ("superseded", "retired"), ("revoked", "retired")]}),
    ("request", {"start": "received", "transitions": [("received", "served"), ("received", "refused"), ("served", "receipted"),
                                                       ("refused", "receipted"), ("receipted", "reconciled")]}),
    ("delivery", {"start": "pending", "transitions": [("pending", "delivered"), ("pending", "failed"), ("failed", "retrying"),
                                                       ("retrying", "delivered"), ("retrying", "dead-lettered"), ("dead-lettered", "replayed"),
                                                       ("replayed", "delivered")]}),
    ("agent identity", {"start": "registered", "transitions": [("registered", "active"), ("active", "suspended"), ("suspended", "active"),
                                                                ("active", "expired"), ("suspended", "revoked"), ("expired", "revoked"),
                                                                ("expired", "active")]}),
    ("component", {"start": "healthy", "transitions": [("healthy", "degraded"), ("degraded", "healthy"), ("degraded", "down"),
                                                        ("healthy", "down"), ("down", "restoring"), ("restoring", "verifying"),
                                                        ("verifying", "healthy"), ("verifying", "down")]}),
])
# transitions that need a named person or a check: (machine, from, to) -> who
GUARDED = {("definition", "proposed", "signed"): "the definition's owner", ("definition", "signed", "in force"): "the sign gate",
           ("agent identity", "registered", "active"): "the human sponsor", ("agent identity", "expired", "active"): "access review",
           ("component", "verifying", "healthy"): "the restore check"}


def transition_ok(machine: str, a: str, b: str) -> bool:
    return (a, b) in set(STATES[machine]["transitions"])


def states_summary() -> dict:
    out = {}
    for m, v in STATES.items():
        st = {v["start"]} | {x for t in v["transitions"] for x in t}
        reach, fr = {v["start"]}, [v["start"]]
        while fr:
            a = fr.pop()
            for s, d in v["transitions"]:
                if s == a and d not in reach:
                    reach.add(d); fr.append(d)
        out[m] = {"states": len(st), "transitions": len(v["transitions"]), "unreachable": sorted(st - reach),
                  "guarded": sum(1 for g in GUARDED if g[0] == m)}
    return out


# recovery tiers: component -> (tier, RPO minutes target, RTO minutes target)
TIERS = OrderedDict([("GW", ("T1", 0, 15)), ("IDP", ("T1", 0, 15)), ("REG", ("T1", 15, 30)), ("POL", ("T1", 15, 30)),
                     ("LAYER", ("T1", 15, 30)), ("WH", ("T2", 60, 240)), ("SIGN", ("T2", 15, 60)), ("LIN", ("T2", 60, 240)),
                     ("EVID", ("T1", 0, 60)), ("BUS", ("T1", 0, 30)), ("ERP", ("T3", 1440, 480)), ("ACTION", ("T2", 0, 60)),
                     ("CAT", ("T2", 60, 240)), ("QRE", ("T2", 60, 240))])
RECOVERY = {"snapshot_hour": 2, "failure_clock": "14:37", "restore_gb_per_min": 6.0, "replay_events_per_s": 900,
            "bus_retention_days": 7, "evidence_store_gb": 410, "events_per_day": 7800, "verify_minutes": 6,
            "failover_minutes": 12, "exception_expires": "2031-09-30"}


def recovery_drill() -> dict:
    """Lose the evidence store at 14:37, restore the 02:00 snapshot, replay the bus; replay with and without event ids."""
    r = RECOVERY
    since = (14 * 60 + 37 - r["snapshot_hour"] * 60) / 1440
    lost = int(round(r["events_per_day"] * since))
    restore_min = r["evidence_store_gb"] / r["restore_gb_per_min"]
    replay_min = (lost + int(0.04 * lost)) / r["replay_events_per_s"] / 60   # 4% of events are redelivered by the bus
    redelivered = int(0.04 * lost)
    stored_with_ids = lost                                  # idempotent store: duplicates dropped
    stored_without = lost + redelivered
    return {"events_since_snapshot": lost, "hours_since_snapshot": round(since * 24, 2),
            "events_lost_without_bus": lost, "events_lost_with_bus": 0,
            "redelivered_by_bus": redelivered, "stored_with_event_ids": stored_with_ids,
            "stored_without_event_ids": stored_without, "duplicates_without_ids": stored_without - lost,
            "restore_minutes": round(restore_min, 1), "replay_minutes": round(replay_min, 2),
            "rto_minutes_measured": round(restore_min + replay_min + r["verify_minutes"], 1),
            "rto_target": TIERS["EVID"][2], "rpo_target": TIERS["EVID"][1],
            "rto_met_from_snapshot": restore_min + replay_min + r["verify_minutes"] <= TIERS["EVID"][2],
            "rto_with_replica_minutes": round(r["failover_minutes"] + replay_min + r["verify_minutes"], 1),
            "decisions_without_receipt_after": reconcile(seed_offset=9)["after_replay"]["decisions_without_receipt"]}


# ---------------------------------------------------------------- the low-level design
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"   # Crockford base 32 (no I, L, O, U)
PREFIX = OrderedDict([("REQ", "request"), ("DEC", "decision"), ("RCP", "receipt"), ("DEF", "definition version"),
                      ("AGT", "agent identity"), ("TLS", "tool registration"), ("ACT", "action")])


def check_char(body: str) -> str:
    """Luhn mod 32 over the Crockford alphabet."""
    n, total, factor = len(ALPHABET), 0, 2
    for ch in reversed(body):
        add = factor * ALPHABET.index(ch)
        add = add // n + add % n
        total += add
        factor = 1 if factor == 2 else 2
    return ALPHABET[(n - total % n) % n]


def make_id(prefix: str, rnd: random.Random) -> str:
    body = "".join(rnd.choice(ALPHABET) for _ in range(10))
    return f"{prefix}-{body}{check_char(body)}"


def id_valid(s: str) -> bool:
    try:
        p, rest = s.split("-")
        return p in PREFIX and len(rest) == 11 and all(c in ALPHABET for c in rest) and check_char(rest[:-1]) == rest[-1]
    except ValueError:
        return False


def id_check_stats(n: int = 400) -> dict:
    rnd = random.Random(SEED + 6)
    subs = swaps = sub_caught = swap_caught = 0
    seen = set()
    for _ in range(n):
        s = make_id("DEC", rnd); seen.add(s)
        body = s.split("-")[1]
        for i in range(len(body)):
            for ch in ALPHABET:
                if ch == body[i]:
                    continue
                subs += 1
                sub_caught += not id_valid("DEC-" + body[:i] + ch + body[i + 1:])
        for i in range(len(body) - 1):
            if body[i] == body[i + 1]:
                continue
            swaps += 1
            t = body[:i] + body[i + 1] + body[i] + body[i + 2:]
            swap_caught += not id_valid("DEC-" + t)
    return {"ids": n, "collisions": n - len(seen), "single_character_errors": subs, "single_caught": sub_caught,
            "adjacent_swaps": swaps, "swaps_caught": swap_caught, "id_length": 15}


# event schemas: type -> (version, required fields with types, producer, consumers)
SCHEMAS = OrderedDict([
    ("request.decided", ("1.3.0", {"id": str, "ts": str, "actor": str, "asker": str, "tool": str, "enforcement_point": str, "decision": str, "rule": str},
                         "GW", ["EVID", "MON"])),
    ("action.executed", ("1.1.0", {"id": str, "ts": str, "actor": str, "asker": str, "record": str, "approval": str, "idempotency_key": str, "outcome": str},
                         "ACTION", ["EVID", "MON", "LIN"])),
    ("definition.signed", ("1.0.2", {"id": str, "ts": str, "definition": str, "version": str, "owner": str, "signature": str},
                           "SIGN", ["EVID", "LAYER", "CAT"])),
    ("receipt.issued", ("1.0.0", {"id": str, "ts": str, "event": str, "chain": str, "prev": str, "point": str},
                        "BUS", ["EVID"])),
    ("lineage.run", ("2-0-2", {"eventType": str, "eventTime": str, "run": dict, "job": dict, "producer": str, "schemaURL": str},
                     "PIPE", ["LIN", "CAT", "MON"])),
])


def validate(event: dict, etype: str) -> list:
    errs = []
    ver, req, *_ = SCHEMAS[etype]
    for f, t in req.items():
        if f not in event:
            errs.append(f"missing {f}")
        elif not isinstance(event[f], t):
            errs.append(f"{f} is not {t.__name__}")
    return errs


def breaking(old: dict, new: dict) -> bool:
    """A change is breaking if a field is removed, renamed or retyped. A new field is added as optional: a minor change."""
    return any(f not in new or new[f] is not t for f, t in old.items())


def version_bump(old: dict, new: dict, ver: str) -> str:
    a, b, c = (int(x) for x in ver.split("."))
    if breaking(old, new):
        return f"{a + 1}.0.0"
    if set(new) != set(old):
        return f"{a}.{b + 1}.0"
    return f"{a}.{b}.{c + 1}"


# permission matrix: role -> entity -> actions
ROLES = OrderedDict([("agent", "an agent under its own identity intersected with the asker"), ("steward", "a person reviewing for an owner"),
                     ("owner", "the accountable executive for a definition or asset"), ("auditor", "internal audit, read only"),
                     ("platform", "the platform engineers who operate components"), ("sponsor", "the human sponsor of an agent identity")])
PERMS = OrderedDict([
    ("definition", {"agent": ["propose"], "steward": ["propose", "review"], "owner": ["sign", "revoke"], "auditor": ["read"], "platform": ["publish"], "sponsor": ["read"]}),
    ("record", {"agent": ["propose"], "steward": ["approve"], "owner": ["read"], "auditor": ["read"], "platform": [], "sponsor": []}),
    ("agent identity", {"agent": [], "steward": [], "owner": ["read"], "auditor": ["read"], "platform": ["issue"], "sponsor": ["register", "suspend", "revoke"]}),
    ("tool registration", {"agent": [], "steward": [], "owner": ["approve"], "auditor": ["read"], "platform": ["register"], "sponsor": ["read"]}),
    ("policy bundle", {"agent": [], "steward": [], "owner": ["approve"], "auditor": ["read"], "platform": ["publish"], "sponsor": []}),
    ("receipt", {"agent": [], "steward": ["read"], "owner": ["read"], "auditor": ["read"], "platform": ["append"], "sponsor": []}),
])
SEPARATION = [("definition", "propose", "sign"), ("record", "propose", "approve"), ("tool registration", "register", "approve"),
              ("policy bundle", "publish", "approve")]


def permission_audit() -> dict:
    viol, auditor_writes = [], []
    for ent, by in PERMS.items():
        for role, acts in by.items():
            if role == "auditor" and any(a != "read" for a in acts):
                auditor_writes.append((ent, role))
            for ent2, a, b in SEPARATION:
                if ent2 == ent and a in acts and b in acts:
                    viol.append((ent, role, a, b))
    cells = sum(len(v) for v in PERMS.values())
    allowed = sum(len(a) for v in PERMS.values() for a in v.values())
    return {"roles": len(ROLES), "entities": len(PERMS), "cells": cells, "actions_granted": allowed,
            "separation_rules": len(SEPARATION), "violations": [list(v) for v in viol], "auditor_writes": len(auditor_writes)}


# idempotency, retries, receipts, reconciliation: stated inputs
LOAD = {"gateway_calls_per_day": 6200, "writes_per_day": 640, "days": 30, "p_response_lost": 0.012, "max_attempts": 3,
        "buggy_callers": 3, "key_ttl_hours": 24}


def idempotency(with_keys: bool = True) -> dict:
    rnd = random.Random(SEED + 7)
    writes = LOAD["writes_per_day"] * LOAD["days"]
    committed = dup = retries = 0
    for _ in range(writes):
        committed += 1
        attempts = 1
        while rnd.random() < LOAD["p_response_lost"] and attempts < LOAD["max_attempts"]:
            attempts += 1; retries += 1
            if not with_keys:
                committed += 1; dup += 1
    mismatched = LOAD["buggy_callers"] if with_keys else 0
    return {"with_keys": with_keys, "intended_writes": writes, "writes_committed": committed, "duplicate_writes": dup,
            "retries": retries, "key_reuse_with_different_payload_refused": mismatched}


RETRY = {"baseline_rps": 8.0, "capacity_rps": 14.0, "slow_capacity_rps": 6.0, "slow_from_s": 300, "slow_to_s": 600, "duration_s": 900,
         "max_attempts": 3, "base_delay_s": 0.2, "cap_delay_s": 5.0, "step_s": 0.1}


def _poisson_step(rnd, lam):
    k, p, L = 0, 1.0, math.exp(-lam)
    while True:
        p *= rnd.random()
        if p <= L:
            return k
        k += 1


def retry_storm(jitter: bool, budget: bool = False) -> dict:
    """A five-minute warehouse slowdown. The service admits only what its capacity allows in each 0.1 s step; the rest
    fail and are retried (at most three attempts) at once, or after exponential backoff with full jitter."""
    r = RETRY
    rnd = random.Random(SEED + 8)
    st = r["step_s"]
    n = int(r["duration_s"] / st)
    due = [[] for _ in range(n + 100)]
    per_s = [0] * (r["duration_s"] + 2)
    attempts = gave_up = requests = 0
    tokens = 10.0
    for i in range(n):
        t = i * st
        arrivals = [1] * _poisson_step(rnd, r["baseline_rps"] * st)
        requests += len(arrivals)
        tokens = min(10.0, tokens + 0.1 * len(arrivals))
        batch = arrivals + due[i]
        attempts += len(batch)
        per_s[int(t)] += len(batch)
        cap_rps = r["slow_capacity_rps"] if r["slow_from_s"] <= t < r["slow_to_s"] else r["capacity_rps"]
        room = cap_rps * st
        admit = int(room) + (1 if rnd.random() < room - int(room) else 0)
        rnd.shuffle(batch)
        for a in batch[admit:]:
            if a >= r["max_attempts"] or (budget and tokens < 1):
                gave_up += 1
                continue
            if budget:
                tokens -= 1
            delay = rnd.uniform(0, min(r["cap_delay_s"], r["base_delay_s"] * 2 ** a)) if jitter else 0.0
            due[min(n + 99, i + 1 + int(delay / st))].append(a + 1)
    peak = max(per_s[:r["duration_s"]])
    return {"jitter": jitter, "retry_budget": budget, "requests": requests, "attempts": attempts, "attempts_per_request": round(attempts / requests, 2),
            "peak_attempts_per_s": peak, "peak_multiple_of_baseline": round(peak / r["baseline_rps"], 2),
            "requests_that_exhausted_three_attempts": gave_up, "share_failed_to_caller": round(gave_up / requests, 4)}


def _chain(events: list) -> list:
    prev, out = "0" * 8, []
    for e in events:
        h = hashlib.sha256((prev + json.dumps(e, sort_keys=True)).encode()).hexdigest()[:8]
        out.append({"event": e["id"], "prev": prev, "chain": h}); prev = h
    return out


def verify_chain(events: list, receipts: list) -> int:
    """Return the index of the first receipt that does not match, or -1."""
    prev = "0" * 8
    for i, (e, r) in enumerate(zip(events, receipts)):
        h = hashlib.sha256((prev + json.dumps(e, sort_keys=True)).encode()).hexdigest()[:8]
        if r["prev"] != prev or r["chain"] != h:
            return i
        prev = r["chain"]
    return -1


def receipts_demo(tamper_at: int | None = None, n: int = 2000) -> dict:
    rnd = random.Random(SEED + 10)
    events = [{"id": make_id("DEC", rnd), "ts": i, "point": rnd.choice(list(nl.ENFORCEMENT)), "decision": rnd.choice(["served", "refused"])} for i in range(n)]
    rc = _chain(events)
    if tamper_at is not None:
        events[tamper_at] = dict(events[tamper_at], decision="served" if events[tamper_at]["decision"] == "refused" else "refused")
    return {"decisions": n, "chain_ok": verify_chain(events, rc) == -1, "first_bad": verify_chain(events, rc)}


def reconcile(seed_offset: int = 0) -> dict:
    """One working day: decisions at the ten points against receipts in the evidence store; a bus outage drops some."""
    rnd = random.Random(SEED + 11 + seed_offset)
    n = LOAD["gateway_calls_per_day"] + LOAD["writes_per_day"]
    decisions = {i: rnd.choice(list(nl.ENFORCEMENT)) for i in range(n)}
    outage_start, outage_min = 10 * 60 + 12, 11
    dropped = [i for i in decisions if outage_start <= (i * 1440 / n) < outage_start + outage_min and rnd.random() < 0.7]
    adapter_late = [i for i, p in decisions.items() if p in ("IDP", "WH", "ENV") and rnd.random() < 0.004]
    missing = set(dropped) | set(adapter_late)
    orphan_receipts = 2                                  # receipts for decisions nobody logged (a retried key)
    return {"decisions": n, "receipts": n - len(missing) + orphan_receipts, "decisions_without_receipt": len(missing),
            "dropped_in_outage": len(dropped), "adapter_late": len(set(adapter_late) - set(dropped)),
            "receipts_without_decision": orphan_receipts,
            "after_replay": {"decisions_without_receipt": 0, "receipts_without_decision": orphan_receipts},
            "outage_minutes": outage_min,
            "share_missing": round(len(missing) / n, 4)}


# capacity and cost: stated inputs, not quotes
SIZES = {"request.decided": 1100, "action.executed": 1600, "definition.signed": 900, "receipt.issued": 400, "lineage.run": 3200}
DAILY = {"request.decided": LOAD["gateway_calls_per_day"], "action.executed": LOAD["writes_per_day"], "definition.signed": 36,
         "receipt.issued": LOAD["gateway_calls_per_day"] + LOAD["writes_per_day"] + 36, "lineage.run": 8174}
PRICES = {"storage_gb_month": 0.03, "per_million_events": 2.0, "bus_broker_month": 900.0, "gateway_instance_month": 1100.0,
          "retention_years": 7}


def capacity() -> dict:
    per_day = {k: DAILY[k] * SIZES[k] for k in SIZES}
    gb_day = sum(per_day.values()) / 1e9
    gb_year = gb_day * 365
    stored = gb_year * PRICES["retention_years"]
    events_day = sum(DAILY.values())
    storage_cost = stored * PRICES["storage_gb_month"] * 12 / 2    # average half-full over the retention years, a year of billing
    stream_cost = events_day * 365 / 1e6 * PRICES["per_million_events"]
    brokers = len(C["BUS"][5]) * PRICES["bus_broker_month"] * 12
    gws = len(C["GW"][5]) * PRICES["gateway_instance_month"] * 12
    return {"events_per_day": events_day, "gb_per_day": round(gb_day, 3), "gb_per_year": round(gb_year, 1),
            "gb_held_at_retention": round(stored, 0), "retention_years": PRICES["retention_years"],
            "annual_cost_usd": {"storage": round(storage_cost), "events": round(stream_cost), "bus_brokers": round(brokers), "gateway_instances": round(gws)},
            "annual_cost_total_usd": round(storage_cost + stream_cost + brokers + gws), "by_event_gb_per_day": {k: round(v / 1e9, 4) for k, v in per_day.items()}}


# ---------------------------------------------------------------- blast radius, zone loss and the consistency check
CONTROL_DEPS = {"GW": ["IDP", "REG"], "LAYER": ["SIGN", "QRE"], "ACTION": ["SIGN", "EVID"]}


def required(pid: str) -> list:
    """The components a path needs to be refused or served: its route plus the control calls each one makes."""
    chain = route(pid)
    out = list(chain)
    for c in chain:
        out += [d for d in CONTROL_DEPS.get(c, []) if d not in out]
    return out


def blast_radius() -> dict:
    cnt = Counter()
    for pid in nl.PATHS:
        for c in set(required(pid)):
            cnt[c] += 1
    return {k: cnt[k] for k in C if cnt[k]}


def zone_loss(zone: str, plan: bool) -> dict:
    inst = instances(plan)
    down = lambda c: bool(inst[c]) and all(z == zone for z in inst[c])   # has instances, all in the lost zone
    bad = [pid for pid in nl.PATHS if any(down(c) for c in required(pid))]
    return {"zone": zone, "plan": plan, "paths_unavailable": len(bad), "paths": len(nl.PATHS), "path_ids": bad}


def single_instance(plan: bool = False) -> list:
    inst = instances(plan)
    return [c for c in C if len(inst[c]) == 1 and C[c][1] != "surface" and c != "PROV"]


def _reaches(edges: set, start: str, goal: str) -> bool:
    seen, fr = {start}, [start]
    while fr:
        a = fr.pop()
        if a == goal:
            return True
        for s, d in edges:
            if s == a and d not in seen:
                seen.add(d); fr.append(d)
    return False


def check_views(views: dict | None = None) -> dict:
    """The consistency check. Each finding is a rule and the thing that broke it."""
    v = views or build_views()
    f = []
    hld, dep, seq = v["hld"], v["deployment"], v["sequences"]
    edges = {tuple(e) for e in hld["edges"]}
    comps = set(hld["components"])
    for c in sorted(comps):
        if c != "ENV" and not dep["instances"].get(c):
            f.append(("C1", f"{c} is in the high-level design but not placed in a zone"))
    for c in dep["instances"]:
        if c not in comps:
            f.append(("C1", f"{c} is placed in a zone but not in the high-level design"))
    for k, hops in seq.items():
        for h in hops:
            s, d = h[0], h[1]
            if s != d and (s, d) not in edges and (d, s) not in edges:
                f.append(("C2", f"sequence '{k}' hop {s} to {d} is not an edge in the high-level design"))
    for p in nl.ENFORCEMENT:
        if p not in hld["enforcement_points"]:
            f.append(("C3", f"enforcement point {p} is missing from the high-level design"))
    for k, hops in seq.items():       # a sequence that touches the gateway must show the registry and identity checks
        pairs = {(h[0], h[1]) for h in hops}
        if ("GW", "ACTION") in pairs or ("GW", "LAYER") in pairs:
            for need in ("IDP", "REG"):
                if ("GW", need) not in pairs:
                    f.append(("C2", f"sequence '{k}' omits the gateway's call to {need}"))
    for pid in nl.PATHS:
        chain = route(pid)
        for a, b in zip(chain, chain[1:]):
            if (a, b) not in edges:
                f.append(("C6", f"path {pid} needs {a} to {b}, which is not an edge"))
    for c in sorted(comps):
        if C[c][6] and c not in TIERS and c != "POL" and c != "BUS":
            f.append(("C5", f"{c} holds state but has no recovery tier"))
    for p, c in hld["enforcement_points"].items():
        if c in comps and not _reaches(edges, c, "EVID"):
            f.append(("C7", f"enforcement point {p} has no path to the evidence store"))
    lp = lineage_pins()
    if lp["mismatches"]:
        f.append(("C4", f"{lp['mismatches']} emitter and consumer facet versions disagree with the pin"))
    return {"findings": len(f), "detail": [list(x) for x in f]}


def build_views() -> dict:
    return {"hld": view_hld(), "deployment": view_deployment(True), "sequences": {k: [list(h) for h in v] for k, v in view_sequences().items()}}


# ---------------------------------------------------------------- the first generation, gate, scoreboard
FIRST_FINDINGS = [
    ("C1", "the merge review screen was placed in the Milwaukee data centre in the deployment sketch; it runs in region A"),
    ("C2", "the read sequence went from the gateway to the semantic layer without the registry check Chapter 39 requires"),
    ("C3", "enforcement point WH was missing from the first high-level design: the row and column policies had been drawn inside the semantic layer"),
    ("C6", "the lineage store had no inbound edge from the event bus, only from the catalogue"),
    ("C5", "the evidence store held state and had no recovery tier"),
    ("C2", "the write sequence omitted the synchronous receipt"),
    ("C1", "the warehouse had one instance in the deployment sketch and two in the high-level design"),
]


def gate() -> dict:
    d = recovery_drill()
    return {"entry": 30, "kind": "Design gate", "result": "pass with one condition", "date": GATE_DATE.isoformat(),
            "weekday": GATE_DATE.strftime("%a"), "standard": STANDARD,
            "checks": ["one model, five generated views; the consistency check passes with 0 findings",
                       "all ten enforcement points on the high-level design, each with an owner and a receipt path",
                       "every action path carries an idempotency key and a synchronous receipt; every read path an asynchronous receipt with reconciliation",
                       "the recovery drill restores the evidence store with 0 events lost and inside its tier's recovery time"],
            "checks_passed": 3, "checks_total": 4,
            "condition": {"what": "evidence store replica in region B", "owner": "Ravi Sundaram", "expires": RECOVERY["exception_expires"],
                          "measured_minutes": d["rto_minutes_measured"], "target_minutes": d["rto_target"]},
            "accountable_executive": "Carl Henriksen", "platform_owner": "Ravi Sundaram"}


def scoreboard() -> dict:
    return {"falls_recorded": 5, "gate_register_entries": 30, "gate_30": f"Design gate, {STANDARD}, Thu 29 May 2031",
            "diagrams_before": drawings_census()["diagrams"], "models_after": 1, "views_generated": 5,
            "findings_first_generation": len(FIRST_FINDINGS), "findings_now": check_views()["findings"],
            "enforcement_points_on_the_plane": f"{len(PEP)} of {len(nl.ENFORCEMENT)}",
            "copilot": "no decision recorded", "production_pack": "held under P-RED, C1 to C3 carried"}


def timeline() -> list:
    ev = [(nl.OPS_REVIEW, "Carl's operations review asks where the ten enforcement points live (Chapter 44)"),
          (nl.GATE, "Gate register entry 29 (Build gate)"),
          (DRAWINGS_ASKED, "Elena asks Hannah Voss and Tomás Ortega for every diagram that shows any enforcement point"),
          (DRAWINGS_COUNTED, "Diagrams counted: 31 in 9 places"),
          (WORKSHOP, "Workshop: one model of the plane; 23 components; five zones"),
          (FIRST_VIEWS, "First generated views; the consistency check finds 7 problems"),
          (LLD_REVIEW, "Low-level design review: identifiers, events, permissions, receipts"),
          (DRILL, "Recovery drill in a copy: the evidence store is lost and rebuilt"),
          (GATE_DATE, "Gate register entry 30 (Design gate)"),
          (COPPERFIELD, "Copperfield: one page, three views"),
          (SIGNED, f"{STANDARD} signed")]
    return [{"date": d.isoformat(), "weekday": d.strftime("%a"), "event": e} for d, e in ev]


DETAILS = {"drawings_asked_of": "Hannah Voss and Tomás Ortega", "workshop_people": "Ravi Sundaram, Hannah Voss, Neil Hartmann, Walt Brubaker, Tomás Ortega, Priya Raman",
           "lld_reviewers": "Ravi Sundaram, Neil Hartmann, Ingrid Solberg and Patrick Mulcahy's audit team",
           "signers": "Ravi Sundaram, Neil Hartmann, Hannah Voss, Walt Brubaker, Elena Vasquez and Ingrid Solberg",
           "gate_accountable": "Carl Henriksen", "ops_question": "where do the ten live and who can see all ten at once"}


# ---------------------------------------------------------------- Copperfield
def copperfield() -> dict:
    parts = [("Where the data lives", "the ERP, the borrowing-base workbook, the payroll system"),
             ("What the assistant can touch", "ERP reports and the shared drive; no write, no email"),
             ("How it comes back", "restore the workbook from last night's copy and the ERP from the supplier's backup")]
    return {"date": COPPERFIELD.isoformat(), "weekday": COPPERFIELD.strftime("%a"), "views": len(parts), "components": 5,
            "restore_test_minutes": 25, "signed_by": "Paul Brenner", "kept_by": "Marta Kowalczyk", "page": [list(p) for p in parts]}


# ---------------------------------------------------------------- injections
def inject_view_drift() -> dict:
    v = build_views()
    v["sequences"]["read"] = [h for h in v["sequences"]["read"] if h[1] != "REG"]       # hand-edited sequence drops the registry
    v["sequences"]["read"].append(["GW", "PROV2", "call a model", "data", 5, .3, True])
    v["deployment"]["instances"]["MDM"] = []                                                # hand-edited deployment loses a component
    r = check_views(v)
    return {"findings": r["findings"], "detail": r["detail"], "gate_check": "fails: a view edited by hand no longer agrees with the model"}


def inject_retry_without_idempotency() -> dict:
    a, b = idempotency(True), idempotency(False)
    return {"intended_writes": a["intended_writes"], "duplicate_writes_without_keys": b["duplicate_writes"],
            "duplicate_writes_with_keys": a["duplicate_writes"], "retries": b["retries"],
            "gate_check": "fails: a retry that can write twice is not safe on an action path"}


def inject_breaking_event_change() -> dict:
    old = {f: t for f, t in SCHEMAS["request.decided"][1].items()}
    new = {("verdict" if f == "decision" else f): t for f, t in old.items()}
    rnd = random.Random(SEED + 12)
    n = DAILY["request.decided"]
    evs = [{"id": make_id("DEC", rnd), "ts": "t", "actor": "a", "asker": "b", "tool": "t", "enforcement_point": "GW", "verdict": "refused", "rule": "NL07"} for _ in range(n)]
    rejected = sum(1 for e in evs if validate(e, "request.decided"))
    counted_by_line = n - rejected                                      # the monthly line counts valid decisions only
    return {"events_in_a_day": n, "rejected_by_consumers": rejected, "counted_by_the_monthly_line": counted_by_line,
            "line_reads": 0 if counted_by_line == 0 else counted_by_line, "version_bump_required": version_bump(old, new, "1.3.0"),
            "gate_check": "fails: a rename without a major version makes every refusal vanish from the line, and the line reads zero"}


def injections() -> dict:
    return {"view-drift": inject_view_drift(), "retry-without-idempotency": inject_retry_without_idempotency(),
            "breaking-event-change": inject_breaking_event_change()}


# ---------------------------------------------------------------- the run
def run_chapter() -> dict:
    ids = id_check_stats()
    return {"seed": SEED, "standard": STANDARD, "components": len(C), "edges": len(EDGES),
            "planes": {p: sum(1 for v in C.values() if v[1] == p) for p in PLANES},
            "enforcement_points": {p: PEP[p] for p in nl.ENFORCEMENT}, "bundle_fed": BUNDLE_FED, "adapter_fed": ADAPTER_FED,
            "drawings": drawings_census(), "consistency": check_views(), "first_findings": [list(x) for x in FIRST_FINDINGS],
            "blast_radius": blast_radius(), "zone_loss": [zone_loss("ca", False), zone_loss("ca", True), zone_loss("dc", False), zone_loss("dc", True)],
            "latency_read": latency("read"), "latency_write": latency("write"), "delegation_hops": len(DELEGATION),
            "lineage": lineage_pins(), "states": states_summary(), "recovery_drill": recovery_drill(),
            "ids": ids, "permissions": permission_audit(), "idempotency": [idempotency(True), idempotency(False)],
            "retry": [retry_storm(False), retry_storm(True), retry_storm(True, True)], "receipts": [receipts_demo(), receipts_demo(tamper_at=1337)],
            "reconcile": reconcile(), "capacity": capacity(), "copperfield": copperfield(), "gate": gate(),
            "scoreboard": scoreboard(), "details": DETAILS}


def report_markdown() -> str:
    d = drawings_census()
    L = [f"# Governance plane {STANDARD} (halden-kit ch45, Worked scenario)", "", f"Seed {SEED}. No language model is called.", "",
         "| Id | Component | Plane | Owner | Enforcement point | Zones now | Zones in plan |", "|---|---|---|---|---|---|---|"]
    for k, v in C.items():
        L.append(f"| {k} | {v[0]} | {v[1]} | {v[2]} | {v[3] or '-'} | {', '.join(v[4]) or '-'} | {', '.join(v[5]) or '-'} |")
    L += ["", f"- Components {len(C)}, edges {len(EDGES)}; diagrams before {d['diagrams']}; consistency findings now {check_views()['findings']}.", ""]
    return "\n".join(L) + "\n"


def log_csv() -> str:
    L = ["component,name,plane,owner,enforcement_point,zones_now,zones_plan,tier,rpo_min,rto_min,paths_on_route"]
    br = blast_radius()
    for k, v in C.items():
        t = TIERS.get(k, ("", "", ""))
        L.append(f"{k},{v[0].replace(',', ';')},{v[1]},{v[2]},{v[3]},{'|'.join(v[4])},{'|'.join(v[5])},{t[0]},{t[1]},{t[2]},{br.get(k, 0)}")
    return "\n".join(L) + "\n"
