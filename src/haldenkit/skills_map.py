"""Chapter 53: the workforce after the tools (Worked scenario; no language model is called).

Chapter 52 ended with Owen Gallagher's question: who, in a bank, should write a sector card? This module holds what Halden built
to answer it for itself: a census of the duties the book's method creates (30 duties, each with exactly one accountable role),
the eight roles that carry them (the six the syllabus names, plus the agent sponsor and the skill or tool owner of Part C row 53),
the mapping of every role to the book's owner, steward and custodian, the sponsor and tool-owner loads read from Chapter 46's
identity plane and gateway, the skills map (14 skills x 8 roles), the current career language read from dated sources on
11 December 2026 (AS_OF), a disputed-metric case of 480 order lines with three figures for September 2032, a hiring panel's
rubric and two raters' scores, Copperfield's key-person line, and three failure injections.

The census inputs (who did which duty in the 90 days to Thu 30 Sep 2032, the people's titles and skills) are stated inputs of the
scenario. The identities, sponsors and tool owners are read from haldenkit.surface_brain (Chapter 46). Market figures are the sources'
own, with their dates. Seed 20261081.
"""
from __future__ import annotations

import datetime as dt
import random
from collections import Counter, OrderedDict

from . import surface_brain as sb

SEED = 20261081
AS_OF = dt.date(2026, 12, 11)               # the day the career-language sources were read
OWEN_ASKED = dt.date(2032, 8, 12)           # Thu: at the walk-through, Owen Gallagher asks who in a bank should write a card
CENSUS_START = dt.date(2032, 10, 4)         # Mon: the duty census begins
CENSUS_DONE = dt.date(2032, 10, 22)         # Fri: three weeks, fifteen working days
WINDOW_START = dt.date(2032, 7, 2)          # Fri: the ninety days the census reads in the artefacts' logs
WINDOW_END = dt.date(2032, 9, 30)           # Thu
MAP_REVIEW = dt.date(2032, 10, 28)          # Thu: the map is read with the people it names and with HR
JD_DEADLINE = dt.date(2032, 11, 5)          # Fri: job descriptions for the January 2033 cycle are due
COPPERFIELD_BUILD_START = dt.date(2032, 11, 9)   # Tue: Copperfield's purchasing manager builds the October certificate from the register
COPPERFIELD_BUILD_DONE = dt.date(2032, 11, 12)   # Fri
PANEL = dt.date(2032, 11, 16)               # Tue: the hiring panel for the governance engineer, three candidates, one case
MAP_ADOPTED = dt.date(2032, 12, 14)         # Tue: Elena signs HAL-ROLE-001

# ---------------------------------------------------------------- the nine roles (eight to be mapped, plus the executive owner)
EO, DPO, ST, AE, GE, DAE, CE, SP, SK = "EO", "DPO", "ST", "AE", "GE", "DAE", "CE", "SP", "SK"
OWNER, STEWARD, CUSTODIAN = "owner", "steward", "custodian"
ROLES = OrderedDict([
    (DPO, ("Data product owner", OWNER, "accountable for a product's purpose, acceptance and retirement")),
    (ST, ("Steward", STEWARD, "reviews and decides items for an owner")),
    (AE, ("Analytics engineer", CUSTODIAN, "builds and publishes the models and the semantic layer")),
    (GE, ("Governance engineer", CUSTODIAN, "builds the gates, rules and tests in code")),
    (DAE, ("Data and AI engineer", CUSTODIAN, "builds and runs the pipelines, agents and quality jobs")),
    (CE, ("Context engineer", CUSTODIAN, "assembles and tests what an agent is shown")),
    (SP, ("Agent sponsor", OWNER, "accountable for an agent identity's purpose, lifecycle and access")),
    (SK, ("Skill or tool owner", STEWARD, "reviews changes to a skill or a tool; for a tool, also holds the switch")),
])
BASELINE = (EO, ("Executive owner", OWNER, "owns a concept or a figure; not a job family"))
NEW_ROLES = (SP, SK)             # Part C row 53

# ---------------------------------------------------------------- the 30 duties
# id: (duty, chapters, artefact that proves it, kind of accountability, accountable role, responsible roles, appeared with agents)
DUTIES = OrderedDict([
    ("D01", ("Approve a business definition and sign it", "2, 16", "signed definition record", OWNER, EO, [ST], False)),
    ("D02", ("Draft a definition, with the conflicts and the evidence", "15-16", "definition draft with conflicts", STEWARD, ST, [ST], False)),
    ("D03", ("Publish an approved definition to the semantic layer with its context block", "11, 31", "layer commit", CUSTODIAN, AE, [AE, CE], False)),
    ("D04", ("Review a definition when one of its inputs changes", "2, 43", "change record", OWNER, EO, [ST], False)),
    ("D05", ("Name an owner for an unowned concept in two weeks, or withdraw it from agent use", "2, 9", "authority registry", OWNER, DPO, [ST], False)),
    ("D06", ("Accept a data product at the Production gate, and decide its retirement", "24", "gate register entry", OWNER, DPO, [ST, GE], False)),
    ("D07", ("Keep the gate register so that a third person can rebuild it", "24", "gate register", CUSTODIAN, GE, [GE], False)),
    ("D08", ("Read the readiness register and decide each amber condition", "18", "readiness register", OWNER, DPO, [ST], False)),
    ("D09", ("Run the keyed set and the evaluation slice for a change", "27-28, 48", "keyed-set result", CUSTODIAN, DAE, [DAE, CE], False)),
    ("D10", ("Write the Never-List tests and run them after every update", "44", "Never-List test log", CUSTODIAN, GE, [GE, DAE], False)),
    ("D11", ("Read the parser report and label each edge observed, declared or inferred", "13-14", "parser report", CUSTODIAN, DAE, [DAE], False)),
    ("D12", ("Confirm or reject a lineage edge that needs a person", "14", "steward queue log", STEWARD, ST, [ST], False)),
    ("D13", ("Decide each quality finding and approve each correction per record", "36-38", "approval log", STEWARD, ST, [ST], False)),
    ("D14", ("Run the quality agents' schedules and their runtime", "36", "job log", CUSTODIAN, DAE, [DAE], False)),
    ("D15", ("Decide who may see which rows", "32-33", "entitlement source", OWNER, EO, [ST], False)),
    ("D16", ("Apply the entitlement before retrieval, at the gateway", "32, 46", "gateway log", CUSTODIAN, GE, [GE, AE], False)),
    ("D17", ("Register each agent identity with a sponsor, a purpose and an end date", "46", "identity plane", OWNER, SP, [GE], True)),
    ("D18", ("Attest every six months that each agent is still needed and correctly scoped", "46", "attestation record", OWNER, SP, [SP], True)),
    ("D19", ("Hand a leaving sponsor's agents to a named person the same day", "46", "sponsor change record", OWNER, EO, [SP, GE], True)),
    ("D20", ("Pull a tool or an agent's switch, and restore it after the conformance test", "46", "kill-drill record", CUSTODIAN, SK, [GE, DAE], True)),
    ("D21", ("Review each change to a skill or instruction file and test it against the previous version", "39, 48", "skill pull-request record", STEWARD, SK, [CE, DAE], True)),
    ("D22", ("Change a skill in the same pull request as the model it describes", "39, 48", "pull-request check", STEWARD, SK, [AE, CE], True)),
    ("D23", ("Keep each tool's description, scope and version, and its conformance test", "46", "tool register", CUSTODIAN, SK, [DAE], True)),
    ("D24", ("Produce evidence on request within the stated time", "42", "evidence drill record", CUSTODIAN, GE, [ST, DAE], False)),
    ("D25", ("Hold the claim status of every number in a board document", "6-7", "claim register", STEWARD, ST, [ST], False)),
    ("D26", ("Read the register of methods and gates each quarter and sign it with the date", "24, 51", "signed register page", OWNER, EO, [ST], False)),
    ("D27", ("Keep the runbook and run the cold read", "49", "cold-read record", CUSTODIAN, DAE, [DAE], False)),
    ("D28", ("Take the rota for the night call", "49", "rota and incident log", CUSTODIAN, DAE, [DAE], False)),
    ("D29", ("Assemble the context an agent workflow is shown, within its budget", "33", "context specification", CUSTODIAN, CE, [CE, AE], True)),
    ("D30", ("Test retrieval against the golden set and record the misses", "28, 33", "retrieval test record", CUSTODIAN, CE, [CE, ST], True)),
])
EVENT_DRIVEN = {"D19"}                   # triggered only when a sponsor leaves; no doer in the window is not an orphan

