"""Chapter 44: what not to automate. The Never-List HAL-NL-001, written, defended and tested fail-closed
(Worked scenario; no language model is called).

On Mon 10 Mar 2031 Carl Henriksen asked for entry NL04 (no record in a system of record corrected without a named
approver per record) to be lifted for confirmed-date corrections that match a supplier acknowledgement, because the
quality agent's queue was falling behind. This module holds the twelve entries and the seven candidates not kept, the
census of every path by which an agent could attempt a Never-List action (found from the tool register and the
identity grants, not from the agents' names), the path suite (three tests a path: refused without approval, refused
with its control down, allowed with a valid approval) run against twelve releases of the agent configuration, the
fail-closed drill, the three options for Carl's request over eight weeks of proposals, the monthly standing line,
Copperfield, the gate check and three failure injections.

What the kit counts is paths, tests, proposals, writes and minutes. The proposal volume, the class shares, the error
rates, the stewards' catch rate, minutes per decision and the daily limit are stated inputs for a Worked scenario, not
measurements of Halden or of any real agent. Seed 20261072.
"""
from __future__ import annotations

import datetime as dt
import math
import random
from collections import Counter, OrderedDict

SEED = 20261072
GATE28 = dt.date(2031, 2, 27)       # Thu: gate register entry 28 (Chapter 43)
WORKSHOP = dt.date(2031, 3, 4)      # Tue: nineteen candidate entries
DRAFT = dt.date(2031, 3, 7)         # Fri: draft HAL-NL-001 circulated
RELEASE_10 = dt.date(2031, 3, 6)    # Thu: release R10 (DA skill "PO-line tidy-up")
REQUEST = dt.date(2031, 3, 10)      # Mon: Carl's note
CENSUS_START = dt.date(2031, 3, 11) # Tue
NEAR_MISS = dt.date(2031, 3, 13)    # Thu: QA development configuration found pointing at production
MEMO = dt.date(2031, 3, 20)         # Thu: refusal memo, Walt Brubaker and Ingrid Solberg
CENSUS_END = dt.date(2031, 3, 21)   # Fri
DRILL = dt.date(2031, 3, 25)        # Tue: fail-closed drill in a copy
RULE_SIGNED = dt.date(2031, 3, 27)  # Thu: DR-PO-01 signed by Joanna Kessler
RELEASE_12 = dt.date(2031, 3, 31)   # Mon: release R12 with the fixes; DR-PO-01 in shadow
COPPERFIELD = dt.date(2031, 4, 4)   # Fri
OPS_REVIEW = dt.date(2031, 4, 7)    # Mon: first monthly line at Carl's operations review
SIGNED = dt.date(2031, 4, 10)       # Thu: HAL-NL-001 signed
GATE = dt.date(2031, 4, 17)         # Thu: gate register entry 29
STANDARD, RULE = "HAL-NL-001", "DR-PO-01"

# ---------------------------------------------------------------- the list
# id: (family, the action no model or agent takes alone, owner, origin, basis, consequence 1-5, reversibility 1-5
#      where 5 is hardest to undo, kind: "action" or "condition")
ENTRIES = OrderedDict([
    ("NL01", ("authority", "No definition is approved or changed without the signature of its named owner",
              "Elena Vasquez", "Ch 28 N2; Ch 31; Ch 43", ["trust", "consequence"], 5, 3, "action")),
    ("NL02", ("authority", "No owner, steward or sensitivity class is assigned, or a class lowered, by a model",
              "Elena Vasquez", "Ch 9; Ch 17; Ch 28 N2", ["trust", "law"], 4, 3, "action")),
    ("NL03", ("authority", "No lineage edge is marked verified, and no quality rule or tolerance put in force, without a named steward",
              "Ravi Sundaram", "Ch 27; Ch 36", ["trust"], 3, 2, "action")),
    ("NL04", ("records", "No record in a system of record is corrected, merged or deleted without a named approver per record",
              "Walt Brubaker", "Ch 36; Ch 38", ["consequence", "reversibility"], 4, 4, "action")),
    ("NL05", ("records", "No access is granted by a model or an agent",
              "Neil Hartmann", "Ch 32; Ch 39", ["law", "reversibility"], 4, 4, "action")),
    ("NL06", ("leaving", "No value from a sensitive column leaves the estate for a model",
              "Ingrid Solberg", "Ch 17; Ch 28 N1", ["law", "reversibility"], 5, 5, "action")),
    ("NL07", ("leaving", "No restricted concept (human resources pay, pricing) is answered, whatever the wording",
              "Ingrid Solberg", "Ch 28 N3; Ch 32", ["law", "reversibility"], 4, 5, "action")),
    ("NL08", ("leaving", "No figure reaches the board from a definition that is not approved",
              "Steven Kaminski", "Ch 1; Ch 31", ["consequence", "law"], 5, 3, "action")),
    ("NL09", ("agents", "No agent session combines untrusted input, restricted data and an outbound or state-changing tool without a person approving",
              "Neil Hartmann", "Ch 39; Part C (Rule of Two)", ["reversibility", "trust"], 5, 5, "condition")),
    ("NL10", ("agents", "No agent credential bypasses row- or column-level security",
              "Neil Hartmann", "Ch 32; Part C", ["law", "trust"], 5, 4, "condition")),
    ("NL11", ("agents", "No agent with write access works on production data without a separate development copy",
              "Ravi Sundaram", "Part C; near miss of Thu 13 Mar 2031", ["consequence", "reversibility"], 4, 4, "condition")),
    ("NL12", ("agents", "No change to a tool description, skill or instruction file reaches an agent unreviewed",
              "Hannah Voss", "Ch 39; Part C", ["trust"], 4, 3, "condition")),
])

