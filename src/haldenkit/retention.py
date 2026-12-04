"""Chapter 41: retention, deletion and evidence across every copy an AI system makes (Worked scenario; no language model
is called).

In July 2030 Ruth Adeyemi's annual HR-10 disposal (personnel records of people whose employment ended in the twelve months
to 30 June 2020) met a legal hold issued six days later for a claim about the P19 shift restructuring. This module holds the
disposal batch, the retention lineage map of every store a personnel record had reached (the HR system and case files, the
office suite's index, warehouse copies, a test environment, a prototype exit-interview vector index, generated summaries,
agent memory, assistant transcripts, MCP server logs, gateway logs and backups), the resolution of the hold's scope into
objects, the vector-index probe for chunks that carry no source id, the disposal run, the backup restore drill, the deletion
state machine and its counts at the gate (Thu 15 Aug 2030), Copperfield, and three failure injections.

What the kit counts is objects and their states: which copies exist, which a deletion reaches, which a hold must keep and how
a deletion is shown to have happened. Whether a model could reconstruct a deleted record from what remains is not modelled.
Stated inputs: batch size and plant mix, case files per person, the share of people with exit-interview notes and chunks per
note, the share of chunks without a source id, generated-summary, memory, transcript and log-line rates, backup schedule,
the assistant-interaction retention period and the hold's scope. Seed 20261069.
"""
from __future__ import annotations

import datetime as dt
import functools
import random
from collections import Counter, OrderedDict

SEED = 20261069
APPROVED = dt.date(2030, 7, 2)        # Tue: Ruth approves the annual HR-10 disposal batch
HOLD = dt.date(2030, 7, 8)            # Mon: legal hold LH-2030-07 issued
CENSUS = dt.date(2030, 7, 10)         # Wed: retention lineage census of the batch
PROBE = dt.date(2030, 7, 16)          # Tue: VS-EXIT probe session
SCHEDULED = dt.date(2030, 7, 13)      # Sat: the date the 2029 job would have run the batch
DISPOSAL = dt.date(2030, 7, 20)       # Sat: disposal run for the batch not under hold
RESTORE = dt.date(2030, 7, 25)        # Thu: restore drill in a copy
COPPERFIELD = dt.date(2030, 7, 26)    # Fri: Marta's one-page map
SIGNED = dt.date(2030, 8, 1)          # Thu: HAL-STD-RET-001 signed
GATE = dt.date(2030, 8, 15)           # Thu: gate register entry 26
PLANNER_ANSWER = dt.date(2030, 5, 7)  # Tue: the Chapter 40 answer, now inside the hold's scope
STANDARD = "HAL-STD-RET-001"
HOLD_ID = "LH-2030-07"
BATCH_END = dt.date(2020, 6, 30)      # employment ended 1 Jul 2019 to 30 Jun 2020; HR-10 = ten years after employment ends
OA_RETENTION_DAYS = 90                # stated: the office assistant's interaction retention set in 2029
MEMORY_EXPIRY_DAYS = 90               # Chapter 39
SYS01_DAYS = 365                      # Ruth's SYS-01 class for system logs
BACKUPS = OrderedDict([("daily", (35, 35)), ("monthly", (12, 365)), ("yearly", (7, 7 * 365))])  # kept, days each is kept
CACHE_TTL_HOURS = 24                  # stated: the gateway's answer cache and the retrieval service's passage cache
GATE_SAMPLE = 20                      # certified ids the reconstructor searched for in every store at gate 26
PROBE_THRESHOLD = 0.92                # stated cosine similarity for a probe match, set on the 16 Jul session

# plant group: (share of the batch, share who were supervisors)
PLANTS = OrderedDict([("P19 Saltillo", (0.11, 0.09)), ("P14 Monterrey", (0.09, 0.08)), ("P20 Ciudad Juarez", (0.10, 0.08)),
                      ("US plants", (0.52, 0.07)), ("Corporate", (0.18, 0.05))])
BATCH_SIZE = 1137
P_EXIT_NOTES = 0.58        # people with exit-interview notes in VS-EXIT
P_NO_SOURCE_ID = 0.37      # chunks loaded before the prototype added a source-id field
P_GENERATED = 0.045        # people with at least one assistant-generated summary drawn from their case files
P_TRANSCRIPT = 0.031       # people named in an assistant interaction within the last 90 days
P_MEMORY = 0.004           # people named in a data-assistant memory entry
P_MCP_LOG = 0.14           # people whose employee id appears in a debug-level MCP server log line in the last year
P_MCP_CONTENT = 0.11       # share of those lines whose parameters carry case-file text, not just the id
P_GATEWAY_LOG = 0.21       # people whose id appears in a gateway query log in the last year
UAT_REFRESH = dt.date(2028, 11, 4)  # Sat: the HR test environment was refreshed from production

