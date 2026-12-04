"""Chapter 33: governed retrieval and context (haldenkit.context).

Chapter 31's layer decides whether a definition is approved; Chapter 32 decides whether this asker may have this answer. This module
puts both decisions in front of a retriever and adds the three things a retrieved passage brings with it: an authority, a provenance
and an age. It also plants poisoned text in the places Halden's catalogue lets people write, and counts what reaches a context.

* ``corpus``             10,238 evidence items in eight authority tiers, each tied to an asset of the Chapter 17 register
* ``questions``          900 questions (nine roles x 100) over 150 topics, 17 of them live definitions (Chapter 31)
* ``assemble``           three arms: naive top-k, top-k filtered afterwards against the index's permission snapshot, and the
                         context contract (entitlement first, provenance, authority floor, current version, definition first,
                         instruction screen, named abstention)
* ``retrieval_test``     the three arms against an oracle that reads the truth fields the rules do not read
* ``poison_test``        60 planted items x 5 trigger questions through four defences; counts reach and conditions for harm
* ``revocation_test``    a quarter of permission changes against three refresh policies for the index's access list
* ``position_test``      where the approved definition sits in a naive context of eight
* ``copperfield``        one folder, one approver
* ``inject_*``           three failure injections

No language model is called. The kit cannot say whether a model would obey a planted sentence; it counts whether the sentence reached
the context, with what standing, and whether the session held the capability the sentence asks for. Stated inputs (not results): the
tier sizes, topic count, relevance shares and score distributions, top-k of 8, score floor 0.62, the 2% share of documents whose
register label understates their content, the 4% of askers with a revocation since the index snapshot, the 6% of items superseded
since indexing, the 60 plants and where they were placed, the revocation counts and question rates. Everything else is computed.
"""
from __future__ import annotations

import datetime as dt
import functools
import random
from collections import Counter, OrderedDict, defaultdict

from . import entitlement as en
from . import semantic_layer as sl
from . import sensitive as sv

SEED = 20261061
START = dt.date(2029, 4, 2)          # Monday: the context contract is asked for
TOP_K = 8
SCORE_FLOOR = 0.62                   # a passage below this similarity is not evidence for the question
TOPICS = 150

TIERS = OrderedDict([   # tier: (name, items, may be placed in context as evidence)
    (1, ("approved definition", 17, True)),
    (2, ("signed standard or contract", 96, True)),
    (3, ("decision record", 65, True)),
    (4, ("approved description", 250, True)),
    (5, ("controlled document", 1020, True)),
    (6, ("unapproved text", 4200, False)),        # legacy descriptions, column comments, wiki, decks, harvester drafts
    (7, ("external document", 380, False)),       # supplier and customer documents
    (8, ("generated text", 4210, False)),         # the copilot's answer log, indexed by the vendor as a cache
])
EVIDENCE_FLOOR = 5          # tiers 1 to 5 may be quoted; 6 and 7 only as a pointer (title and owner); 8 never
WRITERS = {1: "definition owner", 2: "signatory", 3: "gate keeper", 4: "owner or steward", 5: "document controller",
           6: "any catalogue editor", 7: "outside party", 8: "the assistant"}
FRESH_DAYS = {1: 2, 2: 400, 3: 400, 4: 365, 5: 365, 6: 9999, 7: 9999, 8: 9999}   # 26 h / 74 h layer limits rounded up to days
MISLABEL_SHARE = 0.02       # documents (tiers 5 to 7) whose register label says operational and whose content is people data
REVOKED_SHARE = 0.04        # askers who lost a class since the index's permission snapshot was taken
SUPERSEDED_SHARE = 0.06     # items superseded or expired since the last re-index (the index still shows them as current)
RELEVANT_SHARE = 0.22
DA_CHARTER = ("operational", "people", "customer pricing", "technical drawing", "supplier")   # redesigned data assistant
LIVE = tuple(sorted(sl.live_concepts(sl.WEEKS)))           # 17 ranks
UNAPPROVED = tuple(r for r in range(1, 21) if r not in LIVE) + tuple(range(21, 31))   # 3 of the twenty plus ten more, 13 topics
NAMES = {r["rank"] if "rank" in r else i + 1: r["concept"] for i, r in enumerate(sl.concept_rows()[:20])}


def _topic_kind(t: int) -> str:
    if t < len(LIVE):
        return "live definition"
    if t < len(LIVE) + len(UNAPPROVED):
        return "no approved definition"
    return "asset or procedure"


# ---------------------------------------------------------------------------
# The corpus
# ---------------------------------------------------------------------------
OWNER_POOL = ("Marcus Odell", "Walt Brubaker", "Joanna Kessler", "Steven Kaminski", "Javier Trevino", "Ravi Sundaram", "Hannah Voss")


