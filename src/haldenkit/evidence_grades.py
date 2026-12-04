"""Chapter 6: grade published evidence, trace a quoted number, and size the prize four ways.

Everything here is deterministic and calls no language model. The grades of the published sources are
hand-keyed from pages opened on 28 November 2026 (06-research/references.md); every key carries the
reason. The deck is a Worked scenario: Halden's deck is fictional, but its parameters are labelled and
its published inputs are real. Nothing external can reach grade 1 or 2: the headline of a value map
(``value.HEADLINE_GRADES``) accepts only Halden's own measurements and owned assumptions.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import value as v

# ---------------------------------------------------------------------------
# 1. Grading a published source
# ---------------------------------------------------------------------------
STRENGTH_QUESTIONS = (
    ("measured", "Was the outcome measured, rather than perceived, forecast or modelled?"),
    ("comparison", "Is there a comparison group, a baseline or a randomised contrast?"),
    ("inspectable", "Can you inspect the method: sample, definitions and the calculation?"),
    ("independent", "Is the party that produced the number free of a stake in the answer?"),
    ("selection", "Is the population known, rather than self-selected or a convenience sample?"),
)
TRANSFER_QUESTIONS = (
    ("same_sector", "Is it the same kind of business or workflow as the one you are sizing?"),
    ("same_unit", "Does it count the same thing (hours, cash, tasks, organisations) you are going to count?"),
    ("recent", "Was it measured recently enough, with tools or practices you would use?"),
)


@dataclass(frozen=True)
class Evidence:
    eid: str
    ref: str                      # references.md id
    label: str                    # the claim as the deck quotes it
    design: str                   # experiment | filing | observational | survey | model | prediction | commissioned
    answers: dict[str, bool]      # the five strength questions
    transfer: dict[str, bool]     # the three transfer questions, for Halden's inventory-chain question
    why: str                      # one line: the reason behind the hardest answer


def strength(e: Evidence) -> int:
    """Count of the five strength questions answered yes (0 to 5). A ranking aid, not a grade."""
    return sum(1 for k, _ in STRENGTH_QUESTIONS if e.answers.get(k))


def transfer_failures(e: Evidence) -> list[str]:
    return [k for k, _ in TRANSFER_QUESTIONS if not e.transfer.get(k)]


def external_grade(e: Evidence) -> tuple[int, list[str]]:
    """Grade on the Chapter 3 scale. Grade 3 (analogue) needs a measured outcome, an inspectable method and
    at most one transfer failure. Everything else is grade 4 (asserted). Never 1 or 2."""
    why = []
    if not e.answers.get("measured"):
        why.append("outcome not measured")
    if not e.answers.get("inspectable"):
        why.append("method not inspectable")
    tf = transfer_failures(e)
    if len(tf) > 1:
        why.append("transfer fails on " + " and ".join(tf))
    return (3 if not why else 4), why


def _e(eid, ref, label, design, a, t, why):
    keys = [k for k, _ in STRENGTH_QUESTIONS]
    tkeys = [k for k, _ in TRANSFER_QUESTIONS]
    return Evidence(eid, ref, label, design, dict(zip(keys, a)), dict(zip(tkeys, t)), why)


T, F = True, False
#            measured comparison inspectable independent selection   | sector unit recent
SOURCES: tuple[Evidence, ...] = (
    _e("E1", "R075", "$2.6 trillion to $4.4 trillion a year from generative AI across 63 use cases", "model",
       (F, F, F, F, F), (F, F, T),
       "proprietary database of use cases and expert judgement; 'if fully implemented'; manufacturing value stated as lower"),
    _e("E2", "R078", "95% of organisations are getting zero return from generative AI", "survey",
       (F, F, F, T, F), (F, F, T),
       "52 interviews, 153 conference-survey responses; the authors call the figures directional"),
    _e("E3", "R077", "Only 5% of companies achieve AI value at scale; 60% get none of material value", "survey",
       (F, T, F, F, F), (F, F, T),
       "self-assessed maturity score with cut-offs; the report notes possible perception bias"),
    _e("E4", "R058", "Poor data quality costs organisations at least $12.9 million a year on average", "survey",
       (F, F, F, F, F), (T, F, T),
       "no method on the page; the earlier form of the figure says organisations 'believe' a cost of $15 million"),
    _e("E5", "R076", "80% of data and analytics governance initiatives will fail by 2027", "prediction",
       (F, F, F, F, F), (T, F, T),
       "a prediction; no method on the page; the analyst firm sells advice on the subject"),
    _e("E6", "R079", "385% return on investment from an intelligent data management platform", "commissioned",
       (F, F, T, F, F), (T, T, T),
       "four vendor-supplied references combined into one composite; benefits are the composite's assumptions"),
    _e("E7", "R080", "Productivity growth is 40% higher at companies most exposed to AI", "observational",
       (T, T, F, F, F), (F, F, T),
       "an association across companies; the web page gives no method (the full report was not read)"),
    _e("E8", "R071", "37% of organisations report at least some EBIT impact from AI", "survey",
       (F, T, T, F, F), (F, F, T),
       "self-reported attribution in an online survey; sampling frame not given"),
    _e("E9", "R069", "Experienced developers took 19% longer with AI tools allowed", "experiment",
       (T, T, T, T, F), (F, F, T),
       "randomised trial of 16 developers on 246 tasks; strong, and about a different job"),
    _e("E10", "R003", "A subsidiary's inventory overstated by about $2,119,000 after a conversion error", "filing",
       (T, F, T, F, F), (T, T, T),
       "a company's own filed non-reliance notice; shows what can happen, not how often"),
)
SOURCE_BY_ID = {e.eid: e for e in SOURCES}


def grade_sheet(sources: tuple[Evidence, ...] = SOURCES) -> list[dict]:
    rows = []
    for e in sources:
        g, why = external_grade(e)
        rows.append({"eid": e.eid, "ref": e.ref, "claim": e.label, "design": e.design, "strength": strength(e),
                     "answers": {k: e.answers[k] for k, _ in STRENGTH_QUESTIONS},
                     "transfer_failures": transfer_failures(e), "grade": g, "reasons": why})
    return rows


def sheet_summary(rows: list[dict]) -> dict:
    by_grade: dict[int, int] = {1: 0, 2: 0, 3: 0, 4: 0}
    for r in rows:
        by_grade[r["grade"]] += 1
    return {"sources": len(rows), "by_grade": by_grade,
            "can_enter_a_headline": sum(1 for r in rows if r["grade"] in v.HEADLINE_GRADES),
            "mean_strength": round(sum(r["strength"] for r in rows) / len(rows), 1),
            "strength_zero": [r["eid"] for r in rows if r["strength"] == 0],
            "highest_strength": max(rows, key=lambda r: r["strength"])["eid"]}


# ---------------------------------------------------------------------------
# 2. Tracing a quoted number
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Hop:
    where: str
    figure: float
    population: str      # what the percentage or amount is "of"
    measure: str         # what is counted
    qualifier: str       # wording that bounds the claim ("at least", "believe", "")
    method_open: bool    # can a reader open the method at this hop?


def chain_problems(chain: tuple[Hop, ...]) -> list[str]:
    problems = []
    for a, b in zip(chain, chain[1:]):
        if a.figure != b.figure:
            problems.append(f"figure changes from {a.figure:g} to {b.figure:g} between '{a.where}' and '{b.where}'")
        if a.population != b.population:
            problems.append(f"population changes from {a.population} to {b.population} between '{a.where}' and '{b.where}'")
        if a.measure != b.measure:
            problems.append(f"measure changes from '{a.measure}' to '{b.measure}' between '{a.where}' and '{b.where}'")
        if a.qualifier != b.qualifier:
            problems.append(f"qualifier changes from '{a.qualifier or 'none'}' to '{b.qualifier or 'none'}' between '{a.where}' and '{b.where}'")
    if not chain[-1].method_open:
        problems.append(f"the chain ends at '{chain[-1].where}' without an open method")
    return problems


CHAIN_COST_OF_BAD_DATA = (
    Hop("IBM paper, 2018, quoting Gartner, 23 April 2018", 15.0, "organisations", "annual cost, $ million",
        "believe", False),
    Hop("Gartner data quality page, citing 2020 research", 12.9, "organisations", "annual cost, $ million",
        "at least", False),
)
# The report states the success side (5%); the figures here are the share not succeeding (95%) in each restatement.
CHAIN_MIT = (
    Hop("executive summary, first claim", 95.0, "organisations", "zero return", "", False),
    Hop("executive summary, second claim", 95.0, "integrated AI pilots", "no measurable P&L impact", "", False),
    Hop("executive summary, tool statistics", 95.0, "organisations evaluating enterprise tools", "did not reach production", "", False),
)


def trace_summary() -> dict:
    out = {}
    for name, ch in (("cost_of_bad_data", CHAIN_COST_OF_BAD_DATA), ("genai_divide", CHAIN_MIT)):
        out[name] = {"hops": len(ch), "problems": chain_problems(ch)}
    return out


# ---------------------------------------------------------------------------
# 3. The commissioned composite: what you would have to believe
# ---------------------------------------------------------------------------
# Figures printed in the published study (risk-adjusted, present value at 10%). Inputs, not results.
TEI = {
    "benefits_pv": {"data team capacity": 8_365_036, "data consumer productivity": 8_006_109,
                    "reduced compliance risk": 111_610, "reduced infrastructure cost": 3_947_408},
    "benefits_total_pv": 20_430_163,
    "costs_pv": 4_214_136,
    "npv": 16_216_027,
    "roi_published_pct": 385,
    "capacity_lines": ("data team capacity", "data consumer productivity"),
    "annual_benefits": (8_027_960, 8_227_960, 8_427_960),
    "composite_revenue_usd": 5_000_000_000,
}


def tei_check(t: dict = TEI) -> dict:
    lines = sum(t["benefits_pv"].values())
    roi = (t["benefits_total_pv"] - t["costs_pv"]) / t["costs_pv"]
    cap = sum(t["benefits_pv"][k] for k in t["capacity_lines"])
    cash = t["benefits_total_pv"] - cap
    # Share of the capacity benefit that must turn into real money for the NPV to reach zero.
    break_even_share = max(0.0, (t["costs_pv"] - cash) / cap)
    return {"lines_sum_pv": lines, "lines_match_total": abs(lines - t["benefits_total_pv"]) <= 1,
            "npv_recomputed": t["benefits_total_pv"] - t["costs_pv"],
            "roi_recomputed_pct": round(roi * 100, 1),
            "capacity_pv": cap, "capacity_share_pct": round(cap / t["benefits_total_pv"] * 100, 1),
            "cash_and_risk_pv": cash,
            "roi_if_no_capacity_counts_pct": round((cash - t["costs_pv"]) / t["costs_pv"] * 100, 1),
            "break_even_capacity_share_pct": round(break_even_share * 100, 2)}


def tei_without(line: str, t: dict = TEI) -> dict:
    """Failure injection: set one printed benefit line to zero and recompute everything else."""
    ben = {**t["benefits_pv"], line: 0}
    return tei_check({**t, "benefits_pv": ben, "benefits_total_pv": sum(ben.values())})


# ---------------------------------------------------------------------------
# 4. The prize sized four ways, and the deck
# ---------------------------------------------------------------------------
HALDEN = {"revenue_usd": 6_400_000_000, "loaded_rate_usd_per_h": 95.0, "copilot_questions_per_week": 400,
          "working_weeks": 48}
DECK_PARAMS = {"minutes_saved_per_question": 40, "october_hours_x12": 8_766.0, "share_of_queue_removed": 0.5}
RETAIL_CPG_BAND = (0.012, 0.020)     # McKinsey 2023, retail and consumer packaged goods, share of annual revenue


@dataclass(frozen=True)
class Sizing:
    name: str
    low: float
    base: float
    high: float
    grade: int
    basis: str


def deck_lines(h: dict = HALDEN, p: dict = DECK_PARAMS) -> list[v.ValueItem]:
    """The deck's bottom-up lines as value items, exactly as the deck stated them: no baseline, no named owner."""
    rate = h["loaded_rate_usd_per_h"]
    l1 = h["copilot_questions_per_week"] * h["working_weeks"] * p["minutes_saved_per_question"] / 60 * rate
    l2 = p["october_hours_x12"] * p["share_of_queue_removed"] * rate
    return [
        v.ValueItem("D1", "Assistant answers 400 questions a week, 40 minutes saved each", "ai dependency",
                    l1, l1, l1, 4, mechanism="Faster answers save analyst time", owner=None, baseline=""),
        v.ValueItem("D2", "Engineer queue cut by half, annualised from October 2026", "labour",
                    l2, l2, l2, 4, mechanism="Fewer questions reach the engineers", owner=None, baseline=""),
        v.ValueItem("D3", "Duplicate supplier records (Elena's M3, range and owner removed)", "master data",
                    362_950.00, 362_950.00, 362_950.00, 2, mechanism="Duplicate records cost handling time",
                    owner=None, baseline=""),
    ]


