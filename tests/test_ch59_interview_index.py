"""Tests for Chapter 59: haldenkit.interview_index (HAL-DEF-001)."""
from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

import pytest

from haldenkit import interview_index as ii


def test_scripts_count_and_determinism():
    a = ii.scripts()
    b = ii.scripts()
    assert len(a) == 20
    assert a == b
    assert ii.SEED == 20261087


def test_clean_scripts_pass_validation():
    rows = ii.scripts()
    assert ii.validate(rows) == []


def test_five_rooms_and_balanced_sides():
    rows = ii.scripts()
    rooms = ii.by_room(rows)
    assert list(rooms.keys()) == ["bake-off", "cfo-review", "audit-committee", "audit", "hiring-panel"]
    for code, info in rooms.items():
        assert info["total"] == 4, code
        assert info["asker"] == 2, code
        assert info["answerer"] == 2, code


def test_by_side_totals():
    sides = ii.by_side(ii.scripts())
    assert sides["asker"]["total"] == 10
    assert sides["answerer"]["total"] == 10
    assert sides["asker"]["prep_minutes"] > 0
    assert sides["answerer"]["mean_check_seconds"] > 0


def test_statuses_are_all_allowed():
    statuses = ii.by_status(ii.scripts())
    assert sum(statuses.values()) == 20
    assert set(statuses.keys()) == set(ii.ALLOWED_STATUSES)


def test_all_chapters_in_valid_range():
    for row in ii.scripts():
        assert isinstance(row["chapter"], int)
        assert 1 <= row["chapter"] <= 58
        assert row["kit_command"].startswith("halden-kit ch")


def test_unique_script_ids():
    ids = [r["id"] for r in ii.scripts()]
    assert len(ids) == len(set(ids)) == 20
    assert ids[0] == "DEF-01" and ids[-1] == "DEF-20"


def test_injection_unbacked_claim():
    res = ii.inject_unbacked_claim()
    assert res["injection"] == "unbacked-claim"
    assert res["error_count"] == 3
    assert all(e.startswith("D1 ") for e in res["errors"])


def test_injection_one_sided_script():
    res = ii.inject_one_sided_script()
    assert res["injection"] == "one-sided-script"
    assert res["error_count"] == 2
    assert all(e.startswith("D2 ") for e in res["errors"])


def test_injection_missing_probe():
    res = ii.inject_missing_probe()
    assert res["injection"] == "missing-probe"
    assert res["error_count"] == 4
    assert all(e.startswith("D3 ") for e in res["errors"])


def test_d4_rejects_future_promise_status():
    rows = ii.scripts()
    rows[0]["status"] = "Future promise"
    errs = ii.validate(rows)
    assert len(errs) == 1
    assert errs[0].startswith("D4 DEF-01:")


def test_unknown_injection_raises(tmp_path: Path):
    with pytest.raises(ValueError, match="Unknown injection"):
        ii.run(tmp_path, inject="not-a-real-injection")


def test_run_writes_csv_and_markdown(tmp_path: Path):
    out = ii.run(tmp_path)
    assert out["chapter"] == 59
    assert out["standard"] == "HAL-DEF-001"
    assert out["validation_errors"] == 0
    csv_path = tmp_path / "ch59_defence_index.csv"
    md_path = tmp_path / "ch59_defence_report.md"
    assert csv_path.exists() and md_path.exists()
    with csv_path.open(encoding="utf-8") as fh:
        parsed = list(csv.DictReader(fh))
    assert len(parsed) == 20
    assert "HAL-DEF-001" in md_path.read_text(encoding="utf-8")


def test_cli_ch59_default_and_injection(tmp_path: Path):
    r1 = subprocess.run(
        [sys.executable, "-m", "haldenkit", "ch59", "--workdir", str(tmp_path)],
        check=True, capture_output=True, text=True,
    )
    d1 = json.loads(r1.stdout)
    assert d1["chapter"] == 59 and d1["entries"] == 20
    r2 = subprocess.run(
        [sys.executable, "-m", "haldenkit", "ch59", "--workdir", str(tmp_path), "--inject", "unbacked-claim"],
        check=True, capture_output=True, text=True,
    )
    d2 = json.loads(r2.stdout)
    assert d2["error_count"] == 3


def test_cli_ch58_still_works(tmp_path: Path):
    r = subprocess.run(
        [sys.executable, "-m", "haldenkit", "ch58", "--workdir", str(tmp_path)],
        check=True, capture_output=True, text=True,
    )
    d = json.loads(r.stdout)
    assert "ledger" in d or "standard" in d


def test_makefile_has_ch59_target():
    mk = (Path(__file__).resolve().parents[1] / "Makefile").read_text(encoding="utf-8")
    assert "ch59:" in mk
    assert "haldenkit ch59" in mk
