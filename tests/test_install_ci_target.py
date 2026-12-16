from pathlib import Path

import pytest

from tools.install_ci_target import commands, export_path, paths_for, target_name


@pytest.mark.parametrize("system,version,machine,expected", [
    ("win32", "3.11", "AMD64", "windows-py3.11"),
    ("linux", "3.14", "x86_64", "ubuntu-py3.14"),
])
def test_target(system, version, machine, expected):
    assert target_name(system, version, machine) == expected


@pytest.mark.parametrize("args", [
    ("darwin", "3.11", "x86_64"), ("linux", "3.15", "x86_64"),
    ("win32", "3.11", "ARM64"),
])
def test_target_rejects_unsupported(args):
    with pytest.raises(ValueError):
        target_name(*args)


def test_same_commands_for_profiles(tmp_path):
    for profile in ("ci", "stack"):
        work, py = paths_for(tmp_path, profile, "win32")
        source = work / "isolated-source"
        rows = dict(commands(py, Path("lock.txt"), work, tmp_path / "wheelhouse", source))
        assert rows["devkit"][-1] == str(source)
        assert list(rows) == ["target_wheels", "wheelhouse", "sdk", "devkit", "inventory", "pip_check"]
        assert "--require-hashes" in rows["target_wheels"]
        assert "--require-hashes" in rows["sdk"]
        assert "--only-binary=:all:" in rows["target_wheels"]
        for stage in ("sdk", "devkit"):
            assert {"--isolated", "--no-index", "--no-deps", "--find-links", "--build-constraint"} <= set(rows[stage])
        assert rows["inventory"].count("--report") == 2


def test_reject_export_newline(tmp_path):
    path = tmp_path / "env"
    with pytest.raises(ValueError):
        export_path(path, "PATH=a\nBAD=x")
    assert not path.exists()
    export_path(path, "TDK_TARGET_PYTHON=example")
    assert path.read_bytes() == b"TDK_TARGET_PYTHON=example\n"