def deck_total(lines: list[v.ValueItem] | None = None) -> float:
    return round(sum(i.base_usd for i in (lines or deck_lines())), 2)


def deck_bridge(deck: list[v.ValueItem], cfo_map_base: float, m12_base: float) -> list[dict]:
    """Walk from the deck's headline to the accepted map, step by step. The steps must balance."""
    d = {i.item_id: i.base_usd for i in deck}
    steps = [("Deck headline", deck_total(deck)),
             ("Remove D1: the assistant has no baseline of correct answers and cannot start", -d["D1"]),
             ("Remove D2: October x 12 overstates the year, and hours are capacity", -d["D2"]),
             ("Add M1 and M2: accepted items the deck did not have", round(m12_base, 2))]
    out, run = [], 0.0
    for label, amt in steps:
        run = round(run + amt, 2)
        out.append({"step": label, "amount": round(amt, 2), "running": run})
    out.append({"step": "Accepted map (base)", "amount": 0.0, "running": round(cfo_map_base, 2),
                "balances": abs(run - cfo_map_base) < 0.005})
    return out


def prize_four_ways(accepted_base: float, accepted_low: float, accepted_high: float) -> list[Sizing]:
    rev = HALDEN["revenue_usd"]
    lo, hi = RETAIL_CPG_BAND
    annual_avg = sum(TEI["annual_benefits"]) / 3 * rev / TEI["composite_revenue_usd"]
    dl = deck_total()
    return [
        Sizing("Top-down share of revenue", rev * lo, rev * (lo + hi) / 2, rev * hi, 4,
               "retail and consumer-goods band applied to a manufacturer"),
        Sizing("Published composite scaled by revenue", annual_avg, annual_avg, annual_avg, 4,
               "average annual benefit of a commissioned composite, scaled by revenue"),
        Sizing("The deck, bottom-up", dl, dl, dl, 4, "three lines, no baselines, no owners"),
        Sizing("The accepted map", accepted_low, accepted_base, accepted_high, 2,
               "three items with a mechanism, baseline, named owner and range"),
    ]


