"""Verify the frozen public SCA toolchain before its adoption.

OSV checks package names/versions, not wheel bytes or exploitability. A clean
response is NO_KNOWN_FINDINGS, not a proof of safety. Only the repository's
observed public candidate is sent. Never use private/application locks here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import urllib.request

from tools.audit_environment import summarize
from tools.plan_sca_toolchain import ROOTS, target_environment

ROW = re.compile(r"([a-z0-9]+(?:-[a-z0-9]+)*)==([a-zA-Z0-9][a-zA-Z0-9.!+_-]*) --hash=sha256:([a-f0-9]{64})")
ADVISORY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
MAX = 1024 * 1024
CONTROL = ("jinja2", "2.4.1")
CONTROL_ID = "GHSA-462w-v97r-4m45"


def load_lock(raw: bytes, expected_sha: str, expected_count: int) -> dict[str, str]:
    if len(raw) > MAX or hashlib.sha256(raw).hexdigest() != expected_sha:
        raise ValueError("lock digest mismatch")
    pins = {}
    for line in raw.decode("ascii").splitlines():
        match = ROW.fullmatch(line)
        if not match:
            raise ValueError("invalid lock row")
        name, version, digest = match.groups()
        if name in pins or digest == "0" * 64:
            raise ValueError("duplicate or empty pin")
        pins[name] = version
    if len(pins) != expected_count or not 1 <= expected_count <= 100:
        raise ValueError("lock coverage mismatch")
    if any(pins.get(name) != version for name, version in ROOTS.items()):
        raise ValueError("toolchain root mismatch")
    return pins


def review_osv(pins: dict[str, str], report: dict) -> dict:
    queries = [CONTROL, *sorted(pins.items())]
    results = report["results"]
    if not isinstance(results, list) or len(results) != len(queries):
        raise ValueError("OSV coverage mismatch")
    findings = []
    for index, ((name, version), result) in enumerate(zip(queries, results)):
        if not isinstance(result, dict) or set(result) - {"vulns", "next_page_token"}:
            raise ValueError("unknown OSV response")
        if result.get("next_page_token"):
            raise ValueError("OSV pagination incomplete")
        vulns = result.get("vulns", [])
        if not isinstance(vulns, list):
            raise ValueError("invalid vulnerability list")
        ids = set()
        for vuln in vulns:
            advisory = vuln["id"]
            if not ADVISORY.fullmatch(advisory) or advisory in ids:
                raise ValueError("invalid advisory ID")
            ids.add(advisory)
        if index == 0:
            if CONTROL_ID not in ids:
                raise ValueError("known vulnerable control not detected")
        else:
            findings.extend({"name": name, "version": version, "id": item} for item in sorted(ids))
    return {"status": "FAIL" if findings else "NO_KNOWN_FINDINGS",
            "queried": len(pins), "positive_control": True, "findings": findings,
            "source": "OSV_QUERYBATCH", "scope": "PUBLIC_VERSION_ADVISORIES_ONLY"}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("unexpected OSV redirect")


def query_osv(pins: dict[str, str]) -> dict:
    payload = {"queries": [{"package": {"ecosystem": "PyPI", "name": n}, "version": v}
                           for n, v in [CONTROL, *sorted(pins.items())]]}
    request = urllib.request.Request("https://api.osv.dev/v1/querybatch",
                                    data=json.dumps(payload).encode("ascii"),
                                    headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=30) as response:
        if response.status != 200:
            raise ValueError("OSV request failed")
        raw = response.read(MAX + 1)
    if len(raw) > MAX:
        raise ValueError("oversized response")
    return review_osv(pins, json.loads(raw))


def verify_inventory(pins: dict[str, str], rows: list[dict]) -> None:
    installed = {}
    for row in rows:
        name = re.sub(r"[-_.]+", "-", row["name"]).lower()
        if name in installed:
            raise ValueError("duplicate installed distribution")
        installed[name] = row["version"]
    if pins != installed:
        raise ValueError("installed inventory differs")


def run_json(python: Path, args: list[str], timeout: int, check: bool = True):
    process = subprocess.run([str(python.absolute()), "-I", *args],
                             capture_output=True, timeout=timeout, check=check)
    if len(process.stdout) > MAX:
        raise ValueError("oversized tool output")
    return json.loads(process.stdout), process.returncode


def verify_installed(python: Path, pins: dict[str, str], lock: Path) -> dict:
    before, _ = run_json(python, ["-m", "pip", "--isolated", "--disable-pip-version-check",
                                 "list", "--format=json"], 60)
    verify_inventory(pins, before)
    report, code = run_json(python, ["-m", "pip_audit", "--requirement", str(lock),
                                     "--no-deps", "--disable-pip", "--require-hashes", "--strict",
                                     "--vulnerability-service", "pypi", "--format", "json",
                                     "--desc=off", "--aliases=off", "--progress-spinner=off",
                                     "--timeout", "15"], 300, check=False)
    result = summarize(before, report, code)
    after, _ = run_json(python, ["-m", "pip", "--isolated", "--disable-pip-version-check",
                                "list", "--format=json"], 60)
    verify_inventory(pins, after)
    result.update(source="PYPI_ADVISORIES", inventory_match=True)
    if result["status"] != "NO_KNOWN_FINDINGS":
        result["status"] = "FAIL"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--query-public", action="store_true")
    mode.add_argument("--verify-python", type=Path)
    args = parser.parse_args()
    try:
        env = target_environment()
        os_name = "windows" if env["sys_platform"] == "win32" else "ubuntu"
        target = f'{os_name}-py{env["python_version"]}'
        root = Path("locks/sca")
        ledger = json.loads((root / "observations.json").read_text(encoding="utf-8"))
        entries = [row for row in ledger["targets"] if row["target"] == target]
        if len(entries) != 1 or ledger["status"] != "CANDIDATE_NOT_APPROVED":
            raise ValueError("missing candidate ledger")
        row = entries[0]
        lock = root / f"{target}.txt"
        pins = load_lock(lock.read_bytes(), row["sha256"], row["packages"])
        result = query_osv(pins) if args.query_public else verify_installed(args.verify_python, pins, lock)
        result.update(target=target, lock_sha256=row["sha256"], approved_lock=False)
        print("SCA_TOOLCHAIN_VERIFY " + json.dumps(result, sort_keys=True))
        return int(result["status"] == "FAIL")
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
        print("SCA_TOOLCHAIN_VERIFY " + json.dumps({"status": "BLOCKED", "error_type": type(error).__name__}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
