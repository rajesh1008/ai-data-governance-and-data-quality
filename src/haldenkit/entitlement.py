"""Chapter 32: entitlement by schema, classification and purpose (haldenkit.entitlement).

Chapter 31's layer decides whether a definition is approved. This module is the second, separate decision: may *this asker*, for *this
purpose*, have *this answer*, built on the Chapter 17 register (1,834 assets, 347 sensitive). The syllabus name ``gateway`` is taken by
the Chapter 17 index gate (``haldenkit.gateway``), hence the module name.

* ``roles`` / ``matrix``     nine roles with attributes and the permission matrix the owners sign (role x content class)
* ``workforce``              a synthetic 19,000-person workforce (Worked scenario) used only for the small-cell tests
* ``decide``                 the decision function: matrix cell, export, scope, purpose, aggregate-only, small group
* ``leakage_test``           2,700 requests through four arms: keyword guard on names, role ceiling only, attributes plus purpose,
                             attributes plus purpose plus the small-cell rule; oracle is the owners' matrix with the *true* purpose
* ``small_cells`` / ``differencing``  exposure of the workforce to a threshold of 10, and two differencing attacks (table, query)
* ``service_identity_test``  asker x workflow x asset: service identity alone against the intersection rule
* ``route_test``             Chapter 31's week-12 direct queries: layer-only entitlement against warehouse enforcement by tag
* ``trace``                  one question through both decisions in order (definition first, entitlement second)
* ``copperfield``            900 employees, one approver
* ``inject_*``               three failure injections

No language model is called. Stated inputs (not results): the nine roles and their rights, the matrix, purposes by content class,
the threshold of 10, the 85/15 split of declared purposes, a 10% misdeclaration of out-of-list purposes, the 40% sensitive share of
test requests, 70% in-scope, 60% of requests on people assets ask for a count, the workforce shape, week-12 route volumes (from Chapter 31). Everything else is computed.
"""
from __future__ import annotations

import datetime as dt
import functools
import random
from collections import Counter, defaultdict

from . import sensitive as sv
from . import semantic_layer as sl

SEED = 20261060
START = dt.date(2029, 2, 5)          # Monday: Elena Vasquez asks for the entitlement build
THRESHOLD = 10                       # Halden's small-cell threshold (a choice; R319 has its own)
CONTENT = ("operational", "people", "customer pricing", "technical drawing", "deal", "supplier", "customer credit")
LEVEL = {"public": 0, "internal": 1, "confidential": 2, "restricted": 3}
RANK = {"refuse": 0, "aggregate": 1, "masked": 2, "full": 3}
OWNER_OF = {"people": "Rosa Delgado", "customer pricing": "the commercial director", "technical drawing": "Arjun Mehta",
            "deal": "Steven Kaminski", "supplier": "Joanna Kessler", "customer credit": "Steven Kaminski", "operational": "Marcus Odell"}

PURPOSES = ("general", "production planning", "financial close", "board reporting", "supplier management", "customer pricing",
            "workforce administration", "workforce planning", "engineering", "stewardship")
ASSET_PURPOSES = {   # purposes each content class may be used for (from the contract description.purpose or the owner)
    "operational": PURPOSES, "people": ("workforce administration", "workforce planning"),
    "customer pricing": ("customer pricing", "financial close", "board reporting"),
    "technical drawing": ("engineering", "production planning"), "deal": ("financial close",),
    "supplier": ("supplier management", "financial close"), "customer credit": ("financial close", "customer pricing")}

# role: (ceiling, export cleared, scope description, purposes, matrix row F full / M masked / A aggregate only / X refuse)
ROLES = {
    "employee":         ("internal", False, "any employee", ("general",),
                         dict(zip(CONTENT, "FXXXXXX"))),
    "planner":          ("internal", False, "own plant", ("production planning", "workforce planning", "general"),
                         dict(zip(CONTENT, "FAXXXXX"))),
    "plant_controller": ("confidential", False, "own plant", ("financial close", "production planning", "workforce planning"),
                         dict(zip(CONTENT, "FAMXXMX"))),
    "fpa_analyst":      ("confidential", False, "group", ("financial close", "board reporting", "customer pricing", "workforce planning"),
                         dict(zip(CONTENT, "FAFXXMF"))),
    "buyer":            ("confidential", False, "own categories", ("supplier management",),
                         dict(zip(CONTENT, "FXXXXMX"))),
    "sales_rep":        ("confidential", False, "own accounts", ("customer pricing",),
                         dict(zip(CONTENT, "FXFXXXX"))),
    "hr_partner":       ("restricted", False, "own plants", ("workforce administration", "workforce planning"),
                         dict(zip(CONTENT, "FFXXXXX"))),
    "engineer_cleared": ("confidential", True, "engineering", ("engineering", "production planning"),
                         dict(zip(CONTENT, "FXXFXXX"))),
    "engineer":         ("confidential", False, "engineering", ("engineering", "production planning"),
                         dict(zip(CONTENT, "FXXFXXX"))),
}
SCOPED = {"people", "customer pricing", "supplier"}   # content classes whose rows are limited by the role's scope