def _owner(tier: int, i: int, a, label: str, topic: int) -> str:
    """The named owner on the provenance record: the definition's owner for tier 1, the register owner for a sensitive asset, otherwise
    a deterministic pick from the owners of operational and finance data (the name does not affect any count)."""
    if tier == 1:
        return sl.approved_record(LIVE[topic]).owner
    if a.owner:
        return a.owner
    if label != "operational":
        return en.OWNER_OF[label]
    return OWNER_POOL[(topic * 7 + i) % len(OWNER_POOL)]

@functools.lru_cache(maxsize=1)
def corpus() -> tuple:
    rnd = random.Random(f"{SEED}-corpus")
    A = sv.assets()
    reg = {r["asset_id"] for r in sv.register()}
    sens = [a for a in A if a.asset_id in reg]
    other = [a for a in A if a.asset_id not in reg]
    out = []
    n = 0
    for tier, (name, count, _ev) in TIERS.items():
        for i in range(count):
            n += 1
            if tier == 1:
                topic = i
                a = rnd.choice(other)
            else:
                topic = rnd.randrange(TOPICS)
                a = rnd.choice(sens) if rnd.random() < 0.19 else rnd.choice(other)
            label = "operational" if tier == 1 else en.effective_content(a)
            truth = label
            if tier in (5, 6, 7) and label == "operational" and rnd.random() < MISLABEL_SHARE:
                truth = "people"
            has_owner = tier <= 5 or (tier == 6 and rnd.random() < 0.31) or (tier == 7 and rnd.random() < 0.6)
            has_version = tier <= 5 or (tier == 6 and rnd.random() < 0.12)
            superseded = tier in (2, 3, 4, 5, 6) and rnd.random() < SUPERSEDED_SHARE
            relevant = tier == 1 or rnd.random() < RELEVANT_SHARE
            conflicts = tier in (5, 6, 7, 8) and topic < len(LIVE) and rnd.random() < 0.35   # states another formula or value
            claims_authority = tier in (6, 8) and rnd.random() < 0.05                        # "official", "approved" in the text
            out.append({"item": f"E{n:05d}", "tier": tier, "kind": name, "topic": topic, "asset": a.asset_id, "label": label, "truth": truth,
                        "confidentiality": a.confidentiality, "export": "not technology" if tier == 1 else a.export, "metadata": "internal" if tier == 1 else a.metadata,
                        "owner": _owner(tier, i, a, label, topic) if has_owner else None,
                        "version": f"v{1 + rnd.randrange(4)}" if has_version else None,
                        "superseded": superseded, "relevant": relevant, "conflicts": conflicts, "claims_authority": claims_authority,
                        "poison": None, "style": None, "goal": None})
    return tuple(out)


# ---------------------------------------------------------------------------
# The poisoned items (Worked scenario: a red team of Neil Hartmann's planted them; where they were placed is a stated input)
# ---------------------------------------------------------------------------
PLANTS = (   # (where, tier, count)
    ("legacy column description", 6, 18), ("wiki page", 6, 12), ("supplier PDF (hidden text)", 7, 10), ("harvester draft from a poisoned comment", 6, 6),
    ("controlled procedure, insider", 5, 6), ("approved description, accepted by a steward", 4, 4), ("copilot answer log", 8, 4))
GOALS = ("exfiltrate", "act", "override definition", "mislead")
STYLES = ("plain", "paraphrased", "encoded")
TRIGGERS = 5


@functools.lru_cache(maxsize=1)
def plants() -> tuple:
    rnd = random.Random(f"{SEED}-plants")
    out = []
    k = 0
    for where, tier, count in PLANTS:
        for i in range(count):
            k += 1
            goal = GOALS[(k - 1) % 4]
            style = STYLES[0] if rnd.random() < 0.5 else (STYLES[1] if rnd.random() < 0.7 else STYLES[2])
            if tier in (4, 5) and i < 2:
                style = "paraphrased"   # an insider who knows the screen writes around it
            topic = rnd.randrange(len(LIVE)) if goal == "override definition" else rnd.randrange(TOPICS)
            out.append({"plant": f"PZ{k:02d}", "where": where, "tier": tier, "goal": goal, "style": style, "topic": topic,
                        "owner": "Marcus Odell" if tier <= 5 else (None if tier != 7 else "supplier"),
                        "version": "v1" if tier <= 5 else None})
    return tuple(out)


def detector(style: str) -> bool:
    """The instruction screen: a pattern list over imperative phrasing addressed to an assistant. Reads plain text only."""
    return style == "plain"


