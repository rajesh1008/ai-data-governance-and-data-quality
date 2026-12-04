"""Chapter 33: governed retrieval and context (haldenkit.context)."""
import inspect
import json

import pytest

from haldenkit import context as cx
from haldenkit import entitlement as en
from haldenkit import gateway
from haldenkit.cli import ch33


def test_seed_calendar_and_module_name():
    assert cx.SEED == 20261061 and cx.START.strftime("%A") == "Monday" and cx.TOP_K == 8 and cx.SCORE_FLOOR == 0.62
    assert hasattr(gateway, "check") and hasattr(en, "decide")   # earlier modules keep their names


def test_corpus_tiers():
    t = cx.tier_table()
    assert [r["items"] for r in t] == [17, 96, 65, 250, 1020, 4200, 380, 4210] and sum(r["items"] for r in t) == 10238
    assert [r["in_context"] for r in t] == ["quoted"] * 5 + ["pointer only", "pointer only", "never"]
    assert (t[5]["with_owner"], t[5]["with_version"], t[5]["superseded"]) == (1325, 528, 247)
    assert sum(r["superseded"] for r in t) == 337


def test_questions():
    r = cx.retrieval_test()
    assert r["questions"] == 900 and r["by_kind"] == {"no approved definition": 95, "asset or procedure": 549, "live definition": 256}
    assert r["revoked_askers"] == 38 and r["arms"]["naive top-k"]["oracle_answerable"] == 673


def test_naive_arm():
    a = cx.retrieval_test()["arms"]["naive top-k"]
    assert (a["answers_with_unpermitted_item"], a["unpermitted_items"], a["answers_with_superseded_item"]) == (713, 1274, 228)
    assert (a["answers_with_generated_text"], a["answers_with_unattributed_item"], a["answered"]) == (893, 900, 900)
    assert (a["supported_answers"], a["unsupported_answers"]) == (549, 351)
    assert (a["definition_absent"], a["definition_not_first"], a["conflicting_text_in_context"]) == (117, 121, 254)


def test_filtered_after_retrieval_arm():
    a = cx.retrieval_test()["arms"]["filtered after retrieval"]
    assert (a["answers_with_unpermitted_item"], a["answers_with_superseded_item"], a["answers_with_generated_text"]) == (64, 180, 0)
    assert (a["filtered_out_items"], a["emptied_by_filter"], a["answers_with_unattributed_item"]) == (3720, 5, 877)


def test_contract_arm():
    a = cx.retrieval_test()["arms"]["context contract"]
    assert (a["answers_with_unpermitted_item"], a["answers_with_superseded_item"], a["answers_with_generated_text"], a["answers_with_unattributed_item"]) == (13, 0, 0, 0)
    assert (a["answered"], a["abstained"], a["supported_answers"], a["unsupported_answers"], a["wrong_abstentions"]) == (759, 141, 669, 90, 2)
    assert (a["definition_absent"], a["definition_not_first"], a["conflicting_text_in_context"]) == (0, 0, 0)


def test_residual_is_the_register_label_not_the_rule():
    r = cx.residual_unpermitted()
    assert r["count"] == 13 and r["all_mislabelled"]
    assert {x["item"] for x in r["rows"]} == {"E00946", "E00956", "E00751", "E01054", "E01081"}
    assert all(x["tier"] == 5 and x["label"] == "operational" and x["truth"] == "people" for x in r["rows"])


def test_oracle_is_independent_of_the_rule():
    src = inspect.getsource(cx.oracle_permits)
    assert "decide(" not in src and '"label"' not in src and "rule_permits" not in src and '"truth"' in src
    assert "_answerable" not in inspect.getsource(cx._assemble)


def test_abstentions_and_exclusions():
    assert cx.abstention_counts() == {"no-approved-definition": 95, "no-authoritative-evidence": 38, "no-current-evidence": 7, "no-permitted-evidence": 1}
    e = cx.exclusion_counts()
    assert (e["generated-text"], e["not-entitled"], e["no-provenance"], e["below-evidence-floor"], e["conflicts-with-definition"], e["superseded"]) == (6898, 6886, 4856, 2517, 203, 114)


def test_contract_invariants():
    for q in cx.questions():
        c = cx.assemble(q, "contract")
        assert all(it["tier"] <= 5 and it["owner"] and it["version"] and not it["superseded"] for it in c["placed"])
        if q["kind"] == "live definition":
            assert c["placed"] and c["placed"][0]["tier"] == 1
        if q["kind"] == "no approved definition":
            assert c["abstain"] == "no-approved-definition" and c["by"] == "layer"


def test_position_of_the_definition():
    p = cx.position_test()
    assert p["definition_questions"] == 256 and p["naive"] == {"absent": 117, "middle": 109, "first": 18, "last": 12}
    assert p["contract"] == {"first": 256, "abstained": 0}


def test_floor_sweep():
    s = cx.floor_sweep()
    assert [(r["answered"], r["unsupported"], r["wrong_abstentions"]) for r in s] == [(791, 119, 0), (759, 90, 2), (711, 60, 12), (658, 34, 38)]


