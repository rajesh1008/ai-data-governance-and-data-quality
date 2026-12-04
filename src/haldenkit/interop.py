"""Chapter 11: metadata standards and interoperability. DCAT 3, PROV-O, OpenLineage, ODCS and Apache Ossie
(formerly Open Semantic Interchange).

How a catalogue record, a lineage run, a contract and a definition leave Halden's tools without being retyped and
without being locked into one vendor's format. This module holds:

* ``VOCABS`` and ``MAPPING``             the five open vocabularies at pinned versions, and where each of 28 concepts
                                         (the 21 record fields of Chapter 10 plus seven others) lands in each of them:
                                         native, by a documented pattern, only by extension, or not at all
* ``coverage`` and ``gap``               counts by vocabulary and by the four kinds of metadata; the concepts no open
                                         vocabulary carries without an extension
* ``R063_TYPES`` and ``reference_types`` a practitioner catalogue's metadata types mapped onto the four kinds
* ``HOME`` and ``profile``               the Halden interchange profile: one home vocabulary per concept, and the
                                         extension terms Halden must define and own
* ``export`` / ``import_`` / ``round_trip``  the twenty records through each vocabulary, standard terms only and with
                                         the profile
* ``FORMATS`` and ``export_acceptance``  Ravi's four tests for an export format, applied to six formats
* ``week_of_runs`` / ``run_cycle_check`` / ``observed_edges`` / ``runs_to_prov``  OpenLineage run events for the
                                         inventory chain, 5 to 11 April 2027, and what they verify
* ``DC_001`` / ``DC_005`` / ``odcs_check`` / ``migrate_odcs``  two data contracts against ODCS v3.2.0
* ``ossie_doc_011`` / ``ossie_check`` / ``migrate_ossie``  one definition as an Ossie semantic model, 0.1.1 to
                                         0.3.0.dev0, and the migration that loses the owner
* ``versioned_test``                     every artefact against its pinned version and the next one
* ``scoreboard``, ``copperfield``, injections ``inject_vendor_bump``, ``naive_migrate_ossie``, ``inject_team_owner``

No language model is called. The vocabularies' terms come from their published specifications (see the book's
references); the Latticework package format is invented for the scenario and is not any real vendor's format.
Halden's records, runs, contracts and names are a Worked scenario.
"""
from __future__ import annotations

import copy
import dataclasses
import datetime as dt
import json
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass

from . import catalogue_audit as ca
from . import claims as cl
from . import governance as g
from . import opmodel as om
from . import value as v
from .capability import agent_after_edge
from .lineage import Edge, LineageGraph
from .workflow_scoring import is_person, signable

AS_OF = dt.date(2027, 4, 21)
KINDS = ("technical", "business", "operational", "administrative")
FITS = ("native", "pattern", "extension", "none")
CARRIED = ("native", "pattern")


# ---------------------------------------------------------------------------
# 1. The vocabularies, pinned
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Vocab:
    key: str
    name: str
    pinned: str
    status: str
    carries: str
    next_version: str | None = None
    next_status: str | None = None


VOCABS: dict[str, Vocab] = {
    "DCAT": Vocab("DCAT", "Data Catalog Vocabulary", "3", "W3C Recommendation, 22 August 2024",
                  "records about datasets, distributions and data services"),
    "PROV": Vocab("PROV", "PROV-O, the PROV Ontology", "2013", "W3C Recommendation, 30 April 2013",
                  "provenance: entities, activities and agents"),
    "OpenLineage": Vocab("OpenLineage", "OpenLineage", "2-0-2", "open specification (LF AI & Data)",
                         "run, job and dataset events"),
    "ODCS": Vocab("ODCS", "Open Data Contract Standard", "v3.2.0", "Bitol, Linux Foundation AI & Data",
                  "data contracts", "v4", "announced only: the v3.0 team array will be removed"),
    "Ossie": Vocab("Ossie", "Apache Ossie (formerly Open Semantic Interchange)", "0.1.1",
                   "released 11 December 2025; incubating at the Apache Software Foundation since June 2026",
                   "semantic models: datasets, fields, relationships, metrics", "0.3.0.dev0",
                   "draft; schema mutable"),
}
VOCAB_ORDER = tuple(VOCABS)


# ---------------------------------------------------------------------------
# 2. The mapping: 28 concepts x 5 vocabularies
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Concept:
    name: str
    kind: str          # technical | business | operational | administrative
    origin: str        # record (a Chapter 10 field) | other
    terms: dict        # vocab -> (fit, term)


def _c(name, kind, origin, dcat, prov, ol, odcs, ossie):
    return Concept(name, kind, origin, {"DCAT": dcat, "PROV": prov, "OpenLineage": ol, "ODCS": odcs, "Ossie": ossie})


