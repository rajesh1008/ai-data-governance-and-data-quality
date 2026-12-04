"""Chapter 26: how much of this is AI? Every step of the four arcs classified, the deterministic share computed, the
routing distribution of each arc's items, the cost of an item by route, and the kill switch.

Chapter 25 showed that most of the harvester is not a model. This module turns that into a count.

* ``KINDS`` and ``kind_of``  the five kinds of step (lookup, rule, retrieval, extraction, judgement) and the four questions
                             that decide which kind a step is; the taxonomy is closed
* ``STEPS``                  the step list of each arc. The harvester's list names, for every step, the function or constant
                             in ``haldenkit.harvester`` that performs it in the kit (the drafter's steps are a model's role,
                             played in the kit by the deterministic stand-in, and are counted as the model steps they stand in for)
* ``share``                  the deterministic share of an arc: steps that are lookups or rules, over all steps
* ``paths`` and ``routing``  each arc's items, the path of steps each item takes, and the route the path implies:
                             deterministic, retrieval plus template, model with review, or refused
* ``cost``                   minutes of a person's time and model calls per item, by route (stated assumptions, no prices)
* ``kill_switch``            the model steps off: deterministic and retrieval routes run unchanged; model routes queue for a
                             person (harvester, quality agents) or are refused (semantic layer, data assistant)
* ``copperfield``            the cut for a small site: which arcs are worth a model step at all
* ``inject_*``               three failure injections (count-the-stand-in, retrieval-as-rule, blunt-switch)

Halden and Copperfield are Worked scenarios. The harvester's items come from ``haldenkit.harvester`` (seed 20261053); the
other three arcs' item logs are generated here from seed 20261054 with stated volumes. No language model is called.
"""
from __future__ import annotations

import csv
import io
import random
from collections import Counter, OrderedDict

from . import harvester as hv

SEED = 20261054
KINDS = ("lookup", "rule", "retrieval", "extraction", "judgement")
DETERMINISTIC = ("lookup", "rule")
ROUTES = ("deterministic", "retrieval plus template", "model with review", "refused")
ARCS = OrderedDict([("HV", "the harvester"), ("SL", "the governed semantic layer"), ("QA", "the quality agents"), ("DA", "the data assistant")])
SIGNATURE = {"HV": 66, "SL": 88, "QA": 59, "DA": 35}   # the frame of the figure; the test checks the code reproduces them


# ---------------------------------------------------------------------------
# The taxonomy: four questions, asked in order
# ---------------------------------------------------------------------------
QUESTIONS = (
    ("Q1", "Does the step return a value already stored, found by an exact key, with nothing computed?", "lookup"),
    ("Q2", "Could someone write the expected output for every possible input from a written specification, before seeing the input, and would two careful people write the same output?", "rule"),
    ("Q3", "Is the output a ranked list of candidates taken from a collection, for something else to choose from?", "retrieval"),
    ("Q4", "Does the step turn unstructured text into fields whose values are stated in that text?", "extraction"),
)


def kind_of(q1: bool, q2: bool, q3: bool, q4: bool) -> str:
    """The first question answered yes decides the kind; four noes make a judgement."""
    for ans, (_, _, kind) in zip((q1, q2, q3, q4), QUESTIONS):
        if ans:
            return kind
    return "judgement"


# ---------------------------------------------------------------------------
# The step lists. Each step: id, what it does, kind, where it lives, model (True when it needs a model call to run),
# refuses (True when the step ends an item's path with a refusal or a referral to a person)
# ---------------------------------------------------------------------------
def _s(sid, name, kind, impl, model=False, refuses=False):
    return {"id": sid, "name": name, "kind": kind, "impl": impl, "model": model, "refuses": refuses}


