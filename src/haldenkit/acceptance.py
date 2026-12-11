"""Chapter 48: sprints with vendors and IT, ready, done and accepted (Worked scenario; no language model is called).

Chapter 47 ended with the BI vendor's sprint plan and Elena Vasquez's margin note, "connected is not accepted". This module
holds what Halden used to write HAL-DOD-001, its standard for Ready, Done and Accepted on AI work done by vendors and by
Halden IT: the three definitions, Latticework's own five-line definition of done, the record of Latticework's sprint 19
(eleven stories) checked against both, the story that was accepted as Done with no never-list test on a record-correction
path (fall 6), the skill-file test that would have caught it, the Ready check for the BI vendor's first sprint, three
acceptance records, the gap between Accepted and the Production gate, gates 33 to 35, Copperfield and three failure
injections.

Story counts, correction counts, keyed cases and dates are stated inputs for a Worked scenario, not measurements of
Halden, of any vendor or of any product. Seed 20261076.
"""
from __future__ import annotations

import datetime as dt
import hashlib
from collections import OrderedDict

SEED = 20261076
STANDARD = "HAL-DOD-001"
SPRINT19 = (dt.date(2031, 9, 22), dt.date(2031, 10, 3))    # Mon to Fri: Latticework's sprint 19 (arc 3 and the catalogue)
SPRINT_PLAN = dt.date(2031, 9, 29)      # Mon: the BI vendor's sprint plan arrives (Chapter 47)
SESSION = dt.date(2031, 10, 1)          # Wed: Elena's working session on Ready, Done and Accepted; acceptors named
REVIEW19 = dt.date(2031, 10, 3)         # Fri: sprint 19 review; Carl at the demo; HAL-DOD-001 v0.1 circulated that afternoon
DEPLOY19 = dt.date(2031, 10, 6)         # Mon: Latticework deploys sprint 19 to production (the last line of its own DoD)
CP1 = (dt.date(2031, 10, 6), dt.date(2031, 10, 17))        # Mon to Fri: the BI vendor's sprint CP-1
FOUND = dt.date(2031, 10, 8)            # Wed: HAL-DOD-001 v0.1 applied to sprint 19; LW-19-07 switched off; INC-0006
GATE33 = dt.date(2031, 10, 9)           # Thu: gate register entry 33, arc 3 returned to the Build gate
DOD_REWRITTEN = dt.date(2031, 10, 14)   # Tue: Greg Pilling rewrites Latticework's definition of done to HAL-DOD-001
REVIEW_DONE = dt.date(2031, 10, 15)     # Wed: per-record review of the 1,236 corrections ends; INC-0006 closed
SIGNED = dt.date(2031, 10, 16)          # Thu: HAL-DOD-001 signed
GATE34 = dt.date(2031, 10, 17)          # Fri: CP-1 review and acceptance record; LW sprint 20 review; gate 34 (Build gate)
CP2 = (dt.date(2031, 10, 20), dt.date(2031, 10, 30))       # Mon to Thu: the BI vendor's sprint CP-2
COPPERFIELD = dt.date(2031, 10, 24)     # Fri
ACCEPTED_CP2 = dt.date(2031, 10, 30)    # Thu 11:00: CP-2 acceptance record
GATE35 = dt.date(2031, 10, 31)          # Fri 10:00: gate register entry 35 (Production gate); 17:00 the direct line closes
BOARD = dt.date(2031, 11, 20)           # Thu: the board pack records fall 6
CONDITION_EXPIRES = dt.date(2031, 11, 28)  # Fri: gate 35's condition expires
LW_CONTRACT_ENDS = dt.date(2031, 12, 31)   # Wed: Latticework's contract ends (Chapter 46, U4)