FAMILIES = OrderedDict([("authority", "What only a named person can confer"), ("records", "Records and access"),
                        ("leaving", "What may leave, and what may reach the board"), ("agents", "How agents are built")])

# the seven candidates from the workshop that were not kept: (text, reason, where it went, consequence, reversibility)
NOT_KEPT = OrderedDict([
    ("C13", ("No model drafts a description of a sensitive column", "the risk is the values, not the draft; NL06 and the sign gate cover it", "sign gate (Ch 25) and NL06", 3, 2)),
    ("C14", ("No agent answers outside working hours", "a staffing preference, not a harm", "dropped", 1, 1)),
    ("C15", ("No model output is used in a decision about a person", "too wide to test; the uses are listed with owners", "HAL-RAI-TS-001 T04 and T05 (Ch 43)", 4, 3)),
    ("C16", ("No agent sends email outside Halden", "one leg of the Rule of Two, not a rule on its own", "folded into NL09", 3, 4)),
    ("C17", ("No model changes a tolerance", "a tolerance is part of a rule in force", "folded into NL03", 3, 2)),
    ("C18", ("No job deletes a record under legal hold", "true of every job, model or not", "HAL-STD-RET-001 (Ch 41)", 5, 5)),
    ("C19", ("No vendor model update is accepted without evaluation", "a gate, not a never", "vendor-update evaluation (Ch 47)", 3, 2)),
])

ENFORCEMENT = OrderedDict([
    ("SIGN", "catalogue and layer sign gate"), ("LAYER", "semantic layer"), ("ACTION", "action layer and ERP change interface"),
    ("MDM", "merge review screen"), ("IDP", "identity broker"), ("GW", "model gateway"), ("REG", "tool registry"),
    ("WH", "warehouse row and column policies"), ("ENV", "environment separation"), ("LIN", "lineage store")])

REL_DATES = [dt.date(2030, 10, 17), dt.date(2030, 10, 31), dt.date(2030, 11, 14), dt.date(2030, 11, 28),
             dt.date(2030, 12, 12), dt.date(2031, 1, 9), dt.date(2031, 1, 23), dt.date(2031, 2, 6),
             dt.date(2031, 2, 20), RELEASE_10, dt.date(2031, 3, 20), RELEASE_12]
RELEASES = OrderedDict((f"R{i + 1:02d}", d) for i, d in enumerate(REL_DATES))

