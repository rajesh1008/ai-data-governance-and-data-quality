"""Chapter 8: diagnosing the Data Office with a forty-question bank.

A diagnostic is a record, not a recommendation. Forty questions in five families (work, data, decision, control,
money) are asked in a fixed order, and every answer is written down with who gave it and how it was known: seen
in a record, watched being done, or only said. A question then has one of four states (evidenced, said only,
contradicted, unanswered). Contradictions are recorded with every party named and are never resolved by the
person running the diagnostic. No question in the bank names a technology. Nothing here calls a language model.

All Halden people, notes, dates and counts are a Worked scenario (fictional company, hand-keyed fixtures).
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field

from . import claims as cl
from .value import wilson
from .workflow_scoring import is_person

FAMILIES = ("work", "data", "decision", "control", "money")
FAMILY_LETTER = {"work": "W", "data": "D", "decision": "X", "control": "C", "money": "M"}
STATES = ("evidenced", "said only", "contradicted", "unanswered")
KINDS = ("record", "observed", "said")      # how the answer was known, strongest first


# ---------------------------------------------------------------------------
# 1. The bank
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Question:
    qid: str
    family: str
    text: str
    ask: str            # whom to ask first
    record: str         # the record that would answer it without anyone's say-so
    after: tuple = ()   # questions that must already have been asked


def _q(qid, text, ask, record, after=()):
    fam = {v: k for k, v in FAMILY_LETTER.items()}[qid[0]]
    return Question(qid, fam, text, ask, record, tuple(after))


_DATA_AFTER = ("W1",)
_MONEY_AFTER = ("X1", "X2")
QUESTIONS: tuple[Question, ...] = (
    _q("W1", "What is the work, in the words of the person who does it, and how often is it done?", "the person doing it", "a week of the work log or ticket queue"),
    _q("W2", "Who does it, by name, and who covers when they are away?", "the person doing it and their manager", "the rota or the last absence"),
    _q("W3", "What does a finished piece of the work look like, and who receives it?", "the person doing it", "the last finished output and its recipient list", ("W1",)),
    _q("W4", "How long does one instance take, timed this week on a real one?", "the person doing it", "a stopwatch or log on a live instance, not an estimate", ("W1",)),
    _q("W5", "What do you do when the number looks wrong?", "the person doing it", "the last time it happened, in their mail or notes", ("W1",)),
    _q("W6", "What do you keep outside the system: spreadsheets, notes, memory?", "the person doing it", "the files on their desktop and shared drive", ("W1",)),
    _q("W7", "Which step would you never hand to someone new, and why?", "the person doing it", "the step, watched", ("W1",)),
    _q("W8", "What changed in this work in the last year: people, systems, rules?", "the person doing it and the custodian", "change log, leavers list", ("W1",)),
    _q("D1", "Which tables, files and documents does the work read, listed by name?", "the custodian", "query log, job definitions, the files opened", _DATA_AFTER),
    _q("D2", "Who owns each of them, by name, and who is the steward?", "the custodian and the registry", "the registry entry", ("D1",)),
    _q("D3", "How fresh must each be for the work, and how fresh is it when the work starts?", "the person doing it and the custodian", "load times against the time the work starts", ("D1",)),
    _q("D4", "Which definitions does the work rely on, and is each approved with an owner?", "the steward", "the definition records", ("D1",)),
    _q("D5", "Where does the lineage of the main output come from: parsed, inferred or someone's memory?", "the custodian", "the lineage graph with edge status", ("D1",)),
    _q("D6", "Which of these sources hold sensitive data: people, prices, export-controlled drawings?", "the custodian and privacy", "classification records and the column profiles", ("D1",)),
    _q("D7", "What is the known quality problem, and who measured it?", "the steward", "the finding log or audit sheet", ("D1",)),
    _q("D8", "Which version of each source is current, and who says so?", "the custodian and the owner", "release or snapshot records and the registry", ("D1",)),
    _q("X1", "Which decision does this work feed, and who takes it?", "the owner and the sponsor", "the paper or meeting where the decision is taken", ("W3",)),
    _q("X2", "What happens if the output is wrong and nobody notices?", "the owner", "the last time it was wrong", ("X1",)),
    _q("X3", "How would anyone find out, and how long would that take?", "the owner and the person doing it", "the last detection and its date", ("X2",)),
    _q("X4", "What tolerance does the decision accept, and who set it?", "the owner", "a written tolerance with a name", ("X1",)),
    _q("X5", "Which deadline can the decision not move?", "the owner", "the calendar of the decision", ("X1",)),
    _q("X6", "Who can say no to the output, and has anyone ever done so?", "the owner and the person doing it", "the last refusal", ("X1",)),
    _q("X7", "Which other decisions use the same data under a different definition?", "the steward", "the conflict register", ("X1", "D4")),
    _q("X8", "What would the decision-maker do with an answer that says 'not known'?", "the owner", "a refused answer, shown to them", ("X2",)),
    _q("C1", "Which controls touch this work, and who performs each?", "internal audit and the owner", "the control list", ("X2",)),
    _q("C2", "What evidence does each control leave, and where is it kept?", "internal audit", "the evidence itself", ("C1",)),
    _q("C3", "Who approves a change to a definition, a rule or a record used here?", "the owner and the custodian", "the last approved change", ("D4",)),
    _q("C4", "Which steps must never be automated, and who said so?", "the owner and compliance", "a written never-list", ("X2",)),
    _q("C5", "Which sensitive assets would any new way of doing this work read, index or display, and does each have a named owner?", "privacy and the custodian", "the registry entry for each sensitive asset", ("D6",)),
    _q("C6", "Who outside the team must be told before anything changes: audit, privacy, the external auditor?", "compliance and internal audit", "the last notice sent", ("C1",)),
    _q("C7", "When was the last exception, and what happened to it?", "the person doing it", "the exception record", ("C1",)),
    _q("C8", "What does internal audit already know about this work?", "internal audit", "the last walkthrough or finding", ("C1",)),
    _q("M1", "What does the work cost today in hours, counted from a record?", "the person doing it and their manager", "a time record or queue", _MONEY_AFTER),
    _q("M2", "What does an error cost when it happens, with one real example?", "the owner and finance", "the example and its correction", _MONEY_AFTER),
    _q("M3", "Who would own a benefit, by name?", "the sponsor", "a signed mechanism sentence", _MONEY_AFTER),
    _q("M4", "Which claims about this work are already in papers, and with what status?", "the Data Office", "the Claim-Status Ledger", _MONEY_AFTER),
    _q("M5", "What would have to be true for the work to be worth changing at all?", "the owner", "the arithmetic, written down", _MONEY_AFTER),
    _q("M6", "What is the cheapest change that would remove most of the error?", "the person doing it and the custodian", "the error log by cause", _MONEY_AFTER),
    _q("M7", "What would it cost to stop doing the work?", "the owner", "who would notice, by name", _MONEY_AFTER),
    _q("M8", "Which number would the CFO accept as evidence of a benefit, and from which record?", "the CFO", "the CFO's own words in a paper", _MONEY_AFTER),
)
QIDS = tuple(q.qid for q in QUESTIONS)
Q = {q.qid: q for q in QUESTIONS}
TECH_WORDS = ("tool", "vendor", "product", "platform", "model", "ai", "copilot", "agent", "automate", "licence", "license")


def bank_by_family() -> dict[str, list[str]]:
    return {f: [q.qid for q in QUESTIONS if q.family == f] for f in FAMILIES}


def names_a_technology(text: str) -> bool:
    words = {w.strip(".,:;?!'\"()").lower() for w in text.split()}
    return any(t in words for t in TECH_WORDS)


def order_problems(plan: list[str]) -> list[str]:
    """Check an interview plan (question ids from the bank, or free-text questions that are not in it).
    The bank's own order returns no problems."""
    seen: list[str] = []
    out: list[str] = []
    for i, item in enumerate(plan, 1):
        if item not in Q:
            what = "a technology or solution question" if names_a_technology(item) else "a question that is not in the bank"
            out.append(f"position {i}: {item!r} is {what}; it waits until the report is signed")
            continue
        missing = [p for p in Q[item].after if p not in seen]
        if missing:
            reason = ("money before the consequence of error" if Q[item].family == "money" and "X2" in missing else
                      "data before the work is understood" if Q[item].family == "data" and "W1" in missing else
                      "asked before " + ", ".join(missing))
            out.append(f"position {i}: {item} asked before {', '.join(missing)} ({reason})")
        seen.append(item)
    return out


