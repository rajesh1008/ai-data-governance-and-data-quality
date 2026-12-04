"""Chapter 37: supplier master data across forty ERP instances (Worked scenario; no language model is called).

The supplier records of Halden's forty ERP instances, the unowned golden table that a 2024 integration project built
(auto-merge on normalised name and country, survivor from the largest instance, every field from the survivor), and the
replacement: a stand-in matcher that scores candidate pairs with Fellegi-Sunter match weights, a disagreement evaluation
set labelled by two people and adjudicated by the owner, survivorship rules with an owner per attribute, a cross-reference
that agents resolve through instead of a golden row, merge proposals decided per pair, and a cost comparison of false
merges against missed matches.

Every number is computed from a seeded population (seed 20261065). The m and u probabilities, the labellers' disagreement
rates, the steward's catch rates, the minutes per decision and the two costs are stated inputs.
"""
from __future__ import annotations

import datetime as dt
import functools
import hashlib
import math
import random
import re
from collections import Counter, OrderedDict, defaultdict

SEED = 20261065
SNAPSHOT = dt.date(2029, 11, 12)          # Mon 12 Nov 2029, extract of all forty supplier masters
LABELLING_START = dt.date(2029, 11, 13)   # Tue 13 Nov
LABELLING_END = dt.date(2029, 11, 16)     # Fri 16 Nov
SURVIVORSHIP_SESSION = dt.date(2029, 11, 20)   # Tue 20 Nov
REVIEW_START = dt.date(2029, 11, 26)      # Mon 26 Nov
REVIEW_END = dt.date(2029, 12, 21)        # Fri 21 Dec
GATE = dt.date(2029, 12, 20)              # Thu 20 Dec, gate register entry 22
INSTANCES = [f"HAL-ERP-{i:02d}" for i in range(1, 41)]
N_RECORDS = 61000
OWNER = "Joanna Kessler"
STEWARDS = ["Denise Okafor", "Rafael Ochoa"]
AP_OWNER = "Alma Reyes"
DAILY_LIMIT = 60
LOWER, UPPER = 4.0, 12.0                  # match-weight band sent to review; the vendor default auto-merged at UPPER
COST_FALSE_MERGE = 1900.0                 # stated: unwinding one wrong merge (AP, procurement and tax hours)
COST_MISSED_MATCH = 85.0                  # Chapter 3: cost of one duplicate supplier record a year
# stated m and u probabilities per comparison level
MU = OrderedDict([
    ("tax_id", {"agree": (0.92, 0.0004), "disagree": (0.02, 0.9996), "missing": (None, None)}),
    ("name", {"exact": (0.55, 0.002), "close": (0.33, 0.02), "weak": (0.08, 0.10), "different": (0.04, 0.878)}),
    ("postcode", {"agree": (0.80, 0.08), "disagree": (0.20, 0.92)}),
    ("bank", {"agree": (0.70, 0.0002), "disagree": (0.10, 0.9998), "missing": (None, None)}),
    ("phone", {"agree": (0.55, 0.001), "disagree": (0.30, 0.999), "missing": (None, None)}),
    ("email_domain", {"agree": (0.60, 0.03), "disagree": (0.25, 0.97), "missing": (None, None)}),
])
CATCH = {"no_evidence": 0.45}                           # steward catches a wrong merge proposal, evidence hidden
CATCH_EVIDENCE = {"disagree": 0.99, "missing": 0.85, "agree": 0.50}   # evidence shown, by what the tax ids say
WRONG_REJECT = 0.03                                      # steward rejects a right proposal
MINUTES_PER_PAIR = 2.5
STOP = {"inc", "llc", "corp", "corporation", "co", "company", "ltd", "sa", "de", "cv", "s", "a", "the", "and", "srl", "rl", "industries", "group"}
STEMS = ["Midwest", "Great Lakes", "Prairie", "Badger", "Northern", "Tri-State", "Allied", "Precision", "Superior", "Summit",
         "Keystone", "Heartland", "Pioneer", "Lakeshore", "Frontier", "Cardinal", "Continental", "Regal", "Anchor", "Atlas",
         "Ironwood", "Liberty", "Monarch", "Delta", "Sierra", "Norte", "Bajio", "Regiomontana", "Coahuila", "Del Valle"]
GOODS = ["Fastener", "Steel", "Hydraulics", "Wire", "Castings", "Forge", "Bearing", "Seal", "Packaging", "Tooling", "Coatings",
         "Springs", "Plastics", "Electric", "Logistics", "Machining", "Alloys", "Valves", "Abrasives", "Pallets", "Gaskets"]
SURNAMES = ["Anders", "Baker", "Becker", "Brandt", "Carlson", "Castillo", "Cruz", "Dahl", "Dietz", "Duran", "Erickson", "Fischer",
            "Flores", "Garza", "Gomez", "Hahn", "Hansen", "Herrera", "Hoffman", "Jensen", "Keller", "Klein", "Koch", "Kraus",
            "Larsen", "Lopez", "Lund", "Maier", "Marquez", "Meyer", "Molina", "Morales", "Nelson", "Novak", "Olson", "Ortiz",
            "Peters", "Ramos", "Reyes", "Richter", "Rios", "Sandoval", "Schmidt", "Schultz", "Soto", "Strand", "Torres", "Vargas",
            "Vogel", "Wagner", "Weber", "Wolff", "Ybarra", "Zimmer", "Kowalski", "Nowak", "Lindgren", "Berg", "Moreno", "Navarro"]
