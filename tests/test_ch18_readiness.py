import csv
import io

from haldenkit import readiness as rd
from haldenkit import sensitive as se
from haldenkit.cli import ch18


def test_dates_are_working_days_in_order():
    ds = [rd.HANDED_OVER, rd.RULES_WRITTEN, rd.VIEW_APPROVED, rd.VIEW_BUILT, rd.RECEIPTS_OWNED, rd.REGISTER_DAY,
          rd.DESIGN_REVIEW, rd.JOANNA_BY]
    assert ds == sorted(ds)
    assert all(d.weekday() < 5 for d in ds)
    assert rd.HANDED_OVER > se.GATE_LIVE


def test_six_columns_each_with_an_authority():
    assert rd.COLUMNS == ("source", "freshness", "entitlement", "quality", "lineage", "owner")
    assert set(rd.AUTHORITY) == set(rd.COLUMNS)


def test_register_shape():
    s = rd.summary()
    assert s["rows"] == 65 and s["distinct_fields"] == 55
    assert (s["green"], s["amber"], s["red"]) == (9, 34, 22)
    assert s["workflows_without_red"] == 3


def test_field_status_is_worst_cell():
    for r in rd.register():
        cs = set(r["cells"].values())
        assert r["status"] == ("red" if "red" in cs else "amber" if "amber" in cs else "green")


def test_red_field_rule_pauses_exactly_the_workflows_with_red():
    pw = rd.per_workflow()
    assert [k for k, v in pw.items() if v["red"]] == ["A2", "A4", "DA"]
    for v in pw.values():
        assert v["design"].startswith("paused") == (v["red"] > 0)


def test_agents_able_to_start_unchanged():
    assert rd.scoreboard()["agents_able_to_start"] == "3 of 5"
    pw = rd.per_workflow()
    assert all(pw[a]["red"] == 0 for a in ("A1", "A3", "A5"))


def test_bare_inventory_is_red_on_source():
    for r in rd.register():
        f = next(x for x in rd.FIELDS if x.wid == r["workflow"] and x.field == r["field"])
        if f.concept == "inventory":
            assert r["cells"]["source"] == "red"
    assert rd.resolve("inventory, net, quarter-end").outcome == "resolved"
    assert rd.resolve("on-hand available to build").outcome == "resolved"


def test_freshness_uses_oldest_input_not_table_clock():
    f = next(x for x in rd.FIELDS if x.wid == "A4" and x.field == "fct_po_receipt.received_qty")
    assert rd.age_hours(f) == 26.0 and f.sla_hours == 2
    assert rd.age_hours(f, table_clock=True) == 0.6
    assert rd.freshness_cell(f)[0] == "red" and rd.freshness_cell(f, table_clock=True)[0] == "green"


def test_derived_field_inherits_staleness():
    r = next(x for x in rd.register() if x["workflow"] == "A4" and x["field"] == "fct_po_line.open_qty")
    assert r["cells"]["freshness"] == "red" and r["age_hours"] == 26.0


def test_entitlement_uses_sensitive_register_classes():
    a = {x.name: x for x in se.assets()}
    for r in rd.register():
        t = r["field"].split(".")[0]
        if r["workflow"] == "DA" and t in ("hr_comp_band", "hr_employee_master", "hr_payroll_plant",
                                           "sd_contract_price", "contract_pricing"):
            assert a[t].confidentiality == "restricted"
            assert r["cells"]["entitlement"] == "red"


def test_a4_before_view_all_red_on_entitlement():
    b = rd.a4_before_view()
    assert b["fields"] == b["red_on_entitlement"] == 7
    assert {x.confidentiality for x in se.assets() if x.name == "dim_supplier"} == {"restricted"}


def test_a4_after_view_no_entitlement_red():
    assert all(r["cells"]["entitlement"] != "red" for r in rd.register() if r["workflow"] == "A4")


def test_a4_dry_run_and_quality_breach():
    d = rd.a4_dry_run()
    assert d["open_lines"] == 4180 and d["without_confirmed_date"] == 460 and d["without_confirmed_date_pct"] == 11.0
    assert d["chases_proposed"] == 1028 and d["chases_at_nightly_plants"] == 345
    assert d["chases_for_lines_already_received"] == 66
    assert d["plants_on_change_capture"] == 17
    r = next(x for x in rd.register() if x["workflow"] == "A4" and x["field"] == "fct_po_line.confirmed_date")
    assert r["cells"]["quality"] == "red"


def test_a4_blockers():
    b = rd.a4_blockers()
    assert len(b) == 4
    assert sum(x.startswith("freshness:") for x in b) == 3 and sum(x.startswith("quality:") for x in b) == 1


def test_trace_four_systems():
    t = rd.trace()
    assert len(t) == 4
    assert t[-1]["field_age_hours"] == 26.0 and t[-1]["table_clock_age_hours"] == 0.6


def test_one_field_three_uses_differs_by_use():
    u = {x["workflow"]: x["status"] for x in rd.one_field_three_uses()}
    assert u == {"A2": "red", "A5": "amber", "DA": "red"}


def test_arc4_review():
    a = rd.arc4_review()
    assert a["decision"] == "paused at Design" and a["red_fields"] == 12
    assert a["by_column"]["entitlement"] == 8 and a["by_column"]["source"] == 3 and a["by_column"]["owner"] == 1


def test_inject_table_clock():
    e = rd.inject_table_clock()
    assert len(e["fields_shown_green_wrongly"]) == 3
    assert e["a4_red_before"] == 4 and e["a4_red_after"] == 1


def test_inject_average_score_passes_red_workflows():
    e = rd.inject_average_score()
    assert e["with_red_fields_that_pass"] == ["A2", "A4", "DA"]
    assert e["workflows"]["A2"]["score"] == 75.0


def test_inject_field_only_both_ways_wrong():
    e = rd.inject_field_only()
    assert e["best"]["red_by_workflow"]["A2"] == [6, 2]
    assert e["worst"]["paused"] == ["A2", "A4", "A5", "DA"]


def test_quality_column_mostly_amber():
    c = rd.summary()["cells"]["quality"]
    assert c == {"green": 9, "amber": 55, "red": 1}
    assert sum(rd.quality_tolerances_waiting().values()) == 55


def test_cli_writes_files(tmp_path):
    out = ch18(tmp_path)
    rows = list(csv.DictReader(io.StringIO((tmp_path / "readiness-register.csv").read_text())))
    assert len(rows) == 65
    assert "red-field rule" in (tmp_path / "readiness-rules.md").read_text()
    assert out["readiness"]["scoreboard"]["workflows_without_red_field"] == "3 of 6"