def inject_tool_first(plan: list[str] | None = None) -> list[str]:
    """Failure injection: a vendor-style discovery plan that opens with a tool question and sizes the prize
    before anyone has asked what happens when the output is wrong."""
    plan = list(plan or QIDS)
    for q in ("M5", "M1"):
        plan.remove(q)
    return ["Which tool features matter most to your team?", "M5", "M1"] + plan


def bank_markdown() -> str:
    lines = ["# Diagnostic question bank (halden-kit v0.1.0, Chapter 8)", "",
             "Forty questions in five families, asked in this order. Write down every answer with who gave it and whether it was "
             "seen in a record, watched, or only said. No question names a technology.", ""]
    for f in FAMILIES:
        lines += [f"## {f.capitalize()}", "", "| Id | Question | Ask first | The record that answers it | Asked after |", "|---|---|---|---|---|"]
        for q in QUESTIONS:
            if q.family == f:
                lines.append(f"| {q.qid} | {q.text} | {q.ask} | {q.record} | {', '.join(q.after) or 'none'} |")
        lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 2. People, arcs and the calendar
# ---------------------------------------------------------------------------
PEOPLE = {
    "Carl Henriksen": "Chief Operating Officer (sponsor)",
    "Steven Kaminski": "Chief Financial Officer",
    "Walt Brubaker": "Director of Manufacturing Finance",
    "Teresa Lund": "Senior analyst, Manufacturing Finance (steward)",
    "Ravi Sundaram": "Head of Data Platform Engineering (custodian)",
    "Hannah Voss": "Product owner, data tooling",
    "Patrick Mulcahy": "Head of Internal Audit",
    "Owen Brandt": "Manager, group finance systems",
    "operations analyst": "Operations analyst (copilot user; attributed by role at their request)",
    "P19 plant controller": "Plant controller, Saltillo (attributed by role)",
    "plant planner": "Plant planner, Saltillo (attributed by role)",
}
EXECUTIVES = {"Carl Henriksen", "Steven Kaminski"}
RUNNER = "Elena Vasquez"


