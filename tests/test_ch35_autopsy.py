"""Chapter 35: autopsy of the override that slipped into the layer (haldenkit.autopsy_layer)."""
import json

from haldenkit import autopsy_layer as al
from haldenkit import nl2sql_eval as nq
from haldenkit import semantic_layer as sl
from haldenkit.cli import ch35


def test_seed_dates_and_module_names():
    assert al.SEED == 20261063 and al.CONCEPT == 1
    days = [d.strftime("%a") for d in (al.REVIEW, al.EDIT, al.APPROVED, al.LIVE, al.PACK, al.OPENED, al.AUTOPSY, al.SESSION, al.RELEASE, al.CLOSED, al.SEPT_PACK)]
    assert days == ["Tue", "Mon", "Tue", "Wed", "Thu", "Fri", "Thu", "Tue", "Thu", "Thu", "Thu"]
    assert hasattr(nq, "compile_request") and hasattr(sl, "classify_change")     # earlier modules keep their names


def test_order_book():
    b = al.book_summary()
    assert (b["order_lines"], b["lines_due"], b["cancelled"], b["under_customer_hold"]) == (13300, 12277, 404, 619)
    assert (b["p19_lines_due"], b["p19_customer_collect_due"], b["p19_lines_due_july"], b["customer_collect_lines_due"]) == (918, 175, 128, 467)


def test_two_numbers_and_the_oracle():
    t = al.two_numbers()
    assert (t["board_pack_page_9"], t["copilot_in_operations_update"], t["oracle"]) == (0.8327, 0.8446, 0.8327)
    assert (t["due"], t["on_time_pack"], t["on_time_copilot"], t["gap_points"]) == (1757, 1463, 1484, 1.19)
    assert t["pack_hash"] != t["copilot_hash"]
    e = al.effect()
    assert (e["plant P19"]["definition"], e["plant P19"]["with_override"], e["plant P19"]["due"]) == (0.7266, 0.8906, 128)
    assert (e["region Mexico"]["definition"], e["region Mexico"]["with_override"]) == (0.7663, 0.8284)


def test_oracle_agrees_with_the_compiler_on_every_reference_request():
    assert all(al.run(k, v, m)["value"] == al.oracle(k, v, m)["value"] for k, v, m in al.reference_set())


def test_the_override_missed_what_it_was_for():
    c = al.collect_lines()
    assert (c["customer_collect_lines_due"], c["late_under_definition"], c["ready_by_promise_but_collected_late"], c["made_on_time_by_the_override"]) == (32, 13, 7, 0)
    m = al.what_the_override_moved()
    assert m["verdict_changed"] == 21 and list(m["by_kind"]) == ["carrier lines late at the customer, dispatched by the promise"]


def test_old_process_called_it_a_description_change():
    o = al.old_process()
    assert o["class"] == "description" and o["required_signers"] == ["steward"] and o["merged"]
    assert o["code_owner_by_file"]["overrides/on-time-delivery.yml"] is None
    assert al.override_file_text().splitlines()[1:] == ["concept: CNF-001", "plant: P19", "time_basis: dispatch"]


def test_semantic_diff_rule():
    d = al.semantic_diff()
    assert (d["reference_requests"], d["compiled_text_changed"], d["values_moved"], d["closed_months_moved"]) == (231, 231, 42, 36)
    assert d["moved_by_slice"] == {"group": 7, "region": 7, "segment": 21, "plant": 7}
    assert d["class"] == "semantic (by effect)" and d["largest_move"]["slice"] == "plant P19"
    assert al.figures_moved_statement().startswith("42 of 231 reference requests move")


def test_owner_routing():
    r = al.test_owner_routing()
    assert r["july_change"]["decision"] == "refused" and r["july_change"]["missing"] == ["Marcus Odell"]
    assert (r["with_owner_signature"], r["service_credential_alone"], r["ownership_map_as_it_was"]) == ("merged", "refused", "refused")
    assert r["ownership_map_as_it_was_reasons"] == ["no owner for path: overrides/on-time-delivery.yml"]