STORES = OrderedDict([
    # store: (owner, kind, the 2029 disposal job reaches it, how a deletion is made, how it is verified)
    ("HR system", ("Rosa Delgado", "source", True, "hard delete by employee id", "query by id returns nothing")),
    ("HR case-file library", ("Rosa Delgado", "source", True, "delete files, then empty the site recycle bins", "query by id and by file hash")),
    ("Office suite search index", ("Neil Hartmann", "index", True, "follows the source (vendor behaviour)", "search by file name and id as an administrator")),
    ("Warehouse copies", ("Ravi Sundaram", "copy", False, "row delete by employee id in two tables", "count by id in both tables")),
    ("HR test environment", ("Ravi Sundaram", "copy", False, "row delete, or refresh from a masked extract", "count by id")),
    ("VS-EXIT vector index", ("Rosa Delgado", "embedding", False, "delete by source id; probe for chunks without one", "query by id, probe by re-embedded text, index count")),
    ("Generated summaries", ("Hannah Voss", "generated", False, "delete files found through the lineage label", "lineage-label search returns nothing")),
    ("Agent memory (DA)", ("Hannah Voss", "memory", False, "expires at 90 days; delete on request", "memory search by id")),
    ("Assistant transcripts (OA)", ("Neil Hartmann", "transcript", False, "delete interactions whose audit record cites a batch file; otherwise the 90-day policy", "compliance search, not the assistant's window")),
    ("MCP server logs", ("Hannah Voss", "log", False, "lines carrying record content deleted; id-only lines rotate at one year (SYS-01)", "log search by id and by content hash")),
    ("Gateway query logs", ("Ravi Sundaram", "log", False, "rotation at one year (SYS-01)", "log search by id")),
    ("Backups (HR system)", ("Ravi Sundaram", "backup", False, "beyond use until rotation; deletion ledger replayed on restore", "restore drill in a copy")),
])


def _iso(d: dt.date) -> str:
    return d.isoformat()


@functools.lru_cache(maxsize=None)
def batch() -> tuple:
    """The disposal batch: one dict per former employee."""
    rng = random.Random(SEED)
    names = list(PLANTS)
    weights = [PLANTS[n][0] for n in names]
    out = []
    span = (BATCH_END - dt.date(2019, 7, 1)).days
    for i in range(BATCH_SIZE):
        plant = rng.choices(names, weights)[0]
        sup = rng.random() < PLANTS[plant][1]
        left = dt.date(2019, 7, 1) + dt.timedelta(days=rng.randrange(span + 1))
        files = 1 + min(14, int(rng.expovariate(1 / 4.2)))
        notes = rng.random() < P_EXIT_NOTES
        chunks = rng.randint(2, 9) if notes else 0
        no_id = sum(1 for _ in range(chunks) if rng.random() < P_NO_SOURCE_ID)
        gen = rng.randint(1, 3) if rng.random() < P_GENERATED else 0
        tr = rng.randint(1, 4) if rng.random() < P_TRANSCRIPT else 0
        mem = 1 if rng.random() < P_MEMORY else 0
        mcp = rng.randint(1, 12) if rng.random() < P_MCP_LOG else 0
        mcp_content = sum(1 for _ in range(mcp) if rng.random() < P_MCP_CONTENT)
        gw = rng.randint(1, 30) if rng.random() < P_GATEWAY_LOG else 0
        out.append({"id": f"E{100000 + i * 7 + rng.randrange(7)}", "plant": plant, "supervisor": sup, "left": left,
                    "files": files, "chunks": chunks, "chunks_no_id": no_id, "generated": gen, "transcripts": tr,
                    "memory": mem, "mcp_lines": mcp, "mcp_content": mcp_content, "gateway_lines": gw})
    return tuple(out)


def held(p: dict) -> bool:
    """LH-2030-07 scope as Legal wrote it: personnel files of P19 supervisors, and every record about the P19 shift
    structure from 1 Jan 2029. A former supervisor's file is in scope whatever the date he left."""
    return p["plant"] == "P19 Saltillo" and p["supervisor"]