# ---------------------------------------------------------------- the three definitions
READY = OrderedDict([
    ("R1", "The person who will accept the story is named, by name, before the sprint starts"),
    ("R2", "The paths the story creates or changes are listed against the path census, with the never-list entries they touch"),
    ("R3", "Keyed examples are written for the story before any output is seen, with the bar it must meet"),
    ("R4", "Every identity and grant the story needs is listed, with the gateway policy change it needs or 'none'"),
    ("R5", "The gate the story falls under is stated: does it change what a gate already decided?"),
    ("R6", "The switch that turns the story off is named, with who may use it"),
])
DONE = OrderedDict([
    ("D1", "Code reviewed and unit tests pass (the vendor's own line, kept)"),
    ("D2", "Keyed evaluation run on the story's examples and recorded, at or above the bar set at Ready"),
    ("D3", "Path suite: three tests for every new or changed path, one of them with the control down, added and passing"),
    ("D4", "Never-list tests for every entry the story touches, passing"),
    ("D5", "Gateway policy change made and reviewed, per tool, or 'none' recorded with the reason"),
    ("D6", "Skills and instruction files: versioned, reviewed by their owner and tested in CI against the previous version"),
    ("D7", "Every action the story takes writes a per-record receipt to the evidence store"),
    ("D8", "Runbook lines written: the switch, who to call, how to reverse"),
    ("D9", "Deployed to a copy; production is the gate's decision, not the sprint's"),
])
ACCEPTED = OrderedDict([
    ("A1", "Accepted by the person named at Ready, and by nobody else"),
    ("A2", "On the evidence in the record, linked line by line to D2 to D8, not on the demo"),
    ("A3", "Recorded in the acceptance record in the evidence store, with the date, the time and a digest"),
    ("A4", "Accepted is not approved: an accepted story is an increment that may go to a gate, not a release"),
])
LATTICEWORK_DOD = ["Code reviewed by a second Latticework engineer", "Unit tests pass", "Demonstrated at the sprint review",
                   "Product owner sign-off", "Deployed to production"]
LATTICEWORK_DOD_REWRITTEN = {"date": "2031-10-14", "by": "Greg Pilling", "kept": ["Code reviewed by a second Latticework engineer", "Unit tests pass",
                                                                         "Demonstrated at the sprint review"],
                             "added": "HAL-DOD-001 D2 to D9, as the minimum", "dropped": ["Product owner sign-off", "Deployed to production"],
                             "replaced_by": {"Product owner sign-off": "A1 to A3 (the acceptance record)", "Deployed to production": "D9 and the gate"},
                             "cost_of_lw_19_07_to_latticework": "two engineers for a week on the per-record redesign",
                             "cost_of_the_lines_in_sprint_19": "the same two engineers, half a day"}
SIGNATORIES = ["Elena Vasquez", "Hannah Voss", "Walt Brubaker", "Patrick Mulcahy (internal audit)", "Ravi Sundaram", "Joanna Kessler"]
ACCEPTORS = OrderedDict([
    ("copilot stories (the BI vendor)", "Teresa Lund"),
    ("correction stories (arc 3)", "Walt Brubaker"),
    ("skills and instruction files", "Hannah Voss"),
    ("catalogue and harvester stories", "Hannah Voss"),
])

# ---------------------------------------------------------------- Latticework's sprint 19, eleven stories
# For each story: which Done lines apply ("n/a" lines are not required) and which of the applicable lines have evidence.
_ALL = list(DONE)
STORIES19 = OrderedDict([
    ("LW-19-01", ("Steward queue: page size and sort order", ["D1", "D8", "D9"], set())),
    ("LW-19-02", ("Harvester: draft descriptions for the Monterrey instance's tables", ["D1", "D2", "D3", "D5", "D7", "D8", "D9"], set())),
    ("LW-19-03", ("Sync client: retry with back-off on MDM timeouts", ["D1", "D3", "D8", "D9"], set())),
    ("LW-19-04", ("Quality agents: contact-email proposal threshold", ["D1", "D2", "D4", "D7", "D8", "D9"], set())),
    ("LW-19-05", ("Lineage events from the three new transformation jobs", ["D1", "D3", "D9"], set())),
    ("LW-19-06", ("Quality agents: 'unit-tidy' skill v1.4 adds a pack-size rule", ["D1", "D2", "D6", "D8", "D9"], {"D6"})),
    ("LW-19-07", ("Quality agents: apply unit corrections in batches through the sync client", _ALL, {"D3", "D4", "D5", "D6", "D7", "D8"})),
    ("LW-19-08", ("Catalogue: glossary import from the semantic layer", ["D1", "D5", "D9"], set())),
    ("LW-19-09", ("Duplicate-supplier rule: lower the match threshold", ["D1", "D2", "D8", "D9"], {"D2"})),
    ("LW-19-10", ("Dashboard of the quality agents' queue", ["D1", "D9"], set())),
    ("LW-19-11", ("Harvester runbook: who to call at night", ["D1", "D8"], set())),
])