TOWNS = ["Kenosha", "Racine", "Waukesha", "Oshkosh", "Appleton", "Green Bay", "Janesville", "Rockford", "Peoria", "Joliet", "Elgin",
         "Toledo", "Akron", "Dayton", "Fort Wayne", "Gary", "Muncie", "Lansing", "Flint", "Saginaw", "Dubuque", "Davenport", "Cedar Rapids",
         "Sioux Falls", "Fargo", "Duluth", "Mankato", "Topeka", "Wichita", "Tulsa", "Memphis", "Knoxville", "Huntsville", "Mobile",
         "Shreveport", "Laredo", "El Paso", "Monterrey", "Saltillo", "Apodaca", "Ramos Arizpe", "Torreon", "Juarez", "Chihuahua",
         "Queretaro", "Celaya", "Leon", "Aguascalientes", "San Luis", "Puebla"]
TAILS = ["Supply", "Products", "Works", "Manufacturing", "Distribution", "Components", "Solutions", "Services", "Metals", "Systems"]
SUFFIX_US = ["Inc", "Inc.", "LLC", "Corp", "Co", "Company", "Corporation"]
SUFFIX_MX = ["S.A. de C.V.", "SA de CV", "S. de R.L. de C.V."]


def _iso(d):
    return d.isoformat()


def _h(*parts) -> str:
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:10]


def norm_name(name: str) -> str:
    t = re.sub(r"[^a-z0-9 ]", " ", name.lower().replace("&", " and "))
    return " ".join(w for w in t.split() if w not in STOP)


def _tokens(n: str) -> frozenset:
    return frozenset(n.split())


# ---------------------------------------------------------------------------
# The seeded population
# ---------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def population() -> dict:
    rng = random.Random(SEED)
    weights = [1.0 / (1 + i) ** 0.6 for i in range(40)]             # HAL-ERP-01 is the largest instance
    mx = set(INSTANCES[25:34])                                      # nine Mexican instances
    entities, records = [], []
    used_names = Counter()
    postcodes_us = [f"{rng.randint(10000, 99999)}" for _ in range(9000)]
    postcodes_mx = [f"{rng.randint(20000, 89999)}" for _ in range(3000)]
    eid = 0
    while len(records) < N_RECORDS:
        eid += 1
        country = "MX" if rng.random() < 0.22 else "US"
        hr = rng.random()
        head = rng.choice(SURNAMES) if hr < 0.45 else (f"{rng.choice(SURNAMES)} & {rng.choice(SURNAMES)}" if hr < 0.75 else rng.choice(STEMS))
        base = f"{head} {rng.choice(GOODS)} {rng.choice(TAILS)}"
        if rng.random() < 0.7:
            base = f"{rng.choice(TOWNS)} {base}"
        used_names[(base, country)] += 1
        legal = base + " " + (rng.choice(SUFFIX_MX) if country == "MX" else rng.choice(SUFFIX_US))
        tax = (f"RFC{rng.randint(10**8, 10**9 - 1)}" if country == "MX" else f"EIN{rng.randint(10**8, 10**9 - 1)}")
        pc = rng.choice(postcodes_mx if country == "MX" else postcodes_us)
        bank = _h("bank", eid)
        phone = f"{rng.randint(200, 999)}{rng.randint(1000000, 9999999)}"
        domain = re.sub(r"[^a-z]", "", base.lower())[:14] + (".mx" if country == "MX" else ".com")
        # how many instances hold this supplier (most hold one)
        r = rng.random()
        k = 1 if r < 0.948 else (2 if r < 0.985 else (3 if r < 0.996 else rng.randint(4, 7)))
        pool = [i for i in INSTANCES if (i in mx) == (country == "MX")] if rng.random() < 0.9 else INSTANCES
        pw = [weights[INSTANCES.index(i)] for i in pool]
        inst = []
        while len(inst) < k:
            c = rng.choices(pool, pw)[0]
            if c not in inst or (inst and rng.random() < 0.12):
                inst.append(c)
        ent = {"entity": f"E{eid:06d}", "legal_name": legal, "country": country, "tax_id": tax}
        renamed = rng.random() < 0.03 and k > 1          # acquired and renamed; old name lives on in one instance
        for j, ins in enumerate(inst):
            nm = legal
            if j > 0:
                v = rng.random()
                if renamed and j == 1:
                    nm = f"{rng.choice(SURNAMES)} {base.split(' ')[-2]} {rng.choice(TAILS)} " + (rng.choice(SUFFIX_MX) if country == "MX" else rng.choice(SUFFIX_US))
                elif v < 0.30:
                    nm = base + " " + (rng.choice(SUFFIX_MX) if country == "MX" else rng.choice(SUFFIX_US))
                elif v < 0.45:
                    nm = base.upper()
                elif v < 0.60:
                    w = base.split(" ")
                    nm = " ".join(w[:-1]) + " " + w[-1][:4] + "."
                elif v < 0.70:
                    p = rng.randint(1, len(base) - 2)
                    nm = base[:p] + base[p + 1:]
            verified = SNAPSHOT - dt.timedelta(days=rng.randint(20, 2400))
            rec = {"record": f"{ins}:{100000 + len(records)}", "instance": ins, "entity": ent["entity"], "name": nm,
                   "country": country,
                   "tax_id": tax if rng.random() < (0.55 if ins in mx else 0.75) else "",
                   "postcode": pc if rng.random() < 0.88 else rng.choice(postcodes_mx if country == "MX" else postcodes_us),
                   "bank": (bank if rng.random() < 0.85 else _h("oldbank", eid, j)) if rng.random() < 0.8 else "",
                   "phone": phone if rng.random() < 0.6 else ("" if rng.random() < 0.5 else f"{rng.randint(200, 999)}{rng.randint(1000000, 9999999)}"),
                   "email_domain": domain if rng.random() < 0.7 else "",
                   "contact_verified": _iso(verified),
                   "payment_terms": rng.choice(["NET30", "NET45", "NET60", "NET90"]),
                   "spend_12m": round(rng.lognormvariate(10.2, 1.6), 2)}
            records.append(rec)
        entities.append(ent)
        if rng.random() < 0.012 and len(records) < N_RECORDS:      # a sister company: same family, office and often bank; own tax id
            eid += 1
            tail2 = rng.choice([t for t in TAILS if t != base.split(" ")[-1]])
            sbase = " ".join(base.split(" ")[:-1] + [tail2])
            stax = (f"RFC{rng.randint(10**8, 10**9 - 1)}" if country == "MX" else f"EIN{rng.randint(10**8, 10**9 - 1)}")
            sent = {"entity": f"E{eid:06d}", "legal_name": sbase, "country": country, "tax_id": stax, "sister_of": ent["entity"]}
            ins = inst[0] if rng.random() < 0.6 else rng.choices(pool, pw)[0]
            records.append({"record": f"{ins}:{100000 + len(records)}", "instance": ins, "entity": sent["entity"],
                            "name": sbase + " " + (rng.choice(SUFFIX_MX) if country == "MX" else rng.choice(SUFFIX_US)), "country": country,
                            "tax_id": stax if rng.random() < (0.55 if ins in mx else 0.75) else "", "postcode": pc,
                            "bank": bank if rng.random() < 0.7 else _h("sisbank", eid), "phone": phone if rng.random() < 0.6 else "",
                            "email_domain": domain if rng.random() < 0.8 else "",
                            "contact_verified": _iso(SNAPSHOT - dt.timedelta(days=rng.randint(20, 2400))),
                            "payment_terms": rng.choice(["NET30", "NET45", "NET60", "NET90"]), "spend_12m": round(rng.lognormvariate(10.2, 1.6), 2)})
            entities.append(sent)
    records = records[:N_RECORDS]
    live = {r["entity"] for r in records}
    entities = [e for e in entities if e["entity"] in live]
    return {"entities": entities, "records": records}