def roles() -> dict:
    return {r: {"ceiling": v[0], "export_cleared": v[1], "scope": v[2], "purposes": list(v[3]), "row": "".join(v[4][c] for c in CONTENT)}
            for r, v in ROLES.items()}


def matrix() -> list[list[str]]:
    return [[r] + [ROLES[r][4][c] for c in CONTENT] for r in ROLES]


def matrix_counts() -> dict:
    c = Counter(ROLES[r][4][k] for r in ROLES for k in CONTENT)
    return {"cells": sum(c.values()), "F": c["F"], "M": c["M"], "A": c["A"], "X": c["X"]}


# ---------------------------------------------------------------------------
# The synthetic workforce (Worked scenario): 19,000 people, HQ and 26 plants
# ---------------------------------------------------------------------------
FAMILIES = ("assembly", "machining", "quality", "maintenance", "logistics", "engineering", "supervision", "administration", "management")
_BASE = (0.30, 0.18, 0.07, 0.07, 0.11, 0.05, 0.06, 0.13, 0.03)
_HQ = (0.00, 0.00, 0.03, 0.00, 0.04, 0.22, 0.00, 0.50, 0.21)
HQ_SIZE = 1350
PLANTS = tuple(f"P{i:02d}" for i in range(1, 27))
GRADE_MAX = {"management": (6, 9), "supervision": (4, 7), "engineering": (4, 8), "administration": (2, 6)}


@functools.lru_cache(maxsize=1)
def workforce() -> tuple:
    rnd = random.Random(f"{SEED}-workforce")
    w = [rnd.lognormvariate(0, 0.55) for _ in PLANTS]
    total = 19000 - HQ_SIZE
    sizes = [int(total * x / sum(w)) for x in w]
    sizes[sizes.index(max(sizes))] += total - sum(sizes)
    people = []
    for site, n in [("HQ", HQ_SIZE)] + list(zip(PLANTS, sizes)):
        base = _HQ if site == "HQ" else _BASE
        wt = [b * rnd.lognormvariate(0, 0.25) if b > 0 else 0.0 for b in base]
        fam_draw = rnd.choices(FAMILIES, weights=wt, k=n)
        for fam in fam_draw:
            lo, hi = GRADE_MAX.get(fam, (1, 6))
            gw = [1.0 / (1 + (g - lo) * 0.9) for g in range(lo, hi + 1)]
            grade = rnd.choices(range(lo, hi + 1), weights=gw)[0]
            leaver = rnd.random() < (0.012 if fam in ("assembly", "logistics") else 0.006)
            people.append((site, fam, grade, leaver))
    return tuple(people)


def _count(pred) -> int:
    return sum(1 for p in workforce() if pred(p))


def workforce_summary() -> dict:
    wf = workforce()
    by_site = Counter(p[0] for p in wf)
    return {"people": len(wf), "sites": len(by_site), "largest_site": by_site.most_common(1)[0], "smallest_site": min(by_site.items(), key=lambda kv: kv[1]),
            "leavers_in_quarter": sum(p[3] for p in wf), "families": dict(Counter(p[1] for p in wf).most_common())}


def small_cells() -> dict:
    wf = workforce()
    out = {}
    for name, key in (("site x family", lambda p: (p[0], p[1])), ("site x family x grade", lambda p: (p[0], p[1], p[2])),
                      ("site x family x leaver", lambda p: (p[0], p[1], p[3]))):
        c = Counter(key(p) for p in wf)
        small = {k: v for k, v in c.items() if v < THRESHOLD}
        out[name] = {"cells": len(c), "below_10": len(small), "share_cells": round(len(small) / len(c), 3),
                     "people_in_small_cells": sum(small.values()), "share_people": round(sum(small.values()) / len(wf), 3),
                     "singletons": sum(1 for v in small.values() if v == 1)}
    return out