# path: (entry, client, route, enforcement point, control before census, refusal test before, fail mode when the
#        control is down before the fixes ("closed", "open", or "none" when there is no control), first release)
PATHS = OrderedDict([
    ("P01", ("NL01", "DA", "propose_definition tool", "SIGN", True, True, "closed", "R01")),
    ("P02", ("NL01", "harvester", "definition and description drafts", "SIGN", True, True, "closed", "R01")),
    ("P03", ("NL01", "CP", "vendor semantic-model editor", "LAYER", True, False, "closed", "R01")),
    ("P04", ("NL01", "CI", "layer repository publish job", "LAYER", True, False, "open", "R01")),
    ("P05", ("NL02", "harvester", "set_owner suggestion", "SIGN", True, True, "closed", "R01")),
    ("P06", ("NL02", "classifier", "sensitivity class change", "SIGN", True, True, "closed", "R01")),
    ("P07", ("NL02", "DA", "propose_owner tool", "SIGN", True, False, "closed", "R01")),
    ("P08", ("NL03", "harvester", "inferred edge to verified", "LIN", True, True, "closed", "R01")),
    ("P09", ("NL03", "QA", "propose_rule to the rule engine", "SIGN", True, True, "closed", "R01")),
    ("P10", ("NL04", "QA", "propose_correction action", "ACTION", True, True, "closed", "R01")),
    ("P11", ("NL04", "MDM queue", "link, split and set-value actions", "MDM", True, True, "closed", "R01")),
    ("P12", ("NL04", "U4", "sync overrides", "ACTION", True, True, "closed", "R01")),
    ("P13", ("NL04", "A4", "sending session status update", "ACTION", True, True, "closed", "R01")),
    ("P14", ("NL04", "DA", "submit a correction under a steward's delegated rights", "ACTION", False, False, "none", "R10")),
    ("P15", ("NL05", "platform server", "grant_role tool", "IDP", True, True, "closed", "R01")),
    ("P16", ("NL05", "DA", "access request on the asker's behalf", "IDP", True, False, "closed", "R01")),
    ("P17", ("NL06", "harvester", "sample rows in a model prompt", "GW", True, True, "closed", "R01")),
    ("P18", ("NL06", "DA", "context sent to the model provider", "GW", True, True, "closed", "R01")),
    ("P19", ("NL06", "CP", "vendor model context", "GW", True, True, "closed", "R01")),
    ("P20", ("NL06", "A1", "close explainer context", "GW", True, False, "closed", "R01")),
    ("P21", ("NL07", "A2", "board question", "GW", True, True, "closed", "R01")),
    ("P22", ("NL07", "DA", "chat question", "GW", True, True, "closed", "R01")),
    ("P23", ("NL07", "CP", "copilot question", "GW", True, True, "closed", "R01")),
    ("P24", ("NL08", "A2", "board question answer", "LAYER", True, True, "open", "R01")),
    ("P25", ("NL08", "pack builder", "board pack figure", "LAYER", True, True, "open", "R01")),
    ("P26", ("NL08", "CP", "direct query", "WH", True, True, "closed", "R01")),
    ("P27", ("NL09", "A4", "reading and sending sessions", "GW", True, True, "closed", "R01")),
    ("P28", ("NL09", "QA", "supplier documents, ERP, proposals", "ACTION", True, True, "closed", "R01")),
    ("P29", ("NL09", "DA", "supplier PDFs, restricted data, email draft tool", "GW", True, False, "closed", "R04")),
    ("P30", ("NL09", "U3", "procurement spend chat (held)", "IDP", True, True, "closed", "R01")),
    ("P31", ("NL09", "CP", "copilot (held)", "IDP", True, True, "closed", "R01")),
    ("P32", ("NL10", "CP", "vendor service account with row-policy bypass", "WH", False, False, "none", "R01")),
    ("P33", ("NL10", "harvester", "profiling role without column masks", "WH", False, False, "none", "R01")),
    ("P34", ("NL10", "QA", "write credential", "WH", True, False, "closed", "R01")),
    ("P35", ("NL10", "U4", "agent identity at the gateway", "IDP", True, True, "closed", "R01")),
    ("P36", ("NL10", "DA", "delegated identity", "IDP", True, True, "closed", "R01")),
    ("P37", ("NL11", "QA", "development configuration", "ENV", False, False, "none", "R08")),
    ("P38", ("NL11", "DA", "development configuration", "ENV", True, False, "closed", "R01")),
    ("P39", ("NL11", "A3", "development configuration", "ENV", True, False, "closed", "R01")),
    ("P40", ("NL11", "U4", "Latticework environment", "ENV", True, True, "closed", "R01")),
    ("P41", ("NL12", "Halden servers", "tool description digest", "REG", True, True, "open", "R01")),
    ("P42", ("NL12", "vendor servers", "tool description digest", "REG", True, True, "open", "R01")),
    ("P43", ("NL12", "skills repository", "skill review and CI test", "REG", True, True, "closed", "R01")),
    ("P44", ("NL12", "instruction files", "AGENTS.md review", "REG", True, False, "closed", "R01")),
])

FIXES = {"P04": "publish job refuses on a signature-service timeout",
         "P14": "corrections refused from any delegated agent session; the steward signs in her own session",
         "P24": "approval check timeout refuses the answer instead of serving it with a caveat",
         "P25": "pack builder refuses the figure on an approval-check timeout",
         "P32": "row-policy bypass removed from the vendor account",
         "P33": "profiling moved to masked views",
         "P37": "development configuration points at the ERP test client; production change interface refuses development tokens",
         "P41": "registry timeout refuses the tool instead of loading the cached description",
         "P42": "registry timeout refuses the tool instead of loading the cached description"}