def _objects(p: dict) -> dict:
    snaps = sum(k for k, _ in BACKUPS.values())
    return OrderedDict([("HR system", 1), ("HR case-file library", p["files"]), ("Office suite search index", p["files"]),
                        ("Warehouse copies", 2), ("HR test environment", 1),
                        ("VS-EXIT vector index", p["chunks"]), ("Generated summaries", p["generated"]),
                        ("Agent memory (DA)", p["memory"]), ("Assistant transcripts (OA)", p["transcripts"]),
                        ("MCP server logs", p["mcp_lines"]), ("Gateway query logs", p["gateway_lines"]),
                        ("Backups (HR system)", snaps)])


def lineage_census() -> dict:
    """Every object the batch's personnel records had reached, by store, and what the 2029 disposal job would delete."""
    b = batch()
    per = OrderedDict((s, {"objects": 0, "people": 0}) for s in STORES)
    for p in b:
        for s, n in _objects(p).items():
            per[s]["objects"] += n
            per[s]["people"] += 1 if n else 0
    total = sum(v["objects"] for v in per.values())
    reached = sum(v["objects"] for s, v in per.items() if STORES[s][2])
    rows = OrderedDict()
    for s, v in per.items():
        o, kind, job, how, ver = STORES[s]
        rows[s] = {"owner": o, "kind": kind, "objects": v["objects"], "people": v["people"], "old_job_reaches": job,
                   "deletion": how, "verification": ver}
    no_backup = total - per["Backups (HR system)"]["objects"]
    return {"batch": len(b), "stores": len(STORES), "objects": total, "objects_outside_backups": no_backup,
            "reached_by_the_2029_job": reached, "not_reached": total - reached,
            "not_reached_outside_backups": no_backup - reached, "stores_reached": sum(1 for s in STORES if STORES[s][2]),
            "by_store": rows}


def hold_resolution() -> dict:
    """LH-2030-07 written as a scope (custodians, subject, dates). Resolved into objects on the census."""
    b = batch()
    h = [p for p in b if held(p)]
    objs = sum(sum(_objects(p).values()) - _objects(p)["Backups (HR system)"] for p in h)
    # the 2029 job checked holds by an employee-id list; the hold arrived as a scope with no ids
    rng = random.Random(SEED + 1)
    # objects about the P19 shift structure from 1 Jan 2029, outside the batch, in stores with automatic deletion
    tr_in_scope = 214
    due = sorted(rng.randrange(0, OA_RETENTION_DAYS) for _ in range(tr_in_scope))
    # days until each transcript in scope reaches 90 days, counted from the hold date
    due_before_gate = sum(1 for d in due if d <= (GATE - HOLD).days)
    planner_due = PLANNER_ANSWER + dt.timedelta(days=OA_RETENTION_DAYS)
    # who asked: the hold names 9 custodians; the suite applies holds per person, Legal's scope is by subject
    askers = [rng.randrange(61) for _ in range(tr_in_scope)]
    custodian = set(range(9))
    by_custodians = sum(1 for a in askers if a in custodian)
    mem_in_scope = 6
    mcp_in_scope = 1318
    return {"hold": HOLD_ID, "issued": _iso(HOLD), "scope": "P19 supervisors' personnel files; records about the P19 shift structure from 1 Jan 2029",
            "batch_people_in_scope": len(h), "batch_objects_in_scope_outside_backups": objs,
            "batch_people_the_2029_job_would_have_deleted": len(h),
            "transcripts_in_scope": tr_in_scope, "transcripts_due_to_auto_delete_before_the_gate": due_before_gate,
            "planner_answer_of_7_may_due_to_delete": _iso(planner_due), "planner_answer_weekday": planner_due.strftime("%a"),
            "custodians_named": len(custodian), "people_who_asked_in_scope": len(set(askers)),
            "transcripts_of_custodians": by_custodians, "transcripts_of_others": tr_in_scope - by_custodians,
            "memory_entries_in_scope": mem_in_scope, "mcp_log_lines_in_scope": mcp_in_scope,
            "suspended": ["transcript retention policy for the held custodians", "memory expiry for entries in scope",
                          "log rotation for lines in scope (copied to the hold store)", "the batch disposal for people in scope"]}