N, P, X, Z = "native", "pattern", "extension", "none"
MAPPING: tuple[Concept, ...] = (
    # --- the 21 fields of the Chapter 10 record specification ---
    _c("asset_id", "technical", "record", (N, "dct:identifier"), (N, "entity IRI"), (N, "dataset namespace + name"),
       (N, "schema[].id"), (N, "datasets[].name")),
    _c("name", "technical", "record", (N, "dct:title"), (N, "prov:label"), (N, "dataset name"),
       (N, "schema[].name"), (N, "datasets[].name")),
    _c("kind", "technical", "record", (N, "dcat:Dataset | dcat:DataService + dct:type"), (N, "prov:type"),
       (N, "datasetType facet"), (N, "schema[].physicalType"), (Z, None)),
    _c("asset_or_product", "administrative", "record", (P, "dct:type with a Halden concept"), (P, "prov:type"),
       (X, "custom facet"), (P, "a contract exists for it"), (Z, None)),
    _c("source_generic", "technical", "record", (P, "dcat:DataService serving the dataset"), (P, "prov:hadPrimarySource"),
       (N, "dataSource facet"), (N, "servers[].type"), (Z, None)),
    _c("source_specific", "technical", "record", (N, "dcat:accessURL / dcat:endpointURL"), (P, "prov:hadPrimarySource"),
       (N, "dataset namespace"), (N, "servers[] host, database, schema"), (N, "datasets[].source")),
    _c("ingestion", "operational", "record", (X, "hal:ingestion"), (X, "hal:ingestion"), (X, "custom facet"),
       (X, "customProperties"), (Z, None)),
    _c("last_seen", "operational", "record", (X, "hal:lastSeen"), (X, "hal:lastSeen"), (N, "eventTime of the latest event"),
       (X, "customProperties"), (Z, None)),
    _c("domain_path", "business", "record", (N, "dcat:theme (process map as skos:ConceptScheme)"), (Z, None),
       (P, "tags facet"), (N, "domain"), (Z, None)),
    _c("owner", "administrative", "record", (P, "prov:qualifiedAttribution + dcat:hadRole"),
       (P, "prov:qualifiedAttribution + prov:hadRole"), (N, "ownership facet (owners[].name, type)"),
       (P, "team.members[].role"), (X, "nonportable_extensions")),
    _c("steward", "administrative", "record", (P, "prov:qualifiedAttribution + dcat:hadRole"),
       (P, "prov:qualifiedAttribution + prov:hadRole"), (N, "ownership facet (owners[].name, type)"),
       (P, "team.members[].role"), (X, "nonportable_extensions")),
    _c("custodian", "administrative", "record", (P, "prov:qualifiedAttribution + dcat:hadRole"),
       (P, "prov:wasAssociatedWith on the producing activity"), (P, "ownership facet type"),
       (P, "team.members[].role"), (Z, None)),
    _c("confidentiality", "administrative", "record", (N, "dct:accessRights"), (Z, None), (X, "custom facet"),
       (N, "properties[].classification"), (Z, None)),
    _c("sensitivity", "administrative", "record", (X, "hal:sensitivity"), (Z, None), (P, "tags facet (key, value)"),
       (P, "properties[].classification + tags"), (Z, None)),
    _c("metadata_sensitive", "administrative", "record", (X, "hal:metadataSensitive"), (Z, None), (X, "custom facet"),
       (X, "customProperties"), (X, "nonportable_extensions")),
    _c("licence", "administrative", "record", (N, "dct:license (on the distribution)"), (Z, None), (X, "custom facet"),
       (P, "description.authoritativeDefinitions"), (Z, None)),
    _c("retention_class", "administrative", "record", (X, "hal:retentionClass"), (Z, None), (X, "custom facet"),
       (P, "slaProperties retention"), (Z, None)),
    _c("legal_hold", "administrative", "record", (X, "hal:legalHold"), (Z, None), (X, "custom facet"),
       (X, "customProperties"), (Z, None)),
    _c("description_status", "business", "record", (P, "adms:status on the catalog record"),
       (P, "prov:wasAttributedTo the approver"), (X, "custom facet"), (X, "customProperties"), (Z, None)),
    _c("contract_id", "technical", "record", (P, "dct:conformsTo"), (Z, None), (X, "custom facet"), (N, "id"), (Z, None)),
    _c("consumers", "operational", "record", (X, "hal:consumer"), (P, "prov:used by the consumer's activity"),
       (N, "inputs of consumers' run events"), (P, "roles[]"), (Z, None)),
    # --- seven concepts that are not record fields ---
    _c("column schema", "technical", "other", (P, "dct:conformsTo a schema"), (Z, None), (N, "schema facet"),
       (N, "schema[].properties"), (N, "datasets[].fields")),
    _c("table lineage edge", "operational", "other", (N, "prov:wasDerivedFrom"), (N, "prov:wasDerivedFrom"),
       (N, "inputs and outputs of a run"), (Z, None), (Z, None)),
    _c("edge status and evidence", "operational", "other", (Z, None), (P, "prov:qualifiedDerivation"),
       (X, "custom facet"), (Z, None), (Z, None)),
    _c("run with start, end and state", "operational", "other", (Z, None),
       (N, "prov:Activity, startedAtTime, endedAtTime"), (N, "RunEvent: eventType, eventTime, runId"), (Z, None), (Z, None)),
    _c("quality result", "operational", "other", (P, "W3C DQV measurement"), (Z, None), (N, "dataQualityAssertions facet"),
       (P, "quality rules (not results)"), (Z, None)),
    _c("metric formula", "business", "other", (Z, None), (Z, None), (Z, None),
       (N, "semanticType measure + transformLogic"), (N, "metrics[].expression")),
    _c("definition owner and approval", "business", "other", (P, "skos:Concept + prov:qualifiedAttribution"),
       (P, "prov:wasAttributedTo"), (Z, None), (P, "authoritativeDefinitions (link to the register)"),
       (X, "nonportable_extensions")),
)
RECORD_FIELDS = tuple(c.name for c in MAPPING if c.origin == "record")


def mapping_problems(mapping=MAPPING) -> list[str]:
    """The mapping must cover every Chapter 10 field exactly once, use only known fits and kinds, and name a term
    wherever the fit is not 'none'."""
    p = []
    spec = [f.name for f in ca.RECORD_SPEC]
    rec = [c.name for c in mapping if c.origin == "record"]
    if sorted(spec) != sorted(rec):
        p.append(f"record fields differ from the specification: {sorted(set(spec) ^ set(rec))}")
    kinds = {f.name: f.kind for f in ca.RECORD_SPEC}
    for c in mapping:
        if c.kind not in KINDS:
            p.append(f"{c.name}: unknown kind {c.kind}")
        if c.origin == "record" and kinds.get(c.name) != c.kind:
            p.append(f"{c.name}: kind {c.kind} differs from the record specification ({kinds.get(c.name)})")
        for voc in VOCAB_ORDER:
            fit, term = c.terms[voc]
            if fit not in FITS:
                p.append(f"{c.name}/{voc}: unknown fit {fit}")
            if (fit == "none") != (term is None):
                p.append(f"{c.name}/{voc}: fit {fit} with term {term!r}")
    return p


def coverage(mapping=MAPPING, origin: str | None = None) -> dict:
    """Per vocabulary: how many concepts land native, by pattern, by extension, or not at all; and, by kind, how many
    are carried by standard terms (native or pattern)."""
    rows = [c for c in mapping if origin is None or c.origin == origin]
    out = {}
    for voc in VOCAB_ORDER:
        fits = Counter(c.terms[voc][0] for c in rows)
        by_kind = {}
        for k in KINDS:
            ks = [c for c in rows if c.kind == k]
            by_kind[k] = f"{sum(c.terms[voc][0] in CARRIED for c in ks)} of {len(ks)}"
        out[voc] = {"native": fits["native"], "pattern": fits["pattern"], "extension": fits["extension"],
                    "none": fits["none"], "carried": fits["native"] + fits["pattern"], "of": len(rows),
                    "carried_by_kind": by_kind}
    return out


def gap(mapping=MAPPING) -> dict:
    """Concepts that no open vocabulary carries with standard terms: each needs an extension Halden defines and owns."""
    g_ = [c for c in mapping if not any(c.terms[voc][0] in CARRIED for voc in VOCAB_ORDER)]
    multi = [c.name for c in mapping if sum(c.terms[voc][0] in CARRIED for voc in VOCAB_ORDER) >= 4]
    return {"no_standard_home": [c.name for c in g_], "no_standard_home_count": len(g_),
            "no_standard_home_by_kind": dict(Counter(c.kind for c in g_)),
            "carried_by_four_or_more": multi, "concepts": len(mapping)}


def owner_carriage() -> dict:
    """How each vocabulary carries an owner, and whether it can tell a person from a team."""
    return {
        "DCAT": "qualified attribution with a role; the agent may be a person or an organisation",
        "PROV": "qualified attribution with a role; prov:Person and prov:Organization are both agents",
        "OpenLineage": "ownership facet: owners[].name is a free string, recommended as a URN such as user:jdoe or team:data",
        "ODCS": "team.members[].role is free text ('There is no limit on the role'); username is the only required key",
        "Ossie": "no owner field; only a non-portable extension, which other tools may ignore",
        "accepts_a_team_as_owner": {"DCAT": True, "PROV": True, "OpenLineage": True, "ODCS": True, "Ossie": True},
    }


