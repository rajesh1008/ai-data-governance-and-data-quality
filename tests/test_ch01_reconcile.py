"""Chapter 1: the two inventory figures reconcile exactly, and the injected flag is found."""
import pytest

from haldenkit import reconcile

EXPECTED_FINANCE = 746_936_688.82
EXPECTED_COPILOT = 802_470_162.28


def test_figures_are_deterministic(kit):
    b = reconcile.bridge(kit.db)
    assert b.finance_figure_usd == pytest.approx(EXPECTED_FINANCE, abs=0.01)
    assert b.copilot_figure_usd == pytest.approx(EXPECTED_COPILOT, abs=0.01)


def test_bridge_explains_whole_gap(kit):
    b = reconcile.bridge(kit.db)
    assert b.unexplained_usd == pytest.approx(0.0, abs=0.01)
    # every component is material and has the expected sign
    assert b.eo_reserve_usd > 0 and b.timing_usd > 0 and b.consigned_cnsg_usd > 0
    assert b.in_transit_usd == pytest.approx(6_850_000.00)


def test_failure_injection_flag_found_by_profiling(kit):
    flags = reconcile.find_unfiltered_flags(kit.db)
    assert flags == [("P19", "CNSG", flags[0][2])]
    assert flags[0][2] > 0


def test_dynamic_procedure_is_skipped_not_guessed(tmp_path):
    from pathlib import Path
    from haldenkit import fixtures
    paths = fixtures.build(tmp_path)
    skipped = reconcile.run_pipelines(paths.db, Path(__file__).resolve().parents[1] / "pipelines" / "inventory")
    assert skipped == ["05_sp_refresh_plant_extract.sql"]