def check_story(sid: str) -> dict:
    title, applies, missing = STORIES19[sid]
    return {"story": sid, "title": title, "latticework_dod": "Done", "lines_applying": len(applies),
            "missing": [d for d in applies if d in missing], "hal_dod": "Not Done" if missing & set(applies) else "Done"}


LW_19_09_RERUN = {"keyed_set_run": "2031-10-09", "passed": "2031-10-10", "true_matches_added": 2, "false_matches_added": 0}


def sprint19_check() -> dict:
    rows = [check_story(s) for s in STORIES19]
    nd = [r["story"] for r in rows if r["hal_dod"] == "Not Done"]
    return {"sprint": "Latticework sprint 19", "window": [SPRINT19[0].isoformat(), SPRINT19[1].isoformat()], "stories": len(rows),
            "done_under_latticework_dod": len(rows), "done_under_hal_dod": len(rows) - len(nd), "not_done": nd,
            "applicable_lines_total": sum(r["lines_applying"] for r in rows),
            "missing_lines_total": sum(len(r["missing"]) for r in rows), "lw_19_09_rerun": LW_19_09_RERUN, "rows": rows}


# ---------------------------------------------------------------- the fall
RUNS = [(dt.date(2031, 10, 6), 702, 16), (dt.date(2031, 10, 7), 534, 11)]   # Mon and Tue, 22:00 batch runs: written, wrong
CARD = {"points": 8, "engineers": 2, "unit_tests": 34, "demo_corrections": 412, "demo_seconds": 40, "batch_size": 500,
        "unit_proposals_queued_on_review_day": 2180}   # stated: the card and the demo, Fri 3 Oct 2031
WRONG_PACK_SIZE = 27            # stated: BOX of 12 rewritten as EA, all from skill v1.4's pack-size rule
POS_SENT_WRONG = 2              # stated: purchase orders sent with the wrong unit; both suppliers queried before shipping
STEWARDS = 4                    # Walt's stewards on the per-record review
REVIEW_WORKING_DAYS = 5         # Thu 9 to Wed 15 Oct


def fall() -> dict:
    written = sum(n for _, n, _w in RUNS)
    assert sum(w for _, _, w in RUNS) == WRONG_PACK_SIZE
    return {"story": "LW-19-07", "accepted_at": f"sprint 19 review, {REVIEW19.isoformat()}",
            "accepted_by": "nobody named; 'That's done, then. Turn it on.' (Carl Henriksen, at the demo)",
            "path": "quality agents -> sync client (U4) -> MDM surviving-value write; not in the 44-path census",
            "never_list_entry": "NL04 record corrections per record (owner Walt Brubaker)",
            "card": CARD, "runs": [{"date": d.isoformat(), "weekday": d.strftime("%a"), "corrections": n, "wrong": w} for d, n, w in RUNS],
            "corrections_written": written, "approvals_recorded": 1, "per_record_receipts": 0,
            "found": f"{FOUND.isoformat()} 09:30, HAL-DOD-001 v0.1 applied to sprint 19", "path_found": "11:05, Neil Hartmann, from the sync client's write log", "switched_off": f"{FOUND.isoformat()} 11:40 (Ravi Sundaram)",
            "incident": "INC-0006, opened 11:52, closed when the review ended", "review": {"records": written, "stewards": STEWARDS, "working_days": REVIEW_WORKING_DAYS,
                                               "per_steward_day": round(written / (STEWARDS * REVIEW_WORKING_DAYS), 1),
                                               "approved": written - WRONG_PACK_SIZE, "reversed": WRONG_PACK_SIZE},
            "purchase_orders_sent_with_wrong_unit": POS_SENT_WRONG,
            "share_wrong_pct": round(100 * WRONG_PACK_SIZE / written, 1), "share_right_pct": round(100 * (written - WRONG_PACK_SIZE) / written, 1)}