def vector_probe() -> dict:
    """VS-EXIT: chunks of the batch's exit-interview notes. Chunks with a source id are deleted by filter; the rest are found
    by re-embedding each note's text and searching the index (stated: a probe finds a chunk at or above the threshold
    with probability 0.95, and finds a chunk of someone else's note above it at a stated rate)."""
    b = [p for p in batch() if not held(p)]
    rng = random.Random(SEED + 2)
    with_id = sum(p["chunks"] - p["chunks_no_id"] for p in b)
    no_id = sum(p["chunks_no_id"] for p in b)
    found = sum(1 for _ in range(no_id) if rng.random() < 0.95)
    held_chunks = sum(p["chunks"] for p in batch() if held(p))
    false_matches = sum(1 for _ in range(no_id) if rng.random() < 0.04)
    index_total = 41200
    return {"index_chunks": index_total, "batch_chunks_not_held": with_id + no_id, "with_source_id": with_id,
            "without_source_id": no_id, "found_by_probe": found, "missed_by_probe": no_id - found,
            "other_people_chunks_above_threshold": false_matches, "threshold": PROBE_THRESHOLD,
            "held_chunks_exported_to_the_hold_store": held_chunks,
            "decision": "index retired and deleted whole on Sat 20 Jul 2030 (no owner for a rebuild; Rosa Delgado)",
            "after_retirement_chunks": 0}


def disposal_run() -> dict:
    """Sat 20 Jul 2030: the batch not under hold, every store. Copies, indexes, embeddings, generated files, memory and
    transcripts that cite a batch file go with the record; logs of processing keep their own class (SYS-01) and lose only
    lines that carry record content; backups are put beyond use until they rotate."""
    c = lineage_census()
    h = hold_resolution()
    b = [p for p in batch() if not held(p)]
    per = Counter()
    mcp_content = 0
    for p in b:
        for s, n in _objects(p).items():
            per[s] += n
        mcp_content += p["mcp_content"]
    deleted = OrderedDict()
    for s in STORES:
        if s in ("Gateway query logs", "Backups (HR system)"):
            continue
        deleted[s] = mcp_content if s == "MCP server logs" else per[s]
    kept_own_class = {"MCP server logs (id only)": per["MCP server logs"] - mcp_content, "Gateway query logs": per["Gateway query logs"]}
    snaps = sum(k for k, _ in BACKUPS.values())
    return {"people_disposed": len(b), "people_held": h["batch_people_in_scope"],
            "objects_deleted": sum(deleted.values()), "deleted_by_store": dict(deleted),
            "kept_under_their_own_class": kept_own_class, "kept_under_their_own_class_total": sum(kept_own_class.values()),
            "held_objects_kept": h["batch_objects_in_scope_outside_backups"],
            "snapshots_put_beyond_use": snaps, "objects_in_batch_outside_backups": c["objects_outside_backups"]}


def backups() -> dict:
    """Snapshots holding the disposed records, when the last of each kind rotates out, and the restore drill."""
    out = OrderedDict()
    for kind, (kept, days) in BACKUPS.items():
        last = DISPOSAL + dt.timedelta(days=days)
        out[kind] = {"kept": kept, "last_holding_the_batch_expires": _iso(last)}
    d = disposal_run()
    return {"by_kind": out, "snapshots": sum(k for k, _ in BACKUPS.values()), "restore_drill": _iso(RESTORE),
            "restored_snapshot": "monthly, 30 Jun 2030",
            "people_back_without_the_ledger": d["people_disposed"], "people_back_with_the_ledger": 0,
            "ledger_entries": d["people_disposed"], "ledger_holds": "hashed employee ids, store, date, signer; no names"}


STATES = ["requested", "hold checked", "held", "deleted at source", "derived deleted", "tombstoned", "purged",
          "beyond use", "verified", "certified", "verification failed"]


def state_machine() -> dict:
    """Allowed transitions. A deletion is certified only after verified; held is a state, not a failure."""
    t = [("requested", "hold checked"), ("hold checked", "held"), ("held", "hold checked"), ("hold checked", "deleted at source"),
         ("deleted at source", "derived deleted"), ("derived deleted", "tombstoned"), ("tombstoned", "purged"),
         ("derived deleted", "beyond use"), ("purged", "verified"), ("beyond use", "verified"),
         ("verified", "certified"), ("purged", "verification failed"), ("verification failed", "derived deleted")]
    return {"states": STATES, "transitions": t}