STEPS = {
    "HV": (
        _s("HV01", "select the tables read by A1, A3 and A5", "rule", "batch"),
        _s("HV02", "refuse tables that fail the enrichment checks (no owner, sensitive, legacy)", "rule", "REFUSED_AT_ENRICHMENT", refuses=True),
        _s("HV03", "read the column list from the catalogue export", "lookup", "batch"),
        _s("HV04", "read the grain keys from the parsed GROUP BY", "lookup", "TABLES"),
        _s("HV05", "write the grain sentence from the parsed keys", "rule", "review_queue"),
        _s("HV06", "decide which evidence a column may use (no profile of a sensitive column)", "rule", "evidence_for"),
        _s("HV07", "read the evidence: profile counts, parser source, approved definition", "lookup", "evidence_for"),
        _s("HV08", "expand abbreviations from the dictionary", "lookup", "expand"),
        _s("HV09", "assemble a template description, one sourced sentence per fact", "rule", "text_of"),
        _s("HV10", "strip clauses that cite no evidence", "rule", "check_draft"),
        _s("HV11", "refuse a draft that only restates the name", "rule", "restates_name", refuses=True),
        _s("HV12", "refer an item with nothing but its name, or a table whose grain the parser cannot read", "rule", "check_draft", refuses=True),
        _s("HV13", "order the queue table by table within each steward's budget", "rule", "review_queue"),
        _s("HV14", "count coverage on approved descriptions only", "rule", "queue_summary"),
        _s("HV15", "list the outside assets and their fields from the query log and BI metadata", "lookup", "OUTSIDE"),
        _s("HV16", "match a run trace that names the source", "lookup", "decide_edge"),
        _s("HV17", "confirm or reject an edge on code or a trace that names its source", "rule", "decide_edge"),
        _s("HV18", "hold an edge with name and values only as awaiting trace", "rule", "decide_edge"),
        _s("HV19", "keep inferred edges in their own store, out of every coverage figure", "rule", "scoreboard"),
        _s("HV20", "choose the sense of a name the dictionary gives more than one meaning", "judgement", "DICT_MEANING", model=True),
        _s("HV21", "compose a column description a reader can use from the sourced clauses", "judgement", "draft_column", model=True),
        _s("HV22", "extract the meaning-bearing clause from an approved definition's text", "extraction", "draft_column", model=True),
        _s("HV23", "explain what a column's codes mean when no reference table labels them", "judgement", "draft_column", model=True),
        _s("HV24", "write what a table is for, beyond its grain", "judgement", "review_queue", model=True),
        _s("HV25", "extract the source column named in a BI model's definition text", "extraction", "propose_edges", model=True),
        _s("HV26", "extract a spreadsheet's field list from its header rows", "extraction", "OUTSIDE", model=True),
        _s("HV27", "rank candidate source columns by name similarity", "retrieval", "similarity"),
        _s("HV28", "compare the value profiles of a field and a candidate", "retrieval", "propose_edges"),
        _s("HV29", "retrieve the approved description of the same join key in another table", "retrieval", "queue_summary"),
    ),
    "SL": (
        _s("SL01", "identify the caller and its entitlements", "lookup", "entitlements"),
        _s("SL02", "refuse a concept the caller is not entitled to (HR, pricing)", "rule", "entitlements", refuses=True),
        _s("SL03", "resolve a concept by its identifier", "lookup", "semantic model"),
        _s("SL04", "resolve a phrase that is on the concept's approved synonym list", "lookup", "synonyms"),
        _s("SL05", "read the approved definition and its version", "lookup", "definitions"),
        _s("SL06", "apply the grain and time logic of the definition", "rule", "semantic model"),
        _s("SL07", "compile the request to SQL", "rule", "compiler"),
        _s("SL08", "read the quality status of the concept", "lookup", "quality status"),
        _s("SL09", "apply the status rule: answer, caveat or decline the held records", "rule", "STATUS_RULES"),
        _s("SL10", "read the freshness of the scope", "lookup", "freshness"),
        _s("SL11", "refuse when the scope is older than the consumer's limit", "rule", "freshness", refuses=True),
        _s("SL12", "execute the compiled query", "rule", "warehouse"),
        _s("SL13", "attach the definition id, the version and the lineage reference", "lookup", "lineage"),
        _s("SL14", "format the answer from a template with units and period", "rule", "templates"),
        _s("SL15", "log the request, the compiled SQL and the answer", "rule", "query log"),
        _s("SL16", "refuse a direct query to a base table", "rule", "routing", refuses=True),
        _s("SL17", "check a filter value against the dimension's allowed values", "rule", "dimensions"),
        _s("SL18", "read the caller's default plant and period", "lookup", "profiles"),
        _s("SL19", "reject a request that names a measure at a grain it does not have", "rule", "semantic model", refuses=True),
        _s("SL20", "cap the rows returned to an agent", "rule", "limits"),
        _s("SL21", "record the consumer against the concept for notices", "rule", "consumers"),
        _s("SL22", "return the answer with its quality status in the same response", "rule", "response"),
        _s("SL23", "rank candidate concepts for a phrase that is not on any synonym list", "retrieval", "synonym search"),
        _s("SL24", "extract the filters and the period from a request written in words", "extraction", "phrase parser", model=True),
        _s("SL25", "map a phrase with no synonym match to one concept", "judgement", "phrase mapper", model=True),
    ),
    "QA": (
        _s("QA01", "run the load contract on arrival", "rule", "load contract"),
        _s("QA02", "run the owners' tolerances per field", "rule", "HAL-DQS-001"),
        _s("QA03", "check freshness against the SLA", "rule", "freshness"),
        _s("QA04", "look up the owner and the signed reaction", "lookup", "register"),
        _s("QA05", "look up the consumers in the register, the lineage graph and the query log", "lookup", "consumers"),
        _s("QA06", "suppress a planned change inside its silence", "rule", "silences"),
        _s("QA07", "order alerts by lineage: a consequence joins its cause's notice", "rule", "lineage"),
        _s("QA08", "merge repeats of an open incident and group by table and day", "rule", "incidents"),
        _s("QA09", "retrieve past findings on the table and the reasons they were dismissed", "retrieval", "dismissals"),
        _s("QA10", "hold the named records and flip the quality status", "rule", "quarantine"),
        _s("QA11", "read the archive record for a proposed value by key", "lookup", "archive"),
        _s("QA12", "store the before-image and bind each approval to the proposal's hash", "rule", "repair contract"),
        _s("QA13", "verify against a total the repair did not produce", "rule", "verification"),
        _s("QA14", "score a load against its seasonal baseline with a trained detector", "judgement", "detector", model=True),
        _s("QA15", "suggest whether a monitor finding is a fault, a planned change or noise", "judgement", "triage hint", model=True),
        _s("QA16", "suggest a rule an owner could sign from a pattern of findings", "judgement", "rule suggester", model=True),
        _s("QA17", "retrieve candidate duplicate supplier records", "retrieval", "blocking"),
        _s("QA18", "decide whether two supplier records are the same supplier", "judgement", "matcher", model=True),
        _s("QA19", "extract a confirmed date from a supplier's email", "extraction", "mail reader", model=True),
        _s("QA20", "choose between two archive records that disagree", "judgement", "proposer", model=True),
        _s("QA21", "write the evidence note on a proposal in words", "judgement", "proposer", model=True),
        _s("QA22", "refuse to read a sensitive column for a finding (send it to the owner)", "rule", "SENSITIVE", refuses=True),
    ),
    "DA": (
        _s("DA01", "identify the asker and their entitlements", "lookup", "entitlements"),
        _s("DA02", "refuse a question about an HR or pricing table", "rule", "never-list", refuses=True),
        _s("DA03", "look up an approved definition by concept", "lookup", "definitions"),
        _s("DA04", "look up an approved description by asset", "lookup", "catalogue"),
        _s("DA05", "send a figure request through the semantic layer", "rule", "semantic layer"),
        _s("DA06", "read the quality status of what it answers from", "lookup", "quality status"),
        _s("DA07", "log the question, the sources and the answer", "rule", "query log"),
        _s("DA08", "rank candidate concepts for the question", "retrieval", "concept search"),
        _s("DA09", "rank candidate assets in the catalogue", "retrieval", "catalogue search"),
        _s("DA10", "rank passages from the document set", "retrieval", "document search"),
        _s("DA11", "rank similar questions already answered", "retrieval", "question log"),
        _s("DA12", "extract the entities, plants and periods from the question", "extraction", "question parser", model=True),
        _s("DA13", "extract a figure or a date from a passage", "extraction", "passage reader", model=True),
        _s("DA14", "work out what the asker wants to know", "judgement", "intent", model=True),
        _s("DA15", "choose among candidate assets", "judgement", "chooser", model=True),
        _s("DA16", "decide whether the question is in scope", "judgement", "scope", model=True),
        _s("DA17", "decide when to ask a clarifying question", "judgement", "clarifier", model=True),
        _s("DA18", "compose the answer in words", "judgement", "composer", model=True),
        _s("DA19", "restate a description for a reader outside the domain", "judgement", "composer", model=True),
        _s("DA20", "choose which sources to cite", "judgement", "composer", model=True),
    ),
}