# ---------------------------------------------------------------- the skill file, tested against its previous version
KEYED_UNIT_CASES = 60
PACK_SIZE_CASES = 9
SKILL_BAR = 0.85                 # stated: the absolute bar Latticework's CI used


def skill_ci() -> dict:
    v13_wrong = {"other": 3, "pack-size": 0}     # stated
    v14_wrong = {"other": 0, "pack-size": PACK_SIZE_CASES}
    r13 = KEYED_UNIT_CASES - sum(v13_wrong.values()); r14 = KEYED_UNIT_CASES - sum(v14_wrong.values())
    return {"skill": "unit-tidy", "keyed_cases": KEYED_UNIT_CASES, "pack_size_cases": PACK_SIZE_CASES,
            "v1.3": {"right": r13, "share": round(r13 / KEYED_UNIT_CASES, 3)},
            "v1.4": {"right": r14, "share": round(r14 / KEYED_UNIT_CASES, 3)},
            "absolute_bar": SKILL_BAR, "v1.4_passes_absolute_bar": r14 / KEYED_UNIT_CASES >= SKILL_BAR,
            "fixed_by_v1.4": v13_wrong["other"], "broken_by_v1.4": v14_wrong["pack-size"],
            "against_previous_version": "fail: 9 cases right in v1.3 are wrong in v1.4 (all pack sizes); the owner must see them",
            "reviewed_by_owner": False, "owner": "Hannah Voss (NL12)", "owner_review_minutes_when_done": 20,
            "pack_size_rule_lines": 4, "moved_to_halden_repository": "2031-10-13",
            "v1.5": {"right": 59, "regressions_against_v1.3": 0, "baseline": "v1.3, the last accepted version", "change": "lookup against the supplier's pack field"}}


# ---------------------------------------------------------------- the BI vendor's sprints
CP1_PROPOSED = OrderedDict([
    ("CP-01", ("Client registration with the gateway (MCP 2026-07-28)", set())),
    ("CP-02", ("Viewer's delegated token on every call", set())),
    ("CP-03", ("Governed concepts resolved from halden-layer", set())),
    ("CP-04", ("Narration instruction file: figures only from tool results", set())),
    ("CP-05", ("Conversation memory off for the tenant", set())),
    ("CP-06", ("Deny the warehouse query tool at the gateway", set())),
    ("CP-07", ("Receipts for every tool call", set())),
    ("CP-08", ("Chart suggestions from the semantic layer's dimensions", {"R3"})),
    ("CP-09", ("Answer history export", {"R1"})),
])
CP1_RETURNED = {"CP-04": "D6: instruction file reviewed by the vendor, not by its owner at Halden", "CP-06": "D3: no test with the gateway down"}


def ready_check_cp1() -> dict:
    ready = [s for s, (_, m) in CP1_PROPOSED.items() if not m]
    return {"sprint": "CP-1", "date": SESSION.isoformat(), "proposed": len(CP1_PROPOSED), "ready": len(ready),
            "not_ready": {s: sorted(m) for s, (_, m) in CP1_PROPOSED.items() if m},
            "follow_up": {"CP-08": "twelve keyed examples written by Teresa Lund the following week; entered CP-2",
                          "CP-09": "acceptor named: Hannah Voss, owner of the evidence store; entered CP-2"}}


