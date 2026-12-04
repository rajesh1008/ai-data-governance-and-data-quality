"""Chapter 21: quality incidents and remediation, from the first alert to the consumer notice.

Chapter 20 ended with HAL-MON-001 sending monitor findings to a queue and left open what happens to a quality finding
once it is raised. This module is the process Halden wrote down in December 2027 (HAL-INC-001), as code that can be
run, broken and tested:

* ``STATES`` / ``TRANSITIONS``  the incident state machine (raised, triaged, routed, quarantined, proposed, approved,
                    repaired, verified, closed; dismissed and rolled back as the two side exits) with guards
* ``Incident``      a record that refuses an illegal move, an approval without a name, a repair without a before-image,
                    a verification without an independent total, and a closure without every consumer told
* ``warehouse_graph`` / ``alert_stream`` / ``controls``  a seeded stream of monitor alerts over 120 tables in four layers
                    across the 14 business days after switch-on (22 November to 9 December 2027), and the five alert-fatigue controls applied in order
* ``queue``         a reader's day (180 minutes on the queue) as a first-in first-out simulation; alerts per reader per
                    day, hours to triage, ignored-alert rate (inputs are stated assumptions, not measurements)
* ``repair_case``   the P22 and P25 conversion default as a reversible repair: 137 candidate lines, the archive's
                    movement records, proposals, per-record approvals, a before-image, verification against an
                    independent total, a rollback after a first attempt that counted reversed movements, and a second run
* ``quality_status`` the status a concept carries in the semantic layer and what each consumer does with it
* ``inject_*``      three failure injections (no-before-image, humans-only-notice, no-ordering)

Halden is a Worked scenario. Every number comes from code with a fixed seed. No language model is called.
"""
from __future__ import annotations

import datetime as dt
import functools
import hashlib
import json
import random
from collections import Counter, defaultdict

from . import profiling as pf
from . import quality_contract as qc
from . import readiness as rd

SEED = 20261049
FINDING_RAISED = dt.date(2027, 11, 8)       # Mon: the register re-run finds DQS-A5-07 in breach; A5 paused
MONITORS_ON = pf.SWITCHED_ON                # Mon 22 Nov
WALKTHROUGH = dt.date(2027, 11, 30)         # Tue: Elena, Ravi and Hannah ask where the 8 November finding is
PROCEDURE_DRAFTED = dt.date(2027, 12, 3)   # Fri: Hannah's one-page procedure, used on 6 December
STANDARD_SIGNED = dt.date(2027, 12, 17)     # Fri: HAL-INC-001 signed, after the alert replay
QUARANTINE_DAY = dt.date(2027, 12, 6)       # Mon: incident opened in the log, lines quarantined, first repair, rollback
SECOND_REPAIR = dt.date(2027, 12, 7)        # Tue: corrected script, changed proposals re-approved, verified
CLOSED = dt.date(2027, 12, 9)               # Thu: notice acknowledged, quarantine released, A5 resumed
STANDARD_ID = "HAL-INC-001"
INCIDENT_ID = "INC-0001"
STAMP = lambda d, hh, mm: dt.datetime.combine(d, dt.time(hh, mm))  # noqa: E731

# ---------------------------------------------------------------------------
# The state machine
# ---------------------------------------------------------------------------
STATES = ("raised", "triaged", "routed", "quarantined", "proposed", "approved", "repaired", "verified", "closed",
          "dismissed", "rolled_back")
TRANSITIONS = {
    "raised": ("triaged",),
    "triaged": ("routed", "dismissed"),
    "routed": ("quarantined", "proposed"),          # proposed directly only when the record says why nothing is held
    "quarantined": ("proposed",),
    "proposed": ("approved",),
    "approved": ("repaired",),
    "repaired": ("verified", "rolled_back"),
    "rolled_back": ("proposed",),
    "verified": ("closed", "rolled_back"),
    "closed": ("routed",),                           # a reopened incident goes back to routing
    "dismissed": (),
}
TERMINAL = ("dismissed",)
LIVE_HOLD = ("quarantined", "proposed", "approved", "repaired", "rolled_back")   # states in which a quarantine is in force


class IncidentError(Exception):
    pass