STEP = {s["id"]: s for arc in STEPS.values() for s in arc}


def share(arc: str, steps=None) -> dict:
    steps = steps if steps is not None else STEPS[arc]
    k = Counter(s["kind"] for s in steps)
    det = sum(k[x] for x in DETERMINISTIC)
    return {"arc": arc, "steps": len(steps), "by_kind": {x: k[x] for x in KINDS}, "deterministic": det,
            "share_pct": round(100 * det / len(steps)), "share_exact": round(100 * det / len(steps), 1),
            "model_steps": sum(1 for s in steps if s["model"])}


def shares() -> dict:
    return {a: share(a) for a in ARCS}


# ---------------------------------------------------------------------------
# Items, paths and routes
# ---------------------------------------------------------------------------
def _id(s: str) -> str:
    return s.rstrip("!")


def route_of(path: list[str], steps: dict | None = None) -> str:
    """A path is a list of step ids; a trailing '!' marks the step at which the item was refused or referred to a person."""
    st = steps or STEP
    kinds = [st[_id(s)]["kind"] for s in path]
    if any(s.endswith("!") for s in path):
        return "refused"
    if "judgement" in kinds or "extraction" in kinds:
        return "model with review"
    if "retrieval" in kinds:
        return "retrieval plus template"
    return "deterministic"