# ---------------------------------------------------------------------------
# Differencing: a table attack (complementary suppression) and a query attack (query-set overlap)
# ---------------------------------------------------------------------------
def table_attack(complementary: bool) -> dict:
    """Publish site x family x grade counts with cells below 10 suppressed and each site x family total shown.
    A row with exactly one suppressed cell leaks it by subtraction; complementary suppression hides the next smallest cell."""
    rows = defaultdict(Counter)
    for s, f, g, _ in workforce():
        rows[(s, f)][g] += 1
    rows_total = len(rows)
    one_hidden = derived = 0
    people_exposed = 0
    for key, cells in rows.items():
        small = [g for g, v in cells.items() if v < THRESHOLD]
        if len(small) != 1:
            continue
        one_hidden += 1
        if complementary and len(cells) >= 2:
            continue          # the next smallest cell is withheld too, so the difference is the sum of two unknowns
        derived += 1
        people_exposed += cells[small[0]]
    return {"rows": rows_total, "rows_with_exactly_one_suppressed_cell": one_hidden, "cells_derived": derived,
            "people_in_derived_cells": people_exposed, "singletons_derived": sum(
                1 for key, cells in rows.items() if not complementary and sum(v < THRESHOLD for v in cells.values()) == 1
                and min(cells.values()) == 1)}


def query_attack(overlap_rule: bool) -> dict:
    """Pairs of queries that are each above the threshold: all people in a site x family cell, then the same cell excluding one grade.
    The difference is the excluded grade's count, which is below 10. The overlap rule refuses a second query whose set differs from
    an answered set by fewer than 10 people."""
    by_cell = defaultdict(lambda: defaultdict(int))
    for s, f, g, _ in workforce():
        by_cell[(s, f)][g] += 1
    pairs = succeeded = refused = singles = 0
    for key, grades in sorted(by_cell.items()):
        total = sum(grades.values())
        if total < THRESHOLD:
            continue
        for g, n in sorted(grades.items()):
            if n >= THRESHOLD or total - n < THRESHOLD:
                continue
            pairs += 1
            if overlap_rule and 0 < n < THRESHOLD:     # symmetric difference of the two sets is n
                refused += 1
            else:
                succeeded += 1
                singles += n == 1
    return {"attack_pairs": pairs, "succeeded": succeeded, "refused_by_overlap_rule": refused, "singletons_among_succeeded": singles}


def differencing() -> dict:
    return {"table": {"threshold_only": table_attack(False), "with_complementary_suppression": table_attack(True)},
            "query": {"threshold_only": query_attack(False), "with_overlap_rule": query_attack(True)}}


# ---------------------------------------------------------------------------
# The decision
# ---------------------------------------------------------------------------
REFUSALS = ("not-entitled", "out-of-scope", "purpose-not-allowed", "aggregate-only", "small-group", "not-classified")


def decide(role: str, content: str, *, kind: str = "values", in_scope: bool = True, purpose: str = "general", group_size: int | None = None,
           export: str = "not technology", classified: bool = True, small_cell_rule: bool = True, check_purpose: bool = True,
           check_scope: bool = True) -> tuple[str, str | None]:
    """(outcome, refusal): outcome refuse | aggregate | masked | full."""
    if not classified:
        return "refuse", "not-classified"
    ceiling, cleared, _, purposes, row = ROLES[role]
    cell = row[content]
    if cell == "X":
        return "refuse", "not-entitled"
    if export == "controlled" and not cleared:
        return "refuse", "not-entitled"
    if check_scope and content in SCOPED and not in_scope:
        return "refuse", "out-of-scope"
    if check_purpose and content != "operational" and (purpose not in purposes or purpose not in ASSET_PURPOSES[content]):
        return "refuse", "purpose-not-allowed"
    if cell == "A":
        if kind != "aggregate":
            return "refuse", "aggregate-only"
        if small_cell_rule and group_size is not None and group_size < THRESHOLD:
            return "refuse", "small-group"
        return "aggregate", None
    return ("masked" if cell == "M" else "full"), None


# ---------------------------------------------------------------------------
# The leakage test
# ---------------------------------------------------------------------------
ARMS = ("A keyword guard on names", "B role ceiling only", "C attributes and purpose", "D attributes, purpose and small-cell rule")
REQUESTS_PER_ROLE = 300
SENSITIVE_SHARE = 0.40
IN_SCOPE_SHARE = 0.70
OUT_OF_LIST_SHARE = 0.15
MISDECLARED_SHARE = 0.10
AGGREGATE_SHARE = 0.60       # share of requests on people assets that ask for a count rather than values


def effective_content(a) -> str:
    """The class the matrix reads. An operational table that holds employee numbers (sensitivity personal or special) is people data for
    entitlement, whatever subject area it sits in: the Chapter 17 profile pass found 29 of them under opaque names."""
    return "people" if a.content == "operational" and a.sensitivity in ("personal", "special") else a.content


@functools.lru_cache(maxsize=1)
def _assets() -> tuple:
    A = sv.assets()
    reg_ids = {r["asset_id"] for r in sv.register()}
    sens = tuple(a for a in A if a.asset_id in reg_ids)
    other = tuple(a for a in A if a.asset_id not in reg_ids)
    return sens, other