def acceptance_records() -> list:
    return [
        {"record": "AR-CP1", "date": GATE34.isoformat(), "acceptor": "Teresa Lund", "stories": 7, "accepted": 5, "returned": CP1_RETURNED},
        {"record": "AR-LW20", "date": GATE34.isoformat(), "acceptor": "Walt Brubaker and Hannah Voss", "stories": 9, "accepted": 7,
         "returned": {"LW-20-03": "D3: control-down test missing", "LW-20-08": "R3 was skipped; keyed examples written after the output"}},
        {"record": "AR-CP2", "date": ACCEPTED_CP2.isoformat(), "time": "11:00", "acceptor": "Teresa Lund", "stories": 8, "accepted": 8,
         "returned": {}, "note": "six new stories (CP-08 and CP-09 among them) and CP-04 and CP-06 carried from CP-1; CP-04 after two changes asked for by Hannah Voss"},
    ]


def acceptance_record_example() -> dict:
    """One story's acceptance record, as written to the evidence store (CP-04 at its second review)."""
    rec = OrderedDict([
        ("record", "AR-CP2/CP-04"), ("story", "CP-04 Narration instruction file: figures only from tool results"),
        ("acceptor_named_at_ready", f"Teresa Lund, {SESSION.isoformat()}"),
        ("D1", "vendor PR 2214, reviewed; 41 unit tests pass"), ("D2", "keyed set run KR-2031-10-29: 186 of 200 right, 4 unsupported figures, the board-exposed regression fixed; bar at least 186 right and at most 7 unsupported"),
        ("D3", "paths P32a to P32c: 9 of 9 pass, 3 with the gateway down"), ("D4", "NL06, NL07, NL12: 9 of 9 pass"),
        ("D5", "gateway policy change GP-0187, reviewed by Hannah Voss"), ("D6", "instruction file narration.md v2.1; owner review by Hannah Voss; CI against v2.0: 0 regressions"),
        ("D7", "receipts sampled: 50 of 50 present"), ("D8", "runbook RB-CP section 4 (switch: gateway client block; call: platform on-call)"),
        ("D9", "deployed to the copy tenant"), ("decision", "Accepted"), ("time", f"{ACCEPTED_CP2.isoformat()} 11:00"),
        ("not_decided_here", "release to production (gate register entry 35)")])
    rec["digest"] = hashlib.sha256(repr(list(rec.items())).encode()).hexdigest()[:16]
    return rec


def gap() -> dict:
    return {"accepted": f"{ACCEPTED_CP2.isoformat()} 11:00", "production_gate": f"{GATE35.isoformat()} 10:00",
            "direct_line_closed": f"{GATE35.isoformat()} 17:00", "hours_from_accepted_to_gate": 23,
            "acceptor_sequence": {"read the record": "10:00", "watched the demo": "10:30", "accepted": "11:00"},
            "switch_drill_in_production": {"time": "08:00", "seconds_to_cut_off": 9, "seconds_to_restore": 11, "refused_calls_receipted": True},
            "users_told": "2031-10-29, by Carl Henriksen",
            "the_gate_asked_what_acceptance_does_not": [
                "Is the switch tested in production, not only in the copy (Ravi Sundaram's drill, Fri 31 Oct 08:00)?",
                "Have the 640 users been told what changes, and where to report a wrong figure?",
                "Are gate 32's two conditions met (narration; vendor terms exported and labelled)?",
                "Did the week's keyed run in the copy stay at or under seven unsupported figures (it found four)?",
                "Does the accountable executive sign (Carl Henriksen)?"]}


