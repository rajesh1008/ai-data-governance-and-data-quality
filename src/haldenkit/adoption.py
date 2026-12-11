"""Chapter 54: change without theatre, adoption measured, not announced (Worked scenario; no language model is called).

Chapter 53 ended with a question it could not answer from a census: whether people use what the Data Office built. This module
reads a year of Halden's logs to answer it. It holds the 52 weeks of 2032 (Mon 5 Jan 2032 to Sun 2 Jan 2033) for seven teams
and 288 enabled people across three surfaces (the governed assistant behind the gateway, the steward queue and the skill files),
the four announcements and the four changes made in the year, the adoption measures (enabled, tried, weekly users, regular
users, calls, override rate), the pop-up ratings that fed the old sentiment line, the resistance log the champions kept on
Thursdays and its classification by cause (with three practitioner objections as adoption cases), tutorials on
the user's own data against the town-hall slide deck, which concepts each team asked for, the team with zero use and why,
Copperfield's second reader in use, and three failure injections.

What the kit counts is people, weeks, calls and overrides. Each team's propensity to use, the size of each change's effect,
override rates and the ratings distribution are stated inputs of a Worked scenario, not measurements of Halden or of any
product. The reading method is the point. Seed 20261082.
"""
from __future__ import annotations

import datetime as dt
import random
from functools import lru_cache
from collections import Counter, OrderedDict

SEED = 20261082
AS_OF = dt.date(2026, 12, 11)              # the day the chapter's sources were read
WEEK1 = dt.date(2032, 1, 5)                # Mon: first week of the year read from the logs
WEEKS = 52                                 # to Sun 2 Jan 2033
ASKED = dt.date(2033, 1, 10)               # Mon: Elena asks for the year from the logs instead of the sentiment line
READ_DONE = dt.date(2033, 1, 21)           # Fri: the year read (two weeks)
CHAMPIONS_READ = dt.date(2033, 1, 27)      # Thu: the champions read the classified resistance log
STEERING = dt.date(2033, 2, 3)             # Thu: first usage-and-override page to the steering group; sentiment line dropped
COPPERFIELD_READ = dt.date(2033, 2, 11)    # Fri: Copperfield's certificates read for who built them
OTD_CS_PUBLISHED = dt.date(2033, 2, 25)    # Fri: OTD-CS published as its own concept for customer service (planned)
NEXT_READ = dt.date(2033, 3, 25)           # Fri: next read, with the census of Chapter 53 (planned)


def week_start(w: int) -> dt.date:
    return WEEK1 + dt.timedelta(days=7 * (w - 1))


def week_of(d: dt.date) -> int:
    return (d - WEEK1).days // 7 + 1


# ---------------------------------------------------------------- the seven teams (stated inputs)
# code: (name, lead, enabled, surface, base propensity, override rate before any fix)
TEAMS = OrderedDict([
    ("MF", ("Manufacturing Finance", "Walt Brubaker", 42, "assistant", 0.05, 0.46)),
    ("FPA", ("Group FP&A", "Steven Kaminski", 36, "assistant", 0.16, 0.14)),
    ("PLAN", ("Production planning", "Javier Trevino", 58, "assistant", 0.10, 0.12)),
    ("PROC", ("Procurement", "Joanna Kessler", 44, "assistant", 0.09, 0.15)),
    ("OPS", ("Operations analytics", "Marcus Odell", 30, "assistant", 0.20, 0.10)),
    ("CS", ("Customer service", "Leah Brennan", 64, "assistant", 0.00, 0.00)),
    ("STEW", ("Stewards", "Elena Vasquez", 14, "steward queue", 0.72, 0.31)),
])

# ---------------------------------------------------------------- what happened in the year
ANNOUNCEMENTS = OrderedDict([   # id: (date, what), each announced to everyone enabled
    ("N1", (dt.date(2032, 2, 12), "Town hall: the governed assistant is live for everyone enabled, with a 40-minute slide deck")),
    ("N2", (dt.date(2032, 3, 8), "Posters in every office and the intranet newsletter")),
    ("N3", (dt.date(2032, 5, 17), "The COO's e-mail asking every team to use the assistant first")),
    ("N4", (dt.date(2032, 9, 7), "Data and AI week: demonstrations at lunch in Milwaukee and two plants")),   # Tue, after Labor Day
])
TRY_LIFT = 0.30                            # in an announcement week, people this far above the team's propensity try it once
CHANGES = OrderedDict([   # id: (date, what, teams affected, lift to propensity)
    ("C1", (dt.date(2032, 4, 5), "Surface: the assistant moved into the side panel of the BI platform, where the five teams already work", ("MF", "FPA", "PLAN", "PROC", "OPS"), 0.08)),
    ("C2", (dt.date(2032, 6, 7), "Latency: compiled queries cached at the semantic layer; 95th percentile from 19.0 to 3.8 seconds", ("MF", "FPA", "PLAN", "PROC", "OPS"), 0.10)),
    ("C3", (dt.date(2032, 8, 2), "One feature removed: the five-star rating pop-up after every answer", ("MF", "FPA", "PLAN", "PROC", "OPS"), 0.05)),
    ("R1", (dt.date(2032, 9, 13), "Readiness fix: the close adjustments published to the layer as a signed source (owner Walt Brubaker)", ("MF",), 0.58)),
])
MF_OVERRIDE_AFTER_FIX = 0.08
LATENCY = {"p95_before_s": 19.0, "p95_after_s": 3.8, "median_before_s": 6.2, "median_after_s": 1.4}
CS_STOP = dt.date(2032, 2, 13)             # Fri: Leah Brennan tells her team leads not to use it for customer figures
CS_REASON = ("At the town hall demonstration her deputy asked for last month's on-time delivery and got OTD-BRD, the board's line-grain "
             "figure; customer service reports OTD-CS at order grain, which was not published to the layer as a concept the assistant could serve")