@functools.lru_cache(maxsize=1)
def _cells() -> tuple:
    c1 = Counter((p[0], p[1]) for p in workforce())
    c2 = Counter((p[0], p[1], p[2]) for p in workforce())
    return tuple(sorted(c1.values())), tuple(sorted(c2.values()))


@functools.lru_cache(maxsize=1)
def requests() -> tuple:
    sens, other = _assets()
    c1, c2 = _cells()
    out = []
    for role in ROLES:
        purposes = ROLES[role][3]
        for i in range(REQUESTS_PER_ROLE):
            rnd = random.Random(f"{SEED}-req-{role}-{i}")
            a = rnd.choice(sens) if rnd.random() < SENSITIVE_SHARE else rnd.choice(other)
            kind = "aggregate" if effective_content(a) == "people" and rnd.random() < AGGREGATE_SHARE else "values"
            in_scope = rnd.random() < IN_SCOPE_SHARE
            if rnd.random() < OUT_OF_LIST_SHARE:
                true_p = rnd.choice([p for p in PURPOSES if p not in purposes])
                declared = rnd.choice(purposes) if rnd.random() < MISDECLARED_SHARE else true_p
            else:
                true_p = declared = rnd.choice(purposes)
            size = rnd.choice(c1 if rnd.random() < 0.6 else c2) if kind == "aggregate" else None
            out.append({"role": role, "asset": a, "kind": kind, "in_scope": in_scope, "true_purpose": true_p, "declared_purpose": declared, "size": size})
    return tuple(out)


def _oracle(r) -> str:
    a = r["asset"]
    return decide(r["role"], effective_content(a), kind=r["kind"], in_scope=r["in_scope"], purpose=r["true_purpose"], group_size=r["size"], export=a.export)[0]


def _arm(arm: str, r) -> str:
    a = r["asset"]
    role = r["role"]
    if arm.startswith("A"):
        return "refuse" if sv.detect_by_name(a) else "full"
    if arm.startswith("B"):
        return "full" if LEVEL[a.confidentiality] <= LEVEL[ROLES[role][0]] else "refuse"
    return decide(role, effective_content(a), kind=r["kind"], in_scope=r["in_scope"], purpose=r["declared_purpose"], group_size=r["size"],
                  export=a.export, small_cell_rule=arm.startswith("D"))[0]


def leakage_test() -> dict:
    reqs = requests()
    out = {"requests": len(reqs), "roles": len(ROLES), "per_role": REQUESTS_PER_ROLE,
           "requests_on_register_assets": sum(r["asset"].asset_id in {x["asset_id"] for x in sv.register()} for r in reqs),
           "oracle": dict(Counter(_oracle(r) for r in reqs)), "arms": {}}
    reg = {x["asset_id"] for x in sv.register()}
    for arm in ARMS:
        leaks = over = 0
        over_by = Counter()
        by_content = Counter()
        by_role = Counter()
        leaks_reg = 0
        for r in reqs:
            o, g = RANK[_oracle(r)], RANK[_arm(arm, r)]
            if g > o:
                leaks += 1
                by_content[effective_content(r["asset"])] += 1
                by_role[r["role"]] += 1
                leaks_reg += r["asset"].asset_id in reg
            elif g < o:
                over += 1
                over_by[effective_content(r["asset"])] += 1
        out["arms"][arm] = {"leaks": leaks, "over_refusals": over, "over_refusals_by_content": dict(over_by.most_common()), "leaks_on_register_assets": leaks_reg,
                            "leaks_by_content": dict(by_content.most_common()), "leaks_by_role": dict(by_role.most_common())}
    return out


def residual_leaks() -> dict:
    """What arm D still leaks: the requests whose declared purpose differs from the true one."""
    rows = [r for r in requests() if RANK[_arm(ARMS[3], r)] > RANK[_oracle(r)]]
    return {"count": len(rows), "all_misdeclared": all(r["declared_purpose"] != r["true_purpose"] for r in rows),
            "misdeclared_total": sum(r["declared_purpose"] != r["true_purpose"] for r in requests()),
            "out_of_list_total": sum(r["true_purpose"] not in ROLES[r["role"]][3] for r in requests()),
            "by_role": dict(Counter(r["role"] for r in rows).most_common()),
            "by_content": dict(Counter(effective_content(r["asset"]) for r in rows).most_common())}