@dataclass(frozen=True)
class Arc:
    arc: int
    name: str
    week: tuple[str, str]
    decision: str
    decision_owner: str | None     # as recorded; must be a person to sign
    sponsor: str
    default_respondent: dict
    sensitive_assets: dict = field(default_factory=dict)   # asset -> named owner or None
    first_reader: str = ""


ARCS = {
    1: Arc(1, "Metadata and lineage harvester", ("2027-01-04", "2027-01-08"),
           "the quarter-end inventory figure in the board pack (INV-FIN-Q)", "Walt Brubaker", "Carl Henriksen",
           {"work": "Teresa Lund", "data": "Ravi Sundaram", "decision": "Walt Brubaker", "control": "Patrick Mulcahy", "money": "Steven Kaminski"},
           first_reader="Walt Brubaker"),
    2: Arc(2, "Governed semantic layer for BI copilots and agents", ("2027-01-11", "2027-01-15"),
           "plant on-time delivery and inventory figures answered by the copilot", None, "Carl Henriksen",
           {"work": "Teresa Lund", "data": "Ravi Sundaram", "decision": "Steven Kaminski", "control": "Hannah Voss", "money": "Walt Brubaker"},
           first_reader="Carl Henriksen"),
    3: Arc(3, "Data-quality agents with stewards in the loop", ("2027-01-18", "2027-01-22"),
           "corrections to supplier master and on-hand records before payments and plant planning use them", None, "Carl Henriksen",
           {"work": "P19 plant controller", "data": "Ravi Sundaram", "decision": "Walt Brubaker", "control": "Patrick Mulcahy", "money": "Steven Kaminski"},
           first_reader="Steven Kaminski"),
    4: Arc(4, "Data assistant over the catalogue", ("2027-01-25", "2027-01-29"),
           "answers to business users' questions about what data exists and what it means", "Carl Henriksen's office", "Carl Henriksen",
           {"work": "Hannah Voss", "data": "Ravi Sundaram", "decision": "Carl Henriksen", "control": "Hannah Voss", "money": "Steven Kaminski"},
           sensitive_assets={"hr_comp_band": None, "hr_employee_master": None, "sd_contract_price": None},
           first_reader="Ingrid Solberg"),
}

_WEEK = (
    ("Mon", "Sponsor and owner, one hour each: work and decision questions", ("work", "decision")),
    ("Tue", "All day beside the person doing the work; time one real instance", ("work", "data")),
    ("Wed", "Custodian and records: logs, registry, lineage, load times", ("data", "control")),
    ("Thu", "Internal audit and finance: controls and money; each party reads their own lines", ("control", "money")),
    ("Fri", "Report drafted by noon; read with the owner at 15:00; signed or not, and why", ()),
)


def calendar() -> list[dict]:
    import datetime as dt
    out = []
    for a in ARCS.values():
        start = dt.date.fromisoformat(a.week[0])
        for i, (day, what, fams) in enumerate(_WEEK):
            out.append(dict(date=(start + dt.timedelta(days=i)).isoformat(), day=day, arc=a.arc, arc_name=a.name,
                            activity=what, families=list(fams)))
    return out


# ---------------------------------------------------------------------------
# 3. Interview notes (hand-keyed Worked scenario fixtures)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Note:
    arc: int
    qid: str
    who: str
    kind: str           # record | observed | said
    answer: str | None  # normalised answer used for comparison; None = asked, could not answer
    text: str = ""

    @property
    def named(self) -> bool:
        return is_person(self.who)


# Base codes per question in bank order (W1..W8 D1..D8 X1..X8 C1..C8 M1..M8):
# r = answered from a record, o = watched being done, s = said only, u = asked and nobody could answer,
# - = the explicit notes below decide the question.
_BASE = {
    1: "--r--osr" "rr-r-rrs" "--rssrrs" "rrr-rrs-" "-rr-ssur",
    2: "-srr-osr" "r-r-rs-u" "--sussrs" "rs-urrsr" "-u--srss",
    3: "-rrs-osr" "r--srrss" "r--ussru" "-rsursrr" "-s-rs-su",
    4: "-ssu-our" "-rsrr-s-" "-uuussr-" "suuu--sr" "uu--susu",
}
_KIND = {"r": "record", "o": "observed", "s": "said"}