JOIN_KEYS = ("plant_code", "material_id", "work_center")
CODE_LISTS = ("type_cd", "status", "flag")   # names whose values are codes with no reference table to label them   # the keys the parser reads in every table (harvester.evidence_for)


def harvester_items() -> list[dict]:
    """The trial batch of Chapter 25, every item with the path the Build design gives it. Routes are set by evidence the code
    can see before anything is drafted, never by the steward's key."""
    q = hv.review_queue()
    items = []
    base_tab = ["HV01", "HV03"]
    for r in q["batch"]["refused"]:
        items.append({"arc": "HV", "item": f'table {r["table"]}', "kind": "table", "path": ["HV01", "HV02!"]})
    seen = Counter()
    for it in q["items"]:
        if it["kind"] == "table":
            path = base_tab + (["HV04", "HV05", "HV24", "HV13", "HV14"] if it["state"] == "queued" else ["HV04", "HV12!"])
            items.append({"arc": "HV", "item": f'table {it["table"]}', "kind": "table", "path": path})
            continue
        col = it["column"]
        seen[col] += 1
        path = base_tab + ["HV06", "HV07", "HV08"]
        if it["state"] == "referred":
            path += ["HV12!"]
        elif it["state"] == "rejected by check":
            path += ["HV09", "HV10", "HV11!"]
        else:
            srcs = set(it["sources"].split())
            if col in hv.DICT_MEANING or "definition" in srcs:
                lead = (["HV20"] + (["HV23"] if col in CODE_LISTS else [])) if col in hv.DICT_MEANING else ["HV22"]
                path += lead + ["HV21", "HV10", "HV11", "HV13", "HV14"]
            elif col in JOIN_KEYS and seen[col] > 1:
                path += ["HV29", "HV10", "HV11", "HV13", "HV14"]
            else:
                path += ["HV09", "HV10", "HV11", "HV13", "HV14"]
        items.append({"arc": "HV", "item": f'column {it["table"]}.{col}', "kind": "column", "path": path})
    for e in hv.propose_edges():
        path = ["HV15"] + (["HV26"] if e["kind"] == "spreadsheet" else []) + ["HV27"]
        if "values" in e["evidence"]:
            path.append("HV28")
        if "code" in e["evidence"]:
            path += ["HV25", "HV17"]
        elif "trace" in e["evidence"]:
            path += ["HV16", "HV17"]
        else:
            path += ["HV18", "HV19"]
        items.append({"arc": "HV", "item": f'edge {e["asset"]}.{e["field"]} <- {e["table"]}.{e["column"]}', "kind": "edge", "path": path})
    return items