def test_single_definition_test():
    s = al.single_definition_test()
    assert (s["requests"], s["paths"], s["disagreements"], s["passed"]) == (231, 5, 42, False)
    assert s["wrong_by_path"] == {"copilot": 42, "agents": 42, "plant dashboards": 42, "board pack": 0, "plant bonus": 0}
    assert al.single_definition_test(override_live=False)["disagreements"] == 0


def test_exception_register():
    x = al.test_exception_register()
    assert x["entry_errors"] == [] and x["open_ended_errors"] == ["E-expiry: missing"]
    assert (x["before_effective"]["value"], x["in_force"]["value"], x["after_expiry"]["value"]) == (0.7266, 0.7812, 0.7266)
    assert x["in_force"]["labels"] == ["includes EXC-OTD-001 (customer-collect lines ready on time)"]
    assert x["unregistered_override"]["decision"] == "refused"
    f = al.exception_effect()
    assert (f["group"], f["p19"], f["plants_moved"], f["lines_made_on_time_group"]) == ([0.8327, 0.8418], [0.7266, 0.7812], 8, 16)


def test_window_of_served_answers():
    w = al.window()
    assert (w["working_days_live"], w["requests"], w["served_a_different_value"], w["different_for_closed_months"]) == (28, 1675, 786, 357)
    assert w["by_route"] == {"copilot": 1026, "agents": 649} and w["different_by_route"] == {"copilot": 495, "agents": 291}
    assert w["distinct_askers_affected"] == 334 and len(w["agents_affected"]) == 3


def test_scoreboard_line_and_fall():
    line = al.scoreboard_line()
    assert [w["served_with_more_than_one_value"] for w in line] == [0, 42, 42, 42, 42, 42, 42, 0, 0, 0, 0, 0]
    s = al.scoreboard()
    assert s["falls_recorded"] == 4 and s["gate_register_entries"] == 20 and s["after_release"] == 0


def test_weekly_run_counterfactual():
    c = al.weekly_run_counterfactual()
    assert c["first_failing_monday"] == "2029-07-16" and c["days_after_live"] == 5
    assert (c["requests_before"], c["different_before"], c["requests_from_that_monday"], c["different_from_that_monday"]) == (192, 76, 1483, 710)
    assert c["requests_before"] + c["requests_from_that_monday"] == 1675
    assert c["different_before"] + c["different_from_that_monday"] == 786


def test_injections():
    i = al.injections()
    assert i["classify-by-record"]["class"] == "description" and i["classify-by-record"]["values_moved_unseen"] == 42
    assert i["bypass-for-sync"]["decision"] == "merged (bypass)" and i["bypass-for-sync"]["single_definition_disagreements"] == 42
    assert i["exception-without-expiry"]["validator_errors"] == ["E-expiry: more than a year after the effective date"]
    assert [y["value_if_applied"] for y in i["exception-without-expiry"]["years"]] == [0.7812, 0.7812]


def test_copperfield():
    c = al.copperfield()
    assert (c["lots"], c["bill_and_hold_lots"], c["bill_and_hold_value"], c["difference"]) == (380, 15, 584016.73, 584016.73)
    assert (c["workbook_borrowing_base_inventory"], c["view_after_upgrade"]) == (14270980.44, 14854997.17)


def test_timeline_weekdays():
    T = al.timeline()
    assert len(T) == 12 and T[0]["weekday"] == "Tue" and T[-1]["date"] == "2029-09-20"


def test_cli_writes_report_and_log(tmp_path):
    out = ch35(tmp_path)
    assert json.dumps(out, default=str)
    log = (tmp_path / "autopsy-log.csv").read_text().strip().split("\n")
    assert len(log) == 1676 and log[0].startswith("request,date,route")
    assert "Two numbers" in (tmp_path / "autopsy-report.md").read_text()
    assert ch35(tmp_path, "bypass-for-sync")["autopsy"]["injected"]["effect"]["decision"] == "merged (bypass)"