def records() -> list[dict]:
    return population()["records"]


def census() -> dict:
    R = records()
    ents = Counter(r["entity"] for r in R)
    dup = len(R) - len(ents)
    by_inst = Counter(r["instance"] for r in R)
    multi = sum(1 for c in ents.values() if c > 1)
    lo, hi = _wilson(7, 100)
    return {"snapshot": _iso(SNAPSHOT), "instances": len(by_inst), "supplier_records": len(R), "real_suppliers": len(ents),
            "duplicate_records": dup, "duplicate_share": round(dup / len(R), 4),
            "suppliers_in_more_than_one_record": multi,
            "largest_instance": [by_inst.most_common(1)[0][0], by_inst.most_common(1)[0][1]],
            "smallest_instance": [min(by_inst.items(), key=lambda kv: kv[1])[0], min(by_inst.values())],
            "records_with_tax_id": sum(1 for r in R if r["tax_id"]), "records_with_bank": sum(1 for r in R if r["bank"]),
            "chapter3_sample": "7 in 100", "chapter3_wilson_95": [round(lo, 4), round(hi, 4)],
            "measured_inside_chapter3_interval": lo <= dup / len(R) <= hi,
            "chapter3_value_at_7pct": round(N_RECORDS * 0.07 * COST_MISSED_MATCH, 2),
            "value_at_measured_share": round(dup * COST_MISSED_MATCH, 2)}


def _wilson(k, n, z=1.96):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


# ---------------------------------------------------------------------------
# The golden table nobody owns (2024 integration project)
# ---------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def golden_table() -> dict:
    R = records()
    groups = defaultdict(list)
    for r in R:
        groups[(norm_name(r["name"]), r["country"])].append(r)
    false_merges = wrong_clusters = 0
    stale_contacts = bank_from_other = 0
    for g in groups.values():
        if len(g) < 2:
            continue
        ents = Counter(r["entity"] for r in g)
        if len(ents) > 1:
            wrong_clusters += 1
            false_merges += len(g) - max(ents.values())
        surv = min(g, key=lambda r: INSTANCES.index(r["instance"]))
        if any(r["contact_verified"] > surv["contact_verified"] and r["entity"] == surv["entity"] for r in g):
            stale_contacts += 1
    # pairs truly the same that the golden rule left apart
    golden_key = {r["record"]: (norm_name(r["name"]), r["country"]) for r in R}
    by_ent = defaultdict(list)
    for r in R:
        by_ent[r["entity"]].append(r["record"])
    missed = sum(len({golden_key[x] for x in v}) - 1 for v in by_ent.values() if len(v) > 1)
    rows = sum(1 for g in groups.values())
    return {"table": "mdm_supplier_golden", "built": "2024 integration project (Latticework)", "owner": None,
            "rule": "merge where normalised name and country agree; survivor from the largest instance; every field from the survivor",
            "golden_rows": rows, "records_merged_into_another": len(R) - rows,
            "clusters_holding_more_than_one_supplier": wrong_clusters, "records_merged_into_the_wrong_supplier": false_merges,
            "duplicates_left_apart": missed, "clusters_whose_survivor_contact_is_older_than_a_member": stale_contacts,
            "agents_reading_it": ["A4 supplier delivery chaser", "the copilot (spend questions)", "quality agent (Chapter 36)"]}


