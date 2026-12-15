"""Supplement PyPI SCA with exact public Git commit advisory queries.

An empty OSV result does not establish that a repository is indexed or safe.
No source contents, credentials, installed package data or private commits are
intentionally submitted. Only the canonical public project's CI may query.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tomllib

from tools.sca_lock import ADVISORY, request_osv_batch

ROOT = Path(__file__).resolve().parents[1]
REPO = "TalonSQU/tinvest-devkit"
SHA = re.compile(r"[0-9a-f]{40}")
SDK_LINE = re.compile(
    r"t-tech-investments @ https://github\.com/Invest-SDK/invest-python/archive/"
    r"([0-9a-f]{40})\.zip --hash=sha256:([0-9a-f]{64})"
)
# Introduced commit from the public OSV record for mruby. Never installed.
CONTROL_COMMIT = "9cdf439db52b66447b4e37c61179d54fad6c8f33"
CONTROL_ID = "OSV-2020-744"


def source_targets(checkout: str, lock: str, project: dict) -> dict:
    if not SHA.fullmatch(checkout) or checkout == "0" * 40:
        raise ValueError("invalid checkout SHA")
    lines = [line for line in lock.splitlines() if line and not line.startswith("#")]
    match = SDK_LINE.fullmatch(lines[0]) if len(lines) == 1 else None
    if not match:
        raise ValueError("invalid SDK source lock")
    commit, digest = match.groups()
    expected = lines[0].replace(" --hash=sha256:", "#sha256=")
    deps = project["project"]["dependencies"]
    if ([x for x in deps if x.startswith("t-tech-investments ")] != [expected]
            or commit == "0" * 40 or digest == "0" * 64
            or len({checkout, commit, CONTROL_COMMIT}) != 3):
        raise ValueError("SDK pin mismatch or duplicate commit")
    return {"tinvest-devkit": checkout, "t-tech-investments": commit}


def make_queries(targets):
    return [{"commit": commit} for commit in [CONTROL_COMMIT, *targets.values()]]


def review_response(targets, report):
    if not isinstance(report, dict) or set(report) != {"results"}:
        raise ValueError("invalid OSV batch")
    results = report["results"]
    if not isinstance(results, list) or len(results) != len(targets) + 1:
        raise ValueError("OSV coverage mismatch")
    findings = []
    for name, result in zip(["control", *targets], results):
        if not isinstance(result, dict) or set(result) - {"vulns", "next_page_token"}:
            raise ValueError("invalid OSV result")
        if result.get("next_page_token"):
            raise ValueError("OSV pagination incomplete")
        vulns = result.get("vulns", [])
        if not isinstance(vulns, list):
            raise ValueError("invalid advisory list")
        ids = set()
        for vuln in vulns:
            if not isinstance(vuln, dict):
                raise ValueError("invalid advisory")
            advisory = vuln.get("id")
            if not isinstance(advisory, str) or not ADVISORY.fullmatch(advisory) or advisory in ids:
                raise ValueError("invalid or duplicate advisory ID")
            ids.add(advisory)
        if name == "control":
            if CONTROL_ID not in ids:
                raise ValueError("commit positive control not detected")
        else:
            findings.extend({"name": name, "commit": targets[name], "id": item}
                            for item in sorted(ids))
    return {"status": "FAIL" if findings else "PARTIAL",
            "query_status": "FINDINGS" if findings else "NO_KNOWN_FINDINGS",
            "scope": "PUBLIC_SOURCE_COMMIT_ADVISORIES_ONLY",
            "coverage_verified": False, "positive_control": True,
            "targets": targets, "findings": findings}


def check_context(env, checkout):
    if (env.get("GITHUB_ACTIONS") != "true" or env.get("GITHUB_REPOSITORY") != REPO
            or env.get("GITHUB_SHA") != checkout):
        raise ValueError("canonical CI checkout required")


def main():
    try:
        # Fixed source selection; no arbitrary package/commit CLI.
        checkout = subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True, timeout=10).strip()
        check_context(os.environ, checkout)
        targets = source_targets(checkout, (ROOT / "locks/sdk-source.txt").read_text(
            encoding="utf-8"), tomllib.loads((ROOT / "pyproject.toml").read_text(
            encoding="utf-8")))
        result = review_response(targets, request_osv_batch(make_queries(targets)))
        print("STACK_SOURCE_ADVISORIES " + json.dumps(result, sort_keys=True), flush=True)
        return int(result["status"] == "FAIL")
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print("STACK_SOURCE_ADVISORIES_ERROR " + type(error).__name__, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