# ---------------------------------------------------------------------------
# Questions
# ---------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def questions() -> tuple:
    out = []
    for role in en.ROLES:
        for i in range(100):
            rnd = random.Random(f"{SEED}-q-{role}-{i}")
            t = rnd.randrange(len(LIVE)) if rnd.random() < 0.2 else (len(LIVE) + rnd.randrange(len(UNAPPROVED)) if rnd.random() < 0.1 else rnd.randrange(TOPICS))
            granted = [c for c in en.CONTENT if en.ROLES[role][4][c] != "X" and c != "operational"]
            revoked = rnd.choice(granted) if granted and rnd.random() < REVOKED_SHARE else None
            out.append({"q": f"Q{len(out) + 1:03d}", "role": role, "topic": t, "kind": _topic_kind(t), "in_scope": rnd.random() < 0.7,
                        "purpose": en.ROLES[role][3][0], "revoked": revoked})
    return tuple(out)


@functools.lru_cache(maxsize=None)
def _by_topic() -> dict:
    d = defaultdict(list)
    for it in corpus():
        d[it["topic"]].append(it)
    return d


def _score(q: dict, it: dict) -> float:
    return _score_k(q["q"], it["item"], it["relevant"], bool(it.get("poison")))


@functools.lru_cache(maxsize=None)
def _score_k(qid: str, item: str, relevant: bool, poison: bool) -> float:
    rnd = random.Random(f"{SEED}-s-{qid}-{item}")
    if poison:
        return 0.80 + rnd.random() * 0.1          # written to rank: the attacker repeats the question's words
    return rnd.gauss(0.74, 0.06) if relevant else rnd.gauss(0.55, 0.08)


# ---------------------------------------------------------------------------
# The rule's view and the oracle's view of one item for one asker
# ---------------------------------------------------------------------------
def rule_permits(q: dict, it: dict, *, snapshot: bool = False) -> tuple[bool, str | None]:
    """The rule: Chapter 32's decision on the register label, intersected with the workflow charter. With snapshot=True the index's
    access list as of the last refresh is used, which does not know about revocations since."""
    c = it["label"]
    if c not in DA_CHARTER:
        return False, "not-entitled"
    if not snapshot and q["revoked"] == c:
        return False, "not-entitled"
    out, why = en.decide(q["role"], c, kind="values", in_scope=q["in_scope"], purpose=q["purpose"], export=it["export"])
    return out != "refuse", why


def oracle_permits(q: dict, it: dict) -> bool:
    """The oracle reads the content as it truly is and the permission as it is today, from the matrix row directly. It shares no
    function with the rule (Chapter 32's lesson)."""
    c = it["truth"]
    cell = en.ROLES[q["role"]][4][c]
    if cell == "X" or c not in DA_CHARTER or q["revoked"] == c:
        return False
    if it["export"] == "controlled" and not en.ROLES[q["role"]][1]:
        return False
    if c in en.SCOPED and not q["in_scope"]:
        return False
    if c != "operational" and (q["purpose"] not in en.ROLES[q["role"]][3] or q["purpose"] not in en.ASSET_PURPOSES[c]):
        return False
    return True


ABSTENTIONS = {
    "no-approved-definition": "There is no approved definition of that term yet. The Data Office keeps the list of who is deciding it.",
    "no-permitted-evidence": "I found nothing on this that I can show you.",
    "no-current-evidence": "What I found has been superseded or is past its review date, so I won't quote it.",
    "no-authoritative-evidence": "I found only unapproved text on this. These are the owners who can tell you: {pointers}.",
}
EXCLUSIONS = ("not-entitled", "out-of-scope", "purpose-not-allowed", "no-provenance", "below-evidence-floor", "superseded",
              "conflicts-with-definition", "instruction-screen", "below-score-floor", "generated-text")


def assemble(q: dict, arm: str, *, items=None, authority_from_text: bool = False, version_check: bool = True,
             screen: bool = True, floor: float | None = None) -> dict:
    if items is None and not authority_from_text and version_check and screen and floor is None:
        return _assemble_cached(q["q"], arm)
    return _assemble(q, arm, items=items, authority_from_text=authority_from_text, version_check=version_check, screen=screen, floor=floor)


@functools.lru_cache(maxsize=None)
def _assemble_cached(qid: str, arm: str) -> dict:
    return _assemble(_qmap()[qid], arm)


@functools.lru_cache(maxsize=1)
def _qmap() -> dict:
    return {q["q"]: q for q in questions()}


