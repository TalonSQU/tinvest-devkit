"""Verify local database exclusions with synthetic paths only."""
import subprocess
from pathlib import Path

import pytest

from tinvest_devkit.scaffold import scaffold_project

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("generated", [False, True])
@pytest.mark.parametrize("extension", ["db", "sqlite3"])
def test_database_and_sidecars_are_ignored(tmp_path, extension, generated):
    if generated:
        tmp_path = scaffold_project("DatabaseFixture", destination=tmp_path).project_path
    else:
        (tmp_path / ".gitignore").write_bytes((ROOT / ".gitignore").read_bytes())
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    paths = [f"nested/fixture.{extension}{suffix}" for suffix in ("", "-journal", "-wal", "-shm")]
    result = subprocess.run(["git", "-c", "core.excludesFile=", "check-ignore", "--stdin", "-z"],
                            cwd=tmp_path, input=("\0".join(paths) + "\0").encode("ascii"),
                            capture_output=True, check=True)
    assert result.stdout == ("\0".join(paths) + "\0").encode("ascii")
    control = subprocess.run(["git", "-c", "core.excludesFile=", "check-ignore", "nested/fixture.py"],
                             cwd=tmp_path, capture_output=True)
    assert control.returncode == 1
    exclusions = next(line.split()[1:] for line in (ROOT / "MANIFEST.in").read_text().splitlines()
                      if line.startswith("global-exclude "))
    assert all(f"*.{extension}{suffix}" in exclusions for suffix in ("", "-journal", "-wal", "-shm"))