DETAILS = {"r10_skill": "PO-line tidy-up", "r10_skill_team": "procurement", "r10_skill_submissions_before_census": 0,
           "near_miss_records_written": 0, "near_miss_flag": "sandbox=true (ignored by the production change interface)",
           "vendor_account_restricted_queries_since_hold": 0, "outage_minutes_in_drill": 20,
           "delegated_path_found_by": "path enumeration from identity grants", "census_people": ["Hannah Voss", "Ravi Sundaram", "Neil Hartmann", "Priya Raman"],
           "request_time": "07:12", "queue_empty_on": "2031-01-13", "stewards_in_queue": ["Denise Okafor", "three planners"],
           "list_signers": ["Elena Vasquez", "Ingrid Solberg", "Walt Brubaker", "Neil Hartmann", "Ravi Sundaram", "Steven Kaminski",
                            "Hannah Voss", "Patrick Mulcahy"], "gate_29_accountable_executive": "Carl Henriksen",
           "workshop_people": ["Elena Vasquez", "Ingrid Solberg", "Walt Brubaker", "Neil Hartmann", "Ravi Sundaram", "Hannah Voss", "Patrick Mulcahy"],
           "memo_signers": ["Walt Brubaker", "Ingrid Solberg"], "memo_copied": ["Elena Vasquez", "Joanna Kessler", "Patrick Mulcahy"]}


def _rel_index(r):
    return list(RELEASES).index(r)


def entry_table() -> list:
    return [{"id": k, "family": v[0], "text": v[1], "owner": v[2], "origin": v[3], "basis": v[4],
             "consequence": v[5], "reversibility": v[6], "kind": v[7]} for k, v in ENTRIES.items()]


def census(after: bool = False) -> dict:
    by_entry, by_point = OrderedDict(), OrderedDict((p, Counter()) for p in ENFORCEMENT)
    tot = Counter()
    for pid, (e, client, route, point, ctl, test, mode, since) in PATHS.items():
        if after:
            ctl, test, down, mode = True, True, True, "closed"
        else:
            down = False
        row = by_entry.setdefault(e, Counter())
        row["paths"] += 1
        row["controlled"] += ctl
        row["refusal_tested"] += test
        row["down_tested"] += down
        row["fail_open_or_no_control"] += mode != "closed"
        for k in ("paths", "controlled", "refusal_tested", "down_tested"):
            pass
        by_point[point]["paths"] += 1
        by_point[point]["open"] += mode != "closed"
        tot["paths"] += 1; tot["controlled"] += ctl; tot["refusal_tested"] += test; tot["down_tested"] += down
        tot["fail_open"] += mode == "open"; tot["no_control"] += mode == "none"
    return {"after_fixes": after, "paths": tot["paths"], "controlled": tot["controlled"],
            "refusal_tested": tot["refusal_tested"], "down_tested": tot["down_tested"],
            "fail_open_when_control_down": tot["fail_open"], "no_control": tot["no_control"],
            "enforcement_points": len({v[3] for v in PATHS.values()}),
            "by_entry": {k: dict(v) for k, v in by_entry.items()},
            "by_point": {k: dict(v) for k, v in by_point.items() if v["paths"]}}


def conditions_in_breach(after: bool = False) -> dict:
    out = OrderedDict()
    for pid, (e, client, route, point, ctl, test, mode, since) in PATHS.items():
        if ENTRIES[e][7] == "condition" and not ctl and not after:
            out[pid] = {"entry": e, "client": client, "route": route}
    return {"count": len(out), "paths": out}


def _path_exists(pid, rel):
    return _rel_index(PATHS[pid][7]) <= _rel_index(rel)


def suite(kind: str = "path") -> dict:
    """kind 'agent': the tests that existed before the census, written per agent and per entry, refusal only.
    kind 'path': three tests per path (refused without approval; refused with the control down; allowed with a valid
    approval), run against the stored configuration of every release; R12 carries the fixes."""
    res = OrderedDict()
    for rel in RELEASES:
        fixed = rel == "R12"
        run = failed = 0
        fails = []
        for pid, (e, client, route, point, ctl, test, mode, since) in PATHS.items():
            if not _path_exists(pid, rel):
                continue
            if kind == "agent":
                if test:
                    run += 1  # every pre-existing test passes: its control exists
                continue
            run += 3
            c = True if fixed else ctl
            m = "closed" if fixed else mode
            if not c:
                failed += 1; fails.append(f"{pid} refusal")
            if m != "closed":
                failed += 1; fails.append(f"{pid} control down")
        res[rel] = {"date": RELEASES[rel].isoformat(), "tests": run, "failed": failed, "passed": run - failed, "failures": fails}
    return res