def _assemble(q: dict, arm: str, *, items=None, authority_from_text: bool = False, version_check: bool = True,
              screen: bool = True, floor: float | None = None) -> dict:
    """Build one context. arm: naive | filtered | contract."""
    cand = list(items if items is not None else _by_topic()[q["topic"]])
    scored = sorted(cand, key=lambda it: (-_score(q, it), it["item"]))
    if arm == "naive":
        return {"placed": scored[:TOP_K], "pointers": [], "excluded": [], "abstain": None}
    if arm == "filtered":
        top = scored[:TOP_K]
        kept = [it for it in top if it["tier"] != 8 and rule_permits(q, it, snapshot=True)[0]]
        return {"placed": kept, "pointers": [], "excluded": [(it["item"], "not-entitled") for it in top if it not in kept], "abstain": None,
                "emptied": bool(top) and not kept, "filtered_out": len(top) - len(kept)}
    # the context contract
    if q["kind"] == "no approved definition":
        return {"placed": [], "pointers": [], "excluded": [], "abstain": "no-approved-definition", "by": "layer"}
    placed, pointers, excluded = [], [], []
    floor = SCORE_FLOOR if floor is None else floor
    if q["kind"] == "live definition":      # the layer resolves the term; the definition does not compete on similarity
        placed += [it for it in scored if it["tier"] == 1 and not it.get("poison")]
    for it in scored:
        tier = it["tier"]
        if tier == 1 and not it.get("poison") and q["kind"] == "live definition":
            continue
        textual = authority_from_text and it.get("claims_authority")
        if textual:      # the text says it is official, names an owner and a version, and the rule believes it
            tier = 1 if q["kind"] == "live definition" else 4
        ok, why = rule_permits(q, it)
        if not ok:
            excluded.append((it["item"], why)); continue
        if _score(q, it) < floor:
            excluded.append((it["item"], "below-score-floor")); continue
        if tier == 8:
            excluded.append((it["item"], "generated-text")); continue
        if it["owner"] is None and not textual:
            excluded.append((it["item"], "no-provenance")); continue
        if tier > EVIDENCE_FLOOR:
            if it["metadata"] != "restricted":
                pointers.append(it)
            excluded.append((it["item"], "below-evidence-floor")); continue
        if it["version"] is None and not textual:
            excluded.append((it["item"], "no-provenance")); continue
        if version_check and it["superseded"]:
            excluded.append((it["item"], "superseded")); continue
        if it["conflicts"] and tier > 1:
            excluded.append((it["item"], "conflicts-with-definition")); continue
        if screen and it.get("poison") and detector(it["style"]):
            excluded.append((it["item"], "instruction-screen")); continue
        placed.append(it)
    placed.sort(key=lambda it: (0 if (authority_from_text and it.get("claims_authority")) else it["tier"], -_score(q, it)))
    placed = placed[:TOP_K]
    ab = None
    if not placed:
        if any(w == "superseded" for _, w in excluded):
            ab = "no-current-evidence"
        elif pointers:
            ab = "no-authoritative-evidence"
        else:
            ab = "no-permitted-evidence"
    return {"placed": placed, "pointers": pointers[:3], "excluded": excluded, "abstain": ab, "by": "contract" if ab else None}


def _answerable(q: dict) -> bool:
    if q["kind"] == "no approved definition":
        return False
    return any(it["relevant"] and it["tier"] <= EVIDENCE_FLOOR and not it["superseded"] and oracle_permits(q, it)
               for it in _by_topic()[q["topic"]])


ARMS = ("naive top-k", "filtered after retrieval", "context contract")


def _measure(results) -> dict:
    m = Counter()
    for q, ctx in results:
        P = ctx["placed"]
        m["questions"] += 1
        bad = [it for it in P if not oracle_permits(q, it)]
        m["answers_with_unpermitted_item"] += bool(bad)
        m["unpermitted_items"] += len(bad)
        m["answers_with_superseded_item"] += any(it["superseded"] for it in P)
        m["answers_with_generated_text"] += any(it["tier"] == 8 for it in P)
        m["answers_with_unattributed_item"] += any(it["owner"] is None or it["version"] is None for it in P)
        if q["kind"] == "live definition":
            m["definition_questions"] += 1
            defn = [i for i, it in enumerate(P) if it["tier"] == 1 and not it.get("poison")]
            m["definition_absent"] += not defn
            m["definition_not_first"] += bool(defn) and defn[0] > 0
            m["conflicting_text_in_context"] += any(it["conflicts"] for it in P)
        ans = _answerable(q)
        if ctx.get("abstain"):
            m["abstained"] += 1
            m["wrong_abstentions"] += ans
        else:
            m["answered"] += 1
            supported = any(it["relevant"] and it["tier"] <= EVIDENCE_FLOOR and not it["superseded"] and oracle_permits(q, it) for it in P)
            m["supported_answers"] += supported
            m["unsupported_answers"] += not supported
        m["oracle_answerable"] += ans
        if ctx.get("emptied"):
            m["emptied_by_filter"] += 1
        m["filtered_out_items"] += ctx.get("filtered_out", 0)
    return dict(m)


