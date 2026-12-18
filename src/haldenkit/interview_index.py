"""Chapter 59: From both sides of the table — conversation scripts and defence index.

Worked scenario (no language model is called). Indexes twenty high-stakes exchanges across
five rooms (vendor bake-off, CFO review, audit committee, external and internal audit, and
hiring panel), paired across both sides of the table (asker and answerer). Each entry links
the exchange to a real Halden chapter, artefact, verification command and evidence status.
Preparation minutes and live check seconds are drawn from a seeded generator (seed 20261087)
and are scenario inputs, not empirical findings.

Rules (HAL-DEF-001):
  D1 Every defence entry cites a real chapter (1..58), a named artefact and a kit command.
  D2 Every room carries both sides of the table (asker and answerer).
  D3 Every entry pairs a concrete weak answer with a follow-up probe.
  D4 Every entry carries an allowed evidence status (no unverified future promises).

Three failure injections: unbacked-claim, one-sided-script, missing-probe.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import random
from collections import OrderedDict
from pathlib import Path

SEED = 20261087
AS_OF = dt.date(2034, 5, 25)          # Thu 25 May 2034: one week after the May board
STANDARD = "HAL-DEF-001"
ALLOWED_STATUSES = ("Record", "Measured in production", "Tested", "Claimed (bounded)")

ROOMS = OrderedDict([
    ("bake-off", "Vendor bake-off"),
    ("cfo-review", "CFO review"),
    ("audit-committee", "Audit committee"),
    ("audit", "External and internal audit"),
    ("hiring-panel", "Hiring panel"),
])

RAW_SCRIPTS = [
    # --- Room 1: Vendor bake-off ---
    {
        "id": "DEF-01",
        "room": "bake-off",
        "side": "asker",
        "speaker": "Elena Vasquez",
        "question": "Show me the exact row where your tool refused an unowned metric or an unpinned baseline on our sample file.",
        "strong_answer": "Run the validator on the sample pack; it prints the rule code, the blank field and exits non-zero before a draft is built.",
        "weak_answer": "Our platform uses AI to score data quality automatically and flags anomalies on an executive dashboard.",
        "follow_up_probe": "Which rule code fired, on which row, and what stops a user from exporting the file anyway?",
        "chapter": 56,
        "artefact": "HAL-BRD-001 (rules B1 to B8)",
        "kit_command": "halden-kit ch56 --inject blank-gate-is-green",
        "status": "Tested",
    },
    {
        "id": "DEF-02",
        "room": "bake-off",
        "side": "asker",
        "speaker": "Hannah Voss",
        "question": "If we turn off your cloud endpoint tonight, which controls stay in our own repository and still run?",
        "strong_answer": "The schema rules, the gate definitions and the replay fixtures live as plain files in your git repo and execute offline.",
        "weak_answer": "We guarantee 99.95% uptime and offer an enterprise export feature in the premium tier.",
        "follow_up_probe": "Export one policy right now and run it with the network cable unplugged.",
        "chapter": 48,
        "artefact": "Gate register entry 35 (offline gate replay)",
        "kit_command": "halden-kit ch48",
        "status": "Tested",
    },
    {
        "id": "DEF-03",
        "room": "bake-off",
        "side": "answerer",
        "speaker": "Ravi Subramanian",
        "question": "Why did Halden refuse nine of the thirty-eight tools in the register instead of piloting all of them?",
        "strong_answer": "Nine tools had no named custodian who held the kill switch; HAL-ROLE-001 requires a named tool owner before production access.",
        "weak_answer": "We wanted to keep our stack lean and focus on strategic partners.",
        "follow_up_probe": "Show me the nine refused entries and the date each refusal was logged.",
        "chapter": 53,
        "artefact": "HAL-ROLE-001 (tool register, 29 owned / 9 refused)",
        "kit_command": "halden-kit ch53",
        "status": "Record",
    },
    {
        "id": "DEF-04",
        "room": "bake-off",
        "side": "answerer",
        "speaker": "Elena Vasquez",
        "question": "How do you stop a vendor demo from passing on cherry-picked clean data?",
        "strong_answer": "We run every finalist on the same seeded failure injections, including consignment drift and moved baselines, and score refusal accuracy.",
        "weak_answer": "Our evaluation committee watches each demo carefully and compares features in a spreadsheet.",
        "follow_up_probe": "Which seeded faults did the runner-up miss that the winner caught?",
        "chapter": 58,
        "artefact": "HAL-OUT-001 (injection harness)",
        "kit_command": "halden-kit ch58 --inject hindsight-replan",
        "status": "Tested",
    },
    # --- Room 2: CFO review ---
    {
        "id": "DEF-05",
        "room": "cfo-review",
        "side": "asker",
        "speaker": "Steven Kaminski",
        "question": "Your surplus of $623,163.37 rests on a value base marked Claimed. How far can that value base fall before the surplus hits zero?",
        "strong_answer": "18.6%. Run cost is $2,726,786.63 against a $2,900,000.00 budget, and the value base is $3,349,950.00, so a $623,163.37 drop wipes out the surplus.",
        "weak_answer": "Our ROI is strongly positive and conservative estimates put the payback well under twelve months.",
        "follow_up_probe": "Which two lines make up the largest share of that $3,349,950.00, and when does each move from Claimed to Measured?",
        "chapter": 56,
        "artefact": "May 2033 board register (line B03 / B04)",
        "kit_command": "halden-kit ch56",
        "status": "Claimed (bounded)",
    },
    {
        "id": "DEF-06",
        "room": "cfo-review",
        "side": "asker",
        "speaker": "Steven Kaminski",
        "question": "Why are we booking a benefit in Q3 for a roadmap item that was planned for Q2?",
        "strong_answer": "Under HAL-OUT-001 rule O3, a benefit cannot be counted before delivery; R09 slipped 15 working days into July 2033, so its benefit moves to 2033-Q3.",
        "weak_answer": "The work was substantially complete in June, so Finance can accrue the saving in Q2.",
        "follow_up_probe": "Show me the delivery date in the outcome ledger and the rule that refuses an earlier quarter.",
        "chapter": 58,
        "artefact": "HAL-OUT-001 (rule O3, Table 58.3)",
        "kit_command": "halden-kit ch58 --inject benefit-before-delivery",
        "status": "Record",
    },
    {
        "id": "DEF-07",
        "room": "cfo-review",
        "side": "answerer",
        "speaker": "Elena Vasquez",
        "question": "You retired three governed products in Chapter 50, dropping the count from 38 to 35. Is that programme shrinkage?",
        "strong_answer": "No. It is a recorded worth-it decision from Chapter 50; retiring three low-use products freed maintenance capacity without cutting board-level coverage.",
        "weak_answer": "We consolidated our portfolio to streamline operations and improve efficiency.",
        "follow_up_probe": "Where is the retirement decision recorded, and how do you tell a retirement apart from silent drift?",
        "chapter": 50,
        "artefact": "Worth-it register (38 to 35 governed products)",
        "kit_command": "halden-kit ch50",
        "status": "Record",
    },
    {
        "id": "DEF-08",
        "room": "cfo-review",
        "side": "answerer",
        "speaker": "Kofi Mensah",
        "question": "What did the board-pack redesign save in recurring effort, and how was that measured?",
        "strong_answer": "The February 2033 pack took 11 working days and four phone calls; the May 2033 pack under HAL-BRD-001 took 3 working days, cutting pages from 19 to 6.",
        "weak_answer": "Reporting is much faster now and the team spends far less time chasing spreadsheets.",
        "follow_up_probe": "Who timed the independent read of the May pack, and how many register errors did it catch?",
        "chapter": 56,
        "artefact": "HAL-BRD-001 (Kofi Mensah build log; Sana Iqbal read)",
        "kit_command": "halden-kit ch56",
        "status": "Measured in production",
    },
    # --- Room 3: Audit committee ---
    {
        "id": "DEF-09",
        "room": "audit-committee",
        "side": "asker",
        "speaker": "Dorothy Ellery",
        "question": "Why does row R20 in the May 2034 outcome ledger say OPEN instead of carried forward?",
        "strong_answer": "Because the February 2034 board went without the November paper and no decision was recorded to drop or defer it; HAL-OUT-001 forbids shading an unrecorded miss.",
        "weak_answer": "The November material was folded into the February pack, so the objective was met.",
        "follow_up_probe": "Show me the board minute that closed R20; if there is none, leave the cell OPEN.",
        "chapter": 58,
        "artefact": "Table 58.3 (R20 OPEN cell; HAL-OUT-001 rule O1)",
        "kit_command": "halden-kit ch58 --inject silent-drop",
        "status": "Record",
    },
    {
        "id": "DEF-10",
        "room": "audit-committee",
        "side": "asker",
        "speaker": "Graham Ostrow",
        "question": "If gate entry 41 fails next Friday, which exact deliverable stops and who has authority to hold it?",
        "strong_answer": "HAL-RMP-001 attaches a stop rule to every gate; Hannah Voss holds gate 41 on ASI07 controls, and every downstream item in the dependency chain freezes until it passes.",
        "weak_answer": "We would escalate the issue to the steering committee and put a mitigation plan in place.",
        "follow_up_probe": "Run the roadmap check with the stop rule removed and show me what the validator prints.",
        "chapter": 57,
        "artefact": "HAL-RMP-001 (rules M1 to M7; gate 41)",
        "kit_command": "halden-kit ch57 --inject no-stop-rule",
        "status": "Tested",
    },
    {
        "id": "DEF-11",
        "room": "audit-committee",
        "side": "answerer",
        "speaker": "Patrick Mulcahy",
        "question": "How do we know the eleven open conditions on the May 2033 board pack will not linger past autumn?",
        "strong_answer": "HAL-BRD-001 caps every open condition at six months, with a hard date of Friday 21 October 2033 and a named schedule of eleven packs totalling 13.5 builder-days.",
        "weak_answer": "Management is committed to closing all open items as quickly as resources allow.",
        "follow_up_probe": "How many open conditions remain at the August 2033 board, and which ones are on the critical path?",
        "chapter": 56,
        "artefact": "HAL-BRD-001 (six-month cap; 11-pack schedule)",
        "kit_command": "halden-kit ch56",
        "status": "Record",
    },
    {
        "id": "DEF-12",
        "room": "audit-committee",
        "side": "answerer",
        "speaker": "Elena Vasquez",
        "question": "Why did we cut 29 of the 83 numbers from the February board paper instead of keeping them in an appendix?",
        "strong_answer": "Fourteen had no owner, nine had no baseline, and six were duplicates or decoration; an unowned number in an appendix still carries board authority without accountability.",
        "weak_answer": "We wanted a cleaner, more modern executive summary that is easier to read.",
        "follow_up_probe": "Where is the cut sheet kept, and did any business unit ask for a cut number back?",
        "chapter": 56,
        "artefact": "February 2033 cut sheet (83 numbers: 30 carried, 24 merged, 29 cut)",
        "kit_command": "halden-kit ch56",
        "status": "Record",
    },
    # --- Room 4: External and internal audit ---
    {
        "id": "DEF-13",
        "room": "audit",
        "side": "asker",
        "speaker": "External Auditor",
        "question": "Management told us the net inventory figure is reconciled monthly. What independent evidence supports the $793,861,423.60 figure?",
        "strong_answer": "Inquiry alone is insufficient under PCAOB AS 1105; here is the dated assurance pack with SHA-256 hashes, lineage counts, check results and the 238-second replay trace.",
        "weak_answer": "The finance controller confirmed in our walkthrough that the reconciliation runs every month without issues.",
        "follow_up_probe": "Re-run the hash check on the source extract in front of us and show the baseline of $779,418,265.30 at 31 December 2032.",
        "chapter": 55,
        "artefact": "Assurance pack (Ch55) and 238 s trace (Ch58)",
        "kit_command": "halden-kit ch55",
        "status": "Measured in production",
    },
    {
        "id": "DEF-14",
        "room": "audit",
        "side": "asker",
        "speaker": "Sana Iqbal",
        "question": "Your May 2033 paper passed the automated builder. Why do you still require an independent human read before the board sees it?",
        "strong_answer": "My first read on Wednesday 11 May took 2,160 seconds and caught two register errors the builder missed, which led Kofi to add the parent-gate check.",
        "weak_answer": "The automated pipeline guarantees accuracy, so the second read is just a final sign-off.",
        "follow_up_probe": "Show me the two register errors caught on 11 May and the test case added after them.",
        "chapter": 56,
        "artefact": "Sana Iqbal read log (Wed 11 May 2033; 2,160 s / 1,600 s)",
        "kit_command": "halden-kit ch56 --inject derived-inherits-best",
        "status": "Measured in production",
    },
    {
        "id": "DEF-15",
        "room": "audit",
        "side": "answerer",
        "speaker": "Patrick Mulcahy",
        "question": "Is a clean assurance pack equivalent to an external audit opinion?",
        "strong_answer": "No. An assurance pack binds one board figure to its lineage, controls and hashes so an auditor can test it; it is evidence for an audit, never a substitute for one.",
        "weak_answer": "Yes, our assurance packs provide full audit-grade certification for every board metric.",
        "follow_up_probe": "Which board figures do not have packs, and what controls testing covers them instead?",
        "chapter": 55,
        "artefact": "Assurance pack scope rule (Ch55 positions)",
        "kit_command": "halden-kit ch55",
        "status": "Record",
    },
    {
        "id": "DEF-16",
        "room": "audit",
        "side": "answerer",
        "speaker": "Teresa Lund",
        "question": "How do you prove that the copilot direct route stayed closed after July 2029 rather than reopening quietly?",
        "strong_answer": "The route log shows direct queries closed from Monday 2 July 2029 and the remaining legacy direct line ended on 31 October 2031; gate re-certification checks for drift.",
        "weak_answer": "We sent a policy email in 2029 instructing staff to use only the governed gateway.",
        "follow_up_probe": "Show the telemetry count for direct-route attempts in the last quarter, not the policy email.",
        "chapter": 47,
        "artefact": "Copilot gateway log (closed Mon 2 Jul 2029; legacy line ended 31 Oct 2031)",
        "kit_command": "halden-kit ch47",
        "status": "Measured in production",
    },
    # --- Room 5: Hiring panel ---
    {
        "id": "DEF-17",
        "room": "hiring-panel",
        "side": "asker",
        "speaker": "Elena Vasquez",
        "question": "Candidate A matched 11 of 12 keywords on the CV screen while Candidate C matched 7. Why did the panel hire Candidate C?",
        "strong_answer": "On the eight-criterion case rubric (bar 12 of 16), Candidate C scored 14 with me and 15 with Ravi, while Candidate A scored 6 and 7; inter-rater agreement was 87.5% (kappa 0.8).",
        "weak_answer": "Candidate C had better culture fit and communicated with more executive presence.",
        "follow_up_probe": "Show the eight criteria, the two independent score sheets and where the two raters differed.",
        "chapter": 53,
        "artefact": "Hiring panel rubric (C1 to C8; bar 12/16; kappa 0.8)",
        "kit_command": "halden-kit ch53",
        "status": "Record",
    },
    {
        "id": "DEF-18",
        "room": "hiring-panel",
        "side": "asker",
        "speaker": "Ravi Subramanian",
        "question": "Here are 480 shipment lines where plant on-time delivery is 86.8% and customer-service on-time delivery is 66.9%. What do you check first?",
        "strong_answer": "Decompose the 14.7-point gap between plant (86.8%) and board (72.1%) into transit (9.6) and held (5.1), then isolate the 25 on-time-but-short lines before picking a metric owner.",
        "weak_answer": "I would align stakeholders in a workshop to agree on one single source of truth for on-time delivery.",
        "follow_up_probe": "Who owns the metric at Halden, and what happens to the 36 short-shipped lines under each definition?",
        "chapter": 53,
        "artefact": "Disputed OTD case (480 lines: OTD-PLT 86.8%, OTD-BRD 72.1%, OTD-CS 66.9%)",
        "kit_command": "halden-kit ch53",
        "status": "Tested",
    },
    {
        "id": "DEF-19",
        "room": "hiring-panel",
        "side": "answerer",
        "speaker": "Candidate",
        "question": "Before I accept this governance lead role, how many of your 30 duties currently have only one doer or none at all?",
        "strong_answer": "The October 2032 census found 2 orphaned duties (D22, D30) and 10 single-doer duties, with Priya Raman holding 9 duties; our plan adds 14 second doers across 12 duties.",
        "weak_answer": "We have a mature governance operating model with strong cross-functional coverage.",
        "follow_up_probe": "Which duties are still single-doer today, and does my job description name the duties I am accountable for?",
        "chapter": 53,
        "artefact": "Duty census (30 duties: 2 orphaned, 10 single-doer; HAL-ROLE-001)",
        "kit_command": "halden-kit ch53",
        "status": "Record",
    },
    {
        "id": "DEF-20",
        "room": "hiring-panel",
        "side": "answerer",
        "speaker": "Candidate",
        "question": "When a board deadline collides with a failed data quality gate, what happened the last time someone held the release?",
        "strong_answer": "In Chapter 58, 17 of 23 delivered items slipped rather than bypassing their gates, and R20 stayed OPEN on the May 2034 board sheet with the CFO initials beside 24 of 24.",
        "weak_answer": "Quality is our top priority and leadership always supports the data team.",
        "follow_up_probe": "Can I read the last board pack open-conditions page before signing the offer?",
        "chapter": 58,
        "artefact": "Outcome ledger (23 delivered, 17 slipped, R20 OPEN)",
        "kit_command": "halden-kit ch58",
        "status": "Record",
    },
]


def scripts(seed: int = SEED) -> list[dict]:
    """Return the 20 conversation scripts with seeded prep minutes and live check seconds."""
    r = random.Random(seed)
    out = []
    for item in RAW_SCRIPTS:
        row = dict(item)
        row["prep_minutes"] = r.choice([10, 15, 20, 25, 30, 35, 45])
        row["check_seconds"] = r.choice([30, 45, 60, 90, 120, 180, 238])
        out.append(row)
    return out


def validate(rows: list[dict]) -> list[str]:
    """Validate script rows against HAL-DEF-001 rules D1 to D4."""
    errs: list[str] = []
    for x in rows:
        ch = x.get("chapter")
        art = (x.get("artefact") or "").strip()
        cmd = (x.get("kit_command") or "").strip()
        if not (isinstance(ch, int) and 1 <= ch <= 58) or not art or not cmd:
            errs.append(f"D1 {x['id']}: claim missing chapter, artefact or kit_command")
    for room in ROOMS:
        sides = {x.get("side") for x in rows if x.get("room") == room}
        if not ({"asker", "answerer"} <= sides):
            missing = sorted({"asker", "answerer"} - sides)
            errs.append(f"D2 {room}: missing side(s) {', '.join(missing)}")
    for x in rows:
        weak = (x.get("weak_answer") or "").strip()
        probe = (x.get("follow_up_probe") or "").strip()
        if not weak or not probe:
            errs.append(f"D3 {x['id']}: missing weak_answer or follow_up_probe")
    for x in rows:
        st = x.get("status")
        if st not in ALLOWED_STATUSES:
            errs.append(f"D4 {x['id']}: disallowed status {st!r}")
    return errs


def by_room(rows: list[dict]) -> dict[str, dict]:
    out = OrderedDict()
    for room, label in ROOMS.items():
        sub = [x for x in rows if x["room"] == room]
        out[room] = {
            "label": label,
            "total": len(sub),
            "asker": sum(1 for x in sub if x["side"] == "asker"),
            "answerer": sum(1 for x in sub if x["side"] == "answerer"),
            "prep_minutes": sum(x["prep_minutes"] for x in sub),
            "max_check_seconds": max((x["check_seconds"] for x in sub), default=0),
            "chapters": sorted({x["chapter"] for x in sub}),
        }
    return out


def by_side(rows: list[dict]) -> dict[str, dict]:
    out = OrderedDict()
    for side in ("asker", "answerer"):
        sub = [x for x in rows if x["side"] == side]
        out[side] = {
            "total": len(sub),
            "prep_minutes": sum(x["prep_minutes"] for x in sub),
            "mean_check_seconds": round(sum(x["check_seconds"] for x in sub) / len(sub), 1) if sub else 0.0,
        }
    return out


def by_status(rows: list[dict]) -> dict[str, int]:
    out = OrderedDict((st, 0) for st in ALLOWED_STATUSES)
    for x in rows:
        st = x["status"]
        out[st] = out.get(st, 0) + 1
    return out


def inject_unbacked_claim(seed: int = SEED) -> dict:
    rows = scripts(seed)
    for x in rows:
        if x["id"] in ("DEF-01", "DEF-09", "DEF-17"):
            x["artefact"] = ""
            x["kit_command"] = ""
    errs = validate(rows)
    return {"injection": "unbacked-claim", "error_count": len(errs), "errors": errs}


def inject_one_sided_script(seed: int = SEED) -> dict:
    rows = [x for x in scripts(seed) if not (x["room"] in ("cfo-review", "audit") and x["side"] == "asker")]
    errs = validate(rows)
    return {"injection": "one-sided-script", "error_count": len(errs), "errors": errs}


def inject_missing_probe(seed: int = SEED) -> dict:
    rows = scripts(seed)
    for x in rows:
        if x["id"] in ("DEF-03", "DEF-07", "DEF-13", "DEF-19"):
            x["follow_up_probe"] = ""
    errs = validate(rows)
    return {"injection": "missing-probe", "error_count": len(errs), "errors": errs}


INJECTIONS = OrderedDict([
    ("unbacked-claim", inject_unbacked_claim),
    ("one-sided-script", inject_one_sided_script),
    ("missing-probe", inject_missing_probe),
])


def scripts_csv(rows: list[dict] | None = None) -> str:
    rows = scripts() if rows is None else rows
    buf = io.StringIO()
    cols = [
        "id", "room", "side", "speaker", "chapter", "artefact",
        "kit_command", "status", "prep_minutes", "check_seconds",
    ]
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    for x in rows:
        w.writerow(x)
    return buf.getvalue()


def report_markdown(rows: list[dict] | None = None) -> str:
    rows = scripts() if rows is None else rows
    errs = validate(rows)
    rooms = by_room(rows)
    statuses = by_status(rows)
    total_prep = sum(x["prep_minutes"] for x in rows)
    mean_check = round(sum(x["check_seconds"] for x in rows) / len(rows), 1)
    lines = [
        f"# Chapter 59 Defence Index ({STANDARD}, as of {AS_OF.isoformat()})",
        "",
        f"- Entries: {len(rows)} across {len(ROOMS)} rooms (10 asker, 10 answerer)",
        f"- Validation errors: {len(errs)}",
        f"- Total prep time across all five rooms: {total_prep} minutes ({total_prep / 60:.2f} hours)",
        f"- Mean live check time in the room: {mean_check} seconds",
        f"- Evidence statuses: " + ", ".join(f"{k}={v}" for k, v in statuses.items()),
        "",
        "| Room | Entries | Asker | Answerer | Prep (min) | Max check (s) | Chapters cited |",
        "| --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for code, info in rooms.items():
        chs = ", ".join(str(c) for c in info["chapters"])
        lines.append(
            f"| {info['label']} ({code}) | {info['total']} | {info['asker']} | {info['answerer']} | "
            f"{info['prep_minutes']} | {info['max_check_seconds']} | {chs} |"
        )
    return "\n".join(lines) + "\n"


def run(workdir: Path | str, inject: str | None = None) -> dict:
    if inject is not None:
        if inject not in INJECTIONS:
            raise ValueError(f"Unknown injection {inject!r}; choose from {', '.join(INJECTIONS)}")
        return INJECTIONS[inject]()
    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)
    rows = scripts()
    errs = validate(rows)
    csv_path = wd / "ch59_defence_index.csv"
    md_path = wd / "ch59_defence_report.md"
    csv_path.write_text(scripts_csv(rows), encoding="utf-8")
    md_path.write_text(report_markdown(rows), encoding="utf-8")
    return {
        "chapter": 59,
        "standard": STANDARD,
        "as_of": AS_OF.isoformat(),
        "seed": SEED,
        "entries": len(rows),
        "rooms": len(ROOMS),
        "validation_errors": len(errs),
        "by_room": by_room(rows),
        "by_side": by_side(rows),
        "by_status": by_status(rows),
        "total_prep_minutes": sum(x["prep_minutes"] for x in rows),
        "mean_check_seconds": round(sum(x["check_seconds"] for x in rows) / len(rows), 1),
        "chapters_referenced": sorted({x["chapter"] for x in rows}),
        "outputs": [str(csv_path), str(md_path)],
    }