class Incident:
    """One incident record. Every move is checked against TRANSITIONS and the guard for its target state."""

    def __init__(self, iid: str, subject: str, raised: dt.datetime, raised_by: str):
        self.iid, self.subject = iid, subject
        self.state = "raised"
        self.history: list[dict] = [{"state": "raised", "at": raised, "by": raised_by}]
        self.owner = None
        self.reader = None
        self.hold: set[str] = set()
        self.proposals: dict[str, dict] = {}
        self.approvals: dict[str, dict] = {}
        self.before_image: dict[str, object] | None = None
        self.before_hash: str | None = None
        self.verification: dict | None = None
        self.notified: set[str] = set()
        self.consumers: set[str] = set()
        self.no_hold_reason: str | None = None

    # -- guards ---------------------------------------------------------------
    def _guard(self, to: str, ev: dict) -> None:
        if to == "triaged" and not ev.get("reader"):
            raise IncidentError("triage needs the day's reader named")
        if to == "routed":
            if not ev.get("owner"):
                raise IncidentError("routing needs the decision owner named")
            if not ev.get("consumers"):
                raise IncidentError("routing needs the list of consumers from the register and lineage")
        if to == "dismissed" and not ev.get("reason"):
            raise IncidentError("a dismissal needs a reason")
        if to == "quarantined" and not ev.get("hold"):
            raise IncidentError("a quarantine names the records it holds")
        if to == "proposed" and self.state == "routed" and not ev.get("no_hold_reason"):
            raise IncidentError("proposing from routed without a quarantine needs the reason nothing is held")
        if to == "proposed" and not ev.get("proposals"):
            raise IncidentError("a proposal names the records and their proposed values")
        if to == "approved":
            ap = ev.get("approvals") or {}
            missing = [k for k, p in self.proposals.items() if not self._approved(k, p, ap)]
            if missing:
                raise IncidentError(f"{len(missing)} proposals lack a named approval for the exact proposal")
        if to == "repaired" and ev.get("before_image") is None:
            raise IncidentError("a repair carries a before-image")
        if to == "verified":
            v = ev.get("verification") or {}
            if not v.get("independent_total_matches"):
                raise IncidentError("verification needs an independent total that matches")
        if to == "closed":
            missing = sorted(self.consumers - set(ev.get("notified", ())) - self.notified)
            if missing:
                raise IncidentError(f"consumers not told: {', '.join(missing)}")
            if self.hold and not ev.get("released"):
                raise IncidentError("closing leaves a quarantine in force")

    @staticmethod
    def _approved(key, proposal, approvals) -> bool:
        a = approvals.get(key)
        return bool(a and a.get("by") and a.get("proposal_hash") == proposal["hash"])

    # -- the move ---------------------------------------------------------------
    def move(self, to: str, at: dt.datetime, by: str, **ev) -> "Incident":
        if to not in TRANSITIONS.get(self.state, ()):
            raise IncidentError(f"{self.state} to {to} is not a legal move")
        self._guard(to, ev)
        if to == "triaged":
            self.reader = ev["reader"]
        elif to == "routed":
            self.owner, self.consumers = ev["owner"], set(ev["consumers"])
        elif to == "quarantined":
            self.hold = set(ev["hold"])
        elif to == "proposed":
            self.no_hold_reason = ev.get("no_hold_reason")
            self.proposals = dict(ev["proposals"])
            self.approvals = {}
        elif to == "approved":
            self.approvals = {k: dict(v) for k, v in ev["approvals"].items() if k in self.proposals}
        elif to == "repaired":
            self.before_image = dict(ev["before_image"])
            self.before_hash = image_hash(self.before_image)
        elif to == "verified":
            self.verification = dict(ev["verification"])
        elif to == "rolled_back":
            if ev.get("restored_hash") != self.before_hash:
                raise IncidentError("rollback must restore the before-image exactly (hash differs)")
        elif to == "closed":
            self.notified |= set(ev.get("notified", ()))
            if ev.get("released"):
                self.hold = set()
        self.state = to
        self.history.append({"state": to, "at": at, "by": by, **{k: v for k, v in ev.items()
                                                                  if k in ("reason", "reader", "owner", "note")}})
        return self


def image_hash(image: dict) -> str:
    return hashlib.sha256(json.dumps(sorted((k, str(v)) for k, v in image.items())).encode()).hexdigest()[:16]


def proposal_hash(line: str, old, new, evidence: str) -> str:
    return hashlib.sha256(f"{line}|{old}|{new}|{evidence}".encode()).hexdigest()[:12]


def legal_paths() -> dict:
    """The machine as data: moves per state, entry states, and the one loop (rollback)."""
    return {"states": list(STATES), "transitions": {k: list(v) for k, v in TRANSITIONS.items()},
            "moves": sum(len(v) for v in TRANSITIONS.values()),
            "unreachable": sorted(set(STATES) - {t for v in TRANSITIONS.values() for t in v} - {"raised"})}


# ---------------------------------------------------------------------------
# Alert volume: a stream, five controls, a reader's queue
# ---------------------------------------------------------------------------
LAYERS = (("src", 60), ("stg", 100), ("mart", 140), ("rpt", 60))     # 360 tables
TABLES = 360
METRICS3 = pf.METRICS[:7]   # the seven metric monitors of HAL-MON-001
DAYS = 14                  # Mon 22 Nov to Thu 9 Dec 2027
NOISE_P = 0.0012           # a monitor's chance of a false alarm on a table-metric-day
ROOT_FAULTS = 21
PLANNED_CHANGES = 2
PLANNED_TABLES = 30
PROPAGATE_P = 0.6
READ_MINUTES = 180          # assumption: three hours a day on the queue
MIN_RAW = 6.0               # assumption: minutes to open, locate and judge one raw alert
MIN_NOTICE = 8.0            # assumption: a grouped notice without a root-cause hint
MIN_HINT = 5.0              # assumption: the same notice with a hint, evidence and an owner on it
IGNORED_AFTER_DAYS = 2
READER_LIMIT_PER_DAY = 60   # the Chapter 30 load limit for a steward's day


@functools.lru_cache(maxsize=4)
def warehouse_graph(tables: int = TABLES, seed: int = SEED) -> dict:
    rnd = random.Random(seed)
    scale = tables / TABLES
    names, layer_of, parents = [], {}, defaultdict(list)
    for lay, n in LAYERS:
        for i in range(max(2, round(n * scale))):
            nm = f"{lay}_{i:03d}"
            names.append(nm)
            layer_of[nm] = lay
    layers = [[n for n in names if layer_of[n] == lay] for lay, _ in LAYERS]
    for k in range(1, len(layers)):
        for t in layers[k]:
            for p in rnd.sample(layers[k - 1], rnd.randint(1, min(3, len(layers[k - 1])))):
                parents[t].append(p)
    children = defaultdict(list)
    for t, ps in parents.items():
        for p in ps:
            children[p].append(t)
    return {"tables": names, "layer": layer_of, "parents": dict(parents), "children": dict(children)}


def descendants(g: dict, t: str) -> set[str]:
    out, stack = set(), [t]
    while stack:
        for c in g["children"].get(stack.pop(), ()):
            if c not in out:
                out.add(c)
                stack.append(c)
    return out


def ancestors(g: dict, t: str) -> set[str]:
    out, stack = set(), [t]
    while stack:
        for p in g["parents"].get(stack.pop(), ()):
            if p not in out:
                out.add(p)
                stack.append(p)
    return out