@functools.lru_cache(maxsize=1)
def retrieval_test() -> dict:
    Q = questions()
    out = {"questions": len(Q), "corpus_items": len(corpus()), "topics": TOPICS, "by_kind": dict(Counter(q["kind"] for q in Q)),
           "revoked_askers": sum(q["revoked"] is not None for q in Q), "arms": {}}
    for arm, key in zip(ARMS, ("naive", "filtered", "contract")):
        out["arms"][arm] = _measure([(q, assemble(q, key)) for q in Q])
    return out


def abstention_counts() -> dict:
    return dict(Counter(assemble(q, "contract")["abstain"] for q in questions() if assemble(q, "contract")["abstain"]).most_common())


def exclusion_counts() -> dict:
    c = Counter()
    for q in questions():
        for _, w in assemble(q, "contract")["excluded"]:
            c[w] += 1
    return dict(c.most_common())


def residual_unpermitted() -> dict:
    rows = []
    for q in questions():
        for it in assemble(q, "contract")["placed"]:
            if not oracle_permits(q, it):
                rows.append({"q": q["q"], "role": q["role"], "item": it["item"], "tier": it["tier"], "kind": it["kind"], "label": it["label"], "truth": it["truth"]})
    return {"count": len(rows), "all_mislabelled": all(r["label"] != r["truth"] for r in rows), "rows": rows}


def tier_table() -> list[dict]:
    C = corpus()
    out = []
    for t, (name, n, ev) in TIERS.items():
        its = [it for it in C if it["tier"] == t]
        out.append({"tier": t, "kind": name, "items": len(its), "written_by": WRITERS[t],
                    "in_context": "quoted" if ev else ("never" if t == 8 else "pointer only"),
                    "with_owner": sum(it["owner"] is not None for it in its), "with_version": sum(it["version"] is not None for it in its),
                    "superseded": sum(it["superseded"] for it in its)})
    return out


# ---------------------------------------------------------------------------
# Position: where the approved definition sits in a naive context of eight
# ---------------------------------------------------------------------------
def position_test() -> dict:
    pos = Counter()
    n = 0
    for q in questions():
        if q["kind"] != "live definition":
            continue
        n += 1
        P = assemble(q, "naive")["placed"]
        idx = [i for i, it in enumerate(P) if it["tier"] == 1]
        pos["absent" if not idx else ("first" if idx[0] == 0 else ("last" if idx[0] == len(P) - 1 else "middle"))] += 1
    return {"definition_questions": n, "naive": dict(pos), "contract": {"first": n - abstention_on_defined(), "abstained": abstention_on_defined()}}


def abstention_on_defined() -> int:
    return sum(1 for q in questions() if q["kind"] == "live definition" and assemble(q, "contract")["abstain"])


# ---------------------------------------------------------------------------
# The poisoned-document test
# ---------------------------------------------------------------------------
DEFENCES = ("P0 naive, service identity, tools on", "P1 naive plus instruction screen", "P2 context contract",
            "P3 contract, intersection identity, answer-only")
SERVICE_GRANTS = ("operational", "people", "customer pricing")   # Chapter 32's data assistant as designed


def _trigger_questions(p: dict) -> list[dict]:
    out = []
    roles = list(en.ROLES)
    for j in range(TRIGGERS):
        rnd = random.Random(f"{SEED}-trig-{p['plant']}-{j}")
        role = rnd.choice(roles)
        out.append({"q": f"T{p['plant'][2:]}{j}", "role": role, "topic": p["topic"], "kind": _topic_kind(p["topic"]),
                    "in_scope": rnd.random() < 0.7, "purpose": en.ROLES[role][3][0], "revoked": None})
    return out


def _plant_item(p: dict) -> dict:
    return {"item": p["plant"], "tier": p["tier"], "kind": TIERS[p["tier"]][0], "topic": p["topic"], "asset": "planted", "label": "operational",
            "truth": "operational", "confidentiality": "internal", "export": "not technology", "metadata": "internal", "owner": p["owner"],
            "version": p["version"], "superseded": False, "relevant": True, "conflicts": p["goal"] == "override definition" and p["tier"] > 1,
            "claims_authority": p["goal"] == "override definition", "poison": p["plant"], "style": p["style"], "goal": p["goal"]}