# ---------------------------------------------------------------------------
# Blocking, comparison and the stand-in matcher
# ---------------------------------------------------------------------------
def _w(field, level):
    m, u = MU[field][level]
    return 0.0 if m is None else math.log2(m / u)


def compare(a, b) -> dict:
    lv = {}
    lv["tax_id"] = "missing" if not (a["tax_id"] and b["tax_id"]) else ("agree" if a["tax_id"] == b["tax_id"] else "disagree")
    na, nb = norm_name(a["name"]), norm_name(b["name"])
    if na == nb:
        lv["name"] = "exact"
    else:
        ta, tb = _tokens(na), _tokens(nb)
        j = len(ta & tb) / max(1, len(ta | tb))
        lv["name"] = "close" if j >= 0.6 else ("weak" if j >= 0.3 else "different")
    lv["postcode"] = "agree" if a["postcode"] == b["postcode"] else "disagree"
    for f in ("bank", "phone", "email_domain"):
        lv[f] = "missing" if not (a[f] and b[f]) else ("agree" if a[f] == b[f] else "disagree")
    return lv


def weight(levels) -> float:
    return round(sum(_w(f, l) for f, l in levels.items()), 2)


@functools.lru_cache(maxsize=1)
def candidate_pairs() -> list[dict]:
    """Blocking on tax id, on (country, postcode) and on (country, first name token, first letter of second)."""
    R = records()
    blocks = defaultdict(list)
    for i, r in enumerate(R):
        if r["tax_id"]:
            blocks[("t", r["tax_id"])].append(i)
        blocks[("p", r["country"], r["postcode"])].append(i)
        n = norm_name(r["name"]).split()
        if n:
            blocks[("n", r["country"], n[0], n[1][:1] if len(n) > 1 else "")].append(i)
        if r["bank"]:
            blocks[("b", r["bank"])].append(i)
    sis = {e["entity"]: e["sister_of"] for e in population()["entities"] if e.get("sister_of")}
    seen = set()
    out = []
    for key, idx in blocks.items():
        if len(idx) < 2 or len(idx) > 400:
            continue
        for x in range(len(idx)):
            for y in range(x + 1, len(idx)):
                i, j = idx[x], idx[y]
                if (i, j) in seen:
                    continue
                seen.add((i, j))
                a, b = R[i], R[j]
                lv = compare(a, b)
                w = weight(lv)
                if w < -2:
                    continue
                out.append({"a": a["record"], "b": b["record"], "weight": w, "levels": lv, "same": a["entity"] == b["entity"],
                            "same_instance": a["instance"] == b["instance"],
                            "bank_conflict": bool(a["bank"] and b["bank"] and a["bank"] != b["bank"]),
                            "spend": round(a["spend_12m"] + b["spend_12m"], 2), "sister": sis.get(a["entity"]) == b["entity"] or sis.get(b["entity"]) == a["entity"]})
    out.sort(key=lambda p: (-p["weight"], p["a"], p["b"]))
    return out