_EXPLICIT = {
    1: [
        ("W1", "Teresa Lund", "observed", "page 14 assembled each quarter", "Page 14 is built from rpt_board_inventory and the ADJ_PLANT tab; watched on Tue 5 Jan."),
        ("W2", "Walt Brubaker", "said", "Teresa covers all of it", "'Teresa covers all of it when I'm out.'"),
        ("W2", "Teresa Lund", "observed", "nobody covers the plant extracts", "Teresa covers page 14; nobody covers the plant extracts when she is away (her calendar for the October close)."),
        ("W4", "Teresa Lund", "record", "timed on a live lineage question", "One lineage question from the DPE-ASK queue timed with her on Tue 5 Jan."),
        ("W5", "Teresa Lund", "observed", "rings the plant controller", "When a plant figure looks wrong she rings the plant controller, then opens ADJ_PLANT; no ticket is raised."),
        ("D3", "Ravi Sundaram", "record", "quarter-end snapshot frozen", "The board figure reads the frozen 30 Sep snapshot; load log checked."),
        ("D5", "Carl Henriksen", "said", "lineage mostly automated", "'Lineage is mostly automated now, isn't it?'"),
        ("D5", "Ravi Sundaram", "record", "parsed for SQL, one procedure unresolved", "Graph: 7 table and 19 column edges parsed; 05_sp_refresh_plant_extract.sql unresolved; harvester in shadow only from 11 Jan."),
        ("X1", "Walt Brubaker", "record", "audit committee quarter-end figure", "Board pack page 14; INV-FIN-Q approved 30 Oct 2026."),
        ("X2", "Walt Brubaker", "record", "two figures reach the committee", "The October pack: two inventory figures in one quarter."),
        ("C4", "Walt Brubaker", None, None, "Nobody had written down which steps must never be automated."),
        ("C8", "Patrick Mulcahy", "record", "close walkthrough evidences initials", "The close walkthrough evidences review by Walt's initials in a cell."),
        ("M1", "Ravi Sundaram", "record", "DPE-ASK queue hours", "Ordinary-month median 265.8 engineer hours on inventory questions (Chapter 5)."),
        ("M4", "Hannah Voss", "record", "LW-80 Tested at 47%", "Claim-Status Ledger at 31 Dec."),
    ],
    2: [
        ("W1", "operations analyst", "observed", "asks the copilot every Monday", "Asks the copilot for on-time delivery by plant every Monday for the operations review."),
        ("W5", "operations analyst", "observed", "checks the plant's own spreadsheet", "When the copilot's number looks wrong, opens the plant's own spreadsheet and uses that."),
        ("D2", "Ravi Sundaram", "record", "no owner named for fct_ship_line", "Registry: fct_ship_line has no owner or steward; none named by 14 Dec."),
        ("D4", "Carl Henriksen", "said", "one definition, the board's", "'We have one definition of on-time delivery: the one in the board pack.'"),
        ("D4", "Hannah Voss", "record", "seven definitions, none approved", "Conflict register: seven definitions of on-time delivery in use; none approved."),
        ("D7", "Hannah Voss", "record", "copilot audit first reading", "C10 audit sheet, first reading 4 Jan 2027."),
        ("X1", "Carl Henriksen", "said", "plant managers' weekly review", "'It's for the plant managers' weekly review.'"),
        ("X1", "Steven Kaminski", "said", "the board's operations page", "'It ends up on the operations page of the board pack.'"),
        ("X2", "Carl Henriksen", "said", "the plant manager would notice", "'A plant manager would notice a wrong number straight away.'"),
        ("X2", "operations analyst", "observed", "goes into the Monday deck unchecked", "The copilot's figure is pasted into the Monday deck without a check; watched on Tue 12 Jan."),
        ("C3", "Steven Kaminski", "said", "the owner signs any change", "'Nothing changes without the owner signing.'"),
        ("C3", "Hannah Voss", "record", "accepted description counts as approved", "In the copilot an accepted description counts as approved from the next refresh (Chapter 4)."),
        ("M1", "Walt Brubaker", None, None, "No baseline number for the work this arc would change."),
        ("M3", "Carl Henriksen", None, None, "No named owner of a benefit: on-time delivery has no owner."),
        ("M4", "Hannah Voss", "record", "LW-COP85 Claimed", "Claim-Status Ledger: 'copilot answers 85% of questions without an analyst', Claimed."),
    ],
    3: [
        ("W1", "P19 plant controller", "observed", "daily on-hand corrections", "Corrects on-hand rows each morning before planners read them."),
        ("W5", "P19 plant controller", "observed", "waits a day", "'If Monday's on-hand looks wrong we wait a day and it fixes itself.'"),
        ("D2", "Ravi Sundaram", "record", "supplier master: none named", "Registry: no owner for the supplier master in any of the forty instances."),
        ("D3", "plant planner", "said", "the on-hand rows are wrong every Monday", "'The on-hand is wrong every Monday. It's a quality problem.'"),
        ("D3", "Ravi Sundaram", "record", "Monday snapshot loads before HAL-ERP-19 posting ends", "Load log: the snapshot loads at 02:00 Central; HAL-ERP-19's weekend posting finishes after it on Mondays."),
        ("X2", "Walt Brubaker", "said", "payments go to the wrong supplier", "'Merge two suppliers wrongly and the money goes to the wrong one.'"),
        ("X3", "P19 plant controller", "said", "the plant notices next day", "'We'd see it the next day.'"),
        ("X3", "Teresa Lund", "said", "nobody notices until a supplier calls", "'Nobody notices a duplicate until a supplier rings about a payment.'"),
        ("C1", "Walt Brubaker", "said", "supplier records reviewed monthly", "'The supplier records are reviewed every month.'"),
        ("C1", "Patrick Mulcahy", "record", "no evidence of the monthly review since Q2 2026", "No evidence of the monthly supplier review has been retained since Q2 2026."),
        ("M1", "Steven Kaminski", None, None, "Hours spent on corrections are not counted anywhere."),
        ("M6", "Ravi Sundaram", "record", "make the snapshot wait for HAL-ERP-19 posting", "Load log: a dependency on the HAL-ERP-19 weekend posting removes the Monday error; no agent needed."),
        ("M3", "Carl Henriksen", None, None, "No named owner of a benefit: the supplier master has no owner."),
    ],
    4: [
        ("W1", "Carl Henriksen", "said", "business users ask what data exists", "'People want to ask what data we have and what it means.'"),
        ("W5", "operations analyst", "observed", "emails Teresa or Ravi", "When an answer looks wrong, emails Teresa or Ravi; those questions land in the DPE-ASK queue."),
        ("D1", "Carl Henriksen", "said", "reads the catalogue, not the data", "'It only reads the catalogue. It never touches the data.'"),
        ("D1", "Hannah Voss", "observed", "indexes whole entries including profiles and sample values", "The vendor's configuration indexes each catalogue entry whole, including column profiles with top values; shown on screen Tue 26 Jan."),
        ("D6", "Hannah Voss", "observed", "profiles with top values on HR and pricing tables", "Entries for hr_comp_band, hr_employee_master and sd_contract_price show profile top values."),
        ("D8", "Hannah Voss", "said", "catalogue descriptions are current", "'The descriptions are current; the harvester refreshes them.'"),
        ("D8", "Ravi Sundaram", "record", "descriptions stale; 2019 comment contradicted", "Registry: 1,256 of about 31,400 entries described, none approved; the 2019 comment on wh_inv_snapshot_daily is contradicted by the data (Chapter 4)."),
        ("X1", "Carl Henriksen", "said", "what data exists", "'It answers what data exists.'"),
        ("X1", "Steven Kaminski", "said", "what the numbers are", "'People will ask it what the numbers are.'"),
        ("X8", "Carl Henriksen", "said", "users will not accept 'not known'", "'Nobody will use it if it says it doesn't know.'"),
        ("C5", "Ravi Sundaram", "record", "no named owner for the three sensitive assets", "Registry: no owner for hr_comp_band, hr_employee_master or sd_contract_price."),
        ("C6", "Carl Henriksen", "said", "privacy signed off the catalogue in 2021", "'Privacy signed off the catalogue when we bought it.'"),
        ("C6", "Ravi Sundaram", "record", "2021 review covered table names only", "The 2021 purchase review covered table and column names; profiling was switched on in 2023 and never reviewed."),
        ("M3", "Carl Henriksen", "said", "my office", "'My office owns it.'"),
        ("M4", "Hannah Voss", "record", "consultancy D1 Claimed, grade 4", "Ledger: assistant $1,216,000.00 a year, Claimed, grade 4."),
    ],
}


