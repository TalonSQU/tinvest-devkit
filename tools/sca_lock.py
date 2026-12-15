"""Shared fail-closed public SCA toolchain lock and OSV verification."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import platform
import re
import sys
import urllib.request

ROOTS = {"pip-audit": "2.10.1", "pip": "26.3.1", "setuptools": "84.2.1"}


def target_environment():
    python = f"{sys.version_info.major}.{sys.version_info.minor}"
    machine = platform.machine().lower()
    if (sys.platform not in {"linux", "win32"} or python not in {"3.11", "3.12", "3.13", "3.14"}
            or machine not in {"amd64", "x86_64"} or platform.python_implementation() != "CPython"):
        raise ValueError("unsupported target")
    return {"sys_platform": sys.platform, "python_version": python,
            "platform_machine": platform.machine(), "implementation_name": "cpython"}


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


def request_osv_batch(queries: list[dict]) -> dict:
    payload = {"queries": queries}
    request = urllib.request.Request("https://api.osv.dev/v1/querybatch",
                                    data=json.dumps(payload).encode("ascii"),
                                    headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=30) as response:
        if response.status != 200:
            raise ValueError("OSV request failed")
        raw = response.read(MAX + 1)
    if len(raw) > MAX:
        raise ValueError("oversized response")
    return json.loads(raw)


def query_osv(pins: dict[str, str]) -> dict:
    queries = [{"package": {"ecosystem": "PyPI", "name": n}, "version": v}
               for n, v in [CONTROL, *sorted(pins.items())]]
    return review_osv(pins, request_osv_batch(queries))


def verify_inventory(pins: dict[str, str], rows: list[dict]) -> None:
    installed = {}
    for row in rows:
        name = re.sub(r"[-_.]+", "-", row["name"]).lower()
        if name in installed:
            raise ValueError("duplicate installed distribution")
        installed[name] = row["version"]
    if pins != installed:
        raise ValueError("installed inventory differs")


def select_lock(root: Path, *, require_verified: bool = False):
    env = target_environment()
    os_name = "windows" if env["sys_platform"] == "win32" else "ubuntu"
    target = f'{os_name}-py{env["python_version"]}'
    ledger = json.loads((root / "observations.json").read_text(encoding="utf-8"))
    entries = [row for row in ledger["targets"] if row["target"] == target]
    if len(entries) != 1 or ledger["status"] != "CANDIDATE_NOT_APPROVED":
        raise ValueError("missing observation ledger")
    row = entries[0]
    lock = root / f"{target}.txt"
    with lock.open("rb") as stream:
        raw = stream.read(MAX + 1)
    pins = load_lock(raw, row["sha256"], row["packages"])
    if require_verified:
        verified = json.loads((root / "verification.json").read_text(encoding="utf-8"))
        records = [item for item in verified["targets"] if item["target"] == target]
        if len(records) != 1 or verified["status"] != "VERIFIED_FOR_TARGETS":
            raise ValueError("missing toolchain verification")
        record = records[0]
        if (record["sha256"] != row["sha256"] or record["packages"] != len(pins)
                or record["osv"] != "NO_KNOWN_FINDINGS" or record["pypi"] != "NO_KNOWN_FINDINGS"
                or record["positive_control"] is not True or record["inventory_match"] is not True):
            raise ValueError("toolchain verification differs")
    return target, lock, pins, row["sha256"]
