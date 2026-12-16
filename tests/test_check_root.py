"""Positive and negative controls for the read-only root contract."""
import json
import stat
from types import SimpleNamespace

import pytest

from tools import check_root as gate


@pytest.fixture
def checkout(tmp_path):
    for name in gate.FILES:
        (tmp_path / name).write_text("unchanged", encoding="utf-8")
    for name in gate.DIRECTORIES | {".git"}:
        (tmp_path / name).mkdir()
    return tmp_path


def test_clean_checkout_and_worktree(checkout):
    assert not any(gate.inspect_root(checkout, "checkout").values())
    (checkout / ".git").rmdir()
    (checkout / ".git").write_text("gitdir: unrelated", encoding="utf-8")
    assert not any(gate.inspect_root(checkout, "development").values())


def test_phase_contract(checkout):
    (checkout / "build").mkdir()
    assert gate.inspect_root(checkout, "checkout")["unexpected"] == ["build"]
    assert not any(gate.inspect_root(checkout, "installed").values())
    (checkout / ".pytest_cache").mkdir()
    assert gate.inspect_root(checkout, "installed")["unexpected"] == [".pytest_cache"]
    assert not any(gate.inspect_root(checkout, "tested").values())
    (checkout / "dist").mkdir()
    assert gate.inspect_root(checkout, "tested")["unexpected"] == ["dist"]
    assert not any(gate.inspect_root(checkout, "built").values())


def test_local_protected_objects_are_not_ci_outputs(checkout):
    secret = checkout / ".env"
    secret.write_text("fixture-secret", encoding="utf-8")
    (checkout / ".venv").mkdir()
    assert not any(gate.inspect_root(checkout, "development").values())
    assert gate.inspect_root(checkout, "built")["unexpected"] == [".env", ".venv"]
    assert secret.read_text(encoding="utf-8") == "fixture-secret"


def test_unknown_ignored_and_hidden_objects_are_preserved(checkout):
    (checkout / ".gitignore").write_text("*.tmp", encoding="utf-8")
    output = checkout / "extra.tmp"
    output.write_bytes(b"keep")
    (checkout / ".unknown").mkdir()
    first = gate.inspect_root(checkout, "development")
    assert first["unexpected"] == [".unknown", "extra.tmp"]
    assert first == gate.inspect_root(checkout, "development")
    assert output.read_bytes() == b"keep"


def test_missing_and_wrong_type(checkout):
    (checkout / "README.md").unlink()
    (checkout / "src").rmdir()
    (checkout / "src").touch()
    problems = gate.inspect_root(checkout, "checkout")
    assert problems["missing"] == ["README.md"]
    assert problems["wrong_type"] == ["src"]


def test_link_and_reparse_metadata():
    assert gate.kind(SimpleNamespace(st_mode=stat.S_IFLNK)) == "link_or_reparse"
    assert gate.kind(SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=0x400)) == "link_or_reparse"


def test_directory_link_not_followed(checkout, tmp_path_factory):
    target = tmp_path_factory.mktemp("outside")
    marker = target / "marker"
    marker.write_bytes(b"untouched")
    try:
        (checkout / "build").symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("directory symlinks unavailable")
    assert gate.inspect_root(checkout, "development")["wrong_type"] == ["build"]
    assert marker.read_bytes() == b"untouched"


def test_non_directory_root_fails(checkout):
    with pytest.raises(ValueError):
        gate.inspect_root(checkout / "README.md", "checkout")


def test_cli_counts_without_names_and_opt_in_details(checkout, monkeypatch, capsys):
    monkeypatch.setattr(gate, "__file__", str(checkout / "tools" / "check_root.py"))
    (checkout / "private-name.tmp").touch()
    assert gate.main(["--phase", "checkout"]) == 1
    line = capsys.readouterr().out
    assert "private-name.tmp" not in line
    assert json.loads(line.removeprefix("ROOT_HYGIENE "))["unexpected"] == 1
    assert gate.main(["--details"]) == 1
    assert "private-name.tmp" in capsys.readouterr().out


def test_cli_io_failure_is_blocked(checkout, monkeypatch, capsys):
    def fail(*args):
        raise PermissionError("private-path")
    monkeypatch.setattr(gate, "inspect_root", fail)
    assert gate.main([]) == 2
    line = capsys.readouterr().out
    assert "private-path" not in line
    assert json.loads(line.removeprefix("ROOT_HYGIENE "))["status"] == "BLOCKED"