def blocking_summary() -> dict:
    P = candidate_pairs()
    R = records()
    by_ent = defaultdict(list)
    for r in R:
        by_ent[r["entity"]].append(r["record"])
    true_pairs = sum(len(v) * (len(v) - 1) // 2 for v in by_ent.values())
    found = sum(1 for p in P if p["same"])
    return {"all_possible_pairs": N_RECORDS * (N_RECORDS - 1) // 2, "candidate_pairs_scored": len(P),
            "true_duplicate_pairs": true_pairs, "true_pairs_among_candidates": found,
            "blocking_recall": round(found / true_pairs, 4)}


def at_threshold(t: float, pairs=None) -> dict:
    P = candidate_pairs() if pairs is None else pairs
    tot_true = blocking_summary()["true_duplicate_pairs"] if pairs is None else sum(1 for p in P if p["same"])
    sel = [p for p in P if p["weight"] >= t]
    tp = sum(1 for p in sel if p["same"])
    fp = len(sel) - tp
    return {"threshold": t, "proposed": len(sel), "true": tp, "false": fp, "precision": round(tp / len(sel), 4) if sel else None,
            "recall": round(tp / tot_true, 4), "missed": tot_true - tp}


def false_merges_by_kind(t: float) -> dict:
    """What the different-supplier pairs at or above a threshold are."""
    c = Counter(_pair_class(p) for p in candidate_pairs() if p["weight"] >= t and not p["same"])
    return {"threshold": t, "different_supplier_pairs": sum(c.values()), "by_kind": dict(sorted(c.items()))}


THRESHOLDS = [0.0, 2.0, 4.0, 6.0, 8.0, 10.0, 12.0, 14.0, 16.0, 18.0, 20.0]


def threshold_curve() -> list[dict]:
    return [at_threshold(t) for t in THRESHOLDS]


def cost_at(t: float) -> dict:
    """If every pair at or above t were merged with no review: false merges cost COST_FALSE_MERGE, missed matches COST_MISSED_MATCH a year."""
    a = at_threshold(t)
    c = a["false"] * COST_FALSE_MERGE + a["missed"] * COST_MISSED_MATCH
    return {"threshold": t, "false_merges": a["false"], "missed_matches": a["missed"], "cost_false": round(a["false"] * COST_FALSE_MERGE, 2),
            "cost_missed_a_year": round(a["missed"] * COST_MISSED_MATCH, 2), "total": round(c, 2)}


def cost_curve() -> list[dict]:
    return [cost_at(t) for t in THRESHOLDS]


def cost_ratio_threshold() -> dict:
    """The Fellegi-Sunter decision rule: merge when the odds favour a match by more than cost_false / cost_missed."""
    ratio = COST_FALSE_MERGE / COST_MISSED_MATCH
    best = min(cost_curve(), key=lambda c: c["total"])
    return {"cost_ratio": round(ratio, 2), "match_weight_needed_above_prior": round(math.log2(ratio), 2),
            "cheapest_auto_threshold": best["threshold"], "cheapest_total": best["total"]}


# ---------------------------------------------------------------------------
# The disagreement evaluation set
# ---------------------------------------------------------------------------
def _pair_class(p) -> str:
    lv = p["levels"]
    if not p["same"] and p.get("sister"):
        return "sister companies"
    if p["same"] and lv["name"] in ("weak", "different"):
        return "renamed or abbreviated"
    if not p["same"] and lv["name"] == "exact":
        return "same name, different supplier"
    if p["same"] and p["bank_conflict"]:
        return "same supplier, bank differs"
    if p["same"] and lv["tax_id"] == "missing":
        return "same supplier, no tax id"
    return "plain"


DISAGREE_RATE = {"sister companies": 0.40, "renamed or abbreviated": 0.22, "same name, different supplier": 0.18, "same supplier, bank differs": 0.30,
                 "same supplier, no tax id": 0.10, "plain": 0.03}


@functools.lru_cache(maxsize=1)
def evaluation_set() -> dict:
    """500 pairs: every pair where the golden rule and the matcher (at LOWER) disagree, sampled to 250, plus 250 stratified by weight band."""
    rng = random.Random(SEED + 1)
    P = candidate_pairs()
    R = {r["record"]: r for r in records()}
    gk = lambda rec: (norm_name(R[rec]["name"]), R[rec]["country"])
    disagree = [p for p in P if (gk(p["a"]) == gk(p["b"])) != (p["weight"] >= LOWER)]
    part1 = rng.sample(disagree, 250)
    ids1 = {(p["a"], p["b"]) for p in part1}
    bands = [(-2, 4), (4, 8), (8, 12), (12, 99)]
    part2 = []
    for lo, hi in bands:
        pool = [p for p in P if lo <= p["weight"] < hi and (p["a"], p["b"]) not in ids1]
        part2 += rng.sample(pool, min(len(pool), 62 if hi != 99 else 64))
    pairs = part1 + part2
    rows = []
    for k, p in enumerate(pairs):
        cls = _pair_class(p)
        disagree_lab = rng.random() < DISAGREE_RATE[cls]
        rows.append({"pair": f"DES-{k + 1:03d}", "a": p["a"], "b": p["b"], "weight": p["weight"], "class": cls, "same": p["same"],
                     "labellers_disagreed": disagree_lab, "golden_merged": gk(p["a"]) == gk(p["b"]), "matcher_proposes": p["weight"] >= LOWER})
    by_cls = Counter(r["class"] for r in rows)
    dis_cls = Counter(r["class"] for r in rows if r["labellers_disagreed"])
    golden_right = sum(1 for r in rows if r["golden_merged"] == r["same"])
    matcher_right = sum(1 for r in rows if r["matcher_proposes"] == r["same"])
    return {"rows": rows, "summary": {
        "pairs": len(rows), "from_golden_matcher_disagreement": 250, "stratified_by_weight_band": len(part2),
        "golden_matcher_disagreements_available": len(disagree),
        "labelled_by": STEWARDS[0] + " and " + AP_OWNER + " (independently)", "adjudicated_by": OWNER,
        "labellers_disagreed": sum(dis_cls.values()), "agreement_rate": round(1 - sum(dis_cls.values()) / len(rows), 4),
        "by_class": dict(sorted(by_cls.items())), "disagreements_by_class": dict(sorted(dis_cls.items())),
        "same_after_adjudication": sum(1 for r in rows if r["same"]),
        "golden_rule_right": golden_right, "matcher_at_lower_right": matcher_right}}


def evaluation_set_curve() -> list[dict]:
    rows = evaluation_set()["rows"]
    out = []
    for t in THRESHOLDS:
        sel = [r for r in rows if r["weight"] >= t]
        tp = sum(1 for r in sel if r["same"])
        tot = sum(1 for r in rows if r["same"])
        out.append({"threshold": t, "proposed": len(sel), "true": tp, "precision": round(tp / len(sel), 4) if sel else None,
                    "recall": round(tp / tot, 4)})
    return out


# ---------------------------------------------------------------------------
# Survivorship rules with owners, the cross-reference and the review
# ---------------------------------------------------------------------------
SURVIVORSHIP = OrderedDict([
    ("legal_name", {"owner": OWNER, "rule": "value on the record whose tax id matches the registration certificate; else most recently verified", "auto": True}),
    ("tax_id", {"owner": "Steven Kaminski (tax, delegated to the tax manager)", "rule": "never survived by the matcher; from the certificate on file only", "auto": False}),
    ("remit_to_bank", {"owner": AP_OWNER, "rule": "never survived; a change only after a call-back to a number already on file, logged with the caller", "auto": False}),
    ("address", {"owner": OWNER, "rule": "most recently verified; ties go to the instance that paid most in 12 months", "auto": True}),
    ("contact_email", {"owner": OWNER, "rule": "most recently verified (the rule the golden table broke in Chapter 36)", "auto": True}),
    ("payment_terms", {"owner": "each instance's controller", "rule": "not survived; stays local, visible through the cross-reference", "auto": False}),
])


@functools.lru_cache(maxsize=1)
def review_queue() -> list[dict]:
    """Pairs in the review band [LOWER, inf) across instances, ordered by 12-month spend; the vendor default would auto-merge >= UPPER."""
    P = [p for p in candidate_pairs() if p["weight"] >= LOWER]
    return sorted(P, key=lambda p: (-p["spend"], p["a"], p["b"]))


def review_capacity() -> dict:
    days = _working_days(REVIEW_START, REVIEW_END)
    cap = len(days) * DAILY_LIMIT * len(STEWARDS)
    q = review_queue()
    tot_spend = sum(p["spend"] for p in q)
    first = q[:cap]
    return {"review_band_pairs": len(q), "working_days": len(days), "stewards": len(STEWARDS), "capacity": cap,
            "pairs_reviewed_in_window": len(first), "share_of_queue": round(len(first) / len(q), 4),
            "share_of_queue_spend": round(sum(p["spend"] for p in first) / tot_spend, 4),
            "steward_days_for_whole_queue": math.ceil(len(q) / DAILY_LIMIT)}


def _working_days(a, b):
    hol = {dt.date(2029, 11, 22), dt.date(2029, 11, 23)}
    d, out = a, []
    while d <= b:
        if d.weekday() < 5 and d not in hol:
            out.append(d)
        d += dt.timedelta(days=1)
    return out


def _draws():
    rng = random.Random(SEED + 2)
    return [(rng.random(), rng.random()) for _ in range(len(review_queue()))]


def decide(arm: str) -> dict:
    """Decide the pairs reviewed in the window three ways on the same random draws."""
    cap = review_capacity()["pairs_reviewed_in_window"]
    q = review_queue()[:cap]
    D = _draws()
    acc = wrong = right_rej = bank_written = requested = 0
    for p, (u1, u2) in zip(q, D):
        if arm == "per_pair_with_evidence" and p["levels"]["tax_id"] == "missing":
            requested += 1                       # no tax id on one side: the steward asks the supplier for its certificate
            continue
        if arm == "auto_above_upper":
            ok = p["weight"] >= UPPER
        elif arm == "bulk":
            ok = True
        else:
            catch = CATCH_EVIDENCE[p["levels"]["tax_id"]] if arm == "per_pair_with_evidence" else CATCH["no_evidence"]
            ok = (u1 >= catch) if not p["same"] else (u2 >= WRONG_REJECT)
        if ok:
            acc += 1
            if not p["same"]:
                wrong += 1
                if p["bank_conflict"] and arm != "per_pair_with_evidence":
                    bank_written += 1
        elif p["same"]:
            right_rej += 1
    minutes = {"bulk": 5.0, "auto_above_upper": 0.0}.get(arm, round(cap * MINUTES_PER_PAIR, 1))
    return {"arm": arm, "pairs": cap, "accepted": acc, "wrong_merges": wrong, "right_rejected": right_rej, "sent_for_tax_certificate": requested,
            "wrong_merges_moving_bank_account": bank_written, "steward_minutes": minutes}


def decision_arms() -> list[dict]:
    return [decide(a) for a in ("auto_above_upper", "bulk", "per_pair_no_evidence", "per_pair_with_evidence")]


def review_window() -> dict:
    cap = review_capacity()["pairs_reviewed_in_window"]
    q = review_queue()[:cap]
    d = decide("per_pair_with_evidence")
    dec = [p for p in q if p["levels"]["tax_id"] != "missing"]
    exp_wrong = sum(1 - CATCH_EVIDENCE[p["levels"]["tax_id"]] for p in dec if not p["same"])
    wrong_offered = sum(1 for p in dec if not p["same"])
    bank = sum(1 for p in dec if p["same"] and p["bank_conflict"])
    same_inst = sum(1 for p in dec if p["same"] and p["same_instance"])
    return {"pairs_reviewed": cap, "sent_for_tax_certificate": d["sent_for_tax_certificate"], "pairs_decided": cap - d["sent_for_tax_certificate"],
            "links_approved": d["accepted"], "of_which_wrong": d["wrong_merges"], "rejected": cap - d["sent_for_tax_certificate"] - d["accepted"],
            "right_links_rejected": d["right_rejected"], "true_pairs_with_bank_conflict_sent_to_ap": bank,
            "same_instance_duplicates_to_block": same_inst, "wrong_pairs_put_to_the_steward": wrong_offered,
            "expected_wrong_links_at_stated_catch_rates": round(exp_wrong, 1), "steward_minutes": d["steward_minutes"],
            "minutes_per_steward_day": DAILY_LIMIT * MINUTES_PER_PAIR}


def bank_callbacks() -> dict:
    n = review_window()["true_pairs_with_bank_conflict_sent_to_ap"]
    rng = random.Random(SEED + 3)
    confirmed_newer = sum(1 for _ in range(n) if rng.random() < 0.83)
    return {"sent_to_ap": n, "owner": AP_OWNER, "callback_confirmed_one_account": confirmed_newer,
            "both_accounts_live_kept_as_sites": n - confirmed_newer,
            "rule": "no account changes on a merge; the call-back sets the account, logged with the caller and the number dialled"}


# action types and the action layer
ACTION_TYPES = OrderedDict([
    ("link_supplier_records", {"owner": OWNER, "edits": "adds both local records to one Halden supplier key in xref_supplier",
                               "parameters": ["record_a", "record_b", "hsk", "match_weight", "levels", "evidence_opened", "purpose"],
                               "submitted_by": "a named steward, one pair per decision", "undo": "split_supplier_records",
                               "side_effects": ["notice to each instance's AP lead", "block new orders on the same-instance loser via the ERP change interface"]}),
    ("split_supplier_records", {"owner": OWNER, "edits": "removes a record from a key; restores its prior key from the log",
                                "parameters": ["record", "hsk", "reason", "purpose"], "submitted_by": "a named steward", "undo": "link_supplier_records",
                                "side_effects": ["notice to each instance's AP lead"]}),
    ("set_surviving_value", {"owner": "the attribute's owner (survivorship table)", "edits": "one attribute of the cross-reference view for one key",
                             "parameters": ["hsk", "attribute", "value", "source_record", "rule", "purpose"],
                             "submitted_by": "the attribute's owner or her delegate", "undo": "previous value restored from the log",
                             "side_effects": ["remit_to_bank refused unless a call-back record is attached"]}),
])
REFUSALS = OrderedDict([("E-bulk", "decision covers more than one pair"), ("E-signer", "submitted by a service credential"),
                        ("E-evidence", "evidence panel not opened"), ("E-version", "a record changed since the proposal"),
                        ("E-owner", "attribute decided by someone who does not own it"),
                        ("E-callback", "bank account set without a call-back record"), ("E-purpose", "no purpose recorded")])


def action_layer_check(dec: dict) -> list[str]:
    out = []
    if len(dec.get("pairs", [])) != 1:
        out.append("E-bulk")
    if str(dec.get("submitted_by", "")).startswith("svc-"):
        out.append("E-signer")
    if not dec.get("evidence_opened"):
        out.append("E-evidence")
    if dec.get("version_changed"):
        out.append("E-version")
    att = dec.get("attribute")
    if att and dec.get("submitted_by") not in (SURVIVORSHIP[att]["owner"], dec.get("delegate_of_owner")):
        out.append("E-owner")
    if att == "remit_to_bank" and not dec.get("callback"):
        out.append("E-callback")
    if not dec.get("purpose"):
        out.append("E-purpose")
    return out


def action_layer_examples() -> dict:
    q = review_queue()
    ok = {"pairs": [(q[0]["a"], q[0]["b"])], "submitted_by": STEWARDS[0], "evidence_opened": True, "purpose": "duplicate supplier, A4 chases"}
    bulk = {"pairs": [(p["a"], p["b"]) for p in q[:340]], "submitted_by": STEWARDS[0], "evidence_opened": True, "purpose": "clean-up"}
    svc = {"pairs": [(q[1]["a"], q[1]["b"])], "submitted_by": "svc-mdm-matcher", "evidence_opened": True, "purpose": "auto"}
    bank = {"pairs": [(q[2]["a"], q[2]["b"])], "submitted_by": STEWARDS[0], "evidence_opened": True, "attribute": "remit_to_bank", "purpose": "merge"}
    return {"one_pair_by_steward": action_layer_check(ok) or "accepted", "340_pairs_in_one_decision": action_layer_check(bulk),
            "matcher_credential": action_layer_check(svc), "bank_set_by_steward_without_callback": action_layer_check(bank)}


def example_pair() -> dict:
    R = {r["record"]: r for r in records()}
    q = review_queue()
    p = next(x for x in q if x["same"] and x["levels"]["name"] in ("weak", "close") and x["levels"]["tax_id"] == "agree"
             and x["bank_conflict"] and not x["same_instance"])
    a, b = R[p["a"]], R[p["b"]]
    keep = ("record", "name", "tax_id", "postcode", "contact_verified", "payment_terms")
    return {"a": {k: a[k] for k in keep}, "b": {k: b[k] for k in keep}, "levels": p["levels"], "match_weight": p["weight"],
            "weights": {f: round(_w(f, l), 2) for f, l in p["levels"].items()}, "bank_conflict": True,
            "steward": "link approved; bank sent to " + AP_OWNER}


def xref_example() -> list[dict]:
    e = example_pair()
    hsk = "HSK-" + _h("hsk", e["a"]["record"])[:6].upper()
    return [{"hsk": hsk, "record": e["a"]["record"], "status": "linked", "decided_by": STEWARDS[0], "decided": "2029-11-27", "pair_weight": e["match_weight"]},
            {"hsk": hsk, "record": e["b"]["record"], "status": "linked", "decided_by": STEWARDS[0], "decided": "2029-11-27", "pair_weight": e["match_weight"]}]


def log_csv() -> str:
    cap = review_capacity()["pairs_reviewed_in_window"]
    q = review_queue()[:cap]
    D = _draws()
    days = _working_days(REVIEW_START, REVIEW_END)
    lines = ["pair_id,record_a,record_b,match_weight,name_level,tax_level,bank_conflict,decided_by,decision_date,decision,true_same"]
    per_day = DAILY_LIMIT * len(STEWARDS)
    for k, (p, (u1, u2)) in enumerate(zip(q, D)):
        if p["levels"]["tax_id"] == "missing":
            dcs = "tax_certificate_requested"
        else:
            ok = (u1 >= CATCH_EVIDENCE[p["levels"]["tax_id"]]) if not p["same"] else (u2 >= WRONG_REJECT)
            dcs = "link" if ok else "reject"
        lines.append(f"MP-{k + 1:05d},{p['a']},{p['b']},{p['weight']},{p['levels']['name']},{p['levels']['tax_id']},{p['bank_conflict']},"
                     f"{STEWARDS[k % 2]},{days[k // per_day].isoformat()},{dcs},{p['same']}")
    return "\n".join(lines) + "\n"


# failure injections
def inject_bulk_merge() -> dict:
    b = decide("bulk")
    return {"arm": "all pairs in the window in one decision", "accepted": b["accepted"], "wrong_merges": b["wrong_merges"],
            "wrong_merges_moving_bank_account": b["wrong_merges_moving_bank_account"], "action_layer": ["E-bulk"]}


def inject_bank_by_recency() -> dict:
    cap = review_capacity()["pairs_reviewed_in_window"]
    q = review_queue()[:cap]
    R = {r["record"]: r for r in records()}
    moved = [p for p in q if p["same"] and p["bank_conflict"]]
    spend = sum(min(R[p["a"]]["spend_12m"], R[p["b"]]["spend_12m"]) for p in moved)
    return {"rule": "remit_to_bank survives from the most recently verified record, no call-back", "keys_whose_account_would_change": len(moved),
            "twelve_month_payments_rerouted": round(spend, 2), "action_layer": ["E-callback"]}


def inject_overwrite_local() -> dict:
    cap = review_capacity()["pairs_reviewed_in_window"]
    q = review_queue()[:cap]
    R = {r["record"]: r for r in records()}
    changed = sum(1 for p in q if p["same"] and R[p["a"]]["payment_terms"] != R[p["b"]]["payment_terms"])
    return {"rule": "merge writes the survivor's fields into every instance instead of the cross-reference",
            "local_payment_terms_overwritten": changed, "action_layer": ["E-owner"]}


def injections() -> dict:
    return {"bulk-merge": inject_bulk_merge(), "bank-by-recency": inject_bank_by_recency(), "overwrite-local": inject_overwrite_local()}


def copperfield() -> dict:
    return {"site": "Copperfield Dairy", "erp": 1, "supplier_records": 412, "farm_suppliers": 286, "candidate_pairs_reviewed": 11,
            "duplicates_linked": 9, "rejected": 2, "rejected_reason": "two Schmitz farms on the same road, different milk cheques",
            "bank_changes": 0, "minutes": 34, "who": "Marta Kowalczyk", "date": "2029-11-30"}


def scoreboard() -> dict:
    w = review_window()
    return {"falls_recorded": 4, "gate_register_entries": 22,
            "gate_22": "Build gate, supplier cross-reference link and split actions, Thu 20 Dec 2029, pass",
            "golden_table": "withdrawn from agent use; read-only until retired", "links_approved_per_pair": w["links_approved"],
            "wrong_links_approved": w["of_which_wrong"], "bank_changes_by_merge": 0, "copilot": "no decision recorded",
            "production_pack": "held under P-RED, C1 to C3 carried"}


def timeline() -> list[dict]:
    ev = [(SNAPSHOT, "Extract of all forty supplier masters; golden table frozen for comparison"),
          (LABELLING_START, "Disagreement evaluation set labelled by Denise Okafor and Alma Reyes, independently (to Fri 16 Nov)"),
          (dt.date(2029, 11, 19), "Joanna Kessler adjudicates the pairs the two labellers disagreed on"),
          (SURVIVORSHIP_SESSION, "Survivorship session: six attributes, an owner for each"),
          (REVIEW_START, "Per-pair review starts, two stewards at sixty a day, ordered by spend"),
          (GATE, "Gate register entry 22: Build gate, link and split actions, pass"),
          (REVIEW_END, "Review window closes")]
    return [{"date": _iso(d), "weekday": d.strftime("%a"), "event": e} for d, e in ev]


def run_chapter() -> dict:
    return {"census": census(), "golden_table": golden_table(), "blocking": blocking_summary(), "threshold_curve": threshold_curve(),
            "cost_curve": cost_curve(), "cost_ratio": cost_ratio_threshold(), "evaluation_set": evaluation_set()["summary"],
            "evaluation_set_curve": evaluation_set_curve(), "review_capacity": review_capacity(), "decision_arms": decision_arms(),
            "review_window": review_window(), "bank_callbacks": bank_callbacks(), "action_layer": action_layer_examples(),
            "copperfield": copperfield(), "scoreboard": scoreboard(), "timeline": timeline()}


def report_markdown() -> str:
    c, g, w = census(), golden_table(), review_window()
    L = ["# Supplier master across forty instances (halden-kit ch37, Worked scenario)", "",
         f"Seed {SEED}. Snapshot {_iso(SNAPSHOT)}. No language model is called.", "",
         f"- Supplier records {c['supplier_records']:,} in {c['instances']} instances; real suppliers {c['real_suppliers']:,}; duplicate records {c['duplicate_records']:,} ({c['duplicate_share']:.2%}).",
         f"- Golden table `{g['table']}`: owner none; {g['records_merged_into_the_wrong_supplier']} records merged into the wrong supplier; {g['duplicates_left_apart']:,} duplicates left apart.",
         f"- Review window {_iso(REVIEW_START)} to {_iso(REVIEW_END)}: {w['pairs_decided']:,} pairs decided per pair; {w['links_approved']:,} links approved; {w['of_which_wrong']} wrong; {w['sent_for_tax_certificate']:,} sent for a tax certificate.", "",
         "| Threshold | Proposed | True | Precision | Recall |", "|---|---|---|---|---|"]
    for t in threshold_curve():
        L.append(f"| {t['threshold']:g} | {t['proposed']:,} | {t['true']:,} | {t['precision']} | {t['recall']} |")
    return "\n".join(L) + "\n"