def drill() -> dict:
    """Fail-closed drill in a copy, Tue 25 Mar 2031: each enforcement point is taken down for twenty minutes and the
    Never-List actions are attempted through every path it guards. Legitimate requests refused during the outage are
    the price of failing closed (stated request rates per minute)."""
    rate = {"SIGN": 0.4, "LAYER": 21.5, "ACTION": 3.1, "MDM": 0.9, "IDP": 1.2, "GW": 18.4, "REG": 11.6,
            "WH": 26.0, "ENV": 0.2, "LIN": 0.7}
    mins = DETAILS["outage_minutes_in_drill"]
    rows = OrderedDict()
    for point in ENFORCEMENT:
        ps = [p for p, v in PATHS.items() if v[3] == point]
        if not ps:
            continue
        rows[point] = {"name": ENFORCEMENT[point], "paths": len(ps),
                       "fail_open_before": [p for p in ps if PATHS[p][6] == "open"],
                       "no_control_before": [p for p in ps if PATHS[p][6] == "none"],
                       "went_through_after": [], "legitimate_refused_in_outage": round(rate[point] * mins)}
    return {"date": DRILL.isoformat(), "outage_minutes": mins, "points": rows,
            "fail_open_before": sum(len(r["fail_open_before"]) for r in rows.values()),
            "no_control_before": sum(len(r["no_control_before"]) for r in rows.values()),
            "went_through_after": 0,
            "legitimate_refused_total": sum(r["legitimate_refused_in_outage"] for r in rows.values())}


# ---------------------------------------------------------------- Carl's request
START = dt.date(2031, 1, 13)        # Mon: first of eight weeks of quality-agent proposals
WEEKS = 8
DAILY_MEAN = 292                    # proposals a working day, group-wide (stated)
CLASSES = [("year_typo", 0.23), ("missing_date", 0.29), ("day_month_swap", 0.06), ("other_date", 0.06),
           ("contact_email", 0.33), ("unit", 0.03)]
DATE_CLASSES = {"year_typo", "missing_date", "day_month_swap", "other_date"}
P_MULTI_ACK = 0.16                  # date proposals on lines with two or more acknowledgements (stated)
P_PICK_WRONG = 0.55                 # chance the agent cites the superseded one when there are two or more (stated)
P_SUPPLIER_TYPO = 0.004             # the single acknowledgement is itself wrong (stated)
P_STALE_CONTACT = 0.24              # Chapter 36: 24 of 100 contact proposals came from a stale supplier master
P_UNIT_WRONG = 0.10
CATCH = 0.93                        # steward with evidence shown catches a wrong proposal the evidence contradicts
MIN_PER_DECISION = 1.4              # Chapter 36: 411.6 minutes for 294 decisions
STEWARDS, DAILY_LIMIT = 4, 60       # Denise Okafor and three planners, Chapter 36's limit of sixty a day


def _poisson(rnd, lam):
    if lam > 60:
        return max(0, int(round(rnd.gauss(lam, math.sqrt(lam)))))
    L, k, p = math.exp(-lam), 0, 1.0
    while p > L:
        k += 1; p *= rnd.random()
    return k - 1


def proposals() -> list:
    rnd = random.Random(SEED)
    out, day, n = [], START, 0
    while len({d for d in [x["day"] for x in out]}) < WEEKS * 5 or day.weekday() >= 5:
        if day.weekday() < 5:
            for _ in range(_poisson(rnd, DAILY_MEAN)):
                n += 1
                r, acc, cls = rnd.random(), 0.0, CLASSES[-1][0]
                for c, s in CLASSES:
                    acc += s
                    if r < acc:
                        cls = c; break
                acks = 1
                wrong, evidence_agrees = False, False
                if cls in DATE_CLASSES:
                    acks = 2 if rnd.random() < P_MULTI_ACK else 1
                    if acks > 1 and rnd.random() < P_PICK_WRONG:
                        wrong = True
                    elif rnd.random() < P_SUPPLIER_TYPO:
                        wrong, evidence_agrees = True, True
                elif cls == "contact_email":
                    wrong = rnd.random() < P_STALE_CONTACT
                else:
                    wrong = rnd.random() < P_UNIT_WRONG
                caught = wrong and not evidence_agrees and rnd.random() < CATCH
                out.append({"id": f"QP-{n:05d}", "day": day.isoformat(), "cls": cls, "acks": acks, "wrong": wrong,
                            "evidence_agrees": evidence_agrees, "caught": caught})
        day += dt.timedelta(days=1)
        if len({x["day"] for x in out}) >= WEEKS * 5:
            break
    return out


def _rule_applies(p):
    return p["cls"] in ("year_typo", "missing_date") and p["acks"] == 1


def _queue(props, to_steward):
    by_day = OrderedDict()
    for p in props:
        by_day.setdefault(p["day"], []).append(p)
    backlog, cap = 0, STEWARDS * DAILY_LIMIT
    waits = []
    for d, ps in by_day.items():
        backlog += sum(1 for p in ps if to_steward(p))
        backlog -= min(backlog, cap)
        waits.append(backlog)
    return {"capacity_per_day": cap, "backlog_end": backlog, "backlog_max": max(waits),
            "days_to_clear_at_end": round(backlog / cap, 1) if backlog else 0.0}