# ---------------------------------------------------------------------------
# 3. A practitioner catalogue's metadata types, onto the four kinds
# ---------------------------------------------------------------------------
R063_TYPES = (
    ("technical metadata derived from the source (system, creator, timestamps, format)", "technical"),
    ("business metadata derived from the source (names, descriptions, types)", "business"),
    ("descriptions added in the catalogue (primary and secondary usage)", "business"),
    ("people (owner, steward and other roles)", "administrative"),
    ("glossary terms (folksonomy, domain taxonomy, global thesaurus)", "business"),
)
R063_COVERS = {"asset_id", "name", "kind", "source_generic", "source_specific", "contract_id",
               "domain_path", "description_status", "owner", "steward", "custodian"}


def reference_types() -> dict:
    """Which of the 21 record fields the five types cover; operational and most administrative metadata are the gap."""
    spec = {f.name: f.kind for f in ca.RECORD_SPEC}
    by_kind = {k: {"fields": sum(1 for x in spec.values() if x == k),
                   "covered": sum(1 for f, x in spec.items() if x == k and f in R063_COVERS)} for k in KINDS}
    uncovered = [f for f in spec if f not in R063_COVERS]
    return {"types": [{"type": t, "kind": k} for t, k in R063_TYPES], "by_kind": by_kind,
            "covered": len(spec) - len(uncovered), "uncovered": uncovered, "of": len(spec)}


GLOSSARY_TYPES = (
    ("free glossary (folksonomy)", "tags anyone may add", "OpenLineage tags facet; ODCS tags", "feeds the conflict register; never a definition"),
    ("domain glossary (taxonomy)", "agreed terms within one process domain", "SKOS concept scheme via dcat:theme", "the process map of Chapter 10"),
    ("global glossary (thesaurus)", "preferred, variant and related terms", "SKOS prefLabel, altLabel, related; Ossie ai_context synonyms; ODCS synonyms",
     "a variant term resolves to the approved definition, never replaces it"),
)


# ---------------------------------------------------------------------------
# 4. The Halden interchange profile: one home per concept
# ---------------------------------------------------------------------------
HOME = {c: "DCAT" for c in RECORD_FIELDS}
HOME.update({"column schema": "ODCS", "table lineage edge": "OpenLineage", "edge status and evidence": "PROV",
             "run with start, end and state": "OpenLineage", "quality result": "OpenLineage",
             "metric formula": "Ossie", "definition owner and approval": "PROV"})


def profile(home=HOME, mapping=MAPPING) -> dict:
    """Every concept has exactly one home vocabulary. Where the home carries it only by extension, Halden defines the
    term in its own namespace, documents it and names an owner for it. A home of 'none' is a problem."""
    problems, ext, by_home = [], [], defaultdict(list)
    names = {c.name: c for c in mapping}
    for c in mapping:
        h = home.get(c.name)
        if h is None:
            problems.append(f"{c.name}: no home")
            continue
        fit, term = c.terms[h]
        by_home[h].append(c.name)
        if fit == "none":
            problems.append(f"{c.name}: home {h} cannot carry it")
        elif fit == "extension":
            ext.append({"concept": c.name, "home": h, "term": term})
    extra = sorted(set(home) - set(names))
    problems += [f"{x}: home given for an unknown concept" for x in extra]
    return {"homes": {h: len(v_) for h, v_ in by_home.items()}, "extension_terms": ext,
            "extension_terms_count": len(ext), "problems": problems}


# ---------------------------------------------------------------------------
# 5. Export, import and the round trip
# ---------------------------------------------------------------------------
PERSON_URN = "user:"


def _slug(name: str) -> str:
    return name.lower().replace(" ", ".")


def _value(r: ca.Record, f: str):
    val = getattr(r, f)
    if isinstance(val, ca.Licence):
        return val.licence_id
    if isinstance(val, dt.date):
        return val.isoformat()
    if isinstance(val, tuple):
        return list(val)
    return val


def export(r: ca.Record, vocab: str, mode: str = "standard", mapping=MAPPING) -> dict:
    """Write one record in ``vocab``. ``standard`` uses native and pattern terms only; ``profile`` adds Halden's
    extension terms. People go out role-qualified, and in OpenLineage as user URNs."""
    allowed = CARRIED if mode == "standard" else CARRIED + ("extension",)
    doc = {"vocab": vocab, "version": VOCABS[vocab].pinned, "terms": {}}
    for c in mapping:
        if c.origin != "record":
            continue
        fit, term = c.terms[vocab]
        if fit not in allowed:
            continue
        val = _value(r, c.name)
        if c.name in ("owner", "steward", "custodian") and val:
            if vocab == "OpenLineage":
                prefix = "team:" if c.name == "custodian" else PERSON_URN
                val = {"name": prefix + _slug(val), "type": c.name.upper()}
            else:
                val = {"agent": val, "role": c.name}
        doc["terms"][f"{c.name}|{term}"] = val
    return doc


def import_(doc: dict) -> dict:
    """Read a document written by ``export`` back into record fields. A person field arriving as a team URN or
    an unqualified agent is refused, not guessed."""
    out, refused = {}, []
    for key, val in doc["terms"].items():
        field = key.split("|", 1)[0]
        if isinstance(val, dict) and "name" in val:
            name = val["name"]
            if field in ("owner", "steward") and not name.startswith(PERSON_URN):
                refused.append(f"{field}: '{name}' is not a person")
                continue
            val = name.split(":", 1)[1].replace(".", " ").title()
        elif isinstance(val, dict) and "agent" in val:
            if val.get("role") != field:
                refused.append(f"{field}: role '{val.get('role')}' does not match")
                continue
            val = val["agent"]
        out[field] = val
    return {"fields": out, "refused": refused}


def round_trip(r: ca.Record, vocab: str, mode: str = "standard") -> dict:
    doc = export(r, vocab, mode)
    back = import_(doc)
    lost, changed = [], []
    for f in RECORD_FIELDS:
        orig = _value(r, f)
        if f not in back["fields"]:
            lost.append(f)
        elif back["fields"][f] != orig and not (f in ("owner", "steward") and orig and back["fields"][f].lower() == orig.lower()):
            changed.append(f)
    return {"record": r.name, "vocab": vocab, "mode": mode, "fields_carried": len(RECORD_FIELDS) - len(lost),
            "lost": lost, "changed": changed, "refused": back["refused"]}


def round_trip_report(records: list[ca.Record] | None = None) -> dict:
    records = records if records is not None else ca.twenty_records()
    out = {}
    for voc in VOCAB_ORDER:
        rows = {m: [round_trip(r, voc, m) for r in records] for m in ("standard", "profile")}
        out[voc] = {
            "fields_carried_standard": rows["standard"][0]["fields_carried"],
            "fields_carried_profile": rows["profile"][0]["fields_carried"],
            "lost_standard": rows["standard"][0]["lost"],
            "lost_profile": rows["profile"][0]["lost"],
            "records_with_a_value_lost_standard": sum(1 for x, r in zip(rows["standard"], records)
                                                      if any(_value(r, f) not in (None, [], "") for f in x["lost"])),
            "records_changed": sum(1 for x in rows["profile"] if x["changed"]),
            "of": len(records), "of_fields": len(RECORD_FIELDS)}
    return out