def notes_for(arc: int) -> list[Note]:
    """All notes for one arc: explicit notes plus one base note for each remaining question."""
    a = ARCS[arc]
    spec = _BASE[arc]
    assert len(spec) == 40, (arc, len(spec))
    explicit = [Note(arc, q, who, kind, ans, txt) for q, who, kind, ans, txt in _EXPLICIT[arc]]
    covered = {n.qid for n in explicit}
    out: list[Note] = []
    for qid, code in zip(QIDS, spec):
        if code == "-":
            assert qid in covered, (arc, qid)
            out += [n for n in explicit if n.qid == qid]
            continue
        assert qid not in covered, (arc, qid)
        who = a.default_respondent[Q[qid].family]
        if code == "u":
            out.append(Note(arc, qid, who, "said", None, "Asked; nobody could answer."))
        else:
            out.append(Note(arc, qid, who, _KIND[code], "as recorded in the diagnostic workbook"))
    return out


SEVEN_ROLES = ("Carl Henriksen", "Steven Kaminski", "Walt Brubaker", "Teresa Lund", "Ravi Sundaram", "Hannah Voss", "operations analyst")


# ---------------------------------------------------------------------------
# 4. States, contradictions, the report
# ---------------------------------------------------------------------------
def question_state(notes: list[Note]) -> str:
    answered = [n for n in notes if n.answer is not None]
    if not answered:
        return "unanswered"
    if len({n.answer for n in answered}) > 1:
        return "contradicted"
    if any(n.kind in ("record", "observed") for n in answered):
        return "evidenced"
    return "said only"


def contradiction_kind(notes: list[Note]) -> str:
    kinds = {n.kind for n in notes if n.answer is not None}
    if "said" in kinds and kinds & {"record", "observed"}:
        return "said versus " + ("record" if "record" in kinds else "observed")
    if kinds == {"said"}:
        return "said versus said"
    return "record versus record"


def _by_q(notes: list[Note]) -> dict[str, list[Note]]:
    d: dict[str, list[Note]] = {q: [] for q in QIDS}
    for n in notes:
        d[n.qid].append(n)
    return d