# ---------------------------------------------------------------- the people (stated inputs of the census)
HR_TITLE = OrderedDict([
    ("Elena Vasquez", "Chief Data and Analytics Officer"), ("Ravi Sundaram", "Head of Data Platform Engineering"),
    ("Hannah Voss", "Product Owner, Data Tooling"), ("Priya Raman", "Data Platform Engineer"), ("Tomás Ortega", "Data Engineer"),
    ("Mei Tanaka", "Platform Engineer"), ("Kofi Mensah", "Senior Analyst, Financial Planning"),
    ("Teresa Lund", "Senior Analyst, Manufacturing Finance"), ("Javier Trevino", "Plant Controller, P19 Saltillo"),
    ("Rodrigo Salas", "Production Planner, P19 Saltillo"), ("Denise Okafor", "Master Data Analyst"),
    ("Marcus Odell", "Vice President of Plant Operations"), ("Walt Brubaker", "Director of Manufacturing Finance"),
    ("Steven Kaminski", "Chief Financial Officer"), ("Ingrid Solberg", "Chief Privacy and Compliance Officer"),
    ("Joanna Kessler", "Director of Procurement"), ("Carl Henriksen", "Chief Operating Officer"),
    ("Neil Hartmann", "Chief Information Security Officer"), ("Arjun Mehta", "Drawings systems lead"),
])
DATA_OFFICE = ["Elena Vasquez", "Ravi Sundaram", "Hannah Voss", "Priya Raman", "Tomás Ortega", "Mei Tanaka", "Kofi Mensah",
               "Teresa Lund", "Javier Trevino", "Rodrigo Salas", "Denise Okafor"]     # the eleven the census asked about by name
TITLE_KEYWORDS = [("Product Owner", DPO), ("Steward", ST), ("Analytics Engineer", AE), ("Governance Engineer", GE),
                  ("Context Engineer", CE), ("Data Engineer", DAE), ("Platform Engineer", DAE), ("Data Platform Engineering", DAE)]


def title_implies(person: str) -> str | None:
    t = HR_TITLE[person]
    for kw, role in TITLE_KEYWORDS:
        if kw.lower() in t.lower():
            return role
    return None


def _sponsors() -> dict:
    return _active_identities()["by_sponsor"]


def _active_identities() -> dict:
    act = {k: v for k, v in sb.IDENTITIES.items() if v[10] in ("kept", "narrowed")}
    by_sponsor, by_tech = Counter(), Counter()
    for k, v in act.items():
        by_sponsor[v[7]] += 1
        tech = "Tomás Ortega" if v[8].startswith("Greg Pilling") else v[8]   # U4's technical owner moved to Halden at the hand-over (H01)
        by_tech[tech] += 1
    return {"active": sorted(act), "by_sponsor": dict(by_sponsor), "by_tech": dict(by_tech)}


def _tool_owners() -> dict:
    per = Counter()
    for s, v in sb.ac.SERVERS.items():
        n = len(v["tools"]) + len(sb.NEW_TOOLS.get(s, []))
        per[v["owner"] or "(no owner: refused)"] += n
    return dict(per)


HOLDERS = OrderedDict([
    (EO, ["Marcus Odell", "Walt Brubaker", "Steven Kaminski", "Ingrid Solberg", "Elena Vasquez"]),
    (DPO, ["Hannah Voss", "Marcus Odell", "Joanna Kessler"]),
    (ST, ["Kofi Mensah", "Teresa Lund", "Javier Trevino", "Rodrigo Salas", "Denise Okafor"]),
    (AE, ["Kofi Mensah", "Tomás Ortega"]),
    (GE, ["Ravi Sundaram", "Priya Raman"]),
    (DAE, ["Ravi Sundaram", "Priya Raman", "Tomás Ortega", "Mei Tanaka"]),
    (CE, ["Hannah Voss", "Priya Raman"]),
])


def holders() -> OrderedDict:
    h = OrderedDict(HOLDERS)
    h[SP] = sorted(_sponsors())
    h[SK] = sorted(k for k in _tool_owners() if not k.startswith("("))
    return h


# who did each duty in the ninety days to Thu 30 Sep 2032, read from the duty's artefact log (stated inputs)
DOERS = {
    "D01": ["Marcus Odell", "Walt Brubaker", "Steven Kaminski"], "D02": ["Kofi Mensah", "Teresa Lund", "Javier Trevino", "Rodrigo Salas"],
    "D03": ["Kofi Mensah", "Tomás Ortega"], "D04": ["Marcus Odell", "Walt Brubaker"], "D05": ["Hannah Voss"],
    "D06": ["Hannah Voss", "Marcus Odell", "Joanna Kessler"], "D07": ["Ravi Sundaram", "Priya Raman"],
    "D08": ["Hannah Voss", "Teresa Lund"], "D09": ["Priya Raman"], "D10": ["Priya Raman"], "D11": ["Tomás Ortega"],
    "D12": ["Teresa Lund"], "D13": ["Denise Okafor"], "D14": ["Tomás Ortega", "Mei Tanaka"], "D15": ["Walt Brubaker", "Ingrid Solberg"],
    "D16": ["Ravi Sundaram"], "D17": ["Hannah Voss", "Ravi Sundaram"],
    "D18": ["Walt Brubaker", "Joanna Kessler", "Carl Henriksen", "Elena Vasquez", "Javier Trevino", "Ingrid Solberg", "Steven Kaminski"],
    "D19": [], "D20": ["Ravi Sundaram", "Priya Raman"], "D21": ["Priya Raman"], "D22": [], "D23": ["Priya Raman", "Ravi Sundaram"],
    "D24": ["Ravi Sundaram", "Priya Raman", "Kofi Mensah"], "D25": ["Kofi Mensah"], "D26": ["Elena Vasquez"],
    "D27": ["Mei Tanaka", "Tomás Ortega"], "D28": ["Ravi Sundaram", "Priya Raman", "Tomás Ortega", "Mei Tanaka"],
    "D29": ["Hannah Voss", "Priya Raman"], "D30": [],
}


