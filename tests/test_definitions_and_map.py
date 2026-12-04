from haldenkit import definitions as d
from haldenkit.decision_map import halden_q3_map, to_markdown


def test_inventory_conflict_attributes():
    rec = d.conflict_record(d.inventory_definitions(), consequence="two figures")
    assert set(rec.differing_attributes) == {"formula", "filters", "grain", "time_basis"}
    assert rec.owners_named["INV-COPILOT"] is None
    assert "no owner" in rec.decision_needed_from


def test_whitespace_and_case_do_not_create_conflicts():
    a = d.Definition("otd", "A", "SUM( on_time ) / COUNT(*)", grain="plant, week")
    b = d.Definition("otd", "B", "sum(on_time) / count(*)", grain="Plant, Week")
    assert d.compare(a, b) == {}


def test_hidden_calendar_conflict_detected():
    a = d.Definition("otd", "A", "sum(on_time)/count(*)", calendar="4-4-5 fiscal")
    b = d.Definition("otd", "B", "sum(on_time)/count(*)", calendar="gregorian")
    assert set(d.compare(a, b)) == {"calendar"}


def test_decision_map_marks_ungoverned_rows():
    rows = halden_q3_map()
    assert [r.governed for r in rows] == [True, False, False]
    assert to_markdown(rows).count("\n") == len(rows) + 1
