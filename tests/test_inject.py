from pathlib import Path

from haldenkit import fixtures, inject, reconcile

PIPES = Path(__file__).resolve().parents[1] / "pipelines" / "inventory"


def test_bridge_balances_while_both_figures_are_wrong(tmp_path):
    paths = fixtures.build(tmp_path)
    reconcile.run_pipelines(paths.db, PIPES)
    before = reconcile.bridge(paths.db, rerun_copilot=True)
    changed = inject.consignment_by_location(paths.db, "P24")
    reconcile.run_pipelines(paths.db, PIPES)
    after = reconcile.bridge(paths.db, rerun_copilot=True)
    assert changed > 0
    # both figures now include vendor-owned stock at P24 ...
    assert after.finance_figure_usd > before.finance_figure_usd
    assert after.copilot_figure_usd > before.copilot_figure_usd
    # ... yet the bridge still reconciles, because both definitions share the blind spot
    assert abs(after.unexplained_usd) < 0.01
    # only the flag scan finds it
    flagged = {(p, loc) for p, loc, _ in reconcile.find_unfiltered_flags(paths.db)}
    assert ("P24", "CNSG") in flagged