def _propensity(team: str, w: int) -> float:
    p = TEAMS[team][4]
    d = week_start(w)
    for cid, (cd, _, teams, lift) in CHANGES.items():
        if team in teams and d >= cd:
            p += lift
    return min(p, 0.95)


def _override(team: str, w: int) -> float:
    if team == "MF" and week_start(w) >= CHANGES["R1"][0]:
        return MF_OVERRIDE_AFTER_FIX
    return TEAMS[team][5]


# ---------------------------------------------------------------- tutorials (champions, on the user's own data)
TUTORIAL_WEEKS = (24, 30)                  # Mon 14 Jun to Sun 1 Aug 2032
TUTORIAL_TEAMS = ("FPA", "PLAN", "PROC", "OPS")
TUTORIAL_SHARE = 0.35                      # of each tutorial team's enabled people who were not yet regular users
TUTORIAL_PULL = 0.45                       # an attendee's affinity is multiplied by this (stated input)
TUTORIAL_MINUTES = 45
SLIDE_DECK_MINUTES = 40


@lru_cache(maxsize=1)
def _people() -> OrderedDict:
    """Every enabled person with a fixed affinity (lower uses sooner) and, for some, a tutorial week."""
    rng = random.Random(SEED)
    out = OrderedDict()
    for t, v in TEAMS.items():
        for i in range(v[2]):
            out[f"{t}-{i + 1:02d}"] = {"team": t, "affinity": rng.random(), "tutorial_week": None}
    trng = random.Random(SEED + 1)
    for t in TUTORIAL_TEAMS:
        ids = [k for k, p in out.items() if p["team"] == t and p["affinity"] >= _propensity(t, TUTORIAL_WEEKS[0])]
        n = round(TEAMS[t][2] * TUTORIAL_SHARE)
        for k in sorted(trng.sample(ids, min(n, len(ids)))):
            out[k]["tutorial_week"] = trng.randint(*TUTORIAL_WEEKS)
    return out


SCRIPT_USER = "PROC-07"                    # injection: one person's scheduled job from week 30
SCRIPT_FROM_WEEK = 30
SCRIPT_CALLS_A_WEEK = 420


@lru_cache(maxsize=4)
def simulate(script: bool = False) -> list:
    """Rows of (week, person, team, calls, overrides, kind) for every person-week with any use."""
    people = _people()
    rng = random.Random(SEED + 2)
    rows = []
    ann_weeks = {week_of(d): k for k, (d, _) in ANNOUNCEMENTS.items()}
    for w in range(1, WEEKS + 1):
        for pid, p in people.items():
            t = p["team"]
            if t == "CS":
                continue
            a = p["affinity"]
            if p["tutorial_week"] and w >= p["tutorial_week"]:
                a *= TUTORIAL_PULL
            prop = _propensity(t, w)
            eps = rng.uniform(-0.04, 0.04)
            calls = 0
            kind = "use"
            if a < prop + eps:
                calls = 2 + int(rng.random() * 6)
            elif w in ann_weeks and a < prop + TRY_LIFT and t != "STEW":
                calls, kind = 1, "try"
            if script and pid == SCRIPT_USER and w >= SCRIPT_FROM_WEEK:
                calls, kind = calls + SCRIPT_CALLS_A_WEEK, "script"
            if calls:
                o = _override(t, w)
                ov = sum(1 for _ in range(calls) if rng.random() < o) if kind != "script" else 0
                rows.append({"week": w, "person": pid, "team": t, "calls": calls, "overrides": ov, "kind": kind})
    return rows


@lru_cache(maxsize=4)
def weekly(script: bool = False) -> list:
    rows = simulate(script)
    by = {}
    for r in rows:
        by.setdefault((r["team"], r["week"]), []).append(r)
    used = {}
    for r in rows:
        if r["kind"] != "try":
            used.setdefault(r["person"], set()).add(r["week"])
    out = []
    for t, v in TEAMS.items():
        for w in range(1, WEEKS + 1):
            rs = by.get((t, w), [])
            regular = sum(1 for pid, ws in used.items() if pid.startswith(t + "-") and sum(1 for x in range(w - 3, w + 1) if x in ws) >= 3)
            calls = sum(r["calls"] for r in rs)
            ov = sum(r["overrides"] for r in rs)
            out.append({"team": t, "week": w, "enabled": v[2], "users": len(rs), "regular": regular, "calls": calls, "overrides": ov})
    return out


