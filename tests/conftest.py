from pathlib import Path

import pytest

from cfo_tool.ingest import load_df

DATA = Path(__file__).resolve().parents[1] / "sample_data"


@pytest.fixture
def data():
    return lambda name: load_df(DATA / name)