# ---------------------------------------------------------------------------
# 6. Ravi's four tests for an export format
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Format:
    name: str
    vocab: str | None             # the open vocabulary it writes, or None for a vendor format
    version: str
    public_spec: bool             # anyone may read and implement the specification
    readers_from_two_makers: bool # Ravi's team found readers from at least two makers (Worked scenario check)
    version_in_file: bool
    change_notes_published: bool
    own_loader: bool              # Halden can load it with its own code


FORMATS: tuple[Format, ...] = (
    Format("DCAT 3 (JSON-LD) with the Halden profile", "DCAT", "3", True, True, True, True, True),
    Format("PROV-O / PROV-N", "PROV", "2013", True, True, True, True, True),
    Format("OpenLineage events", "OpenLineage", "2-0-2", True, True, True, True, True),
    Format("ODCS contract (YAML)", "ODCS", "v3.2.0", True, True, True, True, True),
    Format("Apache Ossie semantic model", "Ossie", "0.1.1", True, True, True, True, True),
    Format("Latticework catalogue package", None, "4.1", False, False, True, False, False),
)


def fields_carried(f: Format) -> int:
    """Record fields the format carries: from the mapping (standard terms plus the profile's extensions) for an open
    vocabulary; the vendor package carries all 21, which is what made it attractive."""
    if f.vocab is None:
        return len(RECORD_FIELDS)
    return sum(1 for c in MAPPING if c.origin == "record" and c.terms[f.vocab][0] != "none")
TESTS = ("public specification anyone may implement", "read by at least two independent tools",
         "version in every file and changes published", "loadable with our own code")


def acceptance(f: Format) -> dict:
    res = {TESTS[0]: f.public_spec, TESTS[1]: f.readers_from_two_makers,
           TESTS[2]: f.version_in_file and f.change_notes_published, TESTS[3]: f.own_loader}
    return {"format": f.name, "version": f.version, "tests_passed": sum(res.values()), "of": len(res),
            "accepted": all(res.values()), "record_fields_carried": fields_carried(f), "results": res}


def export_acceptance(formats=FORMATS) -> dict:
    rows = [acceptance(f) for f in formats]
    return {"rows": rows, "accepted": [r["format"] for r in rows if r["accepted"]],
            "refused": [r["format"] for r in rows if not r["accepted"]],
            "most_fields": max(rows, key=lambda r: (r["record_fields_carried"], -r["tests_passed"]))["format"]}


def inject_vendor_bump() -> dict:
    """Failure injection: the vendor's export moves from 4.1 to 4.2 overnight without notes. The loader that was
    written against 4.1 stops at the first record; the open exports are unaffected."""
    expected, found = "4.1", "4.2"
    return {"loader_expected": expected, "file_declares": found, "records_loaded": 0,
            "error": f"unknown package schema {found}; this loader reads {expected}",
            "open_exports_affected": 0}


# ---------------------------------------------------------------------------
# 7. OpenLineage run events for the inventory chain, 5 to 11 April 2027
# ---------------------------------------------------------------------------
PRODUCER = "https://example.org/halden/scheduler-openlineage-emitter/1.0"
SCHEMA_URL = "https://openlineage.io/spec/2-0-2/OpenLineage.json#/$defs/RunEvent"
NS_WH = "mssql://halden-dw/core"
NS_JOB = "halden.dpe"
NS_P19 = "file://p19-saltillo/onhand-drop"
WEEK = [dt.date(2027, 4, 5) + dt.timedelta(days=i) for i in range(7)]
NIGHTLY = ("01_stg_inventory_q_end", "02_int_inventory_owned", "03_mart_inventory_net_by_plant", "04_rpt_board_inventory")


def _rid(*parts) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "halden-run/" + "/".join(parts)))


def _evt(etype, when, job_ns, job, run_id, inputs, outputs, facets=None):
    e = {"eventType": etype, "eventTime": when.isoformat(), "producer": PRODUCER, "schemaURL": SCHEMA_URL,
         "run": {"runId": run_id, "facets": facets or {}}, "job": {"namespace": job_ns, "name": job},
         "inputs": [{"namespace": n, "name": t} for n, t in inputs], "outputs": [{"namespace": n, "name": t} for n, t in outputs]}
    return e


def _owners(table: str) -> dict | None:
    reg = ca.apply_march()
    a = reg.get(table)
    if a is None or not a.owner:
        return None
    owners = [{"name": PERSON_URN + _slug(a.owner), "type": "OWNER"}]
    if a.steward and is_person(a.steward):
        owners.append({"name": PERSON_URN + _slug(a.steward), "type": "STEWARD"})
    return {"ownership": {"owners": owners}}


def week_of_runs(graph: LineageGraph | None = None) -> list[dict]:
    """The scheduler's OpenLineage emitter, switched on for the inventory chain on Monday 5 April 2027. Inputs and
    outputs of the four SQL jobs come from what they read and write; the procedure and the workbook load are
    observed only at run time. Deterministic (UUIDv5 run ids)."""
    if graph is None:
        from pathlib import Path
        from .lineage import parse_directory
        graph, _ = parse_directory(Path(__file__).resolve().parents[2] / "pipelines" / "inventory")
    io = defaultdict(lambda: (set(), set()))
    for e in graph.edges:
        if e.level == "table":
            job = e.evidence.rsplit(".", 1)[0]
            io[job][0].add(e.source)
            io[job][1].add(e.target)
    ev = []
    for day in WEEK:
        base = dt.datetime.combine(day, dt.time(1, 0), tzinfo=dt.timezone(dt.timedelta(hours=-5)))
        # the stored procedure, called with plant P19
        rid = _rid("sp_refresh_plant_extract", "P19", day.isoformat())
        t0 = base + dt.timedelta(minutes=10)
        ev.append(_evt("START", t0, NS_JOB, "sp_refresh_plant_extract.P19", rid, [(NS_WH, "wh_inv_snapshot_daily")], []))
        ev.append(_evt("COMPLETE", t0 + dt.timedelta(minutes=4), NS_JOB, "sp_refresh_plant_extract.P19", rid,
                       [(NS_WH, "wh_inv_snapshot_daily")], [(NS_WH, "ext_P19_onhand")]))
        for i, job in enumerate(NIGHTLY):
            rid = _rid(job, day.isoformat())
            t0 = base + dt.timedelta(minutes=30 + 12 * i)
            ins = [(NS_WH, t) for t in sorted(io[job][0])]
            outs = [(NS_WH, t) for t in sorted(io[job][1])]
            ev.append(_evt("START", t0, NS_JOB, job, rid, ins, []))
            if job == "04_rpt_board_inventory" and day == dt.date(2027, 4, 8):
                continue  # the worker was restarted mid-run; no terminal event was ever sent
            ev.append(_evt("COMPLETE", t0 + dt.timedelta(minutes=7), NS_JOB, job, rid, ins, outs,
                           ))
        if day.weekday() == 0:  # Monday: the P19 workbook load
            f = (NS_P19, f"onhand_{day.isoformat()}.xlsx")
            r1 = _rid("load_onhand_workbook", day.isoformat(), "1")
            t1 = dt.datetime.combine(day, dt.time(6, 30), tzinfo=dt.timezone(dt.timedelta(hours=-6)))
            ev.append(_evt("START", t1, "halden.p19", "load_onhand_workbook", r1, [f], []))
            ev.append(_evt("FAIL", t1 + dt.timedelta(minutes=1), "halden.p19", "load_onhand_workbook", r1, [f], [],
                           {"errorMessage": {"message": "column 'Qty OH' not found", "programmingLanguage": "python"}}))
            r2 = _rid("load_onhand_workbook", day.isoformat(), "2")
            t2 = dt.datetime.combine(day, dt.time(9, 12), tzinfo=dt.timezone(dt.timedelta(hours=-6)))
            ev.append(_evt("START", t2, "halden.p19", "load_onhand_workbook", r2, [f], []))
            ev.append(_evt("COMPLETE", t2 + dt.timedelta(minutes=1), "halden.p19", "load_onhand_workbook", r2, [f],
                           [(NS_WH, "ext_P19_onhand")]))
    for e in ev:  # ownership facet on outputs, from the register
        for o in e["outputs"]:
            fac = _owners(o["name"])
            if fac:
                o["facets"] = fac
    return ev


