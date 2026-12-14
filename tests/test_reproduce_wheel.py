from pathlib import Path
import zipfile

import pytest

from tools.reproduce_wheel import compare_wheels, describe_wheel, only_file, clean_env


def make_wheel(path, data):
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(zipfile.ZipInfo("package/__init__.py"), data)
    return path


def test_identical_wheels_in_different_paths(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    first = make_wheel(a / "demo-1-py3-none-any.whl", b"one")
    second = make_wheel(b / first.name, b"one")
    assert compare_wheels(first, second)["identical"] is True


def test_different_wheel_bytes_detected(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    first = make_wheel(a / "demo-1-py3-none-any.whl", b"one")
    second = make_wheel(b / first.name, b"two")
    assert compare_wheels(first, second)["identical"] is False


def test_duplicate_wheel_entries_fail(tmp_path):
    path = make_wheel(tmp_path / "example.whl", b"one")
    with pytest.warns(UserWarning):
        with zipfile.ZipFile(path, "a") as archive:
            archive.writestr("package/__init__.py", b"two")
    with pytest.raises(RuntimeError, match="duplicate"):
        describe_wheel(path)


def test_missing_or_ambiguous_artifact_fails(tmp_path):
    with pytest.raises(RuntimeError):
        only_file(tmp_path, "*.whl")
    a = make_wheel(tmp_path / "one.whl", b"one")
    assert only_file(tmp_path, "*.whl") == a
    make_wheel(tmp_path / "two.whl", b"two")
    with pytest.raises(RuntimeError):
        only_file(tmp_path, "*.whl")


def test_build_environment_ignores_external_pip_settings(monkeypatch):
    monkeypatch.setenv("PIP_INDEX_URL", "https://invalid.example")
    monkeypatch.setenv("PYTHONPATH", "unexpected")
    monkeypatch.setenv("SSLKEYLOGFILE", "unexpected")
    env = clean_env("1700000000", "2")
    assert "PIP_INDEX_URL" not in env and "PYTHONPATH" not in env
    assert "SSLKEYLOGFILE" not in env
    assert env["SOURCE_DATE_EPOCH"] == "1700000000" and env["PYTHONHASHSEED"] == "2"


def test_tracked_copy_normalizes_destination(tmp_path, monkeypatch):
    from tools import reproduce_wheel
    source = tmp_path / "checkout"
    source.mkdir()
    (source / "file.py").write_text("value = 1", encoding="utf-8")
    monkeypatch.setattr(reproduce_wheel, "ROOT", source.resolve())
    monkeypatch.chdir(tmp_path)
    reproduce_wheel.tracked_copy(["file.py"], Path("copy"))
    assert (tmp_path / "copy/file.py").read_text(encoding="utf-8") == "value = 1"


def test_tracked_copy_rejects_parent_escape(tmp_path, monkeypatch):
    from tools import reproduce_wheel
    root = tmp_path / "checkout"
    root.mkdir()
    (tmp_path / "outside.py").write_text("value = 1", encoding="utf-8")
    monkeypatch.setattr(reproduce_wheel, "ROOT", root.resolve())
    with pytest.raises(RuntimeError, match="outside checkout"):
        reproduce_wheel.tracked_copy(["../outside.py"], tmp_path / "copy")
    assert not (tmp_path / "copy/outside.py").exists()