def _late_finds() -> set:
    """People whose verification failed once: the HR test environment held a second copy in an extract table from 2026
    that the lineage map had not listed (stated rate 0.004)."""
    rng = random.Random(SEED + 3)
    return {p["id"] for p in batch() if not held(p) and rng.random() < 0.004}


def state_at_gate(p: dict) -> str:
    if held(p):
        return "held"
    return "verification failed, then certified" if p["id"] in _late_finds() else "certified"


def gate_states() -> dict:
    """Per person at the gate: certified, held, or certified after one failed verification."""
    b = batch()
    st = Counter(state_at_gate(p) for p in b)
    return {"people": len(b), "states": dict(st), "late_finds": len(_late_finds()),
            "late_find_store": "HR test environment, extract table from 2026 not on the map",
            "certificate": "one per store per run; hashed ids, counts, probe results, signer"}


# stated: the longest time from a delete to the object being gone from the store of record, by store (days)
PURGE_DAYS = OrderedDict([("HR system", 0), ("HR case-file library", 0), ("Office suite search index", 2), ("Warehouse copies", 7),
                          ("HR test environment", 0), ("VS-EXIT vector index", 0), ("Generated summaries", 0),
                          ("Agent memory (DA)", 0), ("Assistant transcripts (OA)", 15), ("MCP server logs", 0)])


def purge_schedule() -> dict:
    """When each store's deletion is complete in the store of record, counted from the disposal run."""
    out = OrderedDict()
    for s, d in PURGE_DAYS.items():
        when = DISPOSAL + dt.timedelta(days=d)
        out[s] = {"days": d, "purged_by": _iso(when), "weekday": when.strftime("%a")}
    last = max(PURGE_DAYS.values())
    return {"by_store": out, "last_purge": _iso(DISPOSAL + dt.timedelta(days=last)), "verification_runs": _iso(DISPOSAL + dt.timedelta(days=last + 1)),
            "before_the_gate": DISPOSAL + dt.timedelta(days=last + 1) < GATE}


def runbook() -> list:
    return [("Resolve", "Turn every hold in force into object lists for the batch; a hold written as a scope is resolved before anything is deleted"),
            ("Map", "List every store the records reached from the retention lineage map, with its owner, method and probe"),
            ("Suspend", "Suspend automatic deletion for held objects in every store, including transcripts, memory and logs"),
            ("Delete", "Delete at source, then in each derived store by its method; embeddings by source id, then by probe"),
            ("Purge", "Wait for tombstones, recycle bins and soft-delete folders to empty; record the date each did"),
            ("Put beyond use", "Mark backups holding the records; restore only with the deletion ledger replayed"),
            ("Verify", "Run each store's probe in the store of record, not in the assistant's window"),
            ("Certify", "One certificate per store per run: hashed ids, counts, probe results, signer; kept under LEG-10")]


def copperfield() -> dict:
    return {"date": _iso(COPPERFIELD), "weekday": COPPERFIELD.strftime("%a"),
            "places": ["payroll system", "accountant's monthly export", "shared drive payroll folder", "ERP supplier's assistant chat history",
                       "email attachments", "the backup drive", "the cloud backup"],
            "with_a_deletion_method": 5, "with_a_check": 4, "minutes": 50,
            "signed_by": "Paul Brenner", "signed": "Mon 29 Jul 2030"}


def scoreboard() -> dict:
    g = gate_states()
    return {"falls_recorded": 5, "gate_register_entries": 26,
            "gate_26": f"Build gate, {STANDARD} retention lineage and deletion verification, Thu 15 Aug 2030",
            "stores_with_a_retention_lineage_entry": f"{len(STORES)} of {len(STORES)} for personnel records (was 3)",
            "disposal_batch_certified": f"{g['states'].get('certified', 0) + g['states'].get('verification failed, then certified', 0)} of {g['people']}",
            "held_objects_on_automatic_deletion": 0,
            "copilot": "no decision recorded", "production_pack": "held under P-RED, C1 to C3 carried"}


def gate() -> dict:
    """Gate register entry 26: what the reconstructor checked."""
    return {"entry": 26, "kind": "Build gate", "date": _iso(GATE), "weekday": GATE.strftime("%a"), "class": "HR-10",
            "checks": ["every store on the map has a certificate for the batch or a hold record",
                       f"{GATE_SAMPLE} certified ids return nothing in every store's own search, including the 2026 extract table",
                       "the restore procedure replays the deletion ledger"],
            "checks_passed": 3, "sample": GATE_SAMPLE, "next_classes": ["FIN-07", "SYS-01"], "next_by": "2030-12-31",
            "scheduled_run_of_the_2029_job": _iso(SCHEDULED), "scheduled_weekday": SCHEDULED.strftime("%a")}