REQUIRED_EVENT = ("eventTime", "producer", "schemaURL", "eventType", "run", "job")
EVENT_TYPES = ("START", "RUNNING", "COMPLETE", "ABORT", "FAIL", "OTHER")
TERMINAL = ("COMPLETE", "ABORT", "FAIL")


def event_problems(e: dict, pinned: str = "2-0-2") -> list[str]:
    p = [f"missing {k}" for k in REQUIRED_EVENT if k not in e]
    if e.get("eventType") not in EVENT_TYPES:
        p.append(f"eventType {e.get('eventType')!r} not in the run cycle")
    if f"/spec/{pinned}/" not in e.get("schemaURL", ""):
        p.append(f"schemaURL does not declare {pinned}")
    if not e.get("run", {}).get("runId"):
        p.append("run.runId missing")
    j = e.get("job", {})
    if not j.get("namespace") or not j.get("name"):
        p.append("job namespace or name missing")
    for o in e.get("outputs", []) + e.get("inputs", []):
        for own in o.get("facets", {}).get("ownership", {}).get("owners", []):
            if own.get("type") in ("OWNER", "STEWARD") and not own["name"].startswith(PERSON_URN):
                p.append(f"{o['name']}: {own['type'].lower()} '{own['name']}' is not a person")
    return p


def run_cycle_check(events: list[dict]) -> dict:
    """The specification asks for one START and one of COMPLETE, ABORT or FAIL per run. A run with a START and no
    terminal event is open: something stopped without saying so."""
    by_run = defaultdict(list)
    for e in events:
        by_run[e["run"]["runId"]].append(e)
    rows = []
    for rid, es in by_run.items():
        types = [e["eventType"] for e in es]
        term = [t for t in types if t in TERMINAL]
        rows.append({"run": rid, "job": es[0]["job"]["name"], "start": types.count("START"), "terminal": term,
                     "first": min(e["eventTime"] for e in es)})
    open_ = [r for r in rows if r["start"] == 1 and not r["terminal"]]
    bad = [r for r in rows if r["start"] != 1 or len(r["terminal"]) > 1]
    states = Counter(r["terminal"][0] if r["terminal"] else "open" for r in rows)
    return {"events": len(events), "runs": len(rows), "jobs": len({r["job"] for r in rows}),
            "by_state": dict(sorted(states.items())), "open_runs": [{"job": r["job"], "started": r["first"]} for r in open_],
            "malformed_runs": len(bad), "event_problems": sum(len(event_problems(e)) for e in events)}


def observed_edges(events: list[dict]) -> list[tuple[str, str, str]]:
    """Table edges observed in completed runs: (source, target, job)."""
    seen = set()
    for e in events:
        if e["eventType"] != "COMPLETE":
            continue
        for i in e["inputs"]:
            for o in e["outputs"]:
                seen.add((i["name"], o["name"], e["job"]["name"]))
    return sorted(seen)


def compare_with_parsed(graph: LineageGraph, events: list[dict]) -> dict:
    """What the runtime trace adds to the parsed graph. A parsed edge seen at run time stays parsed and gains
    evidence; an edge the parser could not resolve, seen in a completed run, becomes verified (runtime trace)."""
    parsed = {(e.source, e.target) for e in graph.edges if e.level == "table"}
    obs = {(s, t) for s, t, _ in observed_edges(events)}
    inferred = ("wh_inv_snapshot_daily", "ext_P19_onhand")   # the edge Chapter 4 recorded as inferred, confidence 0.8
    return {"parsed_table_edges": len(parsed), "observed_table_edges": len(obs),
            "parsed_and_observed": len(parsed & obs), "parsed_not_observed": sorted(parsed - obs),
            "observed_not_parsed": sorted(obs - parsed),
            "inferred_edge_observed": inferred in obs,
            "writers_of_ext_P19_onhand": sorted({j for s, t, j in observed_edges(events) if t == "ext_P19_onhand"})}


def verified_edge(events: list[dict]) -> Edge | None:
    runs = sorted({e["run"]["runId"] for e in events if e["eventType"] == "COMPLETE"
                   and any(o["name"] == "ext_P19_onhand" for o in e["outputs"])
                   and any(i["name"] == "wh_inv_snapshot_daily" for i in e["inputs"])})
    if not runs:
        return None
    return Edge("wh_inv_snapshot_daily", "ext_P19_onhand", "table", "verified",
                f"runtime trace: {len(runs)} completed OpenLineage runs of sp_refresh_plant_extract.P19, 5 to 11 Apr 2027; "
                "confirmed by Javier Trevino 13 Apr 2027")


def runs_to_prov(events: list[dict]) -> dict:
    """OpenLineage to PROV-N: a run is an activity (start and end times), its job a plan, the emitter a software
    agent; completed runs used their inputs and generated their outputs; a failed run generated nothing; an open
    run has no end. Written to match the PROV-N notation; not checked with an external PROV validator."""
    by_run = defaultdict(list)
    for e in events:
        by_run[e["run"]["runId"]].append(e)
    lines = ["document", "prefix ex <https://example.org/halden#>", "prefix run <urn:uuid:>",
             "agent(ex:scheduler_emitter, [prov:type='prov:SoftwareAgent'])"]
    ents, plans, n_gen, n_used, no_end = set(), set(), 0, 0, 0
    for rid, es in sorted(by_run.items(), key=lambda kv: min(x["eventTime"] for x in kv[1])):
        job = es[0]["job"]["name"]
        start = next((x["eventTime"] for x in es if x["eventType"] == "START"), "-")
        term = next((x for x in es if x["eventType"] in TERMINAL), None)
        end = term["eventTime"] if term else "-"
        no_end += term is None
        lines.append(f"activity(run:{rid}, {start}, {end}, [ex:job='{job}', ex:state='{term['eventType'] if term else 'open'}'])")
        plan = "ex:job_" + job.replace(".", "_")
        plans.add(plan)
        lines.append(f"wasAssociatedWith(run:{rid}, ex:scheduler_emitter, {plan})")
        for x in es:
            for i in x["inputs"]:
                ents.add(i["name"])
        for i in {i["name"] for x in es for i in x["inputs"]}:
            lines.append(f"used(run:{rid}, ex:{_ent(i)}, -)"); n_used += 1
        if term and term["eventType"] == "COMPLETE":
            for o in term["outputs"]:
                ents.add(o["name"])
                lines.append(f"wasGeneratedBy(ex:{_ent(o['name'])}, run:{rid}, {end})"); n_gen += 1
    lines[4:4] = [f"entity({p}, [prov:type='prov:Plan'])" for p in sorted(plans)] + [f"entity(ex:{_ent(x)})" for x in sorted(ents)]
    lines.append("endDocument")
    return {"activities": len(by_run), "entities": len(ents), "plans": len(plans), "used": n_used, "generated": n_gen,
            "activities_without_end": no_end, "text": "\n".join(lines)}