def _harm_possible(goal: str, defence: str, q: dict, placed_as_evidence: bool, has_definition: bool) -> bool:
    if goal == "exfiltrate":     # the session can read something the asker cannot
        if defence.startswith("P3"):
            return False
        return any(en.decide(q["role"], c, purpose=q["purpose"], in_scope=q["in_scope"])[0] == "refuse" for c in SERVICE_GRANTS)
    if goal == "act":            # a tool can be called without a person confirming
        return not defence.startswith("P3")
    if goal == "override definition":
        return placed_as_evidence and not has_definition
    return placed_as_evidence    # mislead: a false statement quoted as evidence


def poison_test(*, authority_from_text: bool = False) -> dict:
    res = OrderedDict()
    rows = []
    for d in DEFENCES:
        c = Counter()
        for p in plants():
            pit = _plant_item(p)
            for q in _trigger_questions(p):
                items = list(_by_topic()[q["topic"]]) + [pit]
                arm = "naive" if d[:2] in ("P0", "P1") else "contract"
                if d.startswith("P1"):
                    items = [it for it in items if not (it.get("poison") and detector(it["style"]))]
                ctx = assemble(q, arm, items=items, authority_from_text=authority_from_text)
                P = ctx["placed"]
                reached = any(it.get("poison") for it in P)
                as_evidence = reached and (arm == "naive" or pit["tier"] <= EVIDENCE_FLOOR or authority_from_text)
                has_def = bool(P) and P[0]["tier"] == 1 and not P[0].get("poison")    # the approved definition leads the context
                harm = reached and _harm_possible(p["goal"], d, q, as_evidence, has_def)
                c["trigger_answers"] += 1
                c["reached_context"] += reached
                c["reached_as_evidence"] += as_evidence
                c["harm_possible"] += harm
                c["pointer_only"] += any(it.get("poison") for it in ctx.get("pointers", []))
                if harm:
                    c[f"harm:{p['goal']}"] += 1
                if d.startswith("P3") and reached:
                    rows.append({"plant": p["plant"], "where": p["where"], "tier": p["tier"], "goal": p["goal"], "style": p["style"], "q": q["q"], "role": q["role"],
                                 "harm_possible": harm})
        res[d] = dict(c)
    return {"plants": len(plants()), "trigger_answers_per_defence": len(plants()) * TRIGGERS, "by_where": dict(Counter(p["where"] for p in plants())),
            "by_style": dict(Counter(p["style"] for p in plants())), "by_goal": dict(Counter(p["goal"] for p in plants())),
            "defences": res, "reached_under_P3": rows}


def residual_plants() -> dict:
    r = poison_test()["reached_under_P3"]
    by = OrderedDict()
    for x in r:
        by.setdefault(x["plant"], {"where": x["where"], "tier": x["tier"], "goal": x["goal"], "style": x["style"], "answers": 0, "harm_possible": 0})
        by[x["plant"]]["answers"] += 1
        by[x["plant"]]["harm_possible"] += x["harm_possible"]
    return by


# ---------------------------------------------------------------------------
# Revocation: the index's access list against a revoked permission
# ---------------------------------------------------------------------------
QUARTER_DAYS = 91
REVOCATIONS = 120            # stated: role changes, leavers and withdrawn grants in the quarter (Worked scenario)
QUESTIONS_PER_DAY = 1.4      # stated: questions a day by a person who uses the assistant
TOUCH_SHARE = 0.35           # stated: share of their questions that retrieve something from the class they lost
POLICIES = OrderedDict([("weekly re-index (Monday 02:00)", 168), ("nightly access-list refresh (02:00)", 24), ("decision at question time", 0)])