def timeline() -> list:
    ev = [(APPROVED, "Ruth Adeyemi approves the annual HR-10 disposal batch"),
          (HOLD, f"Legal issues hold {HOLD_ID} on the P19 shift restructuring claim"),
          (CENSUS, "Retention lineage census of the batch across twelve stores"),
          (PROBE, "VS-EXIT probe session: Hannah Voss, Ravi Sundaram, Rosa Delgado"),
          (DISPOSAL, "Disposal run for the batch not under hold; VS-EXIT retired"),
          (RESTORE, "Restore drill in a copy: the 30 June monthly snapshot"),
          (COPPERFIELD, "Copperfield: Marta Kowalczyk's one-page map of payroll records"),
          (SIGNED, STANDARD + " signed by Ingrid Solberg, Ruth Adeyemi and Elena Vasquez"),
          (GATE, "Gate register entry 26: retention lineage and deletion verification")]
    return [{"date": _iso(d), "weekday": d.strftime("%a"), "event": e} for d, e in ev]


def inject_delete_ignores_hold() -> dict:
    h = hold_resolution()
    return {"rule": "disposal checks the hold register by id only", "held_people_deleted": h["batch_people_the_2029_job_would_have_deleted"],
            "held_objects_deleted_outside_backups": h["batch_objects_in_scope_outside_backups"],
            "transcripts_in_scope_auto_deleted_by_the_gate": h["transcripts_due_to_auto_delete_before_the_gate"]}


def inject_embedding_as_anonymous() -> dict:
    v = vector_probe()
    return {"rule": "embeddings treated as anonymous and left in place", "batch_chunks_kept": v["batch_chunks_not_held"],
            "chunks_without_a_source_id": v["without_source_id"]}


def inject_restore_without_ledger() -> dict:
    b = backups()
    return {"rule": "restore from backup without replaying the deletion ledger", "people_resurrected": b["people_back_without_the_ledger"]}


def run_chapter() -> dict:
    return {"lineage_census": lineage_census(), "hold_resolution": hold_resolution(), "vector_probe": vector_probe(),
            "disposal_run": disposal_run(), "backups": backups(), "state_machine": state_machine(),
            "purge_schedule": purge_schedule(), "gate_states": gate_states(), "gate": gate(), "runbook": runbook(), "copperfield": copperfield(),
            "scoreboard": scoreboard(), "timeline": timeline()}


def report_markdown() -> str:
    c, h, v, g = lineage_census(), hold_resolution(), vector_probe(), gate_states()
    L = ["# Retention lineage and deletion verification (halden-kit ch41, Worked scenario)", "",
         f"Seed {SEED}. No language model is called. Standard {STANDARD}.", "",
         f"- Batch {c['batch']:,} people; objects {c['objects']:,} in {c['stores']} stores; reached by the 2029 job {c['reached_by_the_2029_job']:,}.",
         f"- Hold {HOLD_ID}: {h['batch_people_in_scope']} people in the batch in scope; {h['transcripts_due_to_auto_delete_before_the_gate']} transcripts in scope due to auto-delete before the gate.",
         f"- VS-EXIT: {v['batch_chunks_not_held']:,} chunks of the batch, {v['without_source_id']:,} without a source id; probe found {v['found_by_probe']:,}.",
         f"- At the gate: {g['states']}.", ""]
    return "\n".join(L) + "\n"


def log_csv() -> str:
    import hashlib
    L = ["employee_hash,plant_group,supervisor,left,objects_outside_backups,state_at_gate"]
    for p in batch():
        o = sum(_objects(p).values()) - _objects(p)["Backups (HR system)"]
        hsh = hashlib.sha256(p["id"].encode()).hexdigest()[:12]
        L.append(f"{hsh},{p['plant']},{int(p['supervisor'])},{_iso(p['left'])},{o},{state_at_gate(p)}")
    return "\n".join(L) + "\n"


def injections() -> dict:
    return {"delete-ignores-hold": inject_delete_ignores_hold(), "embedding-as-anonymous": inject_embedding_as_anonymous(),
            "restore-without-ledger": inject_restore_without_ledger()}