# Request and finding logs for the other arcs. Volumes are stated assumptions for the 20 working days Mon 3 to Fri 28 April 2028.
LAYER_MIX = (   # kind of request, per working day (mean), path
    ("agent call by concept id (A1, A3, A5)", 41, ["SL01", "SL03", "SL05", "SL06", "SL08", "SL09", "SL10", "SL07", "SL12", "SL13", "SL14", "SL20", "SL21", "SL22", "SL15"]),
    ("report refresh by concept id", 18, ["SL01", "SL03", "SL05", "SL06", "SL08", "SL09", "SL10", "SL07", "SL12", "SL13", "SL14", "SL22", "SL15"]),
    ("phrase on a synonym list", 9, ["SL01", "SL04", "SL05", "SL06", "SL18", "SL17", "SL08", "SL09", "SL10", "SL07", "SL12", "SL13", "SL14", "SL22", "SL15"]),
    ("phrase with no synonym match, one concept offered back", 3, ["SL01", "SL23", "SL14", "SL15"]),
    ("request in words with filters and a period", 4, ["SL01", "SL24", "SL25", "SL17", "SL05", "SL06", "SL07", "SL12", "SL14", "SL22", "SL15"]),
    ("concept the caller may not see", 1.2, ["SL01", "SL03", "SL02!", "SL15"]),
    ("scope older than the consumer's limit", 1.5, ["SL01", "SL03", "SL10", "SL11!", "SL15"]),
    ("measure asked at a grain it does not have", 0.8, ["SL01", "SL03", "SL19!", "SL15"]),
)
QUALITY_MIX = (   # kind of item, per working day (mean), path
    ("signed tolerance breached, records named and held", 2.4, ["QA02", "QA04", "QA05", "QA10"]),
    ("load contract failure", 1.1, ["QA01", "QA04", "QA05", "QA10"]),
    ("freshness breach", 0.9, ["QA03", "QA04", "QA05"]),
    ("planned change inside its silence", 3.0, ["QA02", "QA06"]),
    ("downstream alert joined to its cause", 4.5, ["QA02", "QA07", "QA08"]),
    ("correction proposed from the archive by key", 1.6, ["QA11", "QA12", "QA13"]),
    ("monitor finding needing triage", 1.8, ["QA14", "QA09", "QA15", "QA04", "QA05"]),
    ("repeat of a dismissed pattern, shown with its earlier reason", 0.7, ["QA02", "QA09", "QA04"]),
    ("pattern of findings: rule suggested to an owner", 0.3, ["QA16", "QA04"]),
    ("possible duplicate supplier", 1.2, ["QA17", "QA18", "QA04"]),
    ("confirmed date read from a supplier email", 0.9, ["QA19", "QA04", "QA12"]),
    ("archive records disagree on a correction", 0.4, ["QA11", "QA20", "QA21", "QA12", "QA13"]),
    ("finding on a sensitive column", 0.2, ["QA02", "QA22!"]),
)
ASSISTANT_MIX = (   # kind of question in the design sample (count of 200), path
    ("what does a concept mean (approved definition)", 46, ["DA01", "DA08", "DA03", "DA07"]),
    ("what is in a table (approved description)", 31, ["DA01", "DA09", "DA04", "DA07"]),
    ("a figure by concept, plant and period", 27, ["DA01", "DA12", "DA14", "DA05", "DA06", "DA18", "DA07"]),
    ("which report or table should I use", 24, ["DA01", "DA09", "DA15", "DA04", "DA18", "DA07"]),
    ("what does a policy or procedure say", 22, ["DA01", "DA10", "DA13", "DA18", "DA20", "DA07"]),
    ("a question already answered last month", 9, ["DA01", "DA11", "DA04", "DA07"]),
    ("vague question that needs a clarifying reply", 12, ["DA01", "DA14", "DA17", "DA07"]),
    ("explain a description to someone outside the domain", 8, ["DA01", "DA04", "DA19", "DA07"]),
    ("out of scope (not about data)", 5, ["DA01", "DA16", "DA07"]),
    ("about an HR or pricing table", 16, ["DA01", "DA02!", "DA07"]),
)
WORKING_DAYS = 20