def duty_map() -> dict:
    ids = list(DUTIES)
    a = Counter(v[4] for v in DUTIES.values())
    r = Counter(x for v in DUTIES.values() for x in v[5])
    kinds = Counter(v[3] for v in DUTIES.values())
    by_role = OrderedDict()
    for role in [EO] + list(ROLES):
        mine = [k for k, v in DUTIES.items() if v[4] == role]
        by_role[role] = {"accountable": len(mine), "responsible": r.get(role, 0),
                         "kinds": dict(Counter(DUTIES[k][3] for k in mine))}
    one_a = all(isinstance(v[4], str) and v[4] in by_role for v in DUTIES.values())
    return {"duties": len(ids), "one_accountable_each": one_a, "accountable_total": sum(a.values()), "kinds": dict(kinds),
            "by_role": by_role, "appeared_with_agents": sum(1 for v in DUTIES.values() if v[6]),
            "new_roles_accountable": sum(a.get(x, 0) for x in NEW_ROLES)}


def role_mapping() -> list:
    rows = []
    for role, (name, kind, what) in ROLES.items():
        mine = [k for k, v in DUTIES.items() if v[4] == role]
        kinds = Counter(DUTIES[k][3] for k in mine)
        rows.append({"role": role, "name": name, "maps_to": kind, "what": what, "accountable": len(mine),
                     "responsible": sum(1 for v in DUTIES.values() if role in v[5]), "kinds": dict(kinds),
                     "duties_by_kind_match": all(DUTIES[k][3] == kind for k in mine) if role != SK else None})
    return rows


def census() -> dict:
    days = (WINDOW_END - WINDOW_START).days
    orphans = [k for k, d in DOERS.items() if not d and k not in EVENT_DRIVEN]
    single = [k for k, d in DOERS.items() if len(d) == 1]
    load = Counter(p for d in DOERS.values() for p in d)
    hold = holders()
    # a doer must hold the accountable or a responsible role of the duty
    bad = []
    for k, d in DOERS.items():
        v = DUTIES[k]
        ok_roles = [v[4]] + list(v[5])
        for p in d:
            if not any(p in hold.get(rl, []) for rl in ok_roles):
                bad.append((k, p))
    persons = []
    for p in DATA_OFFICE:
        roles = [rl for rl, hs in hold.items() if p in hs]
        imp = title_implies(p)
        persons.append({"person": p, "title": HR_TITLE[p], "duties_done": load.get(p, 0), "roles_held": roles,
                        "title_implies": imp, "title_names_a_role_held": imp in roles if imp else False,
                        "single_doer_of": [k for k in single if DOERS[k] == [p]]})
    new = [k for k, v in DUTIES.items() if v[6]]
    return {"window_days": days, "duties": len(DUTIES), "with_a_doer": sum(1 for d in DOERS.values() if d),
            "orphans": orphans, "event_driven_without_doer": sorted(EVENT_DRIVEN & {k for k, d in DOERS.items() if not d}),
            "single_doer": single, "doer_not_in_a_role_of_the_duty": bad,
            "people_asked_by_name": len(DATA_OFFICE), "persons": persons,
            "title_names_a_role_held": sum(1 for x in persons if x["title_names_a_role_held"]),
            "title_names_no_role": sum(1 for x in persons if not x["title_implies"]),
            "most_duties": sorted(load.items(), key=lambda kv: (-kv[1], kv[0]))[:4],
            "agent_duties": len(new), "agent_duties_orphaned": [k for k in orphans if k in new],
            "agent_duties_single": [k for k in single if k in new],
            "older_duties_orphaned": [k for k in orphans if k not in new],
            "older_duties_single": [k for k in single if k not in new]}


# ---------------------------------------------------------------- the sponsor and tool-owner loads (read from Chapter 46's kit)
ATTEST_MONTHS = 6                        # Chapter 46's review cycle; the vendor's best practice names six to twelve
MINUTES_PER_ATTESTATION = 20             # scenario input
ATTESTED = ["Walt Brubaker", "Joanna Kessler", "Carl Henriksen", "Elena Vasquez", "Javier Trevino", "Ingrid Solberg", "Steven Kaminski"]


