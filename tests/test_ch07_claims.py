import pytest

from haldenkit import claims as c


def _named(**kw):
    base = dict(date="2026-12-23", kind="test", record="test log", who_ran="Elena Vasquez", site=c.HOME,
                data_owner_chose_sample=True, scored_by="Teresa Lund", scorer_independent_of_seller=True,
                key_before_run=True, value="47%", unit="net hours")
    base.update(kw)
    return c.Event(**base)


def test_five_statuses_in_order():
    assert c.STATUSES[0] == "Claimed" and c.STATUSES[-1] == "Measured in production" and len(c.STATUSES) == 5
    assert [c.SHORT[s] for s in c.STATUSES] == ["C", "D", "T", "S", "P"]


def test_an_unnamed_event_moves_nothing():
    claim = c.ledger_at("2026-12-10")["LW-80"]
    m = c.apply(claim, _named(record=" ", who_ran=""))
    assert not m.accepted and claim.status == "Claimed" and claim.current_value == "80%"


def test_someone_elses_data_caps_at_demonstrated():
    status, why = c.implied_status(_named(site="a Latticework customer"))
    assert status == "Demonstrated on vendor data" and "not Halden's" in why[0]


def test_our_data_is_not_enough_for_a_test():
    status, why = c.implied_status(_named(scored_by="Latticework Data", scorer_independent_of_seller=False, key_before_run=False))
    assert status == "Claimed"
    assert "scored by the seller or by nobody" in why and "no key or baseline written before the run" in why


def test_a_demo_on_our_data_is_still_a_claim():
    status, why = c.implied_status(_named(kind="demonstration"))
    assert status == "Claimed" and why[0].startswith("a demonstration")


def test_shadow_needs_weeks_and_a_counter_measure():
    assert c.implied_status(_named(kind="shadow", weeks=2, counter_measure=True))[0] == "Tested on our metadata and lineage"
    assert c.implied_status(_named(kind="shadow", weeks=8, counter_measure=False))[0] == "Tested on our metadata and lineage"
    assert c.implied_status(_named(kind="shadow", weeks=8, counter_measure=True))[0] == "Measured in shadow"
    assert c.implied_status(_named(kind="production", outputs_used=True, counter_measure=True))[0] == "Measured in production"
    assert c.implied_status(_named(kind="production", outputs_used=False, counter_measure=True))[0] == "Measured in shadow"


def test_a_weaker_event_cannot_quietly_lower_a_status_but_a_withdrawal_can():
    claim = c.ledger_at("2026-12-31")["LW-80"]
    m = c.apply(claim, _named(site="vendor reference"))
    assert not m.accepted and claim.status == "Tested on our metadata and lineage"
    w = c.apply(claim, c.Event("2027-03-01", "withdrawal", "three ERP upgrades changed the population", "Elena Vasquez",
                               to_status="Demonstrated on vendor data"))
    assert w.accepted and w.direction == "down" and claim.status == "Demonstrated on vendor data"


def test_the_eleven_instance_test_and_the_fall():
    t = c.test_summary()
    assert t["design"]["assets"] == 132 and t["design"]["per_arm"] == 66 and t["design"]["instances"] == 11
    assert t["effort_reduction_pct"] == 46.9
    lo, hi = t["interval_95_bootstrap"]
    assert lo < t["effort_reduction"] < hi and hi < 0.80
    assert t["counted_the_vendor_way"] > 0.75 and t["field_population_share_reference"] == pytest.approx(0.7999, abs=1e-4)
    opaque = next(b for b in t["by_class"] if b["cls"] == "opaque")
    assert opaque["reduction"] < 0          # slower with the tool than by hand
    lw = c.ledger_at("2026-12-31")["LW-80"]
    assert (lw.status, lw.current_value) == ("Tested on our metadata and lineage", "47%")
    assert [m.to_status for m in lw.moves if m.accepted and m.direction == "up"] == [
        "Demonstrated on vendor data", "Tested on our metadata and lineage"]


def test_most_of_the_ledger_is_claimed_including_the_data_office():
    after = c.ledger_at("2026-12-31")
    counts = c.status_counts(after)
    assert counts == {"Claimed": 16, "Demonstrated on vendor data": 1, "Tested on our metadata and lineage": 1,
                      "Measured in shadow": 0, "Measured in production": 0}
    assert c.claim_audit(after)["data_office_claims_still_claimed"] == ["EV-MAP", "EV-M3", "EV-C01"]


def test_grade_and_status_are_separate_scales():
    m = c.ledger_at("2026-12-31")["EV-MAP"]
    assert m.evidence_grade == 2 and m.status == "Claimed"


def test_board_page_puts_the_vendor_line_first():
    page = c.board_page(c.ledger_at("2026-12-31"))
    assert len(page) == 12 and page[0]["claim"] == "LW-80" and page[0]["value_now"] == "47%"
    assert all(r["claim"] not in ("LW-62", "LW-95", "CH-11.5M", "CH-900K") for r in page)


def test_claim_audit_counts():
    a = c.claim_audit(c.ledger_at("2026-12-31"))
    assert (a["documents"], a["numbers_found"], a["claim_appearances"], a["record_appearances"], a["distinct_claims"]) == (11, 60, 35, 25, 18)
    assert a["most_repeated"] == "LW-80" and len(c.chain_of(c.ledger_at("2026-12-31")["LW-80"])) == 5


def test_failure_injection_foreign_measurement_is_downgraded():
    led = c.inject_foreign_measurement(c.ledger_at("2026-12-31"))
    assert "cap at 'Demonstrated on vendor data'" in c.audit(led)["BC-6MIN"][0]
    fixed = c.downgrade_foreign(led)
    assert fixed["BC-6MIN"].status == "Demonstrated on vendor data" and not c.audit(fixed)["BC-6MIN"]


def test_chapter_one_interface_still_works():
    claim = c.Claim("X", "x", "1", "", "v", "vendor", "tool")
    with pytest.raises(ValueError):
        claim.move("Measured in shadow", "  ")
    claim.move("Demonstrated on vendor data", "reference report")
    assert claim.history == [("Claimed", "Demonstrated on vendor data", "reference report")]


def test_csv_has_a_row_per_claim():
    text = c.to_csv(c.ledger_at("2026-12-31"))
    assert text.count("\n") == 19 and text.startswith("claim_id,")