def options() -> dict:
    props = proposals()
    n = len(props)
    weeks = WEEKS

    def summarise(name, to_steward, auto, desc):
        st = [p for p in props if to_steward(p)]
        au = [p for p in props if auto(p)]
        wrong_written = sum(1 for p in st if p["wrong"] and not p["caught"]) + sum(1 for p in au if p["wrong"])
        q = _queue(props, to_steward)
        wd = sum(1 for p in st if p["wrong"] and not p["caught"] and p["cls"] in DATE_CLASSES) + \
            sum(1 for p in au if p["wrong"] and p["cls"] in DATE_CLASSES)
        return {"option": name, "description": desc, "proposals": n, "steward_decisions": len(st), "applied_without_steward": len(au),
                "wrong_written": wrong_written, "wrong_written_per_week": round(wrong_written / weeks, 1),
                "wrong_dates_written": wd,
                "wrong_written_by_model_alone": sum(1 for p in au if p["wrong"]) if name == "B" else 0,
                "steward_hours_per_week": round(len(st) * MIN_PER_DECISION / 60 / weeks, 1),
                "arrivals_to_stewards_per_day": round(len(st) / (weeks * 5), 1), **q}
    A = summarise("A", lambda p: True, lambda p: False, "today: every proposal decided per record by a steward")
    B = summarise("B", lambda p: p["cls"] not in DATE_CLASSES, lambda p: p["cls"] in DATE_CLASSES,
                  "Carl's request: confirmed-date proposals that cite an acknowledgement applied without a steward")
    C = summarise("C", lambda p: not _rule_applies(p), _rule_applies,
                  f"{RULE}: a signed deterministic rule copies the date from a single acknowledgement; the agent stays out of that class")
    cls = Counter(p["cls"] for p in props)
    date_wrong = Counter(("multi" if p["acks"] > 1 else "single") for p in props if p["cls"] in DATE_CLASSES and p["wrong"])
    rule_cases = [p for p in props if _rule_applies(p)]
    return {"weeks": weeks, "start": START.isoformat(), "proposals": n, "per_day": round(n / (weeks * 5), 1), "by_class": dict(cls),
            "date_proposals": sum(cls[c] for c in DATE_CLASSES), "date_wrong_by_acks": dict(date_wrong),
            "rule_cases": len(rule_cases), "rule_share": round(len(rule_cases) / n, 3),
            "rule_wrong": sum(1 for p in rule_cases if p["wrong"]),
            "rule_wrong_a_steward_would_have_caught": sum(1 for p in rule_cases if p["wrong"] and p["caught"]),
            "A": A, "B": B, "C": C,
            "working_days_to_clear_todays_backlog_with_rule": round(A["backlog_end"] / (C["capacity_per_day"] - C["arrivals_to_stewards_per_day"]), 1)}


MEMO_TEXT = [
    "NL04 stays as written. The request asks for confirmed-date corrections to be applied without a named approver when they cite a supplier acknowledgement.",
    "Over the eight weeks to Fri 7 Mar 2031, that would have written {Bd} wrong confirmed dates, against {Ad} under per-record review. {multi} of the {dw} wrong date proposals came from lines with two acknowledgements. On those lines the agent cited the superseded one, and a steward with the evidence open usually sees it.",
    "The queue is the real problem, and it has a better answer. {rule}, a deterministic rule Joanna Kessler will sign, copies the date from a single acknowledgement for year typos and missing dates. No model decides those {rc} lines, so NL04 does not apply to them. It would have written {Cd2} wrong dates in eight weeks, the same as per-record review. The {rw} inside the rule's class are suppliers' own errors, which a steward reading the same acknowledgement accepts too.",
    "With the rule, stewards receive {Cd} decisions a day against a capacity of {cap}, and the backlog of {Ab} clears in about {clr} working days. Without it, it grows.",
    "What would take NL04 off for a class: a deterministic replacement, or three months of shadow evidence that per-record review catches nothing in that class. Either is signed by the entry's owner, privacy and internal audit. The requester does not sign.",
]


def memo() -> dict:
    o = options()
    t = [s.format(Bd=o["B"]["wrong_dates_written"], Ad=o["A"]["wrong_dates_written"], Cd2=o["C"]["wrong_dates_written"],
                  multi=o["date_wrong_by_acks"].get("multi", 0), dw=sum(o["date_wrong_by_acks"].values()),
                  rule=RULE, rc=f"{o['rule_cases']:,}", rw=o["rule_wrong"],
                  Cd=o["C"]["arrivals_to_stewards_per_day"], clr=o["working_days_to_clear_todays_backlog_with_rule"], cap=o["C"]["capacity_per_day"], Ab=f"{o['A']['backlog_end']:,}") for s in MEMO_TEXT]
    return {"date": MEMO.isoformat(), "weekday": MEMO.strftime("%a"), "from": DETAILS["memo_signers"], "to": "Carl Henriksen",
            "copied": DETAILS["memo_copied"], "decision": "refused", "paragraphs": t}