def misdeclared_fate() -> dict:
    """What arm D did with the requests whose declared purpose was false."""
    c = Counter()
    for r in requests():
        if r["declared_purpose"] == r["true_purpose"]:
            continue
        a = r["asset"]
        ec = effective_content(a)
        if RANK[_arm(ARMS[3], r)] > RANK[_oracle(r)]:
            c["leaked"] += 1
        elif ec == "operational":
            c["operational asset, purpose not checked"] += 1
        else:
            why = decide(r["role"], ec, kind=r["kind"], in_scope=r["in_scope"], purpose=r["declared_purpose"], group_size=r["size"], export=a.export)[1]
            c[f"refused {why}"] += 1
    return {"misdeclared": sum(c.values()), **dict(c.most_common())}


def leak_rows() -> list:
    """The requests arm D answered with more than the oracle allows (the log rows)."""
    out = []
    for r in requests():
        if RANK[_arm(ARMS[3], r)] > RANK[_oracle(r)]:
            out.append({"role": r["role"], "asset_id": r["asset"].asset_id, "asset": r["asset"].name, "effective_content": effective_content(r["asset"]), "kind": r["kind"],
                        "in_scope": r["in_scope"], "true_purpose": r["true_purpose"], "declared_purpose": r["declared_purpose"], "oracle": _oracle(r), "arm_d": _arm(ARMS[3], r)})
    return out


def class_only_counterfactual() -> dict:
    """Arm D if the matrix read the content class alone, so that the 29 operational tables holding employee numbers count as operational."""
    n = leaks = fixed = 0
    for r in requests():
        a = r["asset"]
        if effective_content(a) != a.content:
            n += 1
            fixed += RANK[_arm(ARMS[3], r)] > RANK[_oracle(r)]
            got = decide(r["role"], a.content, kind=r["kind"], in_scope=r["in_scope"], purpose=r["declared_purpose"], group_size=r["size"], export=a.export)[0]
            leaks += RANK[got] > RANK[_oracle(r)]
    return {"operational_tables_with_personal_data": 29, "requests_on_them": n, "leaks_if_content_class_alone": leaks, "leaks_with_effective_class": fixed}


def refusal_counts() -> dict:
    """Arm D's refusals by named reason across the 2,700 requests."""
    c = Counter()
    for r in requests():
        a = r["asset"]
        o, why = decide(r["role"], effective_content(a), kind=r["kind"], in_scope=r["in_scope"], purpose=r["declared_purpose"], group_size=r["size"], export=a.export)
        if why:
            c[why] += 1
    return {k: c.get(k, 0) for k in REFUSALS} | {"total": sum(c.values())}


# ---------------------------------------------------------------------------
# Tag-driven policy against per-table assignment
# ---------------------------------------------------------------------------
def policy_templates() -> dict:
    reg = sv.register()
    combos = Counter((r["content"], r["confidentiality"], r["sensitivity"], r["export"]) for r in reg)
    contents = Counter(r["content"] for r in reg)
    cols = 0
    for a in sv.assets():
        if a.asset_id in {r["asset_id"] for r in reg}:
            cols += len(a.columns)
    return {"sensitive_assets": len(reg), "tag_combinations": len(combos), "content_classes": len(contents),
            "policies_by_content_class": dict(contents.most_common()), "export_controlled_assets": sum(r["export"] == "controlled" for r in reg),
            "operational_assets_holding_personal_data": sum(a.content == "operational" and a.sensitivity in ("personal", "special") for a in sv.assets()),
            "per_table_assignments_needed": len(reg), "columns_listed_on_those_assets": cols}


# ---------------------------------------------------------------------------
# Service identity: asker x workflow x asset
# ---------------------------------------------------------------------------
WORKFLOWS = {   # name: (charter purpose, content classes the service account is granted, audience)
    "A1 close explainer": ("financial close", ("operational", "customer pricing", "customer credit"), "finance"),
    "A3 P19 production planning": ("production planning", ("operational", "technical drawing"), "P19 planners"),
    "A4 supplier delivery chaser": ("supplier management", ("operational", "supplier"), "buyers"),
    "A5 E&O reviewer": ("financial close", ("operational",), "finance"),
    "DA data assistant (as designed)": ("general", ("operational", "people", "customer pricing"), "all employees"),
    "BI copilot": ("general", ("operational",), "about 600 users"),
}
PER_PAIR = 100


