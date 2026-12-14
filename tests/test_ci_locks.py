"""Check all eight committed wheel manifests against the CI version inventory."""
from pathlib import Path
import re

import pytest

ROOT = Path(__file__).resolve().parents[1]
ROW = re.compile(r"([a-z0-9-]+)==([^\s]+) --hash=sha256:([0-9a-f]{64})")


@pytest.mark.parametrize("os", ["ubuntu", "windows"])
@pytest.mark.parametrize("python", ["3.11", "3.12", "3.13", "3.14"])
def test_wheel_lock_exact_inventory(os, python):
    expected = {}
    for raw in (ROOT / "constraints-ci.txt").read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        name, version = line.split("==", 1)
        if name == "t-tech-investments":
            continue
        if name == "colorama":
            if os != "windows":
                continue
            version = version.split(";", 1)[0].strip()
        expected[name] = version
    actual = {}
    for raw in (ROOT / "locks" / f"{os}-py{python}.txt").read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = ROW.fullmatch(line)
        assert match, "invalid wheel lock line"
        name, version, digest = match.groups()
        assert name not in actual
        assert digest != "0"*64
        actual[name] = version
    assert actual == expected


def test_source_lock_matches_pinned_requirement():
    requirement = next(line for line in (ROOT / "requirements.txt").read_text().splitlines()
                       if line.startswith("t-tech-investments @ "))
    locked = next(line for line in (ROOT / "locks/sdk-source.txt").read_text().splitlines()
                  if line.startswith("t-tech-investments @ "))
    assert locked == requirement.replace("#sha256=", " --hash=sha256:")