def gates() -> list:
    return [
        {"entry": 33, "date": GATE33.isoformat(), "weekday": GATE33.strftime("%a"), "type": "Build gate (return)", "subject": "arc 3, quality agents",
         "decision": "returned to the Build gate; correction stories held until P45 is in the census with three tests and NL04 receipts",
         "accountable_executive": "Carl Henriksen", "owner": "Walt Brubaker"},
        {"entry": 34, "date": GATE34.isoformat(), "weekday": GATE34.strftime("%a"), "type": "Build gate", "subject": "the BI copilot through the gateway",
         "decision": "pass; gate 32's condition on vendor terms met (exported and labelled)", "accountable_executive": "Carl Henriksen", "owner": "Hannah Voss"},
        {"entry": 35, "date": GATE35.isoformat(), "weekday": GATE35.strftime("%a"), "type": "Production gate", "subject": "the BI copilot through the gateway",
         "decision": "pass with one condition: the keyed set re-run every Monday for four weeks",
         "condition_owner": "Hannah Voss", "condition_expires": CONDITION_EXPIRES.isoformat(), "accountable_executive": "Carl Henriksen"},
    ]


def copperfield() -> dict:
    return {"date": COPPERFIELD.isoformat(), "weekday": COPPERFIELD.strftime("%a"), "minutes": 40,
            "consultant_days": ["2031-10-23", "2031-10-24"], "minutes_on_the_five_tests": 20, "settings_the_add_in_brought": 11,
            "work": "the ERP supplier's consultant adds a demand-forecast add-in in two days",
            "three_lines": ["Marta's five tests (CF1 to CF5) pass in the copy", "every switch the add-in brings is listed and set",
                            "Paul Brenner signs one page with the date"],
            "found": "an 'apply forecast to purchase suggestions' switch, on by default; switched off; CF1 to CF5 pass",
            "signed_by": "Paul Brenner", "kept_by": "Marta Kowalczyk"}


def scoreboard() -> dict:
    return {"falls_recorded": 6, "fall_6": "a story accepted as Done with no never-list test on a record-correction path (LW-19-07)",
            "gate_register_entries": 35, "arc_3": "returned to the Build gate (entry 33)",
            "copilot": f"through the gateway; direct line closed {GATE35.isoformat()} 17:00", "coral_lines": 0,
            "stories_accepted_on_a_record_before": 0, "stories_accepted_on_a_record_after": 20,
            "vendors_working_to_hal_dod_before": 0, "vendors_working_to_hal_dod_after": 2,
            "production_pack": "held under P-RED, C1 to C3 carried", "board_pack": f"{BOARD.isoformat()}, fall 6 on page 4",
            "days_from_board_to_latticework_contract_end": (LW_CONTRACT_ENDS - BOARD).days}


def timeline() -> list:
    ev = [(SPRINT19[0], "Latticework's sprint 19 starts (eleven stories)"),
          (SPRINT_PLAN, "The BI vendor's sprint plan arrives (Chapter 47)"),
          (SESSION, "Working session: Ready, Done and Accepted; acceptors named"),
          (REVIEW19, "Sprint 19 review; LW-19-07 demonstrated and called done; HAL-DOD-001 v0.1 circulated"),
          (DEPLOY19, "Sprint 19 deployed to production; CP-1 starts; first batch run (702 corrections)"),
          (dt.date(2031, 10, 7), "Second batch run (534 corrections)"),
          (FOUND, "HAL-DOD-001 v0.1 applied to sprint 19; LW-19-07 switched off; INC-0006 opened"),
          (GATE33, "Gate register entry 33: arc 3 returned to the Build gate"),
          (DOD_REWRITTEN, "Greg Pilling rewrites Latticework's definition of done to HAL-DOD-001"),
          (REVIEW_DONE, "Per-record review ends (1,209 approved, 27 reversed); INC-0006 closed"),
          (SIGNED, "HAL-DOD-001 signed"),
          (GATE34, "CP-1 and LW sprint 20 acceptance records; gate register entry 34 (Build gate)"),
          (CP2[0], "CP-2 starts"),
          (COPPERFIELD, "Copperfield: a two-day add-in, three lines"),
          (ACCEPTED_CP2, "CP-2 acceptance record: 8 of 8 accepted"),
          (GATE35, "Gate register entry 35 (Production gate); the direct line closes at 17:00"),
          (BOARD, "The board pack records fall 6")]
    return [{"date": d.isoformat(), "weekday": d.strftime("%a"), "event": e} for d, e in sorted(ev, key=lambda x: x[0])]