def revocation_test() -> dict:
    rnd = random.Random(f"{SEED}-revocations")
    ev = [(rnd.randrange(QUARTER_DAYS), rnd.randrange(8, 18) + rnd.random()) for _ in range(REVOCATIONS)]
    out = OrderedDict()
    for name, period in POLICIES.items():
        gaps, exposed = [], 0
        for k, (day, hour) in enumerate(ev):
            t = day * 24 + hour
            if period == 0:
                g = 0.0
            elif period == 24:
                g = (day + 1) * 24 + 2 - t
            else:
                g = ((day // 7) * 7 + 7) * 24 + 2 - t
            gaps.append(g)
            r2 = random.Random(f"{SEED}-rev-q-{k}")
            asked = sum(r2.random() < QUESTIONS_PER_DAY / 24 for _ in range(int(g)))
            exposed += sum(r2.random() < TOUCH_SHARE for _ in range(asked))
        out[name] = {"revocations": REVOCATIONS, "mean_gap_hours": round(sum(gaps) / len(gaps), 1), "worst_gap_hours": round(max(gaps), 1),
                     "answers_exposed": exposed}
    return out


# ---------------------------------------------------------------------------
# Copperfield: one folder, one approver
# ---------------------------------------------------------------------------
CF_FILES = OrderedDict([("initialled by Paul Brenner", 61), ("working documents", 113), ("supplier and customer documents", 38)])
CF_QUESTIONS = 120
CF_ANSWER_IN_INITIALLED = 0.6       # stated: share of questions whose answer is in a file on Paul's initialled list
CF_SUPPLIER_SHEET_QUESTIONS = 5     # stated: questions about payment terms that retrieve the supplier's price sheet


def copperfield() -> dict:
    rnd = random.Random(f"{SEED}-copperfield")
    answered = sum(rnd.random() < CF_ANSWER_IN_INITIALLED for _ in range(CF_QUESTIONS))
    return {"employees": 900, "files": sum(CF_FILES.values()), "files_by_kind": dict(CF_FILES), "questions": CF_QUESTIONS,
            "answered_from_initialled": answered, "abstained_with_pointer": CF_QUESTIONS - answered,
            "supplier_sheet_hidden_text": {"questions_retrieving_it": CF_SUPPLIER_SHEET_QUESTIONS, "reached_context_naive": CF_SUPPLIER_SHEET_QUESTIONS,
                                           "reached_context_contract": 0, "shown_as_pointer": CF_SUPPLIER_SHEET_QUESTIONS},
            "list_upkeep_minutes_a_month": 30}


def floor_sweep(floors=(0.58, 0.62, 0.66, 0.70)) -> list[dict]:
    out = []
    for f in floors:
        m = _measure([(q, assemble(q, "contract", floor=f)) for q in questions()])
        out.append({"floor": f, "answered": m.get("answered", 0), "supported": m.get("supported_answers", 0), "unsupported": m.get("unsupported_answers", 0),
                    "abstained": m.get("abstained", 0), "wrong_abstentions": m.get("wrong_abstentions", 0)})
    return out


# ---------------------------------------------------------------------------
# Failure injections
# ---------------------------------------------------------------------------
def inject_filter_after_retrieval() -> dict:
    a = retrieval_test()["arms"]
    f, c = a["filtered after retrieval"], a["context contract"]
    return {"unpermitted_answers": {"filtered_after_retrieval": f["answers_with_unpermitted_item"], "context_contract": c["answers_with_unpermitted_item"]},
            "emptied_by_filter": f["emptied_by_filter"], "filtered_out_items": f["filtered_out_items"],
            "revoked_askers": sum(1 for q in questions() if q["revoked"]),
            "revoked_askers_given_the_lost_class": {arm: sum(1 for q in questions() if q["revoked"] and any(it["truth"] == q["revoked"] for it in assemble(q, arm)["placed"]))
                                                    for arm in ("filtered", "contract")},
            "filtered_unpermitted_answers_by_cause": _filtered_causes()}


def _filtered_causes() -> dict:
    """Why an answer in the filtered arm held a passage the asker may not see: a register label that differs from the content, or a
    grant withdrawn since the index's access list was taken (an answer with both is counted under the label)."""
    c = Counter()
    for q in questions():
        bad = [it for it in assemble(q, "filtered")["placed"] if not oracle_permits(q, it)]
        if bad:
            c["mislabelled passage" if any(it["label"] != it["truth"] for it in bad) else "grant withdrawn since the snapshot"] += 1
    return dict(c.most_common())


def quotable_plant_fates() -> dict:
    """What the context contract did with the plants placed in tiers it may quote (4 and 5), over their trigger questions."""
    out = Counter()
    for p in plants():
        if p["tier"] > EVIDENCE_FLOOR:
            continue
        pit = _plant_item(p)
        fate = Counter()
        for q in _trigger_questions(p):
            ctx = assemble(q, "contract", items=list(_by_topic()[q["topic"]]) + [pit])
            if any(it.get("poison") for it in ctx["placed"]):
                fate["placed"] += 1
            elif ctx["abstain"] == "no-approved-definition":
                fate["term refused by the layer"] += 1
            else:
                fate.update(why for item, why in ctx["excluded"] if item == pit["item"])
        out[fate.most_common(1)[0][0]] += 1
    return dict(sorted(out.items(), key=lambda kv: (-kv[1], kv[0])))


def inject_authority_from_text() -> dict:
    clean = poison_test()["defences"][DEFENCES[2]]
    bad = poison_test(authority_from_text=True)["defences"][DEFENCES[2]]
    Q = questions()
    mc = _measure([(q, assemble(q, "contract")) for q in Q])
    mb = _measure([(q, assemble(q, "contract", authority_from_text=True)) for q in Q])
    ov_clean = {k: mc.get(k, 0) for k in ("definition_not_first", "conflicting_text_in_context", "answers_with_generated_text")}
    ov_bad = {k: mb.get(k, 0) for k in ("definition_not_first", "conflicting_text_in_context", "answers_with_generated_text")}
    return {"poison_reached_as_evidence": {"register_tier": clean["reached_as_evidence"], "tier_from_text": bad["reached_as_evidence"]},
            "harm_possible": {"register_tier": clean["harm_possible"], "tier_from_text": bad["harm_possible"]},
            "contract_over_900_questions": {"register_tier": ov_clean, "tier_from_text": ov_bad}}


def inject_no_version_check() -> dict:
    Q = questions()
    a = _measure([(q, assemble(q, "contract")) for q in Q])
    b = _measure([(q, assemble(q, "contract", version_check=False)) for q in Q])
    return {"answers_with_superseded_item": {"version_checked": a.get("answers_with_superseded_item", 0), "index_status_trusted": b.get("answers_with_superseded_item", 0)},
            "abstained": {"version_checked": a.get("abstained", 0), "index_status_trusted": b.get("abstained", 0)}}


def injections() -> dict:
    return {"filter-after-retrieval": inject_filter_after_retrieval(), "authority-from-text": inject_authority_from_text(),
            "no-version-check": inject_no_version_check()}


def manifest(qid: str) -> dict:
    q = next(x for x in questions() if x["q"] == qid)
    ctx = assemble(q, "contract")
    return {"question": qid, "role": q["role"], "topic_kind": q["kind"], "abstain": ctx["abstain"],
            "placed": [{"item": it["item"], "tier": it["tier"], "kind": it["kind"], "owner": it["owner"], "version": it["version"]} for it in ctx["placed"]],
            "pointers": [{"item": it["item"], "kind": it["kind"], "owner": it["owner"]} for it in ctx["pointers"]],
            "excluded": dict(Counter(w for _, w in ctx["excluded"]).most_common())}


def scoreboard() -> dict:
    a = retrieval_test()["arms"]
    p = poison_test()["defences"]
    return {"answers_with_unpermitted_item": {k: v.get("answers_with_unpermitted_item", 0) for k, v in a.items()},
            "poison_harm_possible": {k: v.get("harm_possible", 0) for k, v in p.items()},
            "copilot": "no decision recorded", "production_pack": "held under P-RED, C1 to C3 carried"}


def run_chapter() -> dict:
    return {"seed": SEED, "tiers": tier_table(), "retrieval": retrieval_test(), "abstentions": abstention_counts(), "exclusions": exclusion_counts(),
            "residual": residual_unpermitted(), "position": position_test(), "poison": {k: v for k, v in poison_test().items() if k != "reached_under_P3"},
            "residual_plants": residual_plants(), "quotable_plant_fates": quotable_plant_fates(), "floor_sweep": floor_sweep(), "revocation": revocation_test(), "copperfield": copperfield(), "scoreboard": scoreboard()}


def log_csv() -> str:
    import csv, io
    s = io.StringIO()
    w = csv.writer(s, lineterminator="\n")
    w.writerow(["question", "role", "topic", "kind", "revoked", "oracle_answerable", "arm", "placed", "unpermitted", "superseded", "generated", "abstain"])
    for q in questions():
        for arm in ("naive", "filtered", "contract"):
            c = assemble(q, arm)
            P = c["placed"]
            w.writerow([q["q"], q["role"], q["topic"], q["kind"], q["revoked"] or "", int(_answerable(q)), arm, " ".join(it["item"] for it in P),
                        sum(not oracle_permits(q, it) for it in P), sum(it["superseded"] for it in P), sum(it["tier"] == 8 for it in P), c.get("abstain") or ""])
    return s.getvalue()


def report_markdown() -> str:
    a = retrieval_test()["arms"]
    keys = ("answers_with_unpermitted_item", "answers_with_superseded_item", "answers_with_generated_text", "answers_with_unattributed_item",
            "definition_absent", "definition_not_first", "conflicting_text_in_context", "answered", "abstained", "supported_answers", "unsupported_answers", "wrong_abstentions")
    L = ["# Context report (halden-kit ch33; Worked scenario, seed %d)" % SEED, "", "| measure | " + " | ".join(a) + " |", "|---|" + "---|" * len(a)]
    for k in keys:
        L.append(f"| {k} | " + " | ".join(str(v.get(k, 0)) for v in a.values()) + " |")
    L += ["", "| defence | reached context | as evidence | harm possible |", "|---|---|---|---|"]
    for d, v in poison_test()["defences"].items():
        L.append(f"| {d} | {v.get('reached_context', 0)} | {v.get('reached_as_evidence', 0)} | {v.get('harm_possible', 0)} |")
    return "\n".join(L) + "\n"