def sizing_summary(rows: list[Sizing]) -> dict:
    base = {s.name: round(s.base, 2) for s in rows}
    accepted = rows[-1].base
    return {"base_usd": base,
            "multiple_of_accepted": {s.name: round(s.base / accepted, 1) for s in rows[:-1]},
            "widest_ratio": round(max(s.base for s in rows) / min(s.base for s in rows), 1),
            "grades": {s.name: s.grade for s in rows}}


# ---------------------------------------------------------------------------
# 5. Failure injection and the whole chapter
# ---------------------------------------------------------------------------
def restore_m3(lines: list[v.ValueItem], owner: str = "AP lead", baseline: str = "61,000 supplier records, 7% sample rate") -> list[v.ValueItem]:
    """Put back what the deck removed from D3: an owner, a baseline and the range. Only D3 can then pass."""
    out = []
    for i in lines:
        if i.item_id == "D3":
            i = v.ValueItem(i.item_id, i.label, i.category, 177_845.50, i.base_usd, 712_937.50, 2,
                            mechanism="Duplicate supplier records cost handling time at $85 a record a year",
                            owner=owner, baseline=baseline)
        out.append(i)
    return out


def run_chapter(db) -> dict:
    from . import workflow_scoring as w
    accepted_items = v.second_map(db)
    hl = v.headline(accepted_items)
    deck = deck_lines()
    rejected = {i.item_id: v.cfo_test(i) for i in deck}
    after = v.headline(restore_m3(deck))
    m12 = sum(i.base_usd for i in accepted_items if i.item_id in ("M1", "M2"))
    sheet = grade_sheet()
    four = prize_four_ways(hl["base_usd"], hl["low_usd"], hl["high_usd"])
    ts = w.tickets()
    base = w.baseline_sheet(ts)
    like_for_like_h = base["annual_hours_like_for_like"] * 0.5
    quarter_h = base["annual_hours_like_for_like"] * 0.25
    return {
        "note": "Worked scenario. The deck is fictional; the published inputs are real and sourced in references.md. No model is called.",
        "grade_sheet": sheet, "grade_summary": sheet_summary(sheet),
        "questions": [q for _, q in STRENGTH_QUESTIONS], "transfer_questions": [q for _, q in TRANSFER_QUESTIONS],
        "traces": trace_summary(),
        "tei": tei_check(),
        "tei_without_infrastructure_line": tei_without("reduced infrastructure cost"),
        "deck": {"lines": {i.item_id: {"label": i.label, "usd": round(i.base_usd, 2), "grade": i.grade} for i in deck},
                 "total_usd": deck_total(deck), "rejected_by_cfo_test": rejected,
                 "accepted_as_stated_usd": v.headline(deck)["base_usd"],
                 "after_restoring_d3": {"accepted_base_usd": after["base_usd"], "low_usd": after["low_usd"], "high_usd": after["high_usd"]}},
        "bridge": deck_bridge(deck, hl["base_usd"], m12),
        "accepted_map": {"low_usd": hl["low_usd"], "base_usd": hl["base_usd"], "high_usd": hl["high_usd"]},
        "deck_to_map_ratio": round(deck_total(deck) / hl["base_usd"], 2),
        "prize_four_ways": [dict(name=s.name, low=round(s.low, 2), base=round(s.base, 2), high=round(s.high, 2),
                                 grade=s.grade, basis=s.basis) for s in four],
        "sizing_summary": sizing_summary(four),
        "like_for_like": {"deck_hours": DECK_PARAMS["october_hours_x12"] * DECK_PARAMS["share_of_queue_removed"],
                          "half_of_like_for_like_hours": like_for_like_h,
                          "half_of_like_for_like_usd": round(like_for_like_h * HALDEN["loaded_rate_usd_per_h"], 2),
                          "elena_quarter_hours": quarter_h,
                          "elena_quarter_usd": round(quarter_h * HALDEN["loaded_rate_usd_per_h"], 2),
                          "assistant_hours_a_year": HALDEN["copilot_questions_per_week"] * HALDEN["working_weeks"] * DECK_PARAMS["minutes_saved_per_question"] / 60},
        "scoreboard": {"external_figures_graded": len(sheet),
                       "external_figures_able_to_enter_a_headline": sheet_summary(sheet)["can_enter_a_headline"],
                       "deck_lines_accepted_as_stated": sum(1 for r in rejected.values() if not r),
                       "headline_base_usd": hl["base_usd"]},
    }