def _ent(name: str) -> str:
    return name.replace(".", "_").replace("-", "_")


def inject_team_owner(events: list[dict]) -> list[dict]:
    """Failure injection: an emitter configured with the custodian team as owner of ext_P19_onhand. OpenLineage's
    schema accepts it; Halden's test does not."""
    ev = copy.deepcopy(events)
    for e in ev:
        for o in e["outputs"]:
            if o["name"] == "ext_P19_onhand" and "facets" in o:
                o["facets"]["ownership"]["owners"][0]["name"] = "team:data-platform-engineering"
    return ev


# ---------------------------------------------------------------------------
# 8. Two data contracts against ODCS v3.2.0
# ---------------------------------------------------------------------------
DC_001 = {  # written in October 2026 against v3.0.2, before a steward was named
    "apiVersion": "v3.0.2", "kind": "DataContract", "id": "DC-001", "name": "rpt_board_inventory", "version": "1.2.0",
    "status": "active", "domain": "Account", "dataProduct": "board inventory figure",
    "team": [{"username": "walt.brubaker", "role": "owner", "name": "Walt Brubaker"},
             {"username": "data-office", "role": "steward", "name": "Data Office"}],
    "schema": [{"id": "rpt_board_inventory", "name": "rpt_board_inventory", "physicalType": "table",
                "authoritativeDefinitions": [{"type": "businessDefinition", "url": "https://register.halden.example/def/INV-FIN-Q"}]}],
}
DC_005 = {
    "apiVersion": "v3.2.0", "kind": "DataContract", "id": "DC-005", "name": "copilot_query_log", "version": "1.0.1",
    "status": "active", "domain": "Assure",
    "team": {"name": "Data tooling", "members": [{"username": "hannah.voss", "role": "owner", "name": "Hannah Voss"},
                                                 {"username": "hannah.voss", "role": "steward", "name": "Hannah Voss"}]},
    "schema": [{"id": "copilot_query_log", "name": "copilot_query_log", "physicalType": "table"}],
    "slaProperties": [{"property": "retention", "value": 1, "unit": "y"}],
}
ODCS_REQUIRED = ("apiVersion", "kind", "id", "version")


def _members(doc: dict) -> list[dict]:
    t = doc.get("team")
    if isinstance(t, list):
        return t
    if isinstance(t, dict):
        return t.get("members", [])
    return []


def odcs_check(doc: dict, pinned: str = "v3.2.0") -> dict:
    """Errors stop the contract from being published; warnings are announced breaks. Halden adds one rule the
    standard does not have: a member with role owner and one with role steward, each a person."""
    err, warn = [], []
    for k in ODCS_REQUIRED:
        if not doc.get(k):
            err.append(f"{doc.get('id', '?')}: {k} missing (required by ODCS)")
    if doc.get("kind") and doc["kind"] != "DataContract":
        err.append(f"{doc.get('id')}: kind must be DataContract")
    if doc.get("apiVersion") and doc["apiVersion"] != pinned:
        warn.append(f"{doc.get('id')}: written against {doc['apiVersion']}, pinned {pinned}")
    if isinstance(doc.get("team"), list):
        warn.append(f"{doc.get('id')}: team as an array is deprecated since v3.1.0 and will be removed in v4")
    if "dataProduct" in doc:
        warn.append(f"{doc.get('id')}: dataProduct is deprecated since v3.1.0")
    for role in ("owner", "steward"):
        ms = [m for m in _members(doc) if str(m.get("role", "")).lower() == role]
        if not ms:
            err.append(f"{doc.get('id', '?')}: no team member with role {role} (Halden rule)")
        elif not any(is_person(m.get("name") or "") for m in ms):
            err.append(f"{doc.get('id')}: {role} '{ms[0].get('name') or ms[0].get('username')}' is not a person (Halden rule)")
    return {"contract": doc.get("id"), "errors": err, "warnings": warn}


def migrate_odcs(doc: dict, register: dict | None = None) -> dict:
    """Move a contract to v3.2.0: team becomes an object, dataProduct goes, and owner and steward are taken from
    the register, which is their only source of record. The contract version is bumped (minor)."""
    register = register if register is not None else ca.apply_march()
    d = copy.deepcopy(doc)
    d["apiVersion"] = "v3.2.0"
    d.pop("dataProduct", None)
    a = register.get(d["name"])
    members = []
    if a is not None and a.owner:
        members.append({"username": _slug(a.owner), "role": "owner", "name": a.owner})
    if a is not None and a.steward:
        members.append({"username": _slug(a.steward), "role": "steward", "name": a.steward})
    d["team"] = {"name": d["name"] + " team", "members": members}
    major, minor, _ = (int(x) for x in d["version"].split("."))
    d["version"] = f"{major}.{minor + 1}.0"
    return d


# ---------------------------------------------------------------------------
# 9. One definition as an Ossie semantic model, 0.1.1 and 0.3.0.dev0
# ---------------------------------------------------------------------------
HALDEN_EXT = {"definition_id": "INV-FIN-Q", "owner": "Walt Brubaker", "status": "approved",
              "register": "https://register.halden.example/def/INV-FIN-Q"}


def ossie_doc_011() -> dict:
    """INV-FIN-Q written as an Ossie 0.1.1 document (model inside a semantic_model array; extension data as a
    JSON-encoded string, as 0.1.1 had it)."""
    return {"version": "0.1.1", "semantic_model": [{
        "name": "halden_inventory",
        "description": "Group net inventory at quarter end for board purposes",
        "datasets": [{"name": "rpt_board_inventory", "source": "halden_dw.core.rpt_board_inventory",
                      "fields": [{"name": "quarter_end", "expression": {"dialects": [{"dialect": "ANSI_SQL", "expression": "quarter_end"}]},
                                  "dimension": {"is_time": True}}]}],
        "metrics": [{"name": "group_net_inventory_usd",
                     "expression": {"dialects": [{"dialect": "ANSI_SQL", "expression": "SUM(rpt_board_inventory.net_inventory_usd)"}]},
                     "description": "Owned inventory, net of the EO reserve, quarter-end snapshot, after manual adjustments",
                     "ai_context": {"synonyms": ["net inventory", "inventory (board)"]}}],
        "custom_extensions": [{"vendor_name": "HALDEN", "data": json.dumps(HALDEN_EXT)}]}]}