def _log(mix, arc: str, seed_offset: int) -> list[dict]:
    r = random.Random(SEED + seed_offset)
    items = []
    for kind, mean, path in mix:
        n = sum(max(0, round(r.gauss(mean, mean ** 0.5))) for _ in range(WORKING_DAYS))
        items += [{"arc": arc, "item": kind, "kind": kind, "path": list(path)} for _ in range(n)]
    return items


def layer_items() -> list[dict]:
    return _log(LAYER_MIX, "SL", 1)


def quality_items() -> list[dict]:
    return _log(QUALITY_MIX, "QA", 2)


def assistant_items() -> list[dict]:
    return [{"arc": "DA", "item": k, "kind": k, "path": list(p)} for k, n, p in ASSISTANT_MIX for _ in range(n)]


ITEMS = {"HV": harvester_items, "SL": layer_items, "QA": quality_items, "DA": assistant_items}


def routing(arc: str, items=None) -> dict:
    items = items if items is not None else ITEMS[arc]()
    c = Counter(route_of(i["path"]) for i in items)
    n = len(items)
    return {"arc": arc, "items": n, "by_route": {r: c[r] for r in ROUTES}, "pct": {r: round(100 * c[r] / n, 1) for r in ROUTES},
            "items_touching_a_model": sum(1 for i in items if any(STEP[_id(s)]["model"] for s in i["path"]))}


# ---------------------------------------------------------------------------
# Cost of an item by route: a person's minutes and model calls (stated assumptions; no prices)
# ---------------------------------------------------------------------------
MINUTES = {   # minutes of a named person's time per item, by arc and route. Harvester values reuse Chapter 25's per-action minutes.
    "HV": {"deterministic": 1.0, "retrieval plus template": 1.0, "model with review": 4.0, "refused": 6.0},
    "SL": {"deterministic": 0.0, "retrieval plus template": 0.0, "model with review": 1.0, "refused": 0.0},
    "QA": {"deterministic": 2.0, "retrieval plus template": 3.0, "model with review": 5.0, "refused": 5.0},
    "DA": {"deterministic": 0.0, "retrieval plus template": 0.5, "model with review": 2.0, "refused": 0.0},
}
MINUTES_NOTE = {
    "HV": "every description is signed (H1): approve 1, edit 4, write 6 (Chapter 25); edges at the same rates for simplicity",
    "SL": "a steward reviews each model-mapped request's mapping in a weekly sample read in full (1 minute); nobody reviews a compiled answer",
    "QA": "a reader or steward per item: 2 to act on a held record, 3 to look at a retrieved candidate, 5 to judge an item that carries a hint (Chapter 21), 5 to hand a sensitive finding to its owner",
    "DA": "the design proposes that an analyst reads every model-composed answer before it is sent in the first weeks (2 minutes), and half a minute for a retrieved one",
}


def cost(arc: str, items=None) -> dict:
    items = items if items is not None else ITEMS[arc]()
    rows = {}
    for r in ROUTES:
        sub = [i for i in items if route_of(i["path"]) == r]
        calls = sum(sum(1 for s in i["path"] if STEP[_id(s)]["model"]) for i in sub)
        rows[r] = {"items": len(sub), "minutes_per_item": MINUTES[arc][r], "minutes": round(MINUTES[arc][r] * len(sub), 1),
                   "model_calls": calls, "calls_per_item": round(calls / len(sub), 2) if sub else 0.0}
    tot_min = round(sum(v["minutes"] for v in rows.values()), 1)
    tot_calls = sum(v["model_calls"] for v in rows.values())
    return {"arc": arc, "by_route": rows, "minutes": tot_min, "model_calls": tot_calls, "items": len(items),
            "minutes_per_item": round(tot_min / len(items), 2), "calls_per_item": round(tot_calls / len(items), 2), "note": MINUTES_NOTE[arc]}


# ---------------------------------------------------------------------------
# The kill switch
# ---------------------------------------------------------------------------
ON_SWITCH = {"HV": "queue", "SL": "refuse", "QA": "queue", "DA": "refuse"}   # what happens to an item whose path needs a model step
ON_SWITCH_WHY = {
    "HV": "a steward can write the description or decide the edge; the item waits in the review queue as 'written by steward' work",
    "SL": "the request is declined with the candidate concepts the synonym search found; agents calling by identifier are untouched",
    "QA": "the finding waits in the reader's queue without a hint; signed rules keep holding records",
    "DA": "the question is declined with a pointer to the definition or description search, which keep running",
}