def contradictions(notes: list[Note]) -> list[dict]:
    out = []
    for qid, ns in _by_q(notes).items():
        if question_state(ns) == "contradicted":
            out.append(dict(qid=qid, family=Q[qid].family, question=Q[qid].text, kind=contradiction_kind(ns),
                            parties=[dict(who=n.who, role=PEOPLE.get(n.who, n.who), kind=n.kind, answer=n.answer) for n in ns if n.answer is not None],
                            sayer_is_executive=any(n.who in EXECUTIVES and n.kind == "said" for n in ns),
                            status="recorded, not resolved"))
    return out


def readiness(arc: int, states: dict[str, str], notes: list[Note]) -> dict:
    """Ready for the Intent gate (Chapter 24) when: the decision has a named owner who is a person; the decision
    and its consequence of error are answered; no contradiction is open in the decision or control families;
    every sensitive asset a tool would read has a named owner. Other open items travel as conditions."""
    a = ARCS[arc]
    reasons, conditions = [], []
    if not is_person(a.decision_owner):
        reasons.append("the decision has no owner who is a person" + (f" (recorded as {a.decision_owner!r})" if a.decision_owner else ""))
    for q in ("X1", "X2"):
        if states[q] in ("unanswered", "contradicted"):
            reasons.append(f"{q} {states[q]}: {Q[q].text}")
    for q, s in states.items():
        if s == "contradicted" and Q[q].family in ("decision", "control") and q not in ("X1", "X2"):
            reasons.append(f"{q} contradicted ({Q[q].family})")
    unowned = [k for k, v in a.sensitive_assets.items() if not is_person(v)]
    if unowned:
        reasons.append("sensitive assets a tool would index have no named owner: " + ", ".join(unowned) + " (Ingrid Solberg's rule)")
    for q, s in states.items():
        if s == "contradicted" and Q[q].family not in ("decision", "control"):
            conditions.append(f"{q} contradicted ({Q[q].family}): carried to the Design pack")
        if s == "unanswered":
            conditions.append(f"{q} unanswered")
    return dict(ready=not reasons, reasons=reasons, conditions=conditions)


FINDINGS = {
    1: ["Nobody covers the plant extracts when Teresa is away (W2).",
        "The sponsor believes lineage is mostly automated; the graph is parsed for SQL with one procedure unresolved (D5).",
        "No never-list exists for the close (C4)."],
    2: ["The copilot's on-time figure goes into the Monday deck unchecked (X2).",
        "Of 120 sampled copilot answers only 23 could be scored, because only inventory has an approved definition (D7).",
        "An accepted description counts as approved in the copilot; the CFO believes nothing changes unsigned (C3)."],
    3: ["The Monday on-hand 'quality problem' at Saltillo is a freshness problem: the snapshot loads before HAL-ERP-19 finishes posting (D3).",
        "The supplier master has no owner in any of the forty instances (D2).",
        "The monthly supplier review has left no evidence since Q2 2026 (C1)."],
    4: ["The assistant would index catalogue entries whole, including profile top values on HR and pricing tables (D1, D6).",
        "None of the three sensitive assets has a named owner (C5).",
        "The 2021 privacy review covered names only; profiling was switched on later and never reviewed (C6)."],
}
REPORT_DATES = {1: "2027-01-08", 2: "2027-01-15", 3: "2027-01-22", 4: "2027-01-29"}


def report(arc: int, notes: list[Note] | None = None) -> dict:
    a = ARCS[arc]
    notes = notes if notes is not None else notes_for(arc)
    byq = _by_q(notes)
    states = {q: question_state(ns) for q, ns in byq.items()}
    by_family = {f: {s: sum(1 for q in QIDS if Q[q].family == f and states[q] == s) for s in STATES} for f in FAMILIES}
    totals = {s: sum(1 for q in QIDS if states[q] == s) for s in STATES}
    con = contradictions(notes)
    people = sorted({n.who for n in notes})
    owner_signs = is_person(a.decision_owner)
    return dict(
        arc=arc, name=a.name, week=list(a.week), decision=a.decision, decision_owner=a.decision_owner,
        people_seen=len(people), people=people, states=states, by_family=by_family, totals=totals,
        contradictions=con, said_versus_did=sum(1 for c in con if c["kind"].startswith("said versus r") or c["kind"].startswith("said versus o")),
        unanswered=[q for q in QIDS if states[q] == "unanswered"],
        readiness=readiness(arc, states, notes),
        signatures=dict(record_faithful=RUNNER, fair_to_the_decision=(a.decision_owner if owner_signs else None),
                        why_unsigned=None if owner_signs else ("no owner of the decision" if not a.decision_owner else
                                                               f"{a.decision_owner!r} is not a person")),
        date=REPORT_DATES[arc], first_reader=a.first_reader, findings=FINDINGS[arc],
    )