@functools.lru_cache(maxsize=4)
def alert_stream(tables: int = TABLES, days: int = DAYS, roots: int = ROOT_FAULTS, planned: int = PLANNED_CHANGES,
                 seed: int = SEED) -> dict:
    """Monitor alerts by day. Each alert: day, table, metric, cause ('fault', 'downstream', 'planned', 'noise'), root
    (the fault or change that caused it, or None for noise)."""
    g = warehouse_graph(tables)
    rnd = random.Random(seed + 7)
    alerts, events = [], []
    upstream_pool = [t for t in g["tables"] if g["layer"][t] in ("src", "stg")]
    chosen = []
    for k in range(roots):
        if chosen and k >= roots - min(4, roots // 3 + 1):   # the last faults recur on a table that failed earlier
            chosen.append((chosen[rnd.randrange(len(chosen))][0],))
        else:
            chosen.append((rnd.choice(upstream_pool),))
    for k, (t,) in enumerate(chosen):
        start = rnd.randrange(0, days - 1)
        dur = rnd.choice((1, 1, 2, 2, 3))
        root = f"F{k + 1:02d}"
        kids = sorted(descendants(g, t))
        hit = {c: [m for m in METRICS3 if rnd.random() < 0.3] or [METRICS3[0]] for c in kids if rnd.random() < PROPAGATE_P}
        events.append({"id": root, "kind": "fault", "table": t, "start": start, "days": dur, "downstream": len(hit)})
        for d in range(start, min(days, start + dur)):
            for m in rnd.sample(METRICS3, rnd.randint(1, 3)):
                alerts.append({"day": d, "table": t, "metric": m, "cause": "fault", "root": root})
            for c, ms in hit.items():
                for m in ms:
                    alerts.append({"day": d, "table": c, "metric": m, "cause": "downstream", "root": root})
    for k in range(planned):
        day = rnd.randrange(2, days - 2)
        sel = rnd.sample(g["tables"], min(PLANNED_TABLES, len(g["tables"]) // 3))
        events.append({"id": f"P{k + 1:02d}", "kind": "planned", "table": None, "start": day, "days": 1, "downstream": len(sel)})
        for t in sel:
            for m in rnd.sample(METRICS3, 3):
                alerts.append({"day": day, "table": t, "metric": m, "cause": "planned", "root": f"P{k + 1:02d}"})
    for d in range(days):
        for t in g["tables"]:
            for m in METRICS3:
                if rnd.random() < NOISE_P:
                    alerts.append({"day": d, "table": t, "metric": m, "cause": "noise", "root": None})
    alerts.sort(key=lambda a: (a["day"], a["table"], a["metric"]))
    return {"alerts": alerts, "events": events, "days": days, "tables": len(g["tables"])}


CONTROL_ORDER = ("suppress planned changes", "order checks by lineage", "merge repeats of an open incident",
                 "group by table and day")


def _suppress_planned(alerts, g):
    return [a for a in alerts if a["cause"] != "planned"]


def _order_by_lineage(alerts, g):
    firing = defaultdict(set)
    for a in alerts:
        firing[a["day"]].add(a["table"])
    return [a for a in alerts if not (ancestors(g, a["table"]) & firing[a["day"]])]   # an ancestor alerts today: a consequence


def _merge_repeats(alerts, g):
    seen, kept = set(), []
    for a in alerts:   # sorted by day; a table-metric still alerting from the day before is the same incident
        seen.add((a["day"], a["table"], a["metric"]))
        if (a["day"] - 1, a["table"], a["metric"]) in seen:
            continue
        kept.append(a)
    return kept


_STEPS = {"suppress planned changes": _suppress_planned, "order checks by lineage": _order_by_lineage,
          "merge repeats of an open incident": _merge_repeats}


def apply_controls(stream: dict, controls: tuple[str, ...] = CONTROL_ORDER, tables: int = TABLES) -> list[dict]:
    """Notifications left after the controls, applied in the order given. Each: day, table, alerts, metrics, causes."""
    g = warehouse_graph(tables)
    alerts = [dict(a) for a in stream["alerts"]]
    for c in controls:
        if c in _STEPS:
            alerts = _STEPS[c](alerts, g)
    notes = []
    if "group by table and day" in controls:
        groups = defaultdict(list)
        for a in alerts:
            groups[(a["day"], a["table"])].append(a)
        for (d, t), xs in sorted(groups.items()):
            notes.append({"day": d, "table": t, "alerts": len(xs), "metrics": sorted({x["metric"] for x in xs}),
                          "causes": sorted({x["cause"] for x in xs}), "downstream_tables": len(descendants(g, t))})
    else:
        for a in alerts:
            notes.append({"day": a["day"], "table": a["table"], "alerts": 1, "metrics": [a["metric"]],
                          "causes": [a["cause"]], "downstream_tables": len(descendants(g, a["table"]))})
    return notes


def queue(notes: list[dict], days: int = DAYS, minutes_each: float = MIN_RAW, read_minutes: int = READ_MINUTES) -> dict:
    """One reader a day, first in first out. Returns alerts per reader-day, hours to triage and the ignored rate."""
    by_day = defaultdict(list)
    for n in notes:
        by_day[n["day"]].append(n)
    backlog, waits, ignored, opened, left = [], [], 0, 0, 0
    per_day = []
    for d in range(days + 60):          # run on after the window until the queue is empty
        backlog += [(d, n) for n in by_day.get(d, ())]
        if d < days:
            per_day.append(len(by_day.get(d, ())))
        used, rest = 0.0, []
        for (arr, n) in backlog:
            if used + minutes_each <= read_minutes:
                waits.append((d - arr) * 8 + 1 + used / 60)        # eight working hours a day; reading starts at 09:00
                used += minutes_each
                opened += 1
                if d - arr >= IGNORED_AFTER_DAYS:
                    ignored += 1
            else:
                rest.append((arr, n))
        backlog = rest
        if not backlog and d >= days:
            break
    left = len(backlog)
    ws = sorted(waits)
    return {"notifications": len(notes), "per_reader_day": round(len(notes) / days, 1), "busiest_day": max(per_day) if per_day else 0,
            "days_over_limit": sum(1 for x in per_day if x > READER_LIMIT_PER_DAY),
            "hours_to_triage_median": round(ws[len(ws) // 2], 1) if ws else 0.0,
            "hours_to_triage_p90": round(ws[int(len(ws) * 0.9)], 1) if ws else 0.0,
            "ignored": ignored, "ignored_pct": round(100 * ignored / max(1, len(notes)), 1), "unread_at_end": left}


def stages(tables: int = TABLES) -> dict:
    """Alerts after each control, cumulative, and the reader's queue after the last (Figure 21.3)."""
    s = alert_stream(tables)
    rows = [{"stage": "raw alerts", "notifications": len(s["alerts"])}]
    for i in range(1, len(CONTROL_ORDER) + 1):
        notes = apply_controls(s, CONTROL_ORDER[:i], tables)
        rows.append({"stage": CONTROL_ORDER[i - 1], "notifications": len(notes)})
    before = queue(apply_controls(s, (), tables), minutes_each=MIN_RAW)
    after = queue(apply_controls(s, CONTROL_ORDER, tables), minutes_each=MIN_HINT)
    nohint = queue(apply_controls(s, CONTROL_ORDER, tables), minutes_each=MIN_NOTICE)
    causes = Counter(a["cause"] for a in s["alerts"])
    notes_after = apply_controls(s, CONTROL_ORDER, tables)
    roots_total = len([e for e in s["events"]])
    root_alerts_kept = sum(1 for n in notes_after if "fault" in n["causes"])
    return {"stream": {"days": s["days"], "tables": s["tables"], "alerts": len(s["alerts"]), "by_cause": dict(causes),
                       "root_faults": ROOT_FAULTS, "planned_changes": PLANNED_CHANGES, "events": s["events"]},
            "stages": rows, "before": before, "after": after, "after_without_hints": nohint,
            "notifications_with_a_fault_at_the_root": root_alerts_kept,
            "assumptions": {"read_minutes_per_day": READ_MINUTES, "minutes_per_raw_alert": MIN_RAW,
                            "minutes_per_notice_without_hint": MIN_NOTICE, "minutes_per_notice_with_hint": MIN_HINT,
                            "ignored_after_working_days": IGNORED_AFTER_DAYS, "reader_limit_per_day": READER_LIMIT_PER_DAY}}


def repeat_incidents(stream: dict | None = None) -> dict:
    s = stream or alert_stream()
    faults = [e for e in s["events"] if e["kind"] == "fault"]
    c = Counter(e["table"] for e in faults)
    return {"root_faults": len(faults), "tables_hit": len(c), "repeat_incidents": sum(v - 1 for v in c.values()),
            "tables_with_repeat": sorted(t for t, v in c.items() if v > 1)}


def missed_by_ordering() -> dict:
    """What ordering can cost: an alert on a table that had its own fault, dropped because an ancestor was alerting
    the same day. Counted against the stream's own record of causes."""
    s = alert_stream()
    before = apply_controls(s, CONTROL_ORDER[:1])
    after = apply_controls(s, CONTROL_ORDER[:2], TABLES)
    g = warehouse_graph()
    firing = defaultdict(set)
    for a in s["alerts"]:
        if a["cause"] != "planned":
            firing[a["day"]].add(a["table"])
    hidden = [a for a in s["alerts"] if a["cause"] == "fault" and ancestors(g, a["table"]) & firing[a["day"]]]
    notified = {a["root"] for a in s["alerts"] if a["cause"] == "fault"} - {a["root"] for a in hidden}
    ev = [e["id"] for e in s["events"] if e["kind"] == "fault"]
    hidden_roots = sorted({a["root"] for a in hidden})
    return {"root_faults": len(ev), "fault_alerts_hidden_behind_an_upstream_alert": len(hidden),
            "root_faults_with_a_hidden_alert": hidden_roots,
            "root_faults_never_hidden": len(ev) - len(hidden_roots), "notices_before_ordering": len(before),
            "notices_after_ordering": len(after)}


def blind_spot() -> dict:
    """Ordering by lineage hides a second fault behind the first for as long as the first is firing. Two faults, one
    on a source table and one on a staging table it feeds, are raised on day 0; the source recovers after day 0."""
    g = warehouse_graph()
    t = next(t for t in g["tables"] if t.startswith("stg_") and g["parents"].get(t))
    p = g["parents"][t][0]
    hand = {"alerts": [{"day": 0, "table": p, "metric": "row_count", "cause": "fault", "root": "A"},
                       {"day": 0, "table": t, "metric": "null_share", "cause": "fault", "root": "B"},
                       {"day": 1, "table": t, "metric": "null_share", "cause": "fault", "root": "B"},
                       {"day": 2, "table": t, "metric": "null_share", "cause": "fault", "root": "B"}], "events": [], "days": 3}
    notes = apply_controls(hand)
    return {"upstream": p, "downstream": t, "notices": [{"day": n["day"], "table": n["table"]} for n in notes],
            "second_fault_hidden_on_day_0": all(n["table"] != t for n in notes if n["day"] == 0),
            "second_fault_visible_from_day": min((n["day"] for n in notes if n["table"] == t), default=None)}


COPPERFIELD_TABLES = 150


def copperfield() -> dict:
    """Copperfield Dairy: one analyst, a budget of five notices a day, anything over goes to a Friday digest."""
    s = alert_stream(COPPERFIELD_TABLES, 20, 18, 2, SEED + 5)
    raw = len(s["alerts"])
    notes = apply_controls(s, CONTROL_ORDER, COPPERFIELD_TABLES)
    per_day = Counter(n["day"] for n in notes)
    over = sum(max(0, v - 5) for v in per_day.values())
    return {"by": "Marta Kowalczyk", "tables": s["tables"], "raw_alerts": raw, "raw_per_day": round(raw / 20, 1),
            "notifications": len(notes), "per_day": round(len(notes) / 20, 1), "busiest_day": max(per_day.values()) if per_day else 0,
            "over_budget_to_digest": over, "budget": "five notices a day; the rest to a Friday digest",
            "time": "twenty minutes a day on the queue"}


# ---------------------------------------------------------------------------
# The repair case: P22 and P25 last-movement dates
# ---------------------------------------------------------------------------
REVERSED_SHARE = 0.08           # lines whose archive holds a later movement that was reversed
MOVEMENT_TYPES = ("receipt", "issue", "transfer")
TEAM_APPROVER = "Teresa Lund"
OWNER = "Walt Brubaker"
CONSUMERS = ("reserve review (Manufacturing Finance)", "A5 excess-and-obsolete reviewer", "data assistant (semantic layer)",
             "BI copilot (direct queries)")


@functools.lru_cache(maxsize=1)
def candidates() -> tuple[dict, ...]:
    """Lines at P22 and P25 whose last-movement date is the conversion date: the set the monitor and DQS-A5-07 see."""
    return tuple(x for x in qc.stock_lines() if x["plant"] in qc.CONVERTED_PLANTS and x["recorded_last"] == qc.CONVERSION_DEFAULT)


@functools.lru_cache(maxsize=1)
def archive() -> dict:
    """The old instances' movement records for the candidate lines: 1 to 4 records each, posted dates; the latest
    posted record is the true last movement unless a later record was reversed."""
    rnd = random.Random(SEED + 11)
    out = {}
    for x in candidates():
        recs = [{"date": x["true_last"], "type": rnd.choice(MOVEMENT_TYPES), "reversed": False}]
        for _ in range(rnd.randint(0, 3)):
            recs.append({"date": x["true_last"] - dt.timedelta(days=rnd.randint(5, 400)), "type": rnd.choice(MOVEMENT_TYPES),
                         "reversed": False})
        if rnd.random() < REVERSED_SHARE:
            later = min(qc.CONVERSION_DEFAULT - dt.timedelta(days=1), x["true_last"] + dt.timedelta(days=rnd.randint(60, 220)))
            if later > x["true_last"]:
                recs.append({"date": later, "type": rnd.choice(MOVEMENT_TYPES), "reversed": True})
        out[x["line"]] = recs
    return out


def _latest(recs, skip_reversed: bool) -> dt.date:
    return max(r["date"] for r in recs if not (skip_reversed and r["reversed"]))


def is_idle(d: dt.date) -> bool:
    return (rd.REGISTER_DAY - d).days > qc.IDLE_DAYS


def proposals(attempt: int) -> dict:
    """Proposed corrections per line. Attempt 1 took the latest posted movement; attempt 2 skips reversed ones."""
    out = {}
    arc = archive()
    for x in candidates():
        new = _latest(arc[x["line"]], skip_reversed=(attempt == 2))
        ev = f"archive {x['line']} n={len(arc[x['line']])}"
        out[x["line"]] = {"old": x["recorded_last"], "new": new, "evidence": ev,
                          "hash": proposal_hash(x["line"], x["recorded_last"].isoformat(), new.isoformat(), ev)}
    return out


def table_state(overrides: dict | None = None) -> dict:
    """last_movement_date for every P22 and P25 line as the warehouse holds it (a dict line to date)."""
    cur = {x["line"]: x["recorded_last"] for x in qc.stock_lines() if x["plant"] in qc.CONVERTED_PLANTS}
    if overrides:
        cur.update(overrides)
    return cur


def idle_total(state: dict) -> dict:
    """Idle lines (more than 365 days at the register day) across all plants, with the P22 and P25 dates as given."""
    lines = qc.stock_lines()
    n = value = 0
    for x in lines:
        d = state.get(x["line"], x["recorded_last"])
        if is_idle(d):
            n += 1
            value += x["value_usd"]
    return {"idle_lines": n, "idle_value_usd": round(value, 2)}


def independent_total() -> dict:
    """The archived instances' own stock-ageing report, produced by a different path from the repair script."""
    return idle_total({x["line"]: x["true_last"] for x in qc.stock_lines()})


def defaulted_share(state: dict) -> dict:
    lines = qc.stock_lines()
    total = sum(x["value_usd"] for x in lines)
    dv = sum(x["value_usd"] for x in lines if state.get(x["line"], x["recorded_last"]) == qc.CONVERSION_DEFAULT
             and x["plant"] in qc.CONVERTED_PLANTS)
    return {"lines": sum(1 for x in lines if x["plant"] in qc.CONVERTED_PLANTS
                         and state.get(x["line"], x["recorded_last"]) == qc.CONVERSION_DEFAULT),
            "value_pct": round(100 * dv / total, 1)}


def verify(state: dict, sample: int = 30) -> dict:
    """Three checks: nothing left at the default; idle count and value equal the independent ageing report; a keyed
    sample of lines compared with the archive by hand."""
    ind = independent_total()
    got = idle_total(state)
    rnd = random.Random(SEED + 13)
    keys = sorted(proposals(2))
    pick = rnd.sample(keys, sample)
    true = {x["line"]: x["true_last"] for x in candidates()}
    sample_ok = sum(1 for k in pick if state.get(k) == true[k])
    left = defaulted_share(state)
    return {"left_at_default": left["lines"], "defaulted_value_pct": left["value_pct"],
            "idle_lines": got["idle_lines"], "idle_lines_independent": ind["idle_lines"],
            "idle_value_usd": got["idle_value_usd"], "idle_value_independent_usd": ind["idle_value_usd"],
            "sample": sample, "sample_matches": sample_ok,
            "independent_total_matches": got == ind, "all_checks_pass": got == ind and left["lines"] == 0}


def repair_case() -> dict:
    """The incident from the 8 November finding to closure on 9 December 2027 (kit-generated timeline)."""
    cands = candidates()
    lines = [x["line"] for x in cands]
    p1, p2 = proposals(1), proposals(2)
    changed = sorted(k for k in p1 if p1[k]["hash"] != p2[k]["hash"])
    pre = table_state()
    before_image = {k: pre[k] for k in lines}
    inc = Incident(INCIDENT_ID, "last_movement_date at P22 and P25 carries the conversion default", STAMP(FINDING_RAISED, 9, 15), "register re-run")
    inc.move("triaged", STAMP(QUARANTINE_DAY, 8, 40), "Hannah Voss", reader="Tomás Ortega",
             note="opened in the log on 6 December from the 8 November emails")
    inc.move("routed", STAMP(QUARANTINE_DAY, 8, 50), "Hannah Voss", owner=OWNER, consumers=CONSUMERS)
    inc.move("quarantined", STAMP(QUARANTINE_DAY, 9, 0), "Tomás Ortega", hold=lines)
    inc.move("proposed", STAMP(QUARANTINE_DAY, 11, 30), "Tomás Ortega", proposals=p1)
    ap1 = {k: {"by": TEAM_APPROVER, "proposal_hash": v["hash"], "at": STAMP(QUARANTINE_DAY, 13, 55)} for k, v in p1.items()}
    inc.move("approved", STAMP(QUARANTINE_DAY, 14, 0), TEAM_APPROVER, approvals=ap1)
    after1 = dict(pre)
    after1.update({k: p1[k]["new"] for k in lines})
    inc.move("repaired", STAMP(QUARANTINE_DAY, 14, 10), "Tomás Ortega", before_image=before_image)
    v1 = verify(after1)
    restored = dict(after1)
    restored.update(inc.before_image)
    inc.move("rolled_back", STAMP(QUARANTINE_DAY, 16, 45), "Tomás Ortega", restored_hash=image_hash({k: restored[k] for k in lines}),
             note="independent idle total did not match")
    inc.move("proposed", STAMP(SECOND_REPAIR, 9, 30), "Tomás Ortega", proposals=p2)
    ap2 = {k: ({"by": TEAM_APPROVER, "proposal_hash": v["hash"], "at": STAMP(SECOND_REPAIR, 11, 40)} if k in changed
               else ap1[k]) for k, v in p2.items()}
    # the first run's approvals stand for proposals whose hash did not change
    ap2 = {k: a for k, a in ap2.items() if a["proposal_hash"] == p2[k]["hash"]}
    inc.move("approved", STAMP(SECOND_REPAIR, 11, 50), TEAM_APPROVER, approvals=ap2)
    after2 = dict(pre)
    after2.update({k: p2[k]["new"] for k in lines})
    inc.move("repaired", STAMP(SECOND_REPAIR, 15, 20), "Tomás Ortega", before_image=before_image)
    v2 = verify(after2)
    inc.move("verified", STAMP(SECOND_REPAIR, 16, 0), "Teresa Lund", verification=v2)
    inc.move("closed", STAMP(CLOSED, 10, 0), "Hannah Voss", notified=CONSUMERS, released=True)
    first = idle_total(after1)
    flips = [k for k in lines if is_idle(p2[k]["new"]) and not is_idle(p1[k]["new"])]
    reasons = Counter(p1[k]["new"] > p2[k]["new"] for k in lines)
    t = [(h["state"], h["at"]) for h in inc.history]
    mins = lambda a, b: int((b - a).total_seconds() // 60)  # noqa: E731
    return {"incident": INCIDENT_ID, "subject": inc.subject, "candidate_lines": len(lines),
            "value_usd": round(sum(x["value_usd"] for x in cands), 2),
            "plants": {p: sum(1 for x in cands if x["plant"] == p) for p in qc.CONVERTED_PLANTS},
            "archive_records": sum(len(v) for v in archive().values()), "lines_with_reversed_movement": sum(1 for v in archive().values() if any(r["reversed"] for r in v)),
            "first_attempt": {"proposals": len(p1), "approvals": len(ap1), "idle_after": first["idle_lines"],
                              "idle_expected": independent_total()["idle_lines"], "lines_wrong": len(changed),
                              "idle_lines_lost": len(flips), "verification": v1},
            "rollback": {"restored_lines": len(lines), "hash_matches": image_hash({k: restored[k] for k in lines}) == inc.before_hash,
                         "table_equals_pre_repair": all(restored[k] == pre[k] for k in lines)},
            "second_attempt": {"proposals": len(p2), "reapproved": len(changed), "approvals_carried_over": len(p2) - len(changed),
                               "verification": v2},
            "before": {"defaulted": defaulted_share(pre), "idle": idle_total(pre), "independent": independent_total()},
            "after": {"defaulted": defaulted_share(after2), "idle": idle_total(after2)},
            "approval_minutes": {"first_run": mins(STAMP(QUARANTINE_DAY, 11, 30), STAMP(QUARANTINE_DAY, 13, 55)),
                                 "changed_only": mins(STAMP(SECOND_REPAIR, 11, 20), STAMP(SECOND_REPAIR, 11, 50))},
            "timeline": [{"state": k, "at": v.isoformat(sep=" ", timespec="minutes")} for k, v in t],
            "days": {"raised_to_triaged": (QUARANTINE_DAY - FINDING_RAISED).days, "triaged_to_closed": (CLOSED - QUARANTINE_DAY).days,
                     "raised_to_closed": (CLOSED - FINDING_RAISED).days},
            "states_visited": [s["state"] for s in inc.history], "hold_after_close": len(inc.hold), "final_state": inc.state,
            "unaffected_lines_at_other_plants": sum(1 for x in qc.stock_lines() if x["plant"] not in qc.CONVERTED_PLANTS
                                                    and x["recorded_last"] == qc.CONVERSION_DEFAULT)}


def blast_radius(graph) -> dict:
    """Who reads last_movement_date: lineage says no parsed edge carries the column; the register says A5; direct
    queries are invisible to both."""
    tab = {(e.source, e.target) for e in graph.edges if e.level == "table"}
    down, front = set(), {"wh_inv_snapshot_daily"}
    while front:
        nxt = {t for (s, t) in tab if s in front} - down
        down |= nxt
        front = nxt
    colcarry = [e for e in graph.edges if e.level == "column" and e.source.endswith(".last_movement_date")]
    readers = sorted({f.wid for f in rd.FIELDS if f.field.endswith("last_movement_date")})
    return {"downstream_tables": sorted(down), "parsed_column_edges_carrying_the_field": len(colcarry),
            "register_readers": readers, "direct_query_readers": "not visible to lineage or the register"}


# ---------------------------------------------------------------------------
# The consumer notice and the quality status
# ---------------------------------------------------------------------------
STATUS_VALUES = ("ok", "caveat", "quarantined")
STATUS_RULES = {"ok": "answer normally", "caveat": "answer and state the open incident in one line",
                "quarantined": "decline for the held records and say why; use the rest"}
CONSUMER_TABLE = (   # (consumer, reads quality status, how it is told)
    ("reserve review (Manufacturing Finance)", False, "email and page-14 note to Walt and Teresa"),
    ("A5 excess-and-obsolete reviewer", True, "status gate on the concept at 07:00; paused until ok"),
    ("data assistant (semantic layer)", True, "status field on the concept; declines or caveats per the rule"),
    ("BI copilot (direct queries)", False, "no field to read: notice to the vendor's configuration owner and a table comment"),
)


def notice_window() -> dict:
    """Which consumers a status field reaches. Two of four read it; the others are told by name."""
    held = {x["line"] for x in candidates()}
    rest = [x for x in qc.stock_lines() if x["plant"] in qc.CONVERTED_PLANTS and x["line"] not in held]
    return {"consumers": len(CONSUMER_TABLE), "consumers_reading_status": sum(1 for c in CONSUMER_TABLE if c[1]),
            "told_by_name_only": [c[0] for c in CONSUMER_TABLE if not c[1]],
            "held_lines": len(candidates()), "held_value_usd": round(sum(x["value_usd"] for x in candidates()), 2),
            "other_lines_at_the_plants": len(rest), "idle_among_the_other_lines": sum(1 for x in rest if is_idle(x["recorded_last"]))}


def a5_resume_run(status_gate: bool) -> dict:
    """On Monday 6 December at 15:00 A5 is run on demand. Walt's team was emailed 'repaired' at 14:15 and lifted the
    pause by hand; the first attempt's dates are live until the rollback at 16:45. Without the status gate A5 runs and
    reads them; with the gate it declines, because 137 lines are quarantined."""
    r = repair_case()
    p1 = proposals(1)
    wrong = {k: p1[k]["new"] for k in p1}
    if status_gate:
        return {"ran": False, "reason": "status quarantined for 137 lines; gate declined", "idle_lines_seen": None}
    st = table_state(wrong)
    got = idle_total(st)
    ind = independent_total()
    return {"ran": True, "idle_lines_seen": got["idle_lines"], "idle_lines_true": ind["idle_lines"],
            "idle_value_seen_usd": got["idle_value_usd"], "idle_value_true_usd": ind["idle_value_usd"],
            "reserve_basis_short_usd": round(ind["idle_value_usd"] - got["idle_value_usd"], 2),
            "lines_mis_aged": r["first_attempt"]["lines_wrong"]}


# ---------------------------------------------------------------------------
# HAL-INC-001
# ---------------------------------------------------------------------------
STANDARD = (
    ("I1", "Every finding gets an incident record, a reader and an owner within one business day.", "The record opens when a finding is raised, not when somebody remembers it. The day's reader triages; routing names the decision's owner and the consumers from the register and lineage."),
    ("I2", "Quarantine is per record, and it flips the quality status the same hour.", "Hold the lines the finding names, not the table; quarantine is a state of the incident, and agents read it from the concept's quality status."),
    ("I3", "A repair is a proposal, approved per record, with a before-image.", "The steward approves each proposal against its evidence; an approval binds to the exact proposal; no bulk approval; the before-image is stored before the first write."),
    ("I4", "Verify against a total the repair did not produce.", "An independent count, report or sample; if it does not match, roll back to the before-image and propose again."),
    ("I5", "Consumers are told, people and agents, before the incident closes.", "Closure needs every consumer on the routing list told; agents through the status field, others by named notice."),
    ("I6", "Alerts are notices: anatomy, order, grouping, suppression with an expiry.", "A notice says what, where, evidence and who owns the check; checks run in lineage order; one notice per table per day; silences carry an end date."),
    ("I7", "Measure the queue.", "Notices per reader per day, hours to triage, ignored-notice rate and repeat incidents, reviewed monthly; a day over 60 notices is a finding against the programme."),
)


def standard() -> dict:
    return {"id": STANDARD_ID, "signed": STANDARD_SIGNED.isoformat(), "signed_by": ["Elena Vasquez", "Ravi Sundaram", "Walt Brubaker"],
            "clauses": [{"id": a, "rule": b, "detail": c} for a, b, c in STANDARD]}


def standard_markdown() -> str:
    s = standard()
    r = repair_case()
    out = [f"# {s['id']}: Quality incidents and remediation", "",
           f"Signed {s['signed']} by {', '.join(s['signed_by'])}. Worked scenario; halden-kit v0.1.0.", ""]
    for c in s["clauses"]:
        out.append(f"- **{c['id']}. {c['rule']}** {c['detail']}")
    out += ["", "## States", "", " -> ".join(["raised", "triaged", "routed", "quarantined", "proposed", "approved", "repaired", "verified", "closed"]),
            "", "Side exits: dismissed (from triaged, with a reason); rolled back (from repaired or verified, to proposed).", "",
            f"## First use: {r['incident']}", "",
            f"{r['candidate_lines']} lines quarantined; first attempt rolled back; second attempt verified; closed {CLOSED.isoformat()}.", ""]
    return "\n".join(out)


def transitions_csv() -> str:
    lines = ["from,to"]
    for a, ts in TRANSITIONS.items():
        for b in ts:
            lines.append(f"{a},{b}")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Failure injections
# ---------------------------------------------------------------------------
def inject_no_before_image() -> dict:
    """Run the repair keyed on the date alone, at every plant, without storing a before-image. Lines at other plants
    that genuinely moved on 6 March 2027 have no archive record in the old instances and are written empty."""
    lines = qc.stock_lines()
    keyed = [x for x in lines if x["recorded_last"] == qc.CONVERSION_DEFAULT]
    legit = [x for x in keyed if x["plant"] not in qc.CONVERTED_PLANTS]
    arc = archive()
    state = table_state()
    wrote_null = 0
    for x in keyed:
        if x["line"] in arc:
            state[x["line"]] = _latest(arc[x["line"]], True)
        else:
            state[x["line"]] = None
            wrote_null += 1
    inc = Incident("INC-X", "date-keyed repair", STAMP(QUARANTINE_DAY, 9, 0), "kit")
    try:
        inc.move("triaged", STAMP(QUARANTINE_DAY, 9, 5), "kit", reader="Tomás Ortega")
        inc.move("routed", STAMP(QUARANTINE_DAY, 9, 6), "kit", owner=OWNER, consumers=CONSUMERS)
        inc.move("quarantined", STAMP(QUARANTINE_DAY, 9, 7), "kit", hold=[x["line"] for x in keyed])
        p = {x["line"]: {"hash": "h"} for x in keyed}
        inc.move("proposed", STAMP(QUARANTINE_DAY, 9, 8), "kit", proposals=p)
        inc.move("approved", STAMP(QUARANTINE_DAY, 9, 9), "kit", approvals={k: {"by": "kit", "proposal_hash": "h"} for k in p})
        inc.move("repaired", STAMP(QUARANTINE_DAY, 9, 10), "kit", before_image=None)
        guard = "accepted"
    except IncidentError as e:
        guard = f"refused: {e}"
    return {"lines_selected_by_date": len(keyed), "at_p22_and_p25": len(keyed) - len(legit), "at_other_plants": len(legit),
            "value_at_other_plants_usd": round(sum(x["value_usd"] for x in legit), 2), "written_empty": wrote_null,
            "recoverable_without_before_image": 0, "state_machine": guard}


def inject_humans_only_notice() -> dict:
    r = repair_case()
    blind = a5_resume_run(False)
    gated = a5_resume_run(True)
    return {"consumers": len(CONSUMER_TABLE), "told_by_email_only": [c[0] for c in CONSUMER_TABLE],
            "without_status_field": blind, "with_status_field": gated,
            "questions_during_hold": notice_window(), "first_attempt_lines_wrong": r["first_attempt"]["lines_wrong"]}


def inject_no_ordering() -> dict:
    s = alert_stream()
    allc = apply_controls(s, ("suppress planned changes", "merge repeats of an open incident", "group by table and day"))
    full = apply_controls(s)
    return {"without_lineage_ordering": {"notifications": len(allc), "queue": queue(allc, minutes_each=MIN_HINT)},
            "with_lineage_ordering": {"notifications": len(full), "queue": queue(full, minutes_each=MIN_HINT)},
            "raw": queue(apply_controls(s, ()), minutes_each=MIN_RAW)}


def injections() -> dict:
    return {"no_before_image": inject_no_before_image(), "humans_only_notice": inject_humans_only_notice(),
            "no_ordering": inject_no_ordering()}


# ---------------------------------------------------------------------------
# Scoreboard
# ---------------------------------------------------------------------------
def tolerances_after_repair() -> tuple:
    from dataclasses import replace
    after = defaulted_share(repair_after_state())["value_pct"]
    return tuple(replace(t, measured=after) if t.tid == "DQS-A5-07" else t for t in qc.tolerances())


def repair_after_state() -> dict:
    s = table_state()
    p2 = proposals(2)
    s.update({k: v["new"] for k, v in p2.items()})
    return s


def scoreboard(graph=None, names=None, registry=None) -> dict:
    out = qc.scoreboard(graph, names, registry)
    ts = tolerances_after_repair()
    reg = qc.register_after(ts)
    pw = rd.per_workflow(reg)
    qa = rd.cells_by_column(reg)["quality"]
    w = Counter("not yet checked" if t.within() is None else "within" if t.within() else "breach" for t in ts)
    able = [k for k in ("A1", "A2", "A3", "A4", "A5") if pw[k]["red"] == 0]
    out["readiness_per_workflow"] = {k: f"{v['fields']} fields: {v['green']} green, {v['amber']} amber, {v['red']} red" for k, v in pw.items()}
    out["workflows_without_red_field"] = f"{sum(1 for v in pw.values() if not v['red'])} of {len(pw)}"
    out["quality_tolerances"] = (f"{len(ts)} entries in HAL-DQS-001 covering {len({(t.wid, t.field) for t in ts})} register rows; "
                                 f"{w.get('within', 0)} within, {w.get('breach', 0)} breach, {w.get('not yet checked', 0)} not yet checked")
    out["quality_column"] = f"{qa.get('green', 0)} green, {qa.get('amber', 0)} amber, {qa.get('red', 0)} red"
    out["agents_able_to_start"] = f"{len(able)} of 5 ({', '.join(able)})"
    out.pop("a5_blocker", None)
    st = stages()
    r = repair_case()
    out["quality_incidents"] = (f"{INCIDENT_ID} closed {CLOSED.isoformat()}: {r['candidate_lines']} lines repaired per record, 1 rollback, "
                                f"verified against an independent total ({r['second_attempt']['verification']['idle_lines']} idle lines)")
    out["incident_standard"] = f"{STANDARD_ID} signed {STANDARD_SIGNED.isoformat()} (record at once, hold per record, approve per record, verify independently, tell people and agents)"
    out["monitoring_queue"] = (f"{st['before']['per_reader_day']} to {st['after']['per_reader_day']} notices per reader per day; "
                               f"ignored {st['before']['ignored_pct']}% to {st['after']['ignored_pct']}%")
    return out


def run_chapter(graph=None, names=None, registry=None) -> dict:
    return {"dates": {"finding_raised": FINDING_RAISED.isoformat(), "monitors_on": MONITORS_ON.isoformat(),
                      "walkthrough": WALKTHROUGH.isoformat(), "standard_signed": STANDARD_SIGNED.isoformat(),
                      "quarantine_and_first_repair": QUARANTINE_DAY.isoformat(), "second_repair": SECOND_REPAIR.isoformat(),
                      "closed": CLOSED.isoformat()},
            "state_machine": legal_paths(), "alerts": stages(), "repeat_incidents": repeat_incidents(),
            "ordering_cost": missed_by_ordering(), "blind_spot": blind_spot(), "repair": repair_case(),
            "blast_radius": blast_radius(graph) if graph is not None else None,
            "status": {"values": {k: STATUS_RULES[k] for k in STATUS_VALUES},
                       "consumers": [{"consumer": a, "reads_status": b, "told_by": c} for a, b, c in CONSUMER_TABLE],
                       "window": notice_window()},
            "standard": standard(), "copperfield": copperfield(), "scoreboard": scoreboard(graph, names, registry)}