def kill_switch(arc: str, items=None) -> dict:
    items = items if items is not None else ITEMS[arc]()
    before = Counter(route_of(i["path"]) for i in items)
    after = Counter()
    for i in items:
        r = route_of(i["path"])
        if any(STEP[_id(s)]["model"] for s in i["path"]):
            after["queued for a person" if ON_SWITCH[arc] == "queue" else "refused by the switch"] += 1
        else:
            after[r] += 1
    unchanged = {r: before[r] == after[r] for r in ("deterministic", "retrieval plus template", "refused")}
    extra = MINUTES[arc]["refused"] if ON_SWITCH[arc] == "queue" else 0.0
    if arc == "HV":
        extra = hv.MINUTES["write"]
    if arc == "QA":
        extra = 8.0            # Chapter 21's assumption for a notice judged without a hint
    queued = after["queued for a person"]
    return {"arc": arc, "on_switch": ON_SWITCH[arc], "why": ON_SWITCH_WHY[arc], "before": {r: before[r] for r in ROUTES},
            "after": dict(after), "non_model_routes_unchanged": all(unchanged.values()),
            "items_affected": sum(1 for i in items if any(STEP[_id(s)]["model"] for s in i["path"])),
            "queued_minutes": round(queued * extra, 1), "model_calls_after": 0}


def blunt_switch(arc: str, items=None) -> dict:
    """The injection: the switch turns off the whole arc, not the model steps."""
    items = items if items is not None else ITEMS[arc]()
    lost = sum(1 for i in items if not any(STEP[_id(s)]["model"] for s in i["path"]))
    return {"arc": arc, "items": len(items), "stopped": len(items), "stopped_that_needed_no_model": lost}


# ---------------------------------------------------------------------------
# Copperfield: which arcs are worth a model step at all
# ---------------------------------------------------------------------------
CF_UPKEEP_MIN = 60   # assumption: minutes a month to keep one model step honest at a small site (its gate page lines, a sampled read, the vendor's change notes)
CF_ARCS = (   # arc, items a month (Worked scenario), items whose path needs a model step, minutes a model saves on one of those
    ("HV", None, None, 2.0),     # from harvester.copperfield(): columns a month and the share that would need a model
    ("SL", 0, 0, 0.0),           # no semantic layer: the covenant workbook is the layer, and Marta is its only caller
    ("QA", 380, 0, 0.0),         # the lot register checks are rules (dates, ages, holds); none needs a model
    ("DA", 0, 0, 0.0),           # no data assistant: thirty people ask Marta
)


def copperfield() -> dict:
    cf = hv.copperfield()
    rows = cf["rows"]
    model_cols = [r for r in rows if r["state"] == "queued" and r["class"] in ("ambiguity-prone", "domain-dependent", "context-aided") and
                  (set(r["sources"]) - {"name", "profile"})]
    template_cols = [r for r in rows if r["state"] == "queued" and r not in model_cols]
    written = [r for r in rows if r["state"] != "queued"]
    per_month = cf["approvals_per_month"]
    share_model = len(model_cols) / len(rows)
    out = []
    for arc, n, m, saved in CF_ARCS:
        if arc == "HV":
            n = per_month
            m = round(per_month * share_model)
        gain = round(m * saved, 1)
        out.append({"arc": arc, "items_per_month": n, "model_items_per_month": m, "minutes_saved": gain, "upkeep": CF_UPKEEP_MIN,
                    "worth_a_model": gain > CF_UPKEEP_MIN})
    return {"columns": len(rows), "template": len(template_cols), "model_role": len(model_cols), "written_by_marta": len(written),
            "model_role_columns": [f'{r["table"]}.{r["column"]}' for r in model_cols], "approvals_per_month": per_month,
            "upkeep_minutes": CF_UPKEEP_MIN, "arcs": out, "arcs_worth_a_model": sum(1 for a in out if a["worth_a_model"])}