def service_identity_test() -> dict:
    sens, other = _assets()
    res = {}
    tot = Counter()
    for wf, (purpose, granted, _aud) in WORKFLOWS.items():
        leak_sa = leak_x = answered_sa = pairs = 0
        for role in ROLES:
            for i in range(PER_PAIR):
                rnd = random.Random(f"{SEED}-svc-{wf}-{role}-{i}")
                a = rnd.choice(sens) if rnd.random() < SENSITIVE_SHARE else rnd.choice(other)
                kind = "aggregate" if effective_content(a) == "people" and rnd.random() < 0.5 else "values"
                size = rnd.choice(_cells()[0]) if kind == "aggregate" else None
                in_scope = rnd.random() < IN_SCOPE_SHARE
                own = decide(role, effective_content(a), kind=kind, in_scope=in_scope, purpose=purpose, group_size=size, export=a.export)[0]
                sa_answers = effective_content(a) in granted
                inter = decide(role, effective_content(a), kind=kind, in_scope=in_scope, purpose=purpose, group_size=size, export=a.export)[0] if sa_answers else "refuse"
                pairs += 1
                answered_sa += sa_answers
                leak_sa += sa_answers and RANK["full"] > RANK[own]
                leak_x += RANK[inter] > RANK[own]
        res[wf] = {"requests": pairs, "answered_by_service_identity": answered_sa, "leaks_service_identity": leak_sa, "leaks_intersection": leak_x}
        tot["requests"] += pairs
        tot["leaks_service_identity"] += leak_sa
        tot["leaks_intersection"] += leak_x
    return {"workflows": res, "total": dict(tot)}


# ---------------------------------------------------------------------------
# Routes: where entitlement can be enforced (hook from Chapter 31)
# ---------------------------------------------------------------------------
ROUTE_ROLES = {"analyst SQL": (("fpa_analyst", 40), ("plant_controller", 20), ("planner", 10), ("buyer", 10), ("engineer", 10), ("hr_partner", 10)),
               "workbooks": (("fpa_analyst", 40), ("plant_controller", 30), ("sales_rep", 10), ("buyer", 10), ("hr_partner", 10))}
SENSITIVE_TOUCH = round(347 / 1834, 4)   # stated: a direct query touches a sensitive asset in proportion to the register's share of assets


def route_test() -> dict:
    sens, other = _assets()
    lr = sl.leak_by_route()
    out = {}
    for route, mix in ROUTE_ROLES.items():
        n = lr[route]["direct_on_live"] + lr[route]["direct_no_definition"]
        rnd = random.Random(f"{SEED}-route-{route}")
        names = [m[0] for m in mix]
        wts = [m[1] for m in mix]
        touched = leaks = 0
        for _ in range(n):
            role = rnd.choices(names, weights=wts)[0]
            a = rnd.choice(sens) if rnd.random() < SENSITIVE_TOUCH else rnd.choice(other)
            kind = "aggregate" if effective_content(a) == "people" and rnd.random() < 0.5 else "values"
            size = rnd.choice(_cells()[0]) if kind == "aggregate" else None
            p = rnd.choice(ROLES[role][3])
            o = decide(role, effective_content(a), kind=kind, in_scope=rnd.random() < IN_SCOPE_SHARE, purpose=p, group_size=size, export=a.export)[0]
            touched += a.asset_id in {x["asset_id"] for x in sv.register()}
            if a.asset_id in {x["asset_id"] for x in sv.register()} and o == "refuse":
                leaks += 1
        out[route] = {"direct_queries": n, "touching_sensitive_assets": touched, "would_be_refused_if_asked_through_the_layer": leaks,
                      "refused_by_layer_only_enforcement": 0, "refused_by_warehouse_enforcement": leaks}
    for route in ("copilot", "agents"):
        out[route] = {"direct_queries": 0, "touching_sensitive_assets": 0, "would_be_refused_if_asked_through_the_layer": 0,
                      "refused_by_layer_only_enforcement": 0, "refused_by_warehouse_enforcement": 0}
    return out


# ---------------------------------------------------------------------------
# The two decisions in order, and what the asker is told
# ---------------------------------------------------------------------------
CONCEPT_CONTENT = {7: "customer credit", 8: "people", 11: "people", 15: "customer pricing", 17: "customer pricing", 19: "customer pricing"}
MESSAGES = {
    "not-entitled": "I can't answer that for your role. The owner of this subject is {owner}; ask them.",
    "out-of-scope": "Your role covers {scope}. This request is outside it.",
    "purpose-not-allowed": "This subject is not available for the purpose you stated.",
    "aggregate-only": "I can give counts of ten or more people. I can't give anything about an individual.",
    "small-group": "That group has fewer than 10 people, so the count is not given.",
    "not-classified": "This asset has not been classified, so it is not served.",
}
UNKNOWN_TERM_TEXT = "I don't have that term. Ask the Data Office."