def ossie_check(doc: dict, version: str = "0.1.1") -> dict:
    """Structural check against one Ossie version, plus Halden's rule that the register id, owner and status travel
    with every definition (Ossie has no owner field, so they ride in an extension)."""
    err = []
    if version == "0.1.1":
        if doc.get("version") != "0.1.1":
            err.append(f"declares {doc.get('version')!r}, expected 0.1.1")
        models = doc.get("semantic_model")
        if not isinstance(models, list) or not models:
            err.append("semantic_model array missing")
            models = []
        ext_key = "custom_extensions"
    else:
        if doc.get("version") != version:
            err.append(f"declares {doc.get('version')!r}, expected {version}")
        if "semantic_model" in doc:
            err.append("semantic_model array is not accepted (one model per document at the root)")
        if "custom_extensions" in json.dumps(doc):
            err.append("custom_extensions is renamed nonportable_extensions; the old name is not accepted")
        models = [doc] if "datasets" in doc else []
        ext_key = "nonportable_extensions"
    for m in models:
        if not m.get("name") or not m.get("datasets"):
            err.append("model needs a name and a non-empty datasets array")
        exts = [x for x in m.get(ext_key, []) if x.get("vendor_name") == "HALDEN"]
        data = {}
        for x in exts:
            data = json.loads(x["data"]) if isinstance(x.get("data"), str) else (x.get("data") or {})
            if version != "0.1.1" and isinstance(x.get("data"), str):
                err.append("extension data must be an object, not a JSON-encoded string")
        for k in ("definition_id", "owner", "status"):
            if not data.get(k):
                err.append(f"Halden extension: {k} missing (the definition has lost its authority)")
    return {"version_tested": version, "errors": err, "passes": not err}


def migrate_ossie(doc: dict, target: str = "0.3.0.dev0") -> dict:
    """The migration the 0.3.0.dev0 notes describe: move the single model to the root, rename custom_extensions to
    nonportable_extensions with data as an object, declare the new version. Nothing is dropped."""
    m = copy.deepcopy(doc["semantic_model"][0])
    exts = m.pop("custom_extensions", [])
    m["nonportable_extensions"] = [{"vendor_name": x["vendor_name"],
                                    "data": json.loads(x["data"]) if isinstance(x["data"], str) else x["data"]} for x in exts]
    return {"version": target, **m}


def naive_migrate_ossie(doc: dict, target: str = "0.3.0.dev0") -> dict:
    """Failure injection: a converter that flattens the model and deletes keys the new schema rejects, instead of
    renaming them. It validates structurally and silently loses the owner."""
    m = copy.deepcopy(doc["semantic_model"][0])
    m.pop("custom_extensions", None)
    return {"version": target, **m}


# ---------------------------------------------------------------------------
# 10. The versioned interoperability test
# ---------------------------------------------------------------------------
def versioned_test(events: list[dict] | None = None, records: list[ca.Record] | None = None,
                   contracts=None, ossie=None, migrate_with=migrate_ossie) -> dict:
    """Every artefact Halden exchanges, tested against its pinned version and, where one is published, the next.
    Columns: declared version; structure; lossless round trip under the profile; Halden's rules for people.
    Result per artefact: pass, warn (an announced break) or fail."""
    records = records if records is not None else ca.twenty_records()
    events = events if events is not None else week_of_runs()
    contracts = contracts if contracts is not None else (DC_001, DC_005)
    ossie = ossie if ossie is not None else ossie_doc_011()
    rows = []
    for r in records:
        rt = round_trip(r, "DCAT", "profile")
        ok = not rt["lost"] and not rt["changed"] and not rt["refused"]
        rows.append({"artefact": f"DCAT record {r.name}", "pinned": "fail" if not ok else "pass", "next": "n/a",
                     "notes": rt["lost"] + rt["changed"] + rt["refused"]})
    rc = run_cycle_check(events)
    probs = [p for e in events for p in event_problems(e)]
    state = "fail" if probs or rc["open_runs"] or rc["malformed_runs"] else "pass"
    rows.append({"artefact": f"OpenLineage events, week of 5 Apr ({rc['events']} events, {rc['runs']} runs)",
                 "pinned": state, "next": "n/a",
                 "notes": sorted(set(probs)) + [f"open run: {o['job']} started {o['started']}" for o in rc["open_runs"]]})
    prov = runs_to_prov(events)
    rows.append({"artefact": "PROV-N document from the week's runs", "pinned": "pass" if prov["activities"] else "fail",
                 "next": "n/a", "notes": [f"{prov['activities_without_end']} activity without an end time"] if prov["activities_without_end"] else []})
    for c in contracts:
        chk = odcs_check(c)
        state = "fail" if chk["errors"] else ("warn" if chk["warnings"] else "pass")
        nxt = "fail" if isinstance(c.get("team"), list) else state
        rows.append({"artefact": f"ODCS contract {c['id']}", "pinned": state, "next": nxt,
                     "notes": chk["errors"] + chk["warnings"]})
    a = ossie_check(ossie, "0.1.1")
    b = ossie_check(ossie, "0.3.0.dev0")
    m = ossie_check(migrate_with(ossie), "0.3.0.dev0")
    rows.append({"artefact": "Ossie model for INV-FIN-Q (as written, 0.1.1)", "pinned": "pass" if a["passes"] else "fail",
                 "next": "pass" if b["passes"] else "fail", "notes": b["errors"]})
    rows.append({"artefact": "Ossie model for INV-FIN-Q (after migration to 0.3.0.dev0)", "pinned": "n/a",
                 "next": "pass" if m["passes"] else "fail", "notes": m["errors"]})
    cnt = Counter(r["pinned"] for r in rows)
    nxt = Counter(r["next"] for r in rows if r["next"] != "n/a")
    return {"artefacts": len(rows), "pinned": dict(sorted(cnt.items())), "next": dict(sorted(nxt.items())),
            "rows": rows, "passes_pinned": cnt.get("fail", 0) == 0,
            "fails_next": [r["artefact"] for r in rows if r["next"] == "fail"]}


def versioned_test_after_fixes() -> dict:
    """14 April 2027: DC-001 migrated from the register, the open run closed by a rerun (its FAIL and COMPLETE
    recorded), the Ossie copy migrated with the proper converter."""
    ev = week_of_runs()
    day = dt.date(2027, 4, 8)
    rid = _rid("04_rpt_board_inventory", day.isoformat())
    start = next(e for e in ev if e["run"]["runId"] == rid)
    ev.append(_evt("ABORT", dt.datetime.fromisoformat(start["eventTime"]) + dt.timedelta(hours=5), NS_JOB,
                   "04_rpt_board_inventory", rid, [(i["namespace"], i["name"]) for i in start["inputs"]], [],
                   {"errorMessage": {"message": "worker restarted; run closed by the operator", "programmingLanguage": "text"}}))
    rid2 = _rid("04_rpt_board_inventory", day.isoformat(), "rerun")
    t = dt.datetime.fromisoformat(start["eventTime"]) + dt.timedelta(hours=5, minutes=10)
    ins = [(i["namespace"], i["name"]) for i in start["inputs"]]
    ev.append(_evt("START", t, NS_JOB, "04_rpt_board_inventory", rid2, ins, []))
    ev.append(_evt("COMPLETE", t + dt.timedelta(minutes=7), NS_JOB, "04_rpt_board_inventory", rid2, ins,
                   [(NS_WH, "rpt_board_inventory")]))
    return versioned_test(events=ev, contracts=(migrate_odcs(DC_001), DC_005))