# ---------------------------------------------------------------------------
# Injections
# ---------------------------------------------------------------------------
def inject_count_the_stand_in() -> dict:
    """Count the stand-in drafter as rules because the kit's code is deterministic: classify by implementation, not by role."""
    steps = [dict(s, kind="rule") if s["impl"] in ("draft_column", "DICT_MEANING") else s for s in STEPS["HV"]]
    return {"inject": "count-the-stand-in", "share_true": share("HV")["share_pct"], "share_injected": share("HV", steps)["share_pct"],
            "steps_moved": sum(1 for s in STEPS["HV"] if s["impl"] in ("draft_column", "DICT_MEANING"))}


def inject_retrieval_as_rule() -> dict:
    """Count retrieval as deterministic because the ranking code is repeatable."""
    out = {}
    for a in ARCS:
        steps = [dict(s, kind="rule") if s["kind"] == "retrieval" else s for s in STEPS[a]]
        out[a] = {"true": share(a)["share_pct"], "injected": share(a, steps)["share_pct"]}
    hv_items = harvester_items()
    edges_name_only = sum(1 for i in hv_items if i["kind"] == "edge" and "HV18" in i["path"])
    return {"inject": "retrieval-as-rule", "shares": out, "harvester_edges_that_would_count_as_settled": edges_name_only}


def inject_blunt_switch() -> dict:
    return {"inject": "blunt-switch", "arcs": {a: blunt_switch(a) for a in ARCS}}


def injections() -> dict:
    return {"count_the_stand_in": inject_count_the_stand_in(), "retrieval_as_rule": inject_retrieval_as_rule(), "blunt_switch": inject_blunt_switch()}


# ---------------------------------------------------------------------------
# Files, Scoreboard, chapter run
# ---------------------------------------------------------------------------
def classification_csv() -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["arc", "step", "what it does", "kind", "deterministic", "needs a model call", "ends with a refusal or referral", "where it lives"])
    for a in ARCS:
        for s in STEPS[a]:
            w.writerow([a, s["id"], s["name"], s["kind"], "yes" if s["kind"] in DETERMINISTIC else "no", "yes" if s["model"] else "no",
                        "yes" if s["refuses"] else "no", s["impl"]])
    return buf.getvalue()


def summary_markdown() -> str:
    sh = shares()
    lines = ["# How much of this is AI? Step classification and routing (Halden, April 2028)", "",
             "Worked scenario; halden-kit v0.1.0, haldenkit.share (seed 20261054; harvester items from seed 20261053).", "",
             "| Arc | Steps | Lookup | Rule | Retrieval | Extraction | Judgement | Deterministic share |", "|---|---|---|---|---|---|---|---|"]
    for a, name in ARCS.items():
        s = sh[a]
        k = s["by_kind"]
        lines.append(f'| {name} | {s["steps"]} | {k["lookup"]} | {k["rule"]} | {k["retrieval"]} | {k["extraction"]} | {k["judgement"]} | {s["share_pct"]}% |')
    lines += ["", "| Arc | Items | Deterministic | Retrieval plus template | Model with review | Refused |", "|---|---|---|---|---|---|"]
    for a, name in ARCS.items():
        r = routing(a)
        lines.append(f'| {name} | {r["items"]} | ' + " | ".join(f'{r["by_route"][x]} ({r["pct"][x]}%)' for x in ROUTES) + " |")
    lines += ["", "Kill switch: model steps off. Deterministic, retrieval and refused routes run unchanged; model routes queue for a person (harvester, quality agents) or are refused (semantic layer, data assistant)."]
    return "\n".join(lines) + "\n"


def scoreboard() -> dict:
    return {"deterministic_share": {a: f'{share(a)["share_pct"]}%' for a in ARCS},
            "routing": {a: routing(a)["by_route"] for a in ARCS},
            "model_calls_per_item": {a: cost(a)["calls_per_item"] for a in ARCS},
            "kill_switch_tested": {a: kill_switch(a)["non_model_routes_unchanged"] for a in ARCS},
            "unchanged": "readiness, agents able to start 3 of 5, gate register 15 entries, approved descriptions 14 of 1,834"}


def run_chapter() -> dict:
    return {"seed": SEED, "questions": [q for q, _, _ in QUESTIONS], "shares": shares(), "routing": {a: routing(a) for a in ARCS},
            "cost": {a: cost(a) for a in ARCS}, "kill_switch": {a: kill_switch(a) for a in ARCS}, "copperfield": copperfield(),
            "scoreboard": scoreboard()}
