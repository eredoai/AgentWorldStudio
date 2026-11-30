import json
import shutil
from pathlib import Path

import pytest

from agent_world_foundry.models import JsonObject

FIXTURES = Path(__file__).with_name("fixtures")


@pytest.fixture
def atlas_world_dir() -> Path:
    return FIXTURES / "worlds" / "atlas_logistics"


@pytest.fixture
def atlas_bundle(tmp_path: Path, atlas_world_dir: Path) -> Path:
    return shutil.copytree(atlas_world_dir, tmp_path / "atlas")


@pytest.fixture
def automationbench_seed() -> JsonObject:
    return json.loads((FIXTURES / "automationbench_seed.json").read_bytes())