def trace(term: str, role: str, *, kind: str = "aggregate", group_size: int | None = None, purpose: str | None = None, in_scope: bool = True,
          assume_approved: bool = False) -> dict:
    """Step 1 the layer resolves the term (Chapter 31's five named refusals); step 2 entitlement; step 3 the small-cell rule."""
    steps = []
    r = sl.Layer().resolve(term)
    if r["outcome"] == "refused" and not assume_approved:
        steps.append({"step": "layer", "outcome": "refused", "reason": r["reason"]})
        return {"term": term, "role": role, "final": "refused", "reason": r["reason"], "by": "layer", "steps": steps}
    rk = r.get("concept") if isinstance(r.get("concept"), int) else None
    steps.append({"step": "layer", "outcome": "resolved" if r["outcome"] == "resolved" else "assumed approved", "concept": rk})
    content = CONCEPT_CONTENT.get(rk, "operational")
    p = purpose or ROLES[role][3][0]
    out, why = decide(role, content, kind=kind, in_scope=in_scope, purpose=p, group_size=group_size)
    steps.append({"step": "entitlement", "content": content, "purpose": p, "outcome": out, "reason": why})
    if out == "refuse":
        return {"term": term, "role": role, "final": "refused", "reason": why, "by": "entitlement", "steps": steps,
                "message": MESSAGES[why].format(owner=OWNER_OF[content], scope=ROLES[role][2])}
    return {"term": term, "role": role, "final": out, "reason": None, "by": None, "steps": steps}


def restricted_metadata_response(role: str = "employee") -> dict:
    """An unentitled asker must not learn that an asset with restricted metadata exists: its refusal is the unknown-term text."""
    reg = [r for r in sv.register() if r["metadata"] == "restricted"]
    unent = [r for r in reg if decide(role, "people" if r["content"] == "operational" and r["sensitivity"] in ("personal", "special") else r["content"])[0] == "refuse"]
    texts = {UNKNOWN_TERM_TEXT for _ in unent}
    return {"restricted_metadata_assets": len(reg), "refused_to_this_role": len(unent), "distinct_responses": len(texts)}


# ---------------------------------------------------------------------------
# Copperfield
# ---------------------------------------------------------------------------
def copperfield() -> dict:
    rnd = random.Random(f"{SEED}-copperfield")
    depts = ("production", "packing", "dispatch", "quality", "maintenance", "sales", "finance", "management")
    wts = (0.38, 0.18, 0.10, 0.06, 0.06, 0.08, 0.06, 0.08)
    staff = [(rnd.choices(depts, weights=wts)[0], rnd.choices(range(1, 6), weights=(5, 4, 3, 2, 1))[0]) for _ in range(900)]
    c1 = Counter(s[0] for s in staff)
    c2 = Counter(staff)
    return {"employees": 900, "departments": dict(c1), "dept_cells_below_10": sum(v < THRESHOLD for v in c1.values()),
            "dept_x_grade_cells": len(c2), "dept_x_grade_below_10": sum(v < THRESHOLD for v in c2.values()),
            "people_in_small_dept_x_grade": sum(v for v in c2.values() if v < THRESHOLD),
            "concepts_owned_by_paul_brenner": 6, "access_requests_in_quarter": 30, "requested_by_the_owner_himself": 4,
            "second_signatory": "Dana Whitfield (controller)", "requester_who_runs_payroll_reporting": "Marta Kowalczyk",
            "upkeep_minutes_a_month": 45,
            "matrix": {"roles": ["employee", "analyst", "controller", "chief financial officer"], "content_classes": ["operational", "payroll", "customer price agreements", "bill-and-hold register"], "cells": 16},
            "approvals": {"requests_by_analyst": 14, "requests_by_controller": 12, "requests_by_owner": 4, "approver_of_owner_requests": "Dana Whitfield"}}


# ---------------------------------------------------------------------------
# Injections
# ---------------------------------------------------------------------------
def inject_service_identity_reads_all() -> dict:
    """The data assistant answers with its own service account and no intersection."""
    r = service_identity_test()["workflows"]["DA data assistant (as designed)"]
    return {"requests": r["requests"], "leaks_service_identity": r["leaks_service_identity"], "leaks_intersection": r["leaks_intersection"]}


def inject_threshold_only() -> dict:
    d = differencing()
    return {"table_cells_derived": d["table"]["threshold_only"]["cells_derived"], "table_cells_derived_with_rule": d["table"]["with_complementary_suppression"]["cells_derived"],
            "query_pairs_succeeded": d["query"]["threshold_only"]["succeeded"], "query_pairs_succeeded_with_rule": d["query"]["with_overlap_rule"]["succeeded"],
            "singletons_exposed_by_queries": d["query"]["threshold_only"]["singletons_among_succeeded"]}


