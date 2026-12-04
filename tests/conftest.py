from pathlib import Path

import pytest

from haldenkit import fixtures, reconcile

ROOT = Path(__file__).resolve().parents[1]
PIPES = ROOT / "pipelines" / "inventory"


@pytest.fixture(scope="session")
def kit(tmp_path_factory):
    paths = fixtures.build(tmp_path_factory.mktemp("halden"))
    reconcile.run_pipelines(paths.db, PIPES)
    return paths
