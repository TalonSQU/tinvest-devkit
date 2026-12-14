"""Check exact CI versions and record pip-selected artifact hashes.

The report is evidence, not an independently approved hash lock. The SDK
source digest is separately pre-pinned; local devkit and build-only artifacts
are not in this download ledger.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from urllib.parse import urlsplit

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

SDK = "t-tech-investments"
SDK_URL = "https://github.com/Invest-SDK/invest-python/archive/5b3bcca6af9d3a4e0bc347261ee6f6493acfe814.zip"
SDK_HASH = "f2c167158ec3dbf3eff134817d46246c2c6b5df5258383ee2dfb7fb51dba9271"
DIGEST = re.compile(r"[0-9a-f]{64}\Z")


def expected_versions(constraints: str, project_version: str) -> dict[str, str]:
    result = {"tinvest-devkit": project_version}
    for line in constraints.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        requirement = Requirement(line)
        if requirement.marker and not requirement.marker.evaluate():
            continue
        specifiers = list(requirement.specifier)
        if (requirement.url or requirement.extras or len(specifiers) != 1
                or specifiers[0].operator != "==" or "*" in specifiers[0].version):
            raise ValueError("expected exact version constraints")
        name = canonicalize_name(requirement.name)
        if name in result:
            raise ValueError(f"duplicate constraint: {name}")
        result[name] = specifiers[0].version
    return result


def compare_versions(expected, snapshot):
    actual = {}
    for row in snapshot:
        name = canonicalize_name(row["name"])
        if name in actual:
            raise ValueError(f"duplicate installed distribution: {name}")
        actual[name] = row["version"]
    if actual != expected:
        raise ValueError(f"inventory mismatch: missing={sorted(expected.keys()-actual.keys())}; "
                         f"extra={sorted(actual.keys()-expected.keys())}; "
                         f"version_drift={sorted(k for k in expected.keys() & actual.keys() if expected[k] != actual[k])}")


def artifact_ledger(expected, reports):
    result = {}
    target = {k: v for k, v in expected.items() if k != "tinvest-devkit"}
    for report in reports:
        if report["version"] != "1":
            raise ValueError("unsupported pip report format")
        for item in report["install"]:
            name = canonicalize_name(item["metadata"]["name"])
            version = item["metadata"]["version"]
            if name in result or target.get(name) != version or item["is_yanked"]:
                raise ValueError(f"unexpected report item: {name}")
            info = item["download_info"]
            digest = info["archive_info"]["hashes"]["sha256"]
            if not DIGEST.fullmatch(digest):
                raise ValueError(f"missing SHA-256: {name}")
            url = urlsplit(info["url"])
            if name == SDK:
                if info["url"].split("#", 1)[0] != SDK_URL or digest != SDK_HASH or not item["is_direct"]:
                    raise ValueError("SDK source provenance mismatch")
            elif (url.scheme != "https" or url.netloc != "files.pythonhosted.org"
                  or url.query or not url.path.endswith(".whl") or item["is_direct"]):
                raise ValueError(f"unexpected PyPI wheel origin/type: {name}")
            result[name] = {"version": version, "sha256": digest,
                            "artifact": "sdk_source" if name == SDK else "pypi_wheel"}
    if result.keys() != target.keys():
        raise ValueError(f"incomplete artifact report: {sorted(target.keys()-result.keys())}")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, action="append", required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    version = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    try:
        expected = expected_versions((root / "constraints-ci.txt").read_text(encoding="utf-8"), version)
        snapshot = json.loads(subprocess.check_output(
            [sys.executable, "-m", "pip", "list", "--format=json"], text=True, timeout=60))
        compare_versions(expected, snapshot)
        ledger = artifact_ledger(expected, [json.loads(p.read_text(encoding="utf-8")) for p in args.report])
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
        print(f"INVENTORY_ERROR {type(error).__name__}", file=sys.stderr)
        return 1
    print("PINNED_INVENTORY " + json.dumps({"status": "PASS", "installed": len(expected),
          "recorded_artifacts": len(ledger), "hashes": ledger, "scope": "TARGET_CI_ONLY"},
          sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
