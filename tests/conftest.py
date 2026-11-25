"""Shared pytest fixtures."""
import tomllib
from pathlib import Path

import pytest

DEFAULTS = Path(__file__).resolve().parents[1] / "sysbet" / "defaults"


@pytest.fixture
def default_configs():
    """Fresh (tm, sm) configuration dicts loaded from the package defaults."""
    with open(DEFAULTS / "prism_tm.toml", "rb") as f:
        tm = tomllib.load(f)
    with open(DEFAULTS / "prism_sm.toml", "rb") as f:
        sm = tomllib.load(f)
    return tm, sm