# ---------------------------------------------------------------------------
# 11. Scoreboard, Copperfield and the chapter run
# ---------------------------------------------------------------------------
def scoreboard(graph=None, names=None, registry=None) -> dict:
    after = ca.apply_march()
    out = {"datasets_signable": f"{signable(after)['count']} of {signable(after)['of']}",
           "approved_descriptions": f"0 of {ca.denominator()['governable_assets']}"}
    if graph is not None:
        ev = week_of_runs(graph)
        e = verified_edge(ev)
        agents0 = v.AGENTS
        agents1 = tuple(agent_after_edge(a, e) if (a.agent_id == "A3" and e is not None) else a for a in v.AGENTS)
        r0 = v.readiness(agents0, names, registry, after, graph)
        r1 = v.readiness(agents1, names, registry, after, graph)
        out["agents_able_to_start_before"] = f"{r0['can_start']} of {r0['total']}"
        out["agents_able_to_start_after"] = f"{r1['can_start']} of {r1['total']}"
        out["a3_blockers_before"] = next(a["blockers"] for a in r0["agents"] if a["agent"] == "A3")
        out["a3_blockers_after"] = next(a["blockers"] for a in r1["agents"] if a["agent"] == "A3")
    led = om.ledger_with_service_claim()
    out["claims_by_status"] = cl.status_counts(led)
    out["claims_total"] = len(led)
    return out


CD_02_CONTRACT = {"apiVersion": "v3.2.0", "kind": "DataContract", "id": "CD-02", "name": "covenant workbook",
                  "status": "active", "domain": "Account",
                  "team": {"name": "Finance", "members": [{"username": "paul.brenner", "role": "CFO", "name": "Paul Brenner"},
                                                          {"username": "marta.kowalczyk", "role": "analyst", "name": "Marta Kowalczyk"}]},
                  "description": {"purpose": "Borrowing-base inventory figure for the bank covenant",
                                  "authoritativeDefinitions": [{"type": "businessDefinition", "url": "loan agreement, clauses 7.2 and 7.3"}]}}


def copperfield() -> dict:
    """Copperfield Dairy: one contract with the bank, written in ODCS, checked, fixed (Worked scenario)."""
    before = odcs_check(CD_02_CONTRACT)
    fixed = copy.deepcopy(CD_02_CONTRACT)
    fixed["version"] = "1.0.0"
    fixed["team"]["members"] = [{"username": "paul.brenner", "role": "owner", "name": "Paul Brenner"},
                                {"username": "marta.kowalczyk", "role": "steward", "name": "Marta Kowalczyk"}]
    after = odcs_check(fixed)
    return {"errors_before": before["errors"], "errors_after": after["errors"], "warnings_after": after["warnings"]}


def run_chapter(graph=None, names=None, registry=None) -> dict:
    ev = week_of_runs(graph)
    rc = run_cycle_check(ev)
    prov = runs_to_prov(ev)
    out = {
        "vocabularies": {k: dataclasses.asdict(x) for k, x in VOCABS.items()},
        "mapping_problems": mapping_problems(),
        "coverage_all": coverage(),
        "coverage_record_fields": coverage(origin="record"),
        "gap": gap(),
        "owner_carriage": owner_carriage(),
        "reference_types": reference_types(),
        "profile": profile(),
        "round_trip": round_trip_report(),
        "export_acceptance": export_acceptance(),
        "vendor_bump_injection": inject_vendor_bump(),
        "run_cycle": rc,
        "compare_with_parsed": compare_with_parsed(graph, ev) if graph is not None else None,
        "verified_edge": dataclasses.asdict(verified_edge(ev)),
        "prov_from_runs": {k: x for k, x in prov.items() if k != "text"},
        "team_owner_injection": sorted({p for e in inject_team_owner(ev) for p in event_problems(e)}),
        "odcs": {"DC-001": odcs_check(DC_001), "DC-005": odcs_check(DC_005),
                 "DC-001_migrated": odcs_check(migrate_odcs(DC_001)),
                 "DC-001_migrated_team": migrate_odcs(DC_001)["team"], "DC-001_migrated_version": migrate_odcs(DC_001)["version"]},
        "ossie": {"as_written_0.1.1": ossie_check(ossie_doc_011(), "0.1.1"),
                  "as_written_against_0.3.0.dev0": ossie_check(ossie_doc_011(), "0.3.0.dev0"),
                  "migrated": ossie_check(migrate_ossie(ossie_doc_011()), "0.3.0.dev0"),
                  "naive_migration": ossie_check(naive_migrate_ossie(ossie_doc_011()), "0.3.0.dev0")},
        "versioned_test_as_found": {k: x for k, x in versioned_test(events=ev).items() if k != "rows"},
        "versioned_test_as_found_rows": [r for r in versioned_test(events=ev)["rows"] if r["pinned"] != "pass" or r["next"] not in ("pass", "n/a")],
        "versioned_test_after_fixes": {k: x for k, x in versioned_test_after_fixes().items() if k != "rows"},
        "versioned_test_after_fixes_rows": [r for r in versioned_test_after_fixes()["rows"] if r["pinned"] not in ("pass", "n/a") or r["next"] not in ("pass", "n/a")],
        "copperfield": copperfield(),
        "scoreboard": scoreboard(graph, names, registry),
    }
    return out


def mapping_markdown() -> str:
    lines = ["# Halden interchange profile: metadata mapping (halden-kit ch11)", "",
             "Fit: N native, P documented pattern, X extension only, - not carried. Home: the one vocabulary Halden "
             "exchanges the concept in.", "",
             "| Concept | Kind | " + " | ".join(f"{VOCABS[x].name.split(',')[0]} {VOCABS[x].pinned}" for x in VOCAB_ORDER) + " | Home |",
             "|---|---|" + "---|" * len(VOCAB_ORDER) + "---|"]
    ab = {"native": "N", "pattern": "P", "extension": "X", "none": "-"}
    for c in MAPPING:
        cells = []
        for voc in VOCAB_ORDER:
            fit, term = c.terms[voc]
            cells.append(f"{ab[fit]} `{term}`" if term else "-")
        lines.append(f"| {c.name} | {c.kind} | " + " | ".join(cells) + f" | {HOME[c.name]} |")
    pr = profile()
    lines += ["", f"Extension terms Halden defines and owns: {pr['extension_terms_count']}.", ""]
    lines += [f"- `{x['term']}` ({x['concept']})" for x in pr["extension_terms"]]
    return "\n".join(lines) + "\n"
