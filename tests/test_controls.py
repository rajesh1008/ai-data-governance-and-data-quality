import pytest

from haldenkit.calibration import expected_calibration_error, reliability, route
from haldenkit.claims import Claim
from haldenkit.gateway import Asset, check


def test_route_fail_closed_never_auto_actions():
    assert route(0.99, auto=0.9, review=0.6) == "auto_action"
    assert route(0.99, auto=0.9, review=0.6, fail_closed=True) == "steward_review"
    assert route(0.3, auto=0.9, review=0.6) == "escalate"


def test_ece_zero_when_perfectly_calibrated():
    scores = [0.25] * 4 + [0.75] * 4
    outcomes = [1, 0, 0, 0, 1, 1, 1, 0]
    assert expected_calibration_error(scores, outcomes, bins=4) == pytest.approx(0.0)
    assert len(reliability(scores, outcomes, bins=4)) == 2


def test_gateway_fails_closed_on_unclassified_and_personal():
    assert not check(Asset("hr.salary", None, None), "plant_analyst", "confidential").allowed
    sal = Asset("hr.salary", "personal", "Ingrid Solberg", frozenset({"hr_partner"}))
    assert not check(sal, "plant_analyst", "personal").allowed
    assert check(sal, "hr_partner", "personal").allowed


def test_claim_status_needs_named_event():
    c = Claim("C-001", "catalogue population effort reduction", "80%", given_by="vendor proposal")
    with pytest.raises(ValueError):
        c.move("Tested on our metadata and lineage", "")
    c.move("Tested on our metadata and lineage", "re-run on eleven Halden instances with steward hours counted")
    assert c.status == "Tested on our metadata and lineage" and len(c.history) == 1