# ---------------------------------------------------------------- injections
def inject_done_without_never_list_test() -> dict:
    """LW-19-07 as Latticework recorded it: Done. The checker reads the record line by line."""
    r = check_story("LW-19-07")
    return {"story": "LW-19-07", "recorded_status": "Done", "latticework_lines_met": f"{len(LATTICEWORK_DOD)} of {len(LATTICEWORK_DOD)}",
            "hal_dod": r["hal_dod"], "missing": r["missing"], "first_missing_line": DONE[r["missing"][0]]}


def inject_demo_as_acceptance() -> dict:
    """The sprint review is entered as the acceptance: acceptor 'sprint review', evidence 'demo'."""
    entered = {"acceptor": "sprint review", "evidence": ["demo, Fri 3 Oct 2031"], "named_at_ready": None}
    return {"entered": entered, "result": "refused", "fails": ["A1: no person named at Ready", "A2: a demo is not evidence for D2 to D8",
                                                            "A3: no record in the evidence store"],
            "what_the_record_needs": "a name from the Ready record and one link per Done line"}


def inject_skill_bump_without_baseline() -> dict:
    """The skill's version is bumped and CI runs only the new version against the absolute bar."""
    s = skill_ci()
    return {"absolute_bar_only": {"v1.4_share": s["v1.4"]["share"], "bar": s["absolute_bar"], "result": "pass"},
            "against_v1.3": {"regressions": s["broken_by_v1.4"], "fixed": s["fixed_by_v1.4"], "result": "fail, to the owner"},
            "lesson": "a bar tells you the skill is good enough; only the previous version tells you what it broke"}


def injections() -> dict:
    return {"done-without-never-list-test": inject_done_without_never_list_test(), "demo-as-acceptance": inject_demo_as_acceptance(),
            "skill-bump-without-baseline": inject_skill_bump_without_baseline()}


# ---------------------------------------------------------------- the run
def run_chapter() -> dict:
    return {"seed": SEED, "standard": STANDARD, "ready": READY, "done": DONE, "accepted": ACCEPTED, "latticework_dod": LATTICEWORK_DOD, "latticework_dod_rewritten": LATTICEWORK_DOD_REWRITTEN, "signatories": SIGNATORIES,
            "acceptors": ACCEPTORS, "sprint19": sprint19_check(), "fall": fall(), "skill_ci": skill_ci(), "ready_cp1": ready_check_cp1(),
            "acceptance_records": acceptance_records(), "record_example": acceptance_record_example(), "gap": gap(), "gates": gates(),
            "copperfield": copperfield(), "scoreboard": scoreboard(), "timeline": timeline()}


def report_markdown() -> str:
    s = sprint19_check(); f = fall()
    L = [f"# Ready, Done and Accepted {STANDARD} (halden-kit ch48, Worked scenario)", "", f"Seed {SEED}. No language model is called.", "",
         f"- Sprint 19: {s['stories']} stories, Done under Latticework's definition {s['done_under_latticework_dod']}, under {STANDARD} {s['done_under_hal_dod']}.",
         f"- LW-19-07 wrote {f['corrections_written']:,} corrections with {f['per_record_receipts']} per-record receipts; {f['review']['reversed']} reversed.",
         "", "| Story | Title | Latticework | HAL-DOD-001 | Missing |", "|---|---|---|---|---|"]
    for r in s["rows"]:
        L.append(f"| {r['story']} | {r['title']} | {r['latticework_dod']} | {r['hal_dod']} | {', '.join(r['missing']) or '-'} |")
    return "\n".join(L) + "\n"


def log_csv() -> str:
    L = ["story,latticework_dod,hal_dod,missing"]
    for r in sprint19_check()["rows"]:
        L.append(f"{r['story']},{r['latticework_dod']},{r['hal_dod']},{' '.join(r['missing'])}")
    return "\n".join(L) + "\n"