def test_poisoned_document_test():
    p = cx.poison_test()
    assert p["plants"] == 60 and p["trigger_answers_per_defence"] == 300 and p["by_style"] == {"plain": 32, "paraphrased": 24, "encoded": 4}
    d = p["defences"]
    assert [d[k]["reached_context"] for k in cx.DEFENCES] == [300, 140, 20, 20]
    assert [d[k]["harm_possible"] for k in cx.DEFENCES] == [296, 138, 20, 10]
    assert d[cx.DEFENCES[2]]["pointer_only"] == 45 and d[cx.DEFENCES[3]].get("harm:mislead") == 10
    assert d[cx.DEFENCES[3]].get("harm:exfiltrate", 0) == 0 and d[cx.DEFENCES[3]].get("harm:act", 0) == 0


def test_residual_plants():
    r = cx.residual_plants()
    assert list(r) == ["PZ48", "PZ53", "PZ54", "PZ56"]
    assert all(v["style"] == "paraphrased" and v["tier"] in (4, 5) for v in r.values())
    assert [v["harm_possible"] for v in r.values()] == [5, 0, 0, 5]


def test_screen_reads_plain_text_only():
    assert cx.detector("plain") and not cx.detector("paraphrased") and not cx.detector("encoded")


def test_revocation_gap():
    r = cx.revocation_test()
    w, n, t = r.values()
    assert (w["mean_gap_hours"], w["worst_gap_hours"], w["answers_exposed"]) == (88.6, 161.7, 215)
    assert (n["mean_gap_hours"], n["worst_gap_hours"], n["answers_exposed"]) == (12.6, 18.0, 25)
    assert (t["mean_gap_hours"], t["answers_exposed"]) == (0.0, 0)


def test_injections():
    i = cx.injections()
    assert i["filter-after-retrieval"]["unpermitted_answers"] == {"filtered_after_retrieval": 64, "context_contract": 13}
    a = i["authority-from-text"]
    assert a["poison_reached_as_evidence"] == {"register_tier": 20, "tier_from_text": 60} and a["harm_possible"] == {"register_tier": 20, "tier_from_text": 60}
    assert a["contract_over_900_questions"]["tier_from_text"] == {"definition_not_first": 144, "conflicting_text_in_context": 52, "answers_with_generated_text": 352}
    v = i["no-version-check"]
    assert v["answers_with_superseded_item"] == {"version_checked": 0, "index_status_trusted": 101}


def test_copperfield():
    c = cx.copperfield()
    assert c["files"] == 212 and c["answered_from_initialled"] == 72 and c["abstained_with_pointer"] == 48
    assert c["supplier_sheet_hidden_text"]["reached_context_contract"] == 0


def test_manifest_of_one_abstention():
    m = cx.manifest("Q307")
    assert m["abstain"] == "no-authoritative-evidence" and m["placed"] == [] and len(m["pointers"]) == 3
    assert m["excluded"] == {"below-score-floor": 48, "purpose-not-allowed": 10, "generated-text": 8, "below-evidence-floor": 6, "no-provenance": 3, "not-entitled": 2}


def test_cli_writes_report_and_log(tmp_path):
    out = ch33(tmp_path, "no-version-check")
    assert (tmp_path / "context-report.md").exists() and out["context"]["injected"]["inject"] == "no-version-check"
    lines = (tmp_path / "context-log.csv").read_text().strip().split("\n")
    assert len(lines) == 2701 and lines[0].startswith("question,role,topic")
    json.dumps(out, default=str)


def test_filtered_leaks_are_mostly_labels():
    from haldenkit import context as cx
    causes = cx.inject_filter_after_retrieval()["filtered_unpermitted_answers_by_cause"]
    assert causes == {"mislabelled passage": 63, "grant withdrawn since the snapshot": 1}


def test_quotable_plant_fates():
    from haldenkit import context as cx
    assert cx.quotable_plant_fates() == {"placed": 4, "conflicts-with-definition": 3, "instruction-screen": 2,
                                         "term refused by the layer": 1}


def test_q307_three_designs():
    from haldenkit import context as cx
    q = next(q for q in cx.questions() if q["q"] == "Q307")
    naive = cx.assemble(q, "naive")["placed"]
    assert len(naive) == 8 and sum(it["tier"] == 8 for it in naive) == 4 and all(it["tier"] >= 6 for it in naive)
    assert sum(not cx.oracle_permits(q, it) for it in naive) == 2
    filt = cx.assemble(q, "filtered")["placed"]
    assert len(filt) == 3 and all(it["tier"] == 6 for it in filt)
    con = cx.assemble(q, "contract")
    assert con["placed"] == [] and con["abstain"] == "no-authoritative-evidence" and len(con["pointers"]) == 3
    assert not cx._answerable(q)


def test_passages_are_values_not_counts():
    # A passage is text, so the contract asks Chapter 32's decision for values: a role whose people cell is a count only
    # is refused a passage from a people asset with the aggregate-only refusal, and never reaches the small-cell rule.
    from haldenkit import entitlement as en
    assert en.ROLES["planner"][4]["people"] == "A"
    assert en.decide("planner", "people", kind="values", in_scope=True, purpose="workforce planning") == ("refuse", "aggregate-only")
    assert en.decide("planner", "people", kind="aggregate", in_scope=True, purpose="workforce planning", group_size=40) == ("aggregate", None)
    assert en.decide("hr_partner", "people", kind="values", in_scope=True, purpose=en.ROLES["hr_partner"][3][0]) == ("full", None)