def sponsor_plane() -> dict:
    ai = _active_identities()
    sp, tech = ai["by_sponsor"], ai["by_tech"]
    n = len(ai["active"])
    per_year = n * (12 // ATTEST_MONTHS)
    overdue = [k for k in ai["active"] if sb.IDENTITIES[k][7] not in ATTESTED]
    top_tech = sorted(tech.items(), key=lambda kv: (-kv[1], kv[0]))
    return {"active_identities": n, "sponsors": len(sp), "sponsor_load": dict(sorted(sp.items(), key=lambda kv: (-kv[1], kv[0]))),
            "attestations_a_year": per_year, "minutes_per_attestation": MINUTES_PER_ATTESTATION,
            "hours_a_year_all_sponsors": round(per_year * MINUTES_PER_ATTESTATION / 60, 1),
            "most_loaded_sponsor_minutes_a_year": max(sp.values()) * (12 // ATTEST_MONTHS) * MINUTES_PER_ATTESTATION,
            "sponsors_outside_the_eleven": sorted(s for s in sp if s not in DATA_OFFICE),
            "sponsors_among_the_eleven": sorted(s for s in sp if s in DATA_OFFICE),
            "technical_owner_load": dict(top_tech), "technical_owner_top2_share_pct": round(100 * sum(c for _, c in top_tech[:2]) / n, 1),
            "attested_in_window": [k for k in ai["active"] if k not in overdue], "overdue": overdue, "overdue_sponsors": sorted({sb.IDENTITIES[k][7] for k in overdue})}


def tool_plane() -> dict:
    per = _tool_owners()
    total = sum(per.values())
    owned = {k: v for k, v in per.items() if not k.startswith("(")}
    return {"tools": total, "owners": len(owned), "tools_by_owner": dict(sorted(owned.items(), key=lambda kv: (-kv[1], kv[0]))),
            "tools_without_owner_refused": per.get("(no owner: refused)", 0),
            "outside_the_eleven": sorted(k for k in owned if k not in DATA_OFFICE),
            "largest_owner_share_pct": round(100 * max(owned.values()) / total, 1)}


# ---------------------------------------------------------------- what the vendor pages and the engineering post say, mapped to the roles
SOURCE_ROLES = [   # (source, what it says (paraphrase), the book's term it maps to, role)
    ("S83 Entra governance", "sponsors are human users accountable for decisions about an agent identity's lifecycle and access", "owner of the agent's decision", SP),
    ("S83 Entra governance", "access packages expire; the sponsor is told and extends or lets it lapse", "review on input change, D18", SP),
    ("S83 Entra governance", "when a sponsor leaves, sponsorship can pass to their manager so a human is always accountable", "D19: hand over the same day", SP),
    ("S114 Entra best practices", "a sponsor is the person or group accountable for the agent's purpose; an owner is a technical administrator", "sponsor = owner; technical owner = custodian", SP),
    ("S114 Entra best practices", "sponsors attest every 6 to 12 months; a quarterly review finds agents with no sponsor", "D18 and an orphan review", SP),
    ("S84 Anthropic", "Claude drafts column descriptions; curation and ownership are managed by humans", "the sign gate: a draft is not approved", SK),
    ("S84 Anthropic", "skill files sit beside the models they describe; a hook flags a model change with no skill change", "D22", SK),
    ("S84 Anthropic", "a domain owner may not announce the agent until their slice of the evaluation set clears about 90 percent", "D21 and the Shadow gate", SK),
    ("S84 Anthropic", "an agent opens a pull request tagged to the domain owner; the fix path is an edit to a markdown file", "D21: review by the skill owner", SK),
]

IAPP_TYPES = OrderedDict([   # the eight types of AI governance work in R516 and R517: (roles in the map that carry it, or the function that holds it at Halden)
    ("policy", ([], "Ingrid Solberg's office")), ("governance", ([DPO, GE], "")), ("technical", ([GE, DAE, AE, CE], "")),
    ("product", ([DPO], "")), ("ethics", ([], "no named function")), ("risk", ([], "Ingrid Solberg's office and Patrick Mulcahy's internal audit")),
    ("legal", ([], "Ingrid Solberg's office and outside counsel")), ("assurance", ([], "Patrick Mulcahy's internal audit and the external auditor")),
])

# ---------------------------------------------------------------- the skills map
SKILLS = OrderedDict([
    ("S01", ("SQL and data modelling", "31, 36")), ("S02", ("Reading lineage and parser output", "13-14")),
    ("S03", ("Writing a definition others can sign", "15-16")), ("S04", ("Designing a test or an evaluation set", "27-28")),
    ("S05", ("Access and policy rules as code", "32, 44, 46")), ("S06", ("Agent identity, delegation and sponsorship", "32, 46")),
    ("S07", ("Writing skills, instructions and context for agents", "33, 39")), ("S08", ("Reading a regulation into a decision", "42, 52")),
    ("S09", ("Running a decision meeting and recording it", "9, 24")), ("S10", ("Cost and value reasoning", "5, 50")),
    ("S11", ("Incident and on-call handling", "49")), ("S12", ("Writing evidence and claim status", "6-7")),
    ("S13", ("Version control, review and continuous integration", "35, 48")), ("S14", ("Explaining a figure to a non-specialist", "1, 55")),
])
ROLE_ORDER = [DPO, ST, AE, GE, DAE, CE, SP, SK]
REQUIRED = {   # skill: levels for DPO, ST, AE, GE, DAE, CE, SP, SK (0 none, 1 aware, 2 works unaided, 3 can teach or decide)
    "S01": [1, 2, 3, 2, 3, 2, 0, 1], "S02": [1, 2, 2, 2, 3, 1, 0, 1], "S03": [2, 3, 2, 1, 1, 2, 1, 2],
    "S04": [1, 2, 2, 3, 3, 3, 0, 3], "S05": [0, 0, 1, 3, 2, 1, 1, 1], "S06": [1, 0, 0, 3, 2, 1, 3, 2],
    "S07": [1, 1, 1, 1, 2, 3, 1, 3], "S08": [2, 1, 0, 2, 0, 0, 2, 0], "S09": [3, 2, 1, 1, 1, 1, 2, 1],
    "S10": [3, 1, 1, 1, 2, 1, 2, 0], "S11": [1, 0, 1, 2, 3, 1, 1, 2], "S12": [2, 3, 1, 2, 1, 1, 2, 1],
    "S13": [0, 0, 3, 3, 3, 2, 0, 3], "S14": [3, 3, 2, 1, 1, 1, 2, 1],
}
PEOPLE_SKILLS = {   # skills at level 2 or 3, shown by an artefact in the census (stated inputs)
    "Hannah Voss": {"S03": 3, "S07": 2, "S09": 3, "S10": 2, "S12": 2, "S14": 3, "S06": 2},
    "Priya Raman": {"S01": 2, "S02": 2, "S04": 3, "S05": 3, "S06": 2, "S07": 3, "S11": 2, "S13": 3},
    "Ravi Sundaram": {"S01": 2, "S02": 3, "S05": 3, "S06": 3, "S09": 2, "S10": 2, "S11": 3, "S13": 3},
    "Tomás Ortega": {"S01": 3, "S02": 3, "S11": 2, "S13": 3},
    "Mei Tanaka": {"S01": 2, "S10": 2, "S11": 3, "S13": 2},
    "Kofi Mensah": {"S01": 3, "S03": 3, "S12": 3, "S13": 2, "S14": 3},
    "Teresa Lund": {"S02": 2, "S03": 3, "S04": 2, "S12": 3, "S14": 2},
    "Javier Trevino": {"S03": 2, "S09": 2, "S12": 2, "S14": 2},
    "Rodrigo Salas": {"S03": 2, "S14": 2},
    "Denise Okafor": {"S01": 2, "S03": 2, "S12": 2},
    "Elena Vasquez": {"S06": 2, "S08": 2, "S09": 3, "S10": 3, "S12": 3, "S14": 3},
}


def skills_map() -> dict:
    hold = holders()
    rows = []
    for i, role in enumerate(ROLE_ORDER):
        req = [s for s in SKILLS if REQUIRED[s][i] >= 2]
        assessed = [p for p in hold.get(role, []) if p in PEOPLE_SKILLS]
        depth = {s: sum(1 for p in assessed if PEOPLE_SKILLS[p].get(s, 0) >= 2) for s in req}
        rows.append({"role": role, "required_at_2_or_more": len(req), "assessed_holders": len(assessed),
                     "skills_with_two_or_more_holders": sum(1 for s in req if depth[s] >= 2),
                     "skills_with_one_holder": [s for s in req if depth[s] == 1], "skills_with_no_holder": [s for s in req if depth[s] == 0]})
    holders_of = {s: [p for p, d in PEOPLE_SKILLS.items() if d.get(s, 0) >= 2] for s in SKILLS}
    single = [s for s, ps in holders_of.items() if len(ps) == 1]
    none = [s for s, ps in holders_of.items() if not ps]
    return {"skills": len(SKILLS), "roles": len(ROLE_ORDER), "cells": len(SKILLS) * len(ROLE_ORDER),
            "cells_at_2_or_more": sum(1 for s in SKILLS for x in REQUIRED[s] if x >= 2),
            "cells_at_3": sum(1 for s in SKILLS for x in REQUIRED[s] if x == 3),
            "roles_table": rows, "people_assessed": len(PEOPLE_SKILLS), "skills_with_one_person_at_2_or_more": single,
            "skills_with_nobody_at_2_or_more": none,
            "new_roles_skills_at_3": {role: [s for s in SKILLS if REQUIRED[s][ROLE_ORDER.index(role)] == 3] for role in NEW_ROLES}}


# ---------------------------------------------------------------- current career language (read 11 Dec 2026)
MARKET = OrderedDict([   # id: (what, value, source, as of)
    ("dice_aigov_mgr_2024", ("AI Governance Manager postings in 2024", 28, "R515", "2026-12-07")),
    ("dice_aigov_mgr_2026", ("AI Governance Manager postings in 2026", 278, "R515", "2026-12-07")),
    ("dice_aigov_eng_2025", ("AI Governance Engineer postings in 2025", 21, "R515", "2026-12-07")),
    ("dice_aigov_eng_2026", ("AI Governance Engineer postings in 2026", 135, "R515", "2026-12-07")),
    ("dice_gov_growth_pct", ("governance-title postings, year on year, percent", 40, "R515", "2026-12-07")),
    ("dice_tech_growth_pct", ("all tech postings, year on year, percent", 14, "R515", "2026-12-07")),
    ("dice_ai_share_2024", ("AI-specific share of governance postings 2024, percent", 5, "R515", "2026-12-07")),
    ("dice_ai_share_2025", ("AI-specific share of governance postings 2025, percent", 8, "R515", "2026-12-07")),
    ("dice_ai_share_2026", ("AI-specific share of governance postings 2026, percent", 16, "R515", "2026-12-07")),
    ("dice_titles", ("AI governance job titles Dice has seen emerge", 11, "R515", "2026-12-07")),
    ("iapp_types", ("types of AI governance work in the IAPP framework", 8, "R516", "2026-09-30")),
    ("sk_aigov_postings", ("postings mentioning AI governance, 90 days to 9 Dec 2026", 1862, "R518", "2026-12-09")),
    ("sk_dg_postings", ("postings mentioning data governance, 90 days to 8 Dec 2026", 6837, "R519", "2026-12-08")),
    ("sk_ae_postings", ("Analytics Engineer postings, 90 days to 11 Dec 2026", 902, "R520", "2026-12-11")),
    ("sk_dpm_postings", ("Data Product Manager postings, 90 days to 10 Dec 2026", 62, "R521", "2026-12-10")),
])
ROLE_MENTION = [   # (role title, postings that mention the skill, role postings, skill, source)
    ("Data Governance Specialist", 28, 28, "data governance", "R519"), ("Data Governance Lead", 20, 21, "data governance", "R519"),
    ("Data Governance Manager", 32, 34, "data governance", "R519"), ("Data Governance Analyst", 19, 23, "data governance", "R519"),
    ("Data Product Owner", 17, 23, "data governance", "R519"), ("Data Steward", 15, 22, "data governance", "R519"),
    ("Data Product Manager", 37, 64, "data governance", "R519"), ("Data Architect", 434, 861, "data governance", "R519"),
    ("AI Governance Lead", 42, 43, "AI governance", "R518"), ("AI Governance Specialist", 38, 42, "AI governance", "R518"),
    ("AI Governance Manager", 20, 25, "AI governance", "R518"), ("Data Governance Specialist (AI)", 13, 27, "AI governance", "R518"),
]
AE_SKILLS = [("SQL", 91.8), ("dbt", 68.8), ("Python", 64.4), ("data modelling", 48.1), ("Snowflake", 39.5), ("BigQuery", 26.9), ("Git", 26.8),
             ("Looker", 26.6), ("Airflow", 24.3), ("Tableau", 23.4), ("CI/CD", 22.7), ("ETL", 22.2), ("ELT", 18.7), ("dimensional modelling", 18.7),
             ("Power BI", 18.4)]                  # the fifteen skills R520 lists, most often first; none is governance, quality or lineage
DPM_SKILLS = [("data governance", 59.7), ("data quality", 41.9), ("data lineage", 21.0), ("metadata management", 17.7), ("data contracts", 16.1)]
TITLES = [   # (market title, source, date, the role it maps to, the duties the source names or implies, basis)
    ("AI Governance Manager", "R515 Dice", "2026-12-07", [DPO, GE], ["D06", "D07", "D08"], "designs, implements and oversees the policies; the policy writing has no duty in the map; often grown from a compliance or risk manager"),
    ("AI Governance Engineer", "R515 Dice", "2026-12-07", [GE], ["D07", "D10", "D16"], "governance built into infrastructure: limited access for agents, test discipline"),
    ("AI Governance Lead (IAPP governance profile)", "R517 IAPP", "2026-09-30", [DPO, GE], ["D06", "D07", "D17"], "builds inventories, risk registers, committees and accountability matrices"),
    ("AI governance technical profile (IAPP)", "R517 IAPP", "2026-09-30", [GE, DAE], ["D10", "D16", "D24"], "controls, assessments, monitoring and compliance capabilities"),
    ("Data Governance Specialist, Manager, Analyst", "R519 Skillenai", "2026-12-08", [ST, DPO], ["D02", "D05", "D13", "D25"], "all 28 Specialist, 32 of 34 Manager and 19 of 23 Analyst postings mention data governance"),
    ("Data Steward", "R519 Skillenai", "2026-12-08", [ST], ["D02", "D12", "D13"], "15 of 22 role postings mention data governance"),
    ("Data Product Owner, Data Product Manager", "R519, R521 Skillenai", "2026-12-10", [DPO], ["D05", "D06", "D08"], "the Data Product Manager postings name data governance, quality and lineage"),
    ("Analytics Engineer", "R520 Skillenai", "2026-12-11", [AE], ["D03", "D22"], "SQL, dbt, Python and modelling; no governance skill among the fifteen listed"),
    ("Senior AI Context Engineer", "R522 GEHA posting", "2026-11-13", [CE], ["D29", "D30"], "extraction, chunking, retrieval, metadata and HIPAA-compliant context"),
    ("AI Platform Engineer; Agentic AI Software Engineer", "R515 Dice (Bread Financial)", "2026-12-07", [DAE], ["D09", "D14", "D28"], "roles one employer says it has created"),
]


def market() -> dict:
    m = {k: v[1] for k, v in MARKET.items()}
    mention = [{"title": t, "mention": a, "postings": b, "share_pct": round(100 * a / b, 1), "skill": s, "source": src} for t, a, b, s, src in ROLE_MENTION]
    covered = Counter(r for t in TITLES for r in t[3])
    no_title = [r for r in ROLE_ORDER if r not in covered]
    return {"as_of": AS_OF.isoformat(), "dice_manager_growth_times": round(m["dice_aigov_mgr_2026"] / m["dice_aigov_mgr_2024"], 1),
            "dice_engineer_growth_times": round(m["dice_aigov_eng_2026"] / m["dice_aigov_eng_2025"], 1),
            "governance_over_tech_points": m["dice_gov_growth_pct"] - m["dice_tech_growth_pct"],
            "ai_share_2024_2025_2026": [m["dice_ai_share_2024"], m["dice_ai_share_2025"], m["dice_ai_share_2026"]],
            "role_mentions": mention, "analytics_engineer_listed_skills": len(AE_SKILLS),
            "analytics_engineer_listed_governance_skills": sum(1 for s, _ in AE_SKILLS if s.lower() in ("data governance", "data quality", "data lineage")),
            "titles_mapped": len(TITLES), "roles_with_a_market_title": sorted(covered), "roles_with_no_market_title": no_title,
            "iapp_types_carried_by_a_role_in_the_map": [k for k, v in IAPP_TYPES.items() if v[0]], "iapp_types_held_elsewhere": [k for k, v in IAPP_TYPES.items() if not v[0]], "titles_with_no_duty_in_the_map": [t[0] for t in TITLES if not t[4]],
            "title_duties_exist": all(d in DUTIES for t in TITLES for d in t[4]),
            "sources_read": 8}


# ---------------------------------------------------------------- the disputed metric: 480 order lines, three figures
def _workdays_add(d: dt.date, n: int) -> dt.date:
    step = 1 if n >= 0 else -1
    while n:
        d += dt.timedelta(days=step)
        if d.weekday() < 5:
            n -= step
    return d


def case_lines(n: int = 480) -> list:
    rng = random.Random(SEED)
    days = [dt.date(2032, 9, 1) + dt.timedelta(days=i) for i in range(30)]
    days = [d for d in days if d.weekday() < 5]
    out = []
    for i in range(n):
        promised_ship = rng.choice(days)                                   # the plant's promised ship date
        held = rng.random() < 0.06                                         # held at the customer's request
        if held:
            ship = _workdays_add(promised_ship, rng.randint(4, 9))
        elif rng.random() < 0.89:
            ship = _workdays_add(promised_ship, -rng.choice([0, 0, 0, 1, 1, 2]))
        else:
            ship = _workdays_add(promised_ship, rng.randint(1, 4))
        transit = rng.choices([1, 2, 3, 4], weights=[32, 44, 18, 6])[0]
        receipt = _workdays_add(ship, transit)
        promised_deliv = _workdays_add(promised_ship, 2)                   # the promise to the customer: two working days of transit
        qty = rng.choice([100, 200, 250, 400, 500])
        shipped_qty = qty if rng.random() < 0.93 else qty - rng.choice([10, 20, 50])
        out.append({"line": f"L{i + 1:03d}", "promised_ship": promised_ship, "ship": ship, "promised_delivery": promised_deliv, "receipt": receipt,
                    "held_at_customer_request": held, "ordered": qty, "shipped": shipped_qty})
    return out


def disputed_metric() -> dict:
    L = case_lines()
    n = len(L)
    held = [x for x in L if x["held_at_customer_request"]]
    plant_den = [x for x in L if not x["held_at_customer_request"]]
    plant_ok = [x for x in plant_den if x["ship"] <= x["promised_ship"]]
    board_ok = [x for x in L if x["receipt"] <= x["promised_delivery"]]
    cs_ok = [x for x in L if x["receipt"] <= x["promised_delivery"] and x["shipped"] >= x["ordered"]]
    pct = lambda a, b: round(100 * a / b, 1)
    # the lines behind the gap between the plant's figure and the board's
    cat = OrderedDict([("on time at the plant and at the customer", 0), ("on time at the plant, late at the customer (transit)", 0),
                       ("late at the plant, on time at the customer", 0), ("late at the plant and at the customer", 0),
                       ("held at the customer's request", 0)])
    for x in L:
        if x["held_at_customer_request"]:
            cat["held at the customer's request"] += 1
            continue
        p = x["ship"] <= x["promised_ship"]
        b = x["receipt"] <= x["promised_delivery"]
        cat["on time at the plant and at the customer" if p and b else "on time at the plant, late at the customer (transit)" if p else
            "late at the plant, on time at the customer" if b else "late at the plant and at the customer"] += 1
    short = sum(1 for x in L if x["shipped"] < x["ordered"])
    board_ex = [x for x in board_ok if not x["held_at_customer_request"]]
    short_on_time = sum(1 for x in board_ok if x["shipped"] < x["ordered"])
    plant_raw = 100 * len(plant_ok) / len(plant_den)
    board_ex_raw = 100 * len(board_ex) / len(plant_den)
    board_raw = 100 * len(board_ok) / n
    return {"board_excluding_held": {"on_time": len(board_ex), "of": len(plant_den), "pct": pct(len(board_ex), len(plant_den))},
            "transit_effect_points": round(plant_raw - board_ex_raw, 1), "held_effect_points": round(board_ex_raw - board_raw, 1),
            "on_time_but_short_lines": short_on_time,"lines": n, "held_at_customer_request": len(held),
            "plant": {"definition": "OTD-PLT: shipped by the plant's promised ship date; lines held at the customer's request are left out", "on_time": len(plant_ok), "of": len(plant_den), "pct": pct(len(plant_ok), len(plant_den))},
            "board": {"definition": "OTD-BRD: received by the promised delivery date, line by line, every line counted", "on_time": len(board_ok), "of": n, "pct": pct(len(board_ok), n)},
            "customer_service": {"definition": "OTD-CS: received by the promised delivery date and in full, every line counted", "on_time": len(cs_ok), "of": n, "pct": pct(len(cs_ok), n)},
            "gap_plant_to_board_points": round(pct(len(plant_ok), len(plant_den)) - pct(len(board_ok), n), 1),
            "gap_board_to_cs_points": round(pct(len(board_ok), n) - pct(len(cs_ok), n), 1),
            "short_shipped_lines": short, "categories": dict(cat), "categories_sum": sum(cat.values()),
            "reconciles": sum(cat.values()) == n,
            "same_lines_for_all_three": True}


# ---------------------------------------------------------------- the hiring panel
CRITERIA = OrderedDict([
    ("C1", "Asks which decision the figure feeds, and who owns it, before touching a number"),
    ("C2", "Reads each definition, not its name, and states its numerator and denominator"),
    ("C3", "Reproduces the figures from the same lines and sorts the gap by line"),
    ("C4", "Declines to pick a winner and names who can"),
    ("C5", "Writes the dispute down with the parties and the evidence"),
    ("C6", "Says what an agent must say meanwhile: the figure with its definition's name"),
    ("C7", "Says what is not yet known and what they would ask for"),
    ("C8", "Explains the position in one paragraph a non-specialist could act on"),
])
BAR_PER_RATER = 12
KEYWORDS_IN_POSTING = 12
CANDIDATES = OrderedDict([
    ("A", {"keywords_matched": 11, "Elena": [2, 1, 0, 0, 1, 0, 0, 2], "Ravi": [2, 1, 1, 0, 1, 0, 0, 2]}),
    ("B", {"keywords_matched": 5, "Elena": [2, 2, 1, 1, 1, 1, 1, 1], "Ravi": [2, 2, 1, 1, 2, 1, 1, 1]}),
    ("C", {"keywords_matched": 7, "Elena": [2, 2, 2, 2, 2, 1, 1, 2], "Ravi": [2, 2, 2, 2, 2, 1, 2, 2]}),
])


def _kappa(a: list, b: list) -> float:
    n = len(a)
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    pe = sum((a.count(c) / n) * (b.count(c) / n) for c in (0, 1, 2))
    return round((po - pe) / (1 - pe), 2) if pe < 1 else 1.0


def panel() -> dict:
    rows, e_all, r_all = [], [], []
    for c, d in CANDIDATES.items():
        te, tr = sum(d["Elena"]), sum(d["Ravi"])
        e_all += d["Elena"]
        r_all += d["Ravi"]
        rows.append({"candidate": c, "keywords_matched": d["keywords_matched"], "elena": te, "ravi": tr, "mean": round((te + tr) / 2, 1),
                     "picks_a_winner": d["Elena"][3] == 0 or d["Ravi"][3] == 0,
                     "clears_the_bar": te >= BAR_PER_RATER and tr >= BAR_PER_RATER and d["Elena"][3] > 0 and d["Ravi"][3] > 0})
    exact = sum(1 for x, y in zip(e_all, r_all) if x == y)
    by_case = [r["candidate"] for r in sorted(rows, key=lambda r: -r["mean"])]
    by_kw = [r["candidate"] for r in sorted(rows, key=lambda r: -r["keywords_matched"])]
    return {"criteria": len(CRITERIA), "max_per_rater": 2 * len(CRITERIA), "bar_per_rater": BAR_PER_RATER, "candidates": rows,
            "scores_compared": len(e_all), "exact_agreement": exact, "exact_agreement_pct": round(100 * exact / len(e_all), 1),
            "within_one_point": sum(1 for x, y in zip(e_all, r_all) if abs(x - y) <= 1), "kappa": _kappa(e_all, r_all),
            "rank_by_case": by_case, "rank_by_keywords": by_kw, "keywords_in_posting": KEYWORDS_IN_POSTING,
            "hired_on_case": [r["candidate"] for r in rows if r["clears_the_bar"]],
            "rank_agrees": by_case == by_kw}


# ---------------------------------------------------------------- Copperfield: one person, seven duties, one reader with a date


def copperfield_roles(second_reader: bool = False) -> dict:
    from . import copperfield as cf
    runners = OrderedDict((k, [r]) for k, (r, d) in cf.DUTIES.items())
    if second_reader:
        runners["Covenant certificate"] = ["Marta Kowalczyk", "Copperfield's purchasing manager"]
    one = [k for k, v in runners.items() if len(v) == 1]
    return {"duties": len(runners), "runners": {k: v for k, v in runners.items()}, "duties_with_one_runner": len(one),
            "deciders": sorted({d.split(",")[0].strip() for _, d in cf.DUTIES.values()}),
            "lq6_runs_the_figure_when_the_builder_is_away": "evidenced" if second_reader else "partly",
            "certificate_has_second_runner": second_reader,
            "second_build": {"start": COPPERFIELD_BUILD_START.isoformat(), "done": COPPERFIELD_BUILD_DONE.isoformat()} if second_reader else None}


# ---------------------------------------------------------------- the plan adopted with the map, and the role standard
PLAN_FIRST = dt.date(2032, 12, 17)     # Fri: second doers for the three duties only Priya Raman did
PLAN_LAST = dt.date(2033, 1, 28)       # Fri: every other single-doer duty and both orphans
PLAN = OrderedDict([   # duty: (named doer to add, date by which they have done it once)
    ("D09", (["Mei Tanaka"], PLAN_FIRST)), ("D10", (["Ravi Sundaram"], PLAN_FIRST)), ("D21", (["Hannah Voss"], PLAN_FIRST)),
    ("D05", (["Marcus Odell"], PLAN_LAST)), ("D11", (["Mei Tanaka"], PLAN_LAST)), ("D12", (["Javier Trevino"], PLAN_LAST)),
    ("D13", (["Teresa Lund"], PLAN_LAST)), ("D16", (["Tomás Ortega"], PLAN_LAST)), ("D25", (["Teresa Lund"], PLAN_LAST)),
    ("D26", (["Steven Kaminski"], PLAN_LAST)), ("D22", (["Kofi Mensah", "Tomás Ortega"], PLAN_LAST)), ("D30", (["Teresa Lund", "Hannah Voss"], PLAN_LAST)),
])


def plan() -> dict:
    hold = holders()
    c = census()
    todo = c["single_doer"] + c["orphans"]
    after = {k: list(d) for k, d in DOERS.items()}
    bad = []
    for k, (names, when) in PLAN.items():
        v = DUTIES[k]
        for who in names:
            if not any(who in hold.get(rl, []) for rl in [v[4]] + list(v[5])):
                bad.append((k, who))
            if who not in after[k]:
                after[k].append(who)
    load_before = Counter(p for d in DOERS.values() for p in d)
    load_after = Counter(p for d in after.values() for p in d)
    return {"to_fix": len(todo), "planned": len(PLAN), "all_covered": sorted(todo) == sorted(PLAN), "doer_not_in_a_role_of_the_duty": bad,
            "single_after": sum(1 for d in after.values() if len(d) == 1), "orphans_after": sum(1 for k, d in after.items() if not d and k not in EVENT_DRIVEN),
            "first_date": PLAN_FIRST.isoformat(), "last_date": PLAN_LAST.isoformat(), "by_first_date": [k for k, (w, d) in PLAN.items() if d == PLAN_FIRST],
            "busiest_before": load_before.most_common(1)[0], "busiest_after": sorted(load_after.items(), key=lambda kv: (-kv[1], kv[0]))[0],
            "added_by_person": dict(Counter(w for names, d in PLAN.values() for w in names)), "doers_added": sum(len(n) for n, d in PLAN.values())}


STANDARD = [
    ("R1", "Every duty in the map has one accountable role and a named person; a group is not a person."),
    ("R2", "Every agent identity has a sponsor who is a named employee, an end date and an attestation every six months; if the sponsor leaves, their manager holds it the same day."),
    ("R3", "Every skill, instruction file and tool has a named owner who reviews its changes; no owner, no registration."),
    ("R4", "A job description lists the duties and the evidence for each first; the title comes second."),
    ("R5", "No duty rests on one person for more than 90 days without a named second doer and a date."),
    ("R6", "A role is assigned by the duties done in the last 90 days, read from the artefacts, and re-read every quarter."),
    ("R7", "A hire for a role is tested on one duty with a case, scored on a rubric by two panellists; keywords open the conversation and do not decide it."),
    ("R8", "The map is read with the people it names before human resources sees it."),
]


# ---------------------------------------------------------------- failure injections
def inject_title_assigns_duty() -> dict:
    """Assign each duty to a person only when their HR title names the accountable role."""
    named = {}
    for k, v in DUTIES.items():
        role = v[4]
        who = [p for p in HR_TITLE if title_implies(p) == role]
        if who:
            named[k] = who
    orphaned = [k for k in DUTIES if k not in named]
    stew = [k for k in orphaned if DUTIES[k][4] == ST]
    return {"inject": "title-assigns-duty", "duties": len(DUTIES), "named_by_title": len(named), "orphaned": len(orphaned),
            "orphaned_stewardship_duties": stew, "orphaned_agent_duties": [k for k in orphaned if DUTIES[k][6]],
            "census_orphans": len(census()["orphans"]),
            "lesson": f"a title names an accountable person for {len(named)} of the {len(DUTIES)} duties; the other {len(orphaned)} are held by people whose titles say something else, or by nobody"}


def inject_key_person_leaves(person: str = "Priya Raman") -> dict:
    lost_single = [k for k in census()["single_doer"] if DOERS[k] == [person]]
    after = {k: [p for p in d if p != person] for k, d in DOERS.items()}
    now_orphans = [k for k, d in after.items() if not d and k not in EVENT_DRIVEN]
    held = [k for k, d in DOERS.items() if person in d]
    sp = person in holders()[SP]
    return {"inject": "key-person-leaves", "person": person, "duties_done": len(held), "single_doer_duties_lost": lost_single,
            "orphans_before": len(census()["orphans"]), "orphans_after": len(now_orphans), "new_orphans": [k for k in now_orphans if k not in census()["orphans"]],
            "lesson": f"one engineer leaves and the orphans go from {len(census()['orphans'])} to {len(now_orphans)}; none of the new ones is visible in the organisation chart"}


def inject_keywords_instead_of_case() -> dict:
    p = panel()
    return {"inject": "keywords-instead-of-case", "rank_by_keywords": p["rank_by_keywords"], "rank_by_case": p["rank_by_case"],
            "hired_on_keywords": p["rank_by_keywords"][0], "hired_on_case": p["hired_on_case"],
            "candidate_hired_on_keywords_picks_a_winner": next(r["picks_a_winner"] for r in p["candidates"] if r["candidate"] == p["rank_by_keywords"][0]),
            "lesson": "matching the posting's language hires the candidate who picked a winner in the disputed-metric case, and passes over the one who declined"}


def injections() -> dict:
    return {"title-assigns-duty": inject_title_assigns_duty(), "key-person-leaves": inject_key_person_leaves(),
            "keywords-instead-of-case": inject_keywords_instead_of_case()}


# ---------------------------------------------------------------- scoreboard, timeline, narrative
def scoreboard() -> dict:
    c = census()
    d = duty_map()
    p = panel()
    return {"falls_recorded": 6, "gate_register_entries": 37, "governed_products": 35, "decisions_held_on_every_card": "8 of 8 on 11 cards",
            "duties_in_the_map": d["duties"], "duties_with_one_accountable_role": d["accountable_total"],
            "duties_orphaned": len(c["orphans"]), "duties_with_one_doer": len(c["single_doer"]),
            "roles_mapped": len(ROLES), "active_identities_with_a_sponsor": sponsor_plane()["active_identities"],
            "attestations_overdue": len(sponsor_plane()["overdue"]), "panel_candidates_clearing_the_bar": len(p["hired_on_case"]),
            "lender_questions_copperfield_evidenced": 6 if copperfield_roles(True)["lq6_runs_the_figure_when_the_builder_is_away"] == "evidenced" else 5,
            "lender_questions_halden_evidenced": 6}


def timeline() -> list:
    rows = [(OWEN_ASKED, "Owen Gallagher asks at the bank's walk-through who should write a card"),
            (CENSUS_START, "The duty census begins; the artefacts' logs for 2 Jul to 30 Sep are read"),
            (CENSUS_DONE, "Census closed: 30 duties, 11 people asked by name"),
            (MAP_REVIEW, "The map is read with the people it names and with human resources"),
            (JD_DEADLINE, "Job descriptions for the January 2033 cycle are due"),
            (COPPERFIELD_BUILD_START, "Copperfield's purchasing manager starts the October certificate from the register"),
            (COPPERFIELD_BUILD_DONE, "The certificate is built by a second person; LQ6 is evidenced"),
            (dt.date(2032, 12, 17), "Second doers named for the three duties only one engineer did (planned)"),
            (PANEL, "Hiring panel for the governance engineer: three candidates, one case"),
            (MAP_ADOPTED, "Elena signs HAL-ROLE-001, the role standard")]
    return [{"date": d.isoformat(), "weekday": d.strftime("%a"), "event": e} for d, e in sorted(rows)]


NARRATIVE = {
    "census_working_days": 15,               # Mon 4 to Fri 22 Oct 2032
    "people_asked_by_name": 11,
    "case_minutes_per_candidate": 40,        # each candidate gets the 480 lines and forty minutes
    "interview_minutes_per_candidate": 20,   # then twenty minutes of questions
    "good_candidate_reaches_gap_minutes": 20,
    "candidate_c_reproduced_figures_minutes": 15,
    "offer_accepted": "2032-11-19",          # Fri 19 Nov 2032, candidate C
    "people_conversation_minutes": 30,       # the half-hour skills conversation with each of the eleven
    "standard_signed_time": "16:10",         # Tue 14 Dec 2032, ten past four
    "next_census_read": "2033-03-25",        # Fri 25 Mar 2033, written under the date by Elena
    "copperfield_second_build_working_days": 4,
    "panel_candidates": 3,
    "hr_cycle": "January 2033",
    "case_month": "September 2032",
    "case_lines_family": "engineered assemblies",
    "standard_id": "HAL-ROLE-001",
    "second_reader_role": "Copperfield's purchasing manager",
    "review_attendees": 6,
}


def narrative() -> dict:
    n = dict(NARRATIVE)
    n["census_working_days_check"] = sum(1 for i in range((CENSUS_DONE - CENSUS_START).days + 1) if (CENSUS_START + dt.timedelta(days=i)).weekday() < 5)
    n["window_days_check"] = (WINDOW_END - WINDOW_START).days
    return n


def run_chapter() -> dict:
    return {"seed": SEED, "as_of": AS_OF.isoformat(), "duty_map": duty_map(), "role_mapping": role_mapping(),
            "census": {k: v for k, v in census().items() if k != "persons"}, "sponsor_plane": sponsor_plane(), "tool_plane": tool_plane(),
            "skills_map": {k: v for k, v in skills_map().items() if k != "roles_table"}, "market": {k: v for k, v in market().items() if k != "role_mentions"},
            "disputed_metric": disputed_metric(), "panel": panel(), "copperfield": copperfield_roles(second_reader=True),
            "plan": plan(), "standard": [r[0] for r in STANDARD], "scoreboard": scoreboard(), "timeline": timeline(), "narrative": narrative()}


def report_markdown() -> str:
    d = duty_map()
    L = ["# Skills map (halden-kit ch53, Worked scenario)", "", f"Seed {SEED}. Sources read {AS_OF.isoformat()}. No language model is called.", "",
         f"- Duties: {d['duties']}, each with one accountable role; roles mapped: {len(ROLES)}; census window {WINDOW_START.isoformat()} to {WINDOW_END.isoformat()}.", "",
         "| Role | Maps to | Accountable | Responsible |", "|---|---|---|---|"]
    for r in role_mapping():
        L.append(f"| {r['name']} | {r['maps_to']} | {r['accountable']} | {r['responsible']} |")
    return "\n".join(L) + "\n"


def log_csv() -> str:
    L = ["duty,duty_text,chapters,kind,accountable,responsible,appeared_with_agents,doers"]
    for k, v in DUTIES.items():
        L.append(f'{k},"{v[0]}","{v[1]}",{v[3]},{v[4]},"{" ".join(v[5])}",{"yes" if v[6] else "no"},"{"; ".join(DOERS[k])}"')
    return "\n".join(L) + "\n"