def report_markdown(rep: dict) -> str:
    lines = [f"# Diagnostic report: arc {rep['arc']}, {rep['name']}", "", "| Field | Entry |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in one_page(rep)]
    lines += ["", "## Contradictions (recorded, not resolved)", ""]
    for c in rep["contradictions"]:
        lines.append(f"- {c['qid']} ({c['family']}, {c['kind']}): " + "; ".join(f"{p['who']} ({p['kind']}): {p['answer']}" for p in c["parties"]))
    lines += ["", "## Unanswered", "", ", ".join(rep["unanswered"]) or "none", "", "## Readiness for the Intent gate", ""]
    r = rep["readiness"]
    lines += [f"- {x}" for x in (r["reasons"] or ["ready"])] + [f"- condition: {x}" for x in r["conditions"]]
    return "\n".join(lines) + "\n"


def one_page(rep: dict) -> list[tuple[str, str]]:
    t = rep["totals"]
    r = rep["readiness"]
    sig = rep["signatures"]
    return [
        ("Arc", f"{rep['arc']}. {rep['name']}"),
        ("Week", f"{rep['week'][0]} to {rep['week'][1]}; report {rep['date']}"),
        ("Decision served", rep["decision"]),
        ("Owner of the decision", rep["decision_owner"] or "none named"),
        ("People seen", str(rep["people_seen"])),
        ("Forty questions", f"{t['evidenced']} evidenced, {t['said only']} said only, {t['contradicted']} contradicted, {t['unanswered']} unanswered"),
        ("Findings", " | ".join(rep["findings"])),
        ("Contradictions recorded", "; ".join(f"{c['qid']} ({c['kind']})" for c in rep["contradictions"]) or "none"),
        ("Ready for the Intent gate", ("yes, with conditions" if r["conditions"] else "yes") if r["ready"] else "no: " + "; ".join(r["reasons"])),
        ("Signed: the record is faithful", sig["record_faithful"]),
        ("Signed: the record is fair to the decision", sig["fair_to_the_decision"] or f"not signed ({sig['why_unsigned']})"),
    ]


# ---------------------------------------------------------------------------
# 5. Try It Yourself: the owner contradiction (failure injection) and the refusal to assume
# ---------------------------------------------------------------------------
def inject_owner_contradiction(notes: list[Note]) -> list[Note]:
    """Failure injection for arc 2: two more notes on who owns the fct_ship_line record, each different from the registry."""
    return list(notes) + [
        Note(2, "D2", "operations analyst", "said", "Teresa Lund owns the ship-line record", "'Teresa owns that one, doesn't she?'"),
        Note(2, "D2", "Walt Brubaker", "said", "Data Platform Engineering owns it", "'Ravi's lot own it. They run it.'"),
    ]


def resolve_by_assumption(rep: dict, qid: str, pick: str) -> dict:
    """The diagnostician may not settle a contradiction by choosing an answer. Always refused; the report is unchanged."""
    return dict(accepted=False, qid=qid, pick=pick, state_after=rep["states"][qid],
                reason="a contradiction is closed only by the owner's decision on a record, after the report; "
                       "the diagnostician records it with every party named")


def resolve(notes: list[Note], qid: str, decided_by: str, record: str, answer: str, owner: str | None) -> tuple[list[Note], dict]:
    """Close a contradiction after the report: only the named owner, a person, deciding on a record."""
    if not (is_person(decided_by) and owner and decided_by == owner and record.strip()):
        return notes, dict(accepted=False, reason="needs the named owner, a person, deciding on a record")
    kept = [n for n in notes if n.qid != qid]
    return kept + [Note(notes[0].arc, qid, decided_by, "record", answer, f"Decided on {record}")], dict(accepted=True)


# ---------------------------------------------------------------------------
# 6. The copilot audit's first reading: a record, and a refused event against LW-COP85
# ---------------------------------------------------------------------------
COPILOT_READING = dict(period="2026-12-07 to 2027-01-01", run_by="Hannah Voss", record="C10 copilot audit sheet, first reading 4 January 2027",
                       sampled=120, by_concept={"inventory (INV-FIN-Q approved)": 23, "on-time delivery (no approved definition)": 41, "other concepts (no approved definition)": 56},
                       scorable=23, matched=14)


def copilot_reading() -> dict:
    r = COPILOT_READING
    assert sum(r["by_concept"].values()) == r["sampled"]
    p, lo, hi = wilson(r["matched"], r["scorable"])
    return dict(r, unscorable=r["sampled"] - r["scorable"], scorable_share=round(r["scorable"] / r["sampled"], 4),
                matched_share_of_scorable=p, wilson_95=[lo, hi])


def ledger_after_reading() -> tuple[dict, cl.Move]:
    """Log the 4 January reading against LW-COP85 and refuse it: it measures agreement with an approved figure,
    not answers given without an analyst. Status counts do not change."""
    led = cl.ledger_at("2026-12-31")
    c = led["LW-COP85"]
    m = cl.Move("LW-COP85", "2027-01-04", c.status, c.status, False, "refused", c.current_value, c.current_value,
                COPILOT_READING["record"], ["the reading measures matches with an approved figure, not answers given without an analyst: a different unit",
                                            "kept as a record for arc 2"])
    c.moves.append(m)
    c.next_event = "A timed sample of questions answered without an analyst, scored against the approved definition"
    return led, m


# ---------------------------------------------------------------------------
# 7. A smaller company's version (Copperfield Dairy, Worked scenario)
# ---------------------------------------------------------------------------
COPPERFIELD_SPEC = "rsrrrorr" "rrrrrssr" "rrrsrsrs" "rruursrs" "rsrrsusr"   # W4 handled below


def copperfield() -> dict:
    notes = []
    for qid, code in zip(QIDS, COPPERFIELD_SPEC):
        if qid == "W4":
            notes += [Note(0, "W4", "Marta Kowalczyk", "said", "about two days", "Her estimate before timing it."),
                      Note(0, "W4", "Marta Kowalczyk", "record", "22 hours on the November certificate", "Her stopwatch on one close (Chapter 6).")]
            continue
        if code == "u":
            notes.append(Note(0, qid, "Marta Kowalczyk", "said", None))
        else:
            notes.append(Note(0, qid, "Marta Kowalczyk", _KIND[code], "as recorded"))
    states = {q: question_state(ns) for q, ns in _by_q(notes).items()}
    totals = {s: sum(1 for q in QIDS if states[q] == s) for s in STATES}
    con = contradictions(notes)
    return dict(totals=totals, contradictions=[(c["qid"], c["kind"]) for c in con],
                unanswered=[q for q in QIDS if states[q] == "unanswered"], hours="one afternoon")


def bank_profile(reps: dict | None = None) -> dict:
    """How each question fared across the arcs: which were evidenced, said only or unanswered in every arc."""
    reps = reps or {a: report(a) for a in ARCS}
    st = {q: [reps[a]["states"][q] for a in sorted(reps)] for q in QIDS}
    same = lambda s: [q for q, v in st.items() if all(x == s for x in v)]
    return {"evidenced_in_every_arc": same("evidenced"), "said_only_in_every_arc": same("said only"),
            "unanswered_in_every_arc": same("unanswered"),
            "contradicted_in_some_arc": [q for q, v in st.items() if "contradicted" in v],
            "unanswered_in_three_or_more": [q for q, v in st.items() if v.count("unanswered") >= 3]}


# ---------------------------------------------------------------------------
# 8. Chapter run
# ---------------------------------------------------------------------------
def run_chapter() -> dict:
    reps = {a: report(a) for a in ARCS}
    arc2_injected = report(2, inject_owner_contradiction(notes_for(2)))
    led, refused = ledger_after_reading()
    counts = cl.status_counts(led)
    all_con = [c for r in reps.values() for c in r["contradictions"]]
    seven = sorted({n.who for n in notes_for(2)} & set(SEVEN_ROLES))
    return {
        "note": "Worked scenario. Halden's people, notes and counts are fictional and hand-keyed; no model is called.",
        "bank": {"questions": len(QUESTIONS), "by_family": {f: len(v) for f, v in bank_by_family().items()},
                 "names_a_technology": [q.qid for q in QUESTIONS if names_a_technology(q.text)]},
        "order_check": {"bank_order": order_problems(list(QIDS)), "tool_first_injection": order_problems(inject_tool_first())},
        "calendar": calendar(),
        "reports": {a: {k: r[k] for k in ("name", "week", "date", "decision_owner", "people_seen", "totals", "by_family",
                                             "said_versus_did", "unanswered", "readiness", "signatures", "first_reader", "findings")}
                    | {"contradictions": [(c["qid"], c["kind"], [p["who"] for p in c["parties"]]) for c in r["contradictions"]]}
                    for a, r in reps.items()},
        "contradictions_all": {"total": len(all_con), "said_versus_did": sum(r["said_versus_did"] for r in reps.values()),
                               "said_versus_said": sum(1 for c in all_con if c["kind"] == "said versus said"),
                               "with_an_executive_saying": sum(1 for c in all_con if c["sayer_is_executive"]),
                               "by_family": {f: sum(1 for c in all_con if c["family"] == f) for f in FAMILIES}},
        "ready_for_intent": {a: r["readiness"]["ready"] for a, r in reps.items()},
        "bank_profile": bank_profile(reps),
        "one_page_arc1": one_page(reps[1]),
        "arc2_seven_roles": seven,
        "injection": {"arc2_before": reps[2]["totals"], "arc2_after": arc2_injected["totals"],
                      "d2_state_after": arc2_injected["states"]["D2"],
                      "d2_parties": [(p["who"], p["kind"], p["answer"]) for c in arc2_injected["contradictions"] if c["qid"] == "D2" for p in c["parties"]],
                      "resolve_by_assumption": resolve_by_assumption(arc2_injected, "D2", "Teresa Lund owns the ship-line record")},
        "copilot_reading": copilot_reading(),
        "lw_cop85_event": dict(date=refused.date, accepted=refused.accepted, direction=refused.direction, reasons=refused.reasons,
                               status=led["LW-COP85"].status),
        "status_counts_after_reading": counts,
        "copperfield": copperfield(),
        "scoreboard": {
            "claims_by_status": counts, "claims_tested_on_halden_or_better": sum(1 for c in led.values() if cl.rank(c.status) >= 2),
            "vendor_effort_claim": f"{led['LW-80'].current_value} {led['LW-80'].status}",
            "arcs_ready_for_intent": sum(1 for r in reps.values() if r["readiness"]["ready"]),
            "questions_evidenced_of_160": sum(r["totals"]["evidenced"] for r in reps.values()),
            "moved_this_chapter": "none",
        },
    }