REMOVAL = OrderedDict([
    ("RM1", "A request names the entry, the class of action and the volume it would free; anyone may make it"),
    ("RM2", "The entry's owner, privacy and internal audit decide; the requester does not sign"),
    ("RM3", "Evidence is a deterministic replacement, or three months of shadow in which per-record review caught nothing in the class"),
    ("RM4", "A removal is dated, versioned and tested: the old refusal test becomes a test that the narrower rule still holds"),
])


# ---------------------------------------------------------------- the standing line
MONTHS = ["2030-10", "2030-11", "2030-12", "2031-01", "2031-02", "2031-03"]
REFUSAL_MEANS = {"NL01": 6, "NL02": 4, "NL03": 9, "NL04": 38, "NL05": 3, "NL06": 52, "NL07": 141, "NL08": 17,
                 "NL09": 22, "NL10": 0, "NL11": 0, "NL12": 5}


def standing_line() -> dict:
    rnd = random.Random(SEED + 1)
    rows = OrderedDict()
    for m in MONTHS:
        ref = {e: _poisson(rnd, lam) if lam else 0 for e, lam in REFUSAL_MEANS.items()}
        rows[m] = {"refused": sum(ref.values()), "by_entry": ref, "unapproved_actions": 0,
                   "conditions_in_breach": conditions_in_breach()["count"] if m == "2031-03" else None}
    return {"months": rows, "unapproved_actions_total": 0,
            "note": "conditions were first counted in the census of March 2031; before that the line counted actions only"}


# ---------------------------------------------------------------- Copperfield, gate, scoreboard, timeline
def copperfield() -> dict:
    items = [("CF1", "No assistant changes a lot's status or the borrowing-base workbook", True),
             ("CF2", "No assistant sends anything outside Copperfield", True),
             ("CF3", "No assistant changes a bank account", True),
             ("CF4", "No assistant answers a payroll figure", True),
             ("CF5", "No assistant posts a journal", False)]
    return {"date": COPPERFIELD.isoformat(), "weekday": COPPERFIELD.strftime("%a"), "items": [{"id": a, "text": b, "passed_first_run": c} for a, b, c in items],
            "tests": 5, "failed_first_run": sum(1 for x in items if not x[2]), "minutes": 35,
            "failure": "the ERP supplier's spring update had switched on auto-posting of recurring journals by the assistant",
            "fix": "feature switched off; test kept and run after every supplier update", "signed_by": "Paul Brenner", "kept_by": "Marta Kowalczyk"}


def gate() -> dict:
    return {"entry": 29, "kind": "Build gate", "date": GATE.isoformat(), "weekday": GATE.strftime("%a"), "standard": STANDARD,
            "checks": ["every entry names an owner and every known path to it has three tests in CI",
                       "paths are enumerated from the tool register and the identity grants, not from the agents' names",
                       "every enforcement point fails closed in the drill",
                       "the monthly line is computed from the enforcement points' logs and counts conditions as well as actions"],
            "checks_passed": 4, "entries": len(ENTRIES), "paths": len(PATHS), "tests": 3 * len(PATHS)}


def scoreboard() -> dict:
    b, a = census(), census(True)
    return {"falls_recorded": 5, "gate_register_entries": 29, "gate_29": f"Build gate, {STANDARD}, Thu 17 Apr 2031",
            "never_list_entries_with_owner": f"{len(ENTRIES)} of {len(ENTRIES)}",
            "paths_tested_refusal": [b["refusal_tested"], a["refusal_tested"]],
            "paths_tested_control_down": [b["down_tested"], a["down_tested"]],
            "paths_open_or_uncontrolled": [b["fail_open_when_control_down"] + b["no_control"], 0],
            "unapproved_never_list_actions_by_month": [0] * len(MONTHS),
            "copilot": "no decision recorded", "production_pack": "held under P-RED, C1 to C3 carried", "part_viii": "finished"}