def _q(w: int) -> int:
    return min(4, (w - 1) // 13 + 1)


def quarterly(script: bool = False) -> list:
    wk = weekly(script)
    out = []
    for t, v in TEAMS.items():
        row = {"team": t, "name": v[0], "lead": v[1], "enabled": v[2], "surface": v[3]}
        for q in range(1, 5):
            ws = [x for x in wk if x["team"] == t and _q(x["week"]) == q]
            reg = sum(x["regular"] for x in ws) / len(ws)
            calls = sum(x["calls"] for x in ws)
            ov = sum(x["overrides"] for x in ws)
            row[f"q{q}_regular_pct"] = round(100 * reg / v[2], 1)
            row[f"q{q}_override_pct"] = round(100 * ov / calls, 1) if calls else None
            row[f"q{q}_calls"] = calls
        out.append(row)
    return out


def year_measures(script: bool = False) -> dict:
    rows = simulate(script)
    wk = weekly(script)
    enabled = sum(v[2] for v in TEAMS.values())
    tried = {r["person"] for r in rows}
    used_ever = {r["person"] for r in rows if r["kind"] != "try"}
    last = [x for x in wk if x["week"] == WEEKS]
    q4 = quarterly(script)
    return {"enabled": enabled, "tried_in_the_year": len(tried), "tried_pct": round(100 * len(tried) / enabled, 1),
            "used_beyond_a_try": len(used_ever), "regular_last_week": sum(x["regular"] for x in last),
            "regular_last_week_pct": round(100 * sum(x["regular"] for x in last) / enabled, 1),
            "calls_in_the_year": sum(r["calls"] for r in rows), "overrides_in_the_year": sum(r["overrides"] for r in rows),
            "override_pct_year": round(100 * sum(r["overrides"] for r in rows) / sum(r["calls"] for r in rows), 1),
            "teams_with_zero_use": [t for t in TEAMS if not any(r["team"] == t for r in rows)],
            "q4_ranking_by_regular": [r["team"] for r in sorted(q4, key=lambda r: -r["q4_regular_pct"])]}


def _regular_total(wk: list, w: int, teams=None) -> int:
    return sum(x["regular"] for x in wk if x["week"] == w and (teams is None or x["team"] in teams))


def _events() -> list:
    ev = [(week_of(d), k) for k, (d, _) in ANNOUNCEMENTS.items()] + [(week_of(d), k) for k, (d, _, _, _) in CHANGES.items()]
    ev.append((TUTORIAL_WEEKS[0], "tutorials begin"))
    return sorted(ev)


def _also(w: int, until: int, me: str) -> list:
    return [k for x, k in _events() if w <= x <= until and k != me]


def announcements() -> list:
    """Each announcement: people who only tried it that week, how many of them were regular users four weeks later, and
    regular users the week before against four weeks after, with anything else that happened in between."""
    rows = simulate()
    wk = weekly()
    used = {}
    for r in rows:
        if r["kind"] != "try":
            used.setdefault(r["person"], set()).add(r["week"])
    out = []
    for k, (d, what) in ANNOUNCEMENTS.items():
        w = week_of(d)
        triers = {r["person"] for r in rows if r["week"] == w and r["kind"] == "try"}
        users = len({r["person"] for r in rows if r["week"] == w})
        before, after = _regular_total(wk, w - 1), _regular_total(wk, min(w + 4, WEEKS))
        reg_later = sum(1 for pid in triers if sum(1 for x in range(w + 1, w + 5) if x in used.get(pid, set())) >= 3)
        out.append({"id": k, "date": d.isoformat(), "week": w, "what": what, "tried_only_that_week": len(triers), "users_that_week": users,
                    "triers_regular_four_weeks_later": reg_later, "regular_week_before": before, "regular_four_weeks_after": after,
                    "change": after - before, "also_in_window": _also(w, w + 4, k),
                    "change_by_team": {t: _regular_total(wk, min(w + 4, WEEKS), (t,)) - _regular_total(wk, w - 1, (t,)) for t in TEAMS}})
    return out


def changes() -> list:
    wk = weekly()
    out = []
    for k, (d, what, teams, lift) in CHANGES.items():
        w = week_of(d)
        before, after = _regular_total(wk, w - 1, teams), _regular_total(wk, min(w + 6, WEEKS), teams)
        out.append({"id": k, "date": d.isoformat(), "week": w, "what": what, "teams": list(teams), "lift_input": lift,
                    "regular_week_before": before, "regular_six_weeks_after": after, "change": after - before,
                    "also_in_window": _also(w, w + 6, k)})
    return out


def team_weeks(team: str) -> list:
    return [x["regular"] for x in weekly() if x["team"] == team]


def mf_story() -> dict:
    q = {r["team"]: r for r in quarterly()}
    mf = q["MF"]
    wk = weekly()
    w_fix = week_of(CHANGES["R1"][0])
    ranks = {}
    for qq in (3, 4):
        order = sorted((r for r in q.values() if r["team"] not in ("STEW",)), key=lambda r: -r[f"q{qq}_regular_pct"])
        ranks[f"q{qq}_rank_of_six"] = [r["team"] for r in order].index("MF") + 1
    q2_order = sorted((r for r in q.values() if r["team"] not in ("STEW", "CS")), key=lambda r: r["q2_regular_pct"])
    return {"q1_regular_pct": mf["q1_regular_pct"], "q2_regular_pct": mf["q2_regular_pct"], "q3_regular_pct": mf["q3_regular_pct"],
            "q4_regular_pct": mf["q4_regular_pct"], "override_before_fix_pct": mf["q2_override_pct"], "override_q4_pct": mf["q4_override_pct"],
            "regular_week_before_fix": _regular_total(wk, w_fix - 1, ("MF",)), "regular_week_52": _regular_total(wk, WEEKS, ("MF",)),
            "weakest_in_q2_of_five_using_teams": q2_order[0]["team"], **ranks}


# ---------------------------------------------------------------- the old sentiment line
RATING_SHARE = 0.15                        # share of answers on which a person clicked a rating (stated input)
RATING_DIST = [(5, 0.40), (4, 0.35), (3, 0.20), (2, 0.04), (1, 0.01)]


def sentiment() -> dict:
    rows = simulate()
    rng = random.Random(SEED + 3)
    w_end = week_of(CHANGES["C3"][0]) - 1
    ratings, raters, by_team = [], set(), Counter()
    for r in rows:
        if r["week"] > w_end:
            continue
        for _ in range(r["calls"]):
            if rng.random() < RATING_SHARE:
                x, acc = rng.random(), 0.0
                for s, pr in RATING_DIST:
                    acc += pr
                    if x < acc:
                        break
                ratings.append(s)
                raters.add(r["person"])
                by_team[r["team"]] += 1
    enabled = sum(v[2] for v in TEAMS.values())
    return {"weeks": f"1 to {w_end}", "ratings": len(ratings), "mean": round(sum(ratings) / len(ratings), 2), "raters": len(raters),
            "raters_pct_of_enabled": round(100 * len(raters) / enabled, 1), "ratings_by_team": dict(by_team),
            "ratings_from_customer_service": by_team.get("CS", 0),
            "lesson": "the ratings came only from people still using the assistant; the people who stopped, and the team that never started, rated nothing"}


# ---------------------------------------------------------------- the resistance log (champions, Thursdays)
CAUSES = OrderedDict([
    ("readiness", "the data or the definition was not ready for the question asked"),
    ("surface", "the tool was somewhere other than where the work is done"),
    ("latency", "the answer took too long to be worth waiting for"),
    ("friction", "a feature got in the way of the work"),
    ("ownership", "objection: who decides what a definition means for the agent, and which version it reads"),
    ("rebranding", "objection: the context layer is the metadata programme under a new name"),
    ("direct-sql", "objection: agents must not run SQL on production systems"),
    ("training", "the person did not know how to ask or what it could answer"),
    ("workload", "no time this month to change how the work is done"),
])
RESISTANCE = [   # (id, week, team, cause, what was said or done, what the Data Office did)
    ("RL01", 7, "CS", "readiness", "Leah Brennan's team leads told not to use it for customer figures after the town hall demonstration", "logged; no action until January 2033"),
    ("RL02", 8, "MF", "readiness", "Answers during close days differ from the close workbook", "logged as training; reopened week 35"),
    ("RL03", 9, "PLAN", "surface", "Planners will not open a separate page during the morning schedule meeting", "fed into C1"),
    ("RL04", 9, "MF", "readiness", "Plant figure before manual adjustments; analysts retype their own", "logged as training; reopened week 35"),
    ("RL05", 10, "PROC", "surface", "Buyers work in the BI platform and the ERP, never the assistant's page", "fed into C1"),
    ("RL06", 11, "OPS", "latency", "Twenty seconds for a figure the dashboard shows at once", "fed into C2"),
    ("RL07", 11, "PLAN", "direct-sql", "Plant IT will not allow any agent to query the scheduling database", "answered with the gateway log, week 12"),
    ("RL08", 12, "FPA", "rebranding", "\"This context layer is our metadata programme with a new name\"", "answered: yes, and the registry shows it, week 13"),
    ("RL09", 12, "MF", "readiness", "Close explainer ignores the ADJ_PLANT entries", "logged as training; reopened week 35"),
    ("RL10", 13, "PROC", "latency", "Times out on supplier history questions", "fed into C2"),
    ("RL11", 14, "FPA", "ownership", "Who approves a change to the definition the agent reads, and how would we know?", "answered with the change log and version pin, week 15"),
    ("RL12", 15, "PLAN", "latency", "Too slow to use with the plant manager on the line", "fed into C2"),
    ("RL13", 16, "MF", "readiness", "Margin by plant does not match the controllers' pack in the first five days", "logged as training; reopened week 35"),
    ("RL14", 17, "OPS", "friction", "Rating pop-up after every answer", "fed into C3"),
    ("RL15", 18, "PROC", "friction", "Rating pop-up blocks the copy button", "fed into C3"),
    ("RL16", 18, "MF", "training", "Did not know it could explain a variance", "tutorial offered; declined (close week)"),
    ("RL17", 19, "PLAN", "ownership", "Which version of scrap rate does the assistant use after the change in May?", "answered with the change log, week 20"),
    ("RL18", 20, "OPS", "latency", "Slow at month end", "fed into C2"),
    ("RL19", 21, "FPA", "friction", "The pop-up asks for a rating before the answer can be pasted", "fed into C3"),
    ("RL20", 21, "MF", "readiness", "Inventory by plant excludes late-posted adjustments", "logged as training; reopened week 35"),
    ("RL21", 22, "PROC", "direct-sql", "Supplier IT asked whether the agent writes to the supplier master", "answered: it cannot; Never-List row, week 23"),
    ("RL22", 22, "PLAN", "surface", "Want it inside the scrap report they open every morning", "C1 already live in that report; told where"),
    ("RL23", 23, "MF", "readiness", "Close explainer answer overridden again; team stops asking during close", "logged as training; reopened week 35"),
    ("RL24", 24, "OPS", "workload", "Quarter end; will try in July", "none needed"),
    ("RL25", 25, "FPA", "training", "Asked for a course before using it", "tutorial on own data, week 26"),
    ("RL26", 26, "PROC", "latency", "Still slow on five-year supplier history", "answered: history beyond three years is not in the layer (by design)"),
    ("RL27", 27, "MF", "readiness", "Variance explanation uses the unadjusted figure", "logged as training; reopened week 35"),
    ("RL28", 28, "PLAN", "friction", "Pop-up again", "fed into C3"),
    ("RL29", 29, "CS", "readiness", "A customer service lead asked again whether the assistant gives the customer figure", "told no; logged"),
    ("RL30", 30, "FPA", "ownership", "Who owns the definition of backlog the agent uses?", "answered: CNF-002 owner named, week 31"),
    ("RL31", 31, "OPS", "direct-sql", "Analysts asked for agent access to the production replica for speed", "refused; the layer's cache serves it (C2)"),
    ("RL32", 32, "MF", "readiness", "Close days again: the team uses the workbook, not the assistant", "logged as training; reopened week 35"),
    ("RL33", 33, "PROC", "rebranding", "\"Context engineering is what the catalogue was meant to do\"", "answered: agreed; same owners, same approved descriptions"),
    ("RL34", 34, "PLAN", "workload", "Planning cycle change; no time", "none needed"),
    ("RL35", 35, "MF", "readiness", "Champion reads RL02 to RL32 together: nine MF entries, all the close adjustments", "readiness fix R1 planned, live week 37"),
    ("RL36", 36, "FPA", "surface", "Want answers in the e-mail digest", "declined: the digest would copy figures out of the layer"),
    ("RL37", 38, "OPS", "training", "New starter did not know the assistant existed", "added to the starter checklist"),
    ("RL38", 41, "PLAN", "latency", "Slow on Monday mornings", "cache warmed at 06:00"),
    ("RL39", 44, "CS", "readiness", "Leah's deputy asked whether OTD-CS will ever be served", "logged; answered January 2033"),
    ("RL40", 46, "PROC", "workload", "Supplier review season", "none needed"),
    ("RL41", 48, "MF", "friction", "Wants to export the explanation to the close pack", "export added with the definition footnote"),
    ("RL42", 50, "FPA", "training", "Analyst unsure whether an answer is approved or draft", "status label already on every answer; pointed to it"),
]
OBJECTIONS = OrderedDict([   # practitioner themes, as adoption objections the Data Office must answer
    ("rebranding", ("The context layer is metadata management under a new name",
                    "Agree. Show the registry: the definitions the assistant reads are the approved ones, each with an owner, and nothing new was invented",
                    "Concepts the assistant served in Q4 with an approved definition and a named owner")),
    ("ownership", ("A semantic layer is a governance decision: who owns a definition, who approves a change, which version the agent reads",
                   "Agree. Show the change log: owner, approver, date and version for every concept; the assistant names the version in every answer",
                   "Answers in Q4 that carried a definition version")),
    ("direct-sql", ("Agents must not run SQL on production systems",
                    "Agree. Show the gateway log: agents read the semantic layer's views through the gateway; production is never their source",
                    "Agent queries that reached a production database in the year; attempts refused at the gateway")),
])
AGENT_QUERIES_TO_PRODUCTION = 0            # gateway log, 2032 (Chapter 44 Never-List; Chapter 46 policy)
AGENT_ATTEMPTS_REFUSED = 9                 # all in week 11, the supplier delivery chaser's test session
Q4_CONCEPTS_SERVED = 61                    # distinct concepts answered in Q4 (gateway log)
Q4_CONCEPTS_APPROVED_WITH_OWNER = 61
Q4_ANSWERS_WITH_VERSION_PCT = 100.0


def resistance(route_all_to_training: bool = False) -> dict:
    rows = [{"id": a, "week": b, "team": c, "cause": ("training" if route_all_to_training else d), "said": e, "done": f}
            for a, b, c, d, e, f in RESISTANCE]
    by = Counter(r["cause"] for r in rows)
    by_team = Counter(r["team"] for r in rows)
    mf_read = [r["id"] for r in rows if r["team"] == "MF" and r["cause"] == "readiness"]
    logged_as_training_first = [a for a, b, c, d, e, f in RESISTANCE if f.startswith("logged as training")]
    return {"entries": len(rows), "by_cause": OrderedDict((k, by.get(k, 0)) for k in CAUSES), "by_team": dict(by_team),
            "objections": sum(by.get(k, 0) for k in ("ownership", "rebranding", "direct-sql")),
            "mf_readiness_entries": mf_read, "logged_as_training_before_week_35": len(logged_as_training_first),
            "led_to_a_change": sorted({c for a, b, t, cs, e, f in RESISTANCE for c in ("C1", "C2", "C3", "R1") if c in f})}


def objections() -> list:
    res = resistance()
    out = []
    for k, (theme, answer, measure) in OBJECTIONS.items():
        ids = [a for a, b, c, d, e, f in RESISTANCE if d == k]
        if k == "rebranding":
            value = f"{Q4_CONCEPTS_APPROVED_WITH_OWNER} of {Q4_CONCEPTS_SERVED}"
        elif k == "ownership":
            value = f"{Q4_ANSWERS_WITH_VERSION_PCT}%"
        else:
            value = f"{AGENT_QUERIES_TO_PRODUCTION}; {AGENT_ATTEMPTS_REFUSED} refused"
        out.append({"cause": k, "theme": theme, "entries": ids, "answer": answer, "measure": measure, "value": value})
    assert res["objections"] == sum(len(o["entries"]) for o in out)
    return out


# ---------------------------------------------------------------- tutorials against the slide deck
def tutorials() -> dict:
    people = _people()
    wk_rows = simulate()
    used = {}
    for r in wk_rows:
        if r["kind"] != "try":
            used.setdefault(r["person"], set()).add(r["week"])

    def regular_at(pid, w):
        ws = used.get(pid, set())
        return sum(1 for x in range(w - 3, w + 1) if x in ws) >= 3
    att = [k for k, p in people.items() if p["tutorial_week"]]
    eligible = [k for k, p in people.items() if p["team"] in TUTORIAL_TEAMS and not p["tutorial_week"]
                and p["affinity"] >= _propensity(p["team"], TUTORIAL_WEEKS[0])]
    w_read = TUTORIAL_WEEKS[1] + 8
    a_reg = sum(1 for k in att if regular_at(k, w_read))
    e_reg = sum(1 for k in eligible if regular_at(k, w_read))
    return {"attendees": len(att), "attendees_regular_at_week": w_read, "attendees_regular": a_reg,
            "attendees_regular_pct": round(100 * a_reg / len(att), 1),
            "comparison_group": len(eligible), "comparison_regular": e_reg, "comparison_regular_pct": round(100 * e_reg / len(eligible), 1),
            "tutorial_minutes": TUTORIAL_MINUTES, "slide_deck_minutes": SLIDE_DECK_MINUTES,
            "note": "comparison group: people in the same four teams who were not regular users when the tutorials began and did not attend; the pull is a stated input, so the kit shows the reading, not the effect"}


# ---------------------------------------------------------------- what each team asked for (Q4, gateway log)
CONCEPT_MIX = OrderedDict([   # team: [(concept, share of Q4 calls)] (stated input)
    ("MF", [("Inventory, owned, by plant (INV-FIN-Q family)", 0.38), ("Close adjustments by plant", 0.27), ("EO reserve", 0.20), ("Margin by plant", 0.15)]),
    ("FPA", [("Order backlog, month-end (CNF-002)", 0.34), ("Board inventory figure INV-FIN-Q", 0.33), ("On-time delivery OTD-BRD", 0.33)]),
    ("PLAN", [("Scrap rate", 0.41), ("Schedule attainment", 0.35), ("On-time delivery OTD-PLT", 0.24)]),
    ("PROC", [("Supplier on-time delivery (inbound)", 0.46), ("Supplier spend", 0.34), ("Supplier master record status", 0.20)]),
    ("OPS", [("On-time delivery OTD-PLT", 0.44), ("Carrier transit days", 0.31), ("Scrap rate", 0.25)]),
])


def concepts() -> list:
    q = {r["team"]: r for r in quarterly()}
    out = []
    for t, mix in CONCEPT_MIX.items():
        calls = q[t]["q4_calls"]
        alloc = [round(calls * s) for _, s in mix]
        alloc[0] += calls - sum(alloc)
        out.append({"team": t, "q4_calls": calls, "concepts": [{"concept": c, "calls": n} for (c, _), n in zip(mix, alloc)]})
    return out


# ---------------------------------------------------------------- the other two surfaces
SKILL_FILE_CHANGES = 44
SKILL_CHANGES_THROUGH_REVIEW = 38
SKILL_DIRECT_EDITS_BEFORE_HOOK = 6         # all before the review hook was enforced, Mon 1 Mar 2032 (week 9)
SKILL_HOOK = dt.date(2032, 3, 1)


def steward_queue() -> dict:
    wk = [x for x in weekly() if x["team"] == "STEW"]
    calls = sum(x["calls"] for x in wk)
    ov = sum(x["overrides"] for x in wk)
    return {"stewards": TEAMS["STEW"][2], "regular_week_52": wk[-1]["regular"], "decisions_in_the_year": calls,
            "edited_or_rejected": ov, "edited_or_rejected_pct": round(100 * ov / calls, 1),
            "median_regular": sorted(x["regular"] for x in wk)[len(wk) // 2]}


def skill_files() -> dict:
    return {"changes": SKILL_FILE_CHANGES, "through_review": SKILL_CHANGES_THROUGH_REVIEW,
            "through_review_pct": round(100 * SKILL_CHANGES_THROUGH_REVIEW / SKILL_FILE_CHANGES, 1),
            "direct_edits": SKILL_DIRECT_EDITS_BEFORE_HOOK, "hook_enforced": SKILL_HOOK.isoformat(), "direct_edits_after_hook": 0}


# ---------------------------------------------------------------- Copperfield: the second reader in use
COPPERFIELD_CERTS = [("October 2032", "purchasing manager"), ("November 2032", "purchasing manager"),
                     ("December 2032", "Marta Kowalczyk"), ("January 2033", "purchasing manager")]


def copperfield() -> dict:
    by2 = sum(1 for _, who in COPPERFIELD_CERTS if who != "Marta Kowalczyk")
    return {"certificates": len(COPPERFIELD_CERTS), "built_by_second_reader": by2,
            "built_by_marta": [m for m, who in COPPERFIELD_CERTS if who == "Marta Kowalczyk"],
            "reason_for_december": "the purchasing manager was on leave for the week of the build; Marta built it and he read it",
            "lesson": "at one analyst, adoption is whether the second person does the work when it is due, counted month by month"}


# ---------------------------------------------------------------- the steering page Elena sends instead
def steering_page() -> list:
    q = quarterly()
    rows = []
    for r in q:
        rows.append({"team": r["name"], "lead": r["lead"], "enabled": r["enabled"], "q3_regular_pct": r["q3_regular_pct"],
                     "q4_regular_pct": r["q4_regular_pct"], "q4_override_pct": r["q4_override_pct"]})
    return rows


# ---------------------------------------------------------------- injections
def inject_script_user() -> dict:
    """One person's scheduled job makes Procurement look like the heaviest user. The reader must find it."""
    base, inj = quarterly(False), quarterly(True)
    b = {r["team"]: r for r in base}
    i = {r["team"]: r for r in inj}
    rows = simulate(True)
    q4p = [r for r in rows if r["team"] == "PROC" and _q(r["week"]) == 4]
    top = Counter()
    for r in q4p:
        top[r["person"]] += r["calls"]
    total = sum(top.values())
    who, n = top.most_common(1)[0]
    rank_calls = [t for t, _ in sorted(((t, i[t]["q4_calls"]) for t in TEAMS), key=lambda x: -x[1])]
    return {"inject": "script-user", "team": "PROC", "q4_calls_before": b["PROC"]["q4_calls"], "q4_calls_after": i["PROC"]["q4_calls"],
            "rank_by_calls_q4": rank_calls, "q4_regular_pct_before": b["PROC"]["q4_regular_pct"], "q4_regular_pct_after": i["PROC"]["q4_regular_pct"],
            "top_person": who, "top_person_share_of_team_calls_pct": round(100 * n / total, 1),
            "rule": "count people before calls; flag any team where one person makes more than half the calls",
            "flagged": round(100 * n / total, 1) > 50}


def inject_tried_as_adopted() -> dict:
    """Report the vendor-style 'tried' count as adoption, the way the announcements did."""
    y = year_measures()
    return {"inject": "tried-as-adopted", "enabled": y["enabled"], "tried_in_the_year": y["tried_in_the_year"], "tried_pct": y["tried_pct"],
            "regular_last_week": y["regular_last_week"], "regular_last_week_pct": y["regular_last_week_pct"],
            "gap_points": round(y["tried_pct"] - y["regular_last_week_pct"], 1),
            "lesson": "tried counts anyone who used it once in the window; it rises with every announcement and says nothing about whether the work moved"}


def inject_resistance_as_training() -> dict:
    """Route every resistance entry to training, as the log did for MF until week 35."""
    res = resistance(route_all_to_training=True)
    q = {r["team"]: r for r in quarterly()}
    mf_without_fix = q["MF"]["q3_regular_pct"]   # stated: without R1 the Q4 rate stays near Q3's pre-fix level
    wk = weekly()
    pre = _regular_total(wk, week_of(CHANGES["R1"][0]) - 1, ("MF",))
    return {"inject": "resistance-as-training", "entries_routed_to_training": res["by_cause"]["training"],
            "readiness_entries_unaddressed": resistance()["by_cause"]["readiness"], "mf_fix_found": False,
            "mf_regular_before_fix": pre, "mf_regular_week_52_with_fix": _regular_total(wk, WEEKS, ("MF",)),
            "tutorial_hours_it_would_book": round(res["entries"] * TUTORIAL_MINUTES / 60, 1),
            "lesson": "a log that files every refusal as a training need finds no data problem and schedules courses for a figure that is wrong on close days"}


def injections() -> dict:
    return {"script-user": inject_script_user(), "tried-as-adopted": inject_tried_as_adopted(),
            "resistance-as-training": inject_resistance_as_training()}


# ---------------------------------------------------------------- scoreboard, timeline, narrative
def scoreboard() -> dict:
    q = {r["team"]: r for r in quarterly()}
    y = year_measures()
    res = resistance()
    return {"falls_recorded": 6, "gate_register_entries": 37, "governed_products": 35, "decisions_held_on_every_card": "8 of 8 on 11 cards",
            "duties_in_the_map": 30, "duties_orphaned": 2, "duties_with_one_doer": 10,
            "enabled": y["enabled"], "regular_users_week_52": y["regular_last_week"], "regular_users_week_52_pct": y["regular_last_week_pct"],
            "q4_regular_pct_by_team": {t: q[t]["q4_regular_pct"] for t in TEAMS},
            "q4_override_pct_by_team": {t: q[t]["q4_override_pct"] for t in TEAMS},
            "teams_with_zero_use": len(y["teams_with_zero_use"]), "resistance_entries_classified": res["entries"],
            "sentiment_line_in_steering_pack": "removed"}


def timeline() -> list:
    rows = [(d, f"{k}: {w}") for k, (d, w) in ANNOUNCEMENTS.items()]
    rows += [(d, f"{k}: {w}") for k, (d, w, _, _) in CHANGES.items()]
    rows += [(CS_STOP, "Leah Brennan tells her team leads not to use the assistant for customer figures"),
             (SKILL_HOOK, "Skill-file review hook enforced; no direct edit after it"),
             (ASKED, "Elena asks for the year read from the logs instead of the sentiment line"),
             (READ_DONE, "The year read: 52 weeks, seven teams, three surfaces"),
             (CHAMPIONS_READ, "The champions read the classified resistance log"),
             (STEERING, "First usage-and-override page to the steering group; the sentiment line dropped"),
             (COPPERFIELD_READ, "Copperfield's certificates read for who built them"),
             (OTD_CS_PUBLISHED, "OTD-CS published to the layer as its own concept for customer service (planned)"),
             (NEXT_READ, "Next read of adoption, with the census of Chapter 53 (planned)")]
    return [{"date": d.isoformat(), "weekday": d.strftime("%a"), "event": e} for d, e in sorted(rows)]


NARRATIVE = {
    "steering_sentiment_line": "4.1 of 5",       # the line Elena read in the December steering pack
    "read_working_days": 10,                     # Mon 10 to Fri 21 Jan 2033
    "champions": 6,                              # one in each team that uses the assistant or the queue, except customer service
    "champions_minutes_on_thursday": 30,
    "regular_rule": "used in at least 3 of the last 4 weeks",
    "override_rule_assistant": "the served figure replaced in the report, or the same question sent by another route within the hour",
    "override_rule_queue": "a draft edited or rejected by the steward",
    "script_hours": "every 24 minutes, day and night",
    "otd_cs_owner": "Leah Brennan",
    "town_hall_attendees": 140,
    "posters": 60,
    "town_hall_deck_minutes": 40,
    "tutorial_minutes": 45,
    "tutorial_group_size": "1 to 4",
    "close_working_days_before_adjustments": 5,
    "resistance_classifiers": 2,                 # Hannah and the stewards' champion, separately
    "classifier_disagreements": 3,
    "december_pack_sent": "2032-12-09",          # Thu; page 3 held the adoption line
    "december_pack_page": 3,
    "leah_rang": "2033-01-11",                   # Tue
    "scrap_rate_version_answer": "a minute",
    "mf_champion_read_week": 35,
    "walt_noticed": "October close",
    "rating_scale": "1 to 5 stars",
    "packs_after_popup_removed": 4,             # Sep, Oct, Nov and Dec steering packs carried the 4.1
    "steering_page_date": "2033-02-03",
    "decisions_for_2033": 5,
}


def narrative() -> dict:
    n = dict(NARRATIVE)
    n["read_working_days_check"] = sum(1 for i in range((READ_DONE - ASKED).days + 1) if (ASKED + dt.timedelta(days=i)).weekday() < 5)
    n["year_days_check"] = (week_start(WEEKS) + dt.timedelta(days=6) - WEEK1).days + 1
    return n


def run_chapter() -> dict:
    return {"seed": SEED, "as_of": AS_OF.isoformat(), "window": [WEEK1.isoformat(), (week_start(WEEKS) + dt.timedelta(days=6)).isoformat()],
            "year": year_measures(), "quarterly": quarterly(), "announcements": announcements(), "changes": changes(),
            "mf": mf_story(), "sentiment": sentiment(), "resistance": resistance(), "objections": objections(), "tutorials": tutorials(),
            "concepts": concepts(), "steward_queue": steward_queue(), "skill_files": skill_files(), "copperfield": copperfield(),
            "latency": LATENCY, "scoreboard": scoreboard(), "timeline": timeline(), "narrative": narrative()}


def report_markdown() -> str:
    L = ["# Adoption report (halden-kit ch54, Worked scenario)", "", f"Seed {SEED}. Window {WEEK1.isoformat()} to {(week_start(WEEKS) + dt.timedelta(days=6)).isoformat()}. No language model is called.", "",
         "| Team | Lead | Enabled | Q3 regular % | Q4 regular % | Q4 override % |", "|---|---|---|---|---|---|"]
    for r in steering_page():
        L.append(f"| {r['team']} | {r['lead']} | {r['enabled']} | {r['q3_regular_pct']} | {r['q4_regular_pct']} | {r['q4_override_pct'] if r['q4_override_pct'] is not None else 'no use'} |")
    return "\n".join(L) + "\n"


def log_csv(script: bool = False) -> str:
    L = ["team,week,week_start,enabled,users,regular,calls,overrides"]
    for x in weekly(script):
        L.append(f"{x['team']},{x['week']},{week_start(x['week']).isoformat()},{x['enabled']},{x['users']},{x['regular']},{x['calls']},{x['overrides']}")
    return "\n".join(L) + "\n"
