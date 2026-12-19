"""Keep current version markers aligned without rewriting historical evidence."""
import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(("path", "pattern"), [
    ("README.md", r"^\*\*Версия (\d+\.\d+\.\d+) —"),
    ("README.en.md", r"^\*\*Version (\d+\.\d+\.\d+) —"),
    ("CHANGELOG.md", r"^## (\d+\.\d+\.\d+) —"),
    ("CHANGELOG.en.md", r"^## (\d+\.\d+\.\d+) —"),
    ("docs/ROADMAP.md", r"^Состояние на [^\n]*?разработка (\d+\.\d+\.\d+)\."),
    ("docs/ROADMAP.en.md", r"^Snapshot on [^\n]*?development (\d+\.\d+\.\d+)\."),
])
def test_current_documentation_version(path, pattern):
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    match = re.search(pattern, (ROOT / path).read_text(encoding="utf-8"), re.MULTILINE)
    assert match is not None, f"Missing current version marker: {path}"
    assert match.group(1) == version, f"Stale current version: {path}"