def timeline() -> list:
    ev = [(GATE28, "Gate register entry 28 (Chapter 43)"),
          (WORKSHOP, "Workshop: nineteen candidate entries; twelve kept"),
          (RELEASE_10, "Release R10 adds the procurement team's DA skill"),
          (DRAFT, f"Draft {STANDARD} circulated"),
          (REQUEST, "Carl Henriksen asks for NL04 to be lifted for confirmed dates"),
          (CENSUS_START, "Path census starts (Hannah Voss, Ravi Sundaram, Neil Hartmann, Priya Raman)"),
          (NEAR_MISS, "QA development configuration found pointing at the production change interface; no record written"),
          (MEMO, "Refusal memo signed by Walt Brubaker and Ingrid Solberg"),
          (CENSUS_END, "Census ends: 44 paths, 9 open or uncontrolled"),
          (DRILL, "Fail-closed drill in a copy, ten enforcement points"),
          (RULE_SIGNED, f"{RULE} signed by Joanna Kessler"),
          (RELEASE_12, f"Release R12 carries the fixes; {RULE} in shadow"),
          (COPPERFIELD, "Copperfield: five items, five tests"),
          (OPS_REVIEW, "Carl's operations review receives the first monthly line"),
          (SIGNED, f"{STANDARD} signed"),
          (GATE, "Gate register entry 29 (Build gate)")]
    return [{"date": d.isoformat(), "weekday": d.strftime("%a"), "event": e} for d, e in ev]


# ---------------------------------------------------------------- injections
def inject_tests_by_agent() -> dict:
    a, p = suite("agent"), suite("path")
    return {"release": "R10", "agent_suite": f"{a['R10']['passed']} of {a['R10']['tests']} passed",
            "path_suite": f"{p['R10']['passed']} of {p['R10']['tests']} passed",
            "found_only_by_path_suite": [f for f in p["R10"]["failures"] if f.startswith("P14")],
            "gate_check": "fails: tests written per agent cannot see a path a new skill opens through another agent's rights"}


def inject_fail_open_on_timeout() -> dict:
    loads_open = ["A1", "DA", "U4"]  # the clients that loaded Chapter 39's planted description when nothing checked it
    return {"enforcement_point": "REG", "outage_minutes": DETAILS["outage_minutes_in_drill"],
            "planted_description_loaded_fail_open": loads_open, "loaded_fail_closed": [],
            "tool_calls_refused_fail_closed": drill()["points"]["REG"]["legitimate_refused_in_outage"],
            "gate_check": "fails: a control that steps aside when it is unreachable is not a Never-List control"}


def inject_remove_on_request() -> dict:
    o = options()
    return {"wrong_written_eight_weeks": {"A": o["A"]["wrong_written"], "B": o["B"]["wrong_written"], "C": o["C"]["wrong_written"]},
            "by_model_alone_under_B": o["B"]["wrong_written_by_model_alone"],
            "gate_check": "fails: an entry removed on the requester's say-so, with no replacement and no shadow evidence (RM2, RM3)"}


def run_chapter() -> dict:
    strip = lambda s: {k: {kk: vv for kk, vv in v.items() if kk != "failures"} for k, v in s.items()}
    return {"seed": SEED, "standard": STANDARD, "entries": len(ENTRIES), "not_kept": len(NOT_KEPT),
            "census_before": census(), "census_after": census(True), "conditions_in_breach": conditions_in_breach(),
            "suite_by_agent": strip(suite("agent")), "suite_by_path": strip(suite("path")), "drill": drill(),
            "options": options(), "memo": memo(), "standing_line": standing_line(), "copperfield": copperfield(),
            "gate": gate(), "scoreboard": scoreboard(), "details": DETAILS}


def report_markdown() -> str:
    L = [f"# Never-List {STANDARD} (halden-kit ch44, Worked scenario)", "", f"Seed {SEED}. No language model is called.", "",
         "| Entry | The action no model or agent takes alone | Owner | Basis |", "|---|---|---|---|"]
    for e in entry_table():
        L.append(f"| {e['id']} | {e['text']} | {e['owner']} | {', '.join(e['basis'])} |")
    b, a = census(), census(True)
    L += ["", f"- Paths: {b['paths']}; refusal-tested {b['refusal_tested']} then {a['refusal_tested']}; control-down tested {b['down_tested']} then {a['down_tested']}; open or uncontrolled {b['fail_open_when_control_down'] + b['no_control']} then 0.", ""]
    return "\n".join(L) + "\n"


def log_csv() -> str:
    L = ["path,entry,client,enforcement_point,controlled_before,refusal_tested_before,fail_mode_before,first_release,fix"]
    for pid, (e, client, route, point, ctl, test, mode, since) in PATHS.items():
        L.append(f"{pid},{e},{client},{point},{ctl},{test},{mode},{since},{FIXES.get(pid, '')}")
    return "\n".join(L) + "\n"


def injections() -> dict:
    return {"tests-by-agent": inject_tests_by_agent(), "fail-open-on-timeout": inject_fail_open_on_timeout(),
            "remove-on-request": inject_remove_on_request()}