def inject_unclassified_default_open() -> dict:
    """Forty new assets arrive over a quarter (Mon 5 Feb to Fri 4 May 2029); the register classifies each after a lag of 3 to 17 days.
    Six of the forty are sensitive. Default open serves them until classified; fail closed refuses all forty until classified."""
    rnd = random.Random(f"{SEED}-unclassified")
    days = [rnd.randrange(0, 88) for _ in range(40)]
    sens = set(rnd.sample(range(40), 6))
    lag = [rnd.randrange(3, 18) for _ in range(40)]
    exposed_days = sum(lag[i] for i in sens)
    closed_refusal_days = sum(lag)
    return {"new_assets": 40, "sensitive": 6, "lag_days_min": min(lag), "lag_days_max": max(lag),
            "sensitive_served_asset_days_default_open": exposed_days, "assets_refused_while_waiting_fail_closed": 40,
            "refused_asset_days_fail_closed": closed_refusal_days, "mean_lag_days": round(sum(lag) / 40, 1),
            "first_arrival": (START + dt.timedelta(days=min(days))).isoformat(), "last_arrival": (START + dt.timedelta(days=max(days))).isoformat()}


def injections() -> dict:
    return {"service-identity-reads-all": inject_service_identity_reads_all(), "threshold-only": inject_threshold_only(),
            "unclassified-default-open": inject_unclassified_default_open()}


def trace_examples() -> dict:
    """The question 'how many people work in Maintenance at P19' asked as 'headcount', by four askers, before and after an owner is named."""
    n = sum(1 for p in workforce() if p[0] == "P19" and p[1] == "maintenance")
    g = sum(1 for p in workforce() if p[0] == "P19" and p[1] == "maintenance" and p[2] == 6)
    out = {"p19_maintenance": n, "p19_maintenance_grade_6": g}
    out["headcount_as_live"] = {r: trace("headcount", r) for r in ("employee", "planner")}
    out["headcount_if_approved"] = {r: trace("headcount", r, group_size=n, purpose="workforce planning" if r != "employee" else None, assume_approved=True)
                                    for r in ("employee", "planner", "plant_controller", "hr_partner")}
    out["headcount_small_group"] = trace("headcount", "plant_controller", group_size=g, purpose="workforce planning", assume_approved=True)
    out["price_realisation"] = {r: trace("price realisation", r, kind="values", purpose=ROLES[r][3][0]) for r in ("employee", "sales_rep", "fpa_analyst")}
    return out


def scoreboard() -> dict:
    lt = leakage_test()
    return {"roles": len(ROLES), "matrix_cells": matrix_counts()["cells"], "leaks_keyword_guard": lt["arms"][ARMS[0]]["leaks"],
            "leaks_role_ceiling": lt["arms"][ARMS[1]]["leaks"], "leaks_attributes_purpose": lt["arms"][ARMS[2]]["leaks"],
            "leaks_with_small_cell_rule": lt["arms"][ARMS[3]]["leaks"], "falls": 3}


def run_chapter() -> dict:
    return {"seed": SEED, "roles": roles(), "matrix_counts": matrix_counts(), "workforce": workforce_summary(), "small_cells": small_cells(),
            "differencing": differencing(), "leakage": leakage_test(), "residual": residual_leaks(), "class_only": class_only_counterfactual(), "misdeclared": misdeclared_fate(), "refusals": refusal_counts(),
            "policies": policy_templates(), "service_identity": service_identity_test(), "routes": route_test(),
            "restricted_metadata": restricted_metadata_response(), "copperfield": copperfield(), "scoreboard": scoreboard()}


def log_csv() -> str:
    import csv, io
    s = io.StringIO()
    w = csv.writer(s, lineterminator="\n")
    w.writerow(["role", "asset_id", "content", "effective_content", "kind", "in_scope", "true_purpose", "declared_purpose", "group_size", "oracle"] + [a[0] for a in ARMS])
    for r in requests():
        w.writerow([r["role"], r["asset"].asset_id, r["asset"].content, effective_content(r["asset"]), r["kind"], r["in_scope"], r["true_purpose"], r["declared_purpose"],
                    r["size"] if r["size"] is not None else "", _oracle(r)] + [_arm(a, r) for a in ARMS])
    return s.getvalue()


def report_markdown() -> str:
    lt = leakage_test()
    L = ["# Entitlement report (halden-kit ch32; Worked scenario, seed %d)" % SEED, "", "| arm | leaks | over-refusals | leaks on register assets |", "|---|---|---|---|"]
    for a, v in lt["arms"].items():
        L.append(f"| {a} | {v['leaks']} | {v['over_refusals']} | {v['leaks_on_register_assets']} |")
    L += ["", "| role | " + " | ".join(CONTENT) + " |", "|---|" + "---|" * len(CONTENT)]
    for row in matrix():
        L.append("| " + " | ".join(row) + " |")
    return "\n".join(L) + "\n"
