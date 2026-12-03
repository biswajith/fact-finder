"""The Playwright server deletes its --root at each start, so it refuses any folder that is not a scratch folder of its own."""

import importlib.util
from pathlib import Path

import pytest

SERVER = Path(__file__).resolve().parents[1] / "web" / "e2e" / "server.py"


@pytest.fixture(scope="module")
def server():
    spec = importlib.util.spec_from_file_location("e2e_server", SERVER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_root_outside_the_scratch_folders_is_refused_and_left_alone(server, tmp_path):
    victim = tmp_path / "runs" / "keep.txt"
    victim.parent.mkdir()
    victim.write_text("mine")
    with pytest.raises(SystemExit, match="--root must be"):
        server.scratch_runs(tmp_path / "runs")
    assert victim.read_text() == "mine"


def test_a_folder_of_the_e2e_directory_that_is_not_scratch_is_refused_and_left_alone(server):
    folder = server.E2E / "files"  # the uploads the specs use: a real folder next to the scratch ones
    before = sorted(p.name for p in folder.iterdir())
    assert before
    with pytest.raises(SystemExit, match="--root must be"):
        server.scratch_runs(folder)
    assert sorted(p.name for p in folder.iterdir()) == before
