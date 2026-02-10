"""Tests for stage loading, freshness checking, and serialization."""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.stages.stage import Stage, PipelineStage
from src.stages.loader import StageLoader, _extract_paths, _extract_params
from src.stages.freshness import check_stage_freshness
from src.lockfile.serialize import to_lockfile_entry


def test_stage_properties():
    stage = Stage(name="test", cmd="echo hi", deps=["a.txt"], outs=["b.txt"])
    assert not stage.is_data_source
    assert not stage.is_callback
    assert stage.all_outs == ["b.txt"]


def test_data_source_stage():
    stage = Stage(name="data", deps=[], outs=["data.csv"])
    assert stage.is_data_source


def test_callback_stage():
    stage = Stage(name="notify", cmd="echo done")
    assert stage.is_callback


def test_compute_md5_deterministic():
    stage = Stage(name="test", cmd="echo hi", deps=["a.txt"], outs=["b.txt"])
    h1 = stage.compute_md5()
    h2 = stage.compute_md5()
    assert h1 == h2


def test_changed_stage_detects_modification():
    stage = Stage(name="test", cmd="echo hi", deps=["a.txt"], outs=["b.txt"])
    stage.md5 = stage.compute_md5()
    assert not stage.changed_stage()

    # Modify the command
    stage.cmd = "echo bye"
    assert stage.changed_stage()


def test_pipeline_stage_addressing():
    stage = PipelineStage(name="train", dvcfile_path="dvc.yaml")
    assert stage.addressing == "dvc.yaml:train"


def test_extract_paths():
    items = ["file1.txt", {"file2.txt": {"cache": False}}, "file3.txt"]
    paths = _extract_paths(items)
    assert paths == ["file1.txt", "file2.txt", "file3.txt"]


def test_extract_params():
    items = ["lr", "epochs", {"alt_params.yaml": ["batch_size"]}]
    params = _extract_params(items)
    assert "params.yaml" in params
    assert "lr" in params["params.yaml"]
    assert "epochs" in params["params.yaml"]
    assert "alt_params.yaml" in params
    assert params["alt_params.yaml"] == ["batch_size"]


def test_frozen_stage_always_fresh():
    stage = Stage(name="frozen", cmd="echo frozen", frozen=True)
    with tempfile.TemporaryDirectory() as tmpdir:
        assert not check_stage_freshness(stage, Path(tmpdir))


def test_always_changed_stage_always_stale():
    stage = Stage(name="dynamic", cmd="echo dynamic", always_changed=True)
    with tempfile.TemporaryDirectory() as tmpdir:
        assert check_stage_freshness(stage, Path(tmpdir))


def test_lockfile_entry_serialization():
    with tempfile.TemporaryDirectory() as tmpdir:
        wdir = Path(tmpdir)
        # Create a dependency file
        dep = wdir / "input.txt"
        dep.write_text("hello")

        stage = Stage(
            name="test",
            cmd="cat input.txt > output.txt",
            deps=["input.txt"],
            outs=["output.txt"],
        )

        entry = to_lockfile_entry(stage, wdir)
        assert entry["cmd"] == "cat input.txt > output.txt"
        assert len(entry["deps"]) == 1
        assert entry["deps"][0]["path"] == "input.txt"
        assert "md5" in entry["deps"][0]


def test_stage_loader():
    loader = StageLoader(dvcfile_path="dvc.yaml", wdir=".")
    stage = loader.load_stage("test", {
        "cmd": "echo hello",
        "deps": ["input.txt"],
        "outs": ["output.txt"],
        "params": ["lr", "epochs"],
    })
    assert stage.name == "test"
    assert stage.cmd == "echo hello"
    assert stage.deps == ["input.txt"]
    assert stage.outs == ["output.txt"]
    assert "params.yaml" in stage.params


if __name__ == "__main__":
    test_stage_properties()
    test_data_source_stage()
    test_callback_stage()
    test_compute_md5_deterministic()
    test_changed_stage_detects_modification()
    test_pipeline_stage_addressing()
    test_extract_paths()
    test_extract_params()
    test_frozen_stage_always_fresh()
    test_always_changed_stage_always_stale()
    test_lockfile_entry_serialization()
    test_stage_loader()
    print("All stage tests passed!")
