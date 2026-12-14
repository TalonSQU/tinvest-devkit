"""Resolve SDK 1.55.1 dependencies for review, without installing them.

Requirements were read from the independently inspected wheel with SHA-256
5264432718d17b87cb414f164d5c5e33c26cfd024d260e32042aebb465789179.
This is a candidate ledger, not an approved hash lock or a security audit.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

WHEEL_SHA256 = "5264432718d17b87cb414f164d5c5e33c26cfd024d260e32042aebb465789179"
# Active mandatory requirements, without extras, on Python 3.11–3.14.
# Marker branches outside that range are intentionally not resolved here.
REQUIREMENTS = (
    "cachetools>=5.2.0,<6.0.0",
    "contourpy>=1.3.3,<2.0.0",
    "deprecation>=2.1.0,<3.0.0",
    "grpcio>=1.75.0,<2.0.0",
    "iprotopy>=0.3.0,<0.4.0",
    "kiwisolver>=1.5.0,<2.0.0",
    "pillow>=12.0.0,<13.0.0",
    "protobuf>=6.31.1,<7.0.0",
    "python-dateutil>=2.8.2,<3.0.0",
    "requests>=2.32.3,<3.0.0",
    "sentry-sdk>=2.47.0,<3.0.0",
)
DIRECT = {requirement.split(">=", 1)[0] for requirement in REQUIREMENTS}
ROW = re.compile(r"([a-z0-9-]+)==([a-zA-Z0-9.!+_-]+) --hash=sha256:([0-9a-f]{64})")
DIGEST = re.compile(r"[0-9a-f]{64}")


def load_lock(text: str) -> dict[str, tuple[str, str]]:
    result = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = ROW.fullmatch(line)
        if not match:
            raise ValueError("invalid existing lock row")
        name, version, digest = match.groups()
        if (name in result or name in {"t-tech-investments", "tinvest-devkit"}
                or digest == "0" * 64):
            raise ValueError("duplicate or unexpected existing lock item")
        result[name] = (version, digest)
    if not result:
        raise ValueError("empty existing lock")
    return result


def resolution_input(baseline: dict[str, tuple[str, str]]) -> str:
    # Ask the resolver to preserve every existing target package, including
    # test tooling, and add the candidate SDK's active direct dependencies.
    return "\n".join([f"{name}=={version}" for name, (version, _) in sorted(baseline.items())]
                     + list(REQUIREMENTS)) + "\n"


def review_report(report: dict, baseline: dict[str, tuple[str, str]]) -> dict:
    if report["version"] != "1":
        raise ValueError("unsupported pip report format")
    items = {}
    for item in report["install"]:
        name = re.sub(r"[-_.]+", "-", item["metadata"]["name"]).lower()
        version = item["metadata"]["version"]
        if (name in items or not re.fullmatch(r"[a-z0-9-]+", name)
                or name in {"t-tech-investments", "tinvest-devkit"}
                or item["is_yanked"] or item["is_direct"]):
            raise ValueError("unexpected report item")
        info = item["download_info"]
        url = urlsplit(info["url"])
        digest = info["archive_info"]["hashes"]["sha256"]
        if (url.scheme != "https" or url.netloc != "files.pythonhosted.org"
                or url.query or url.fragment or not url.path.endswith(".whl")
                or not DIGEST.fullmatch(digest) or digest == "0" * 64):
            raise ValueError("unexpected wheel origin or digest")
        if name in baseline and baseline[name] != (version, digest):
            raise ValueError("existing version or wheel hash drift")
        items[name] = {"version": version, "sha256": digest, "filename": url.path.rsplit("/", 1)[-1]}
    if not (set(baseline) | DIRECT) <= items.keys():
        raise ValueError("incomplete resolution")
    return {
        "status": "RESOLUTION_OBSERVED",
        "wheel_sha256": WHEEL_SHA256,
        "baseline_packages": len(baseline),
        "resolved_packages": len(items),
        "added_direct": sorted(DIRECT - baseline.keys()),
        "added_transitive": sorted(items.keys() - baseline.keys() - DIRECT),
        "pip_version": report["pip_version"],
        "approved_lock": False,
        "installed": False,
        "items": items,
    }


def resolve(baseline: dict[str, tuple[str, str]]) -> dict:
    if sys.version_info[:2] not in {(3, 11), (3, 12), (3, 13), (3, 14)}:
        raise ValueError("unsupported target Python")
    env = {key: value for key, value in os.environ.items()
           if not key.upper().startswith("PIP_")}
    env["PIP_CONFIG_FILE"] = os.devnull
    with tempfile.TemporaryDirectory(prefix="tdk-sdk-plan-") as directory:
        path = Path(directory)
        requirements = path / "requirements.txt"
        report = path / "report.json"
        requirements.write_text(resolution_input(baseline), encoding="utf-8")
        process = subprocess.run(
            [sys.executable, "-m", "pip", "--disable-pip-version-check",
             "--no-input", "--no-cache-dir", "install", "--dry-run",
             "--ignore-installed", "--only-binary=:all:",
             "--index-url", "https://pypi.org/simple", "--timeout", "15",
             "--retries", "1", "--report", str(report), "-r", str(requirements)],
            env=env, capture_output=True, timeout=300, check=False,
        )
        if process.returncode:
            raise RuntimeError("pip resolution failed")
        if report.stat().st_size > 8 * 1024 * 1024:
            raise ValueError("oversized resolution report")
        return review_report(json.loads(report.read_text(encoding="utf-8")), baseline)


def review_audit(items: dict, report: dict, returncode: int) -> dict:
    """Fail closed on any missing version, skip, advisory or inconsistent exit."""
    expected = {name: row["version"] for name, row in items.items()}
    seen = set()
    findings = []
    skipped = []
    for row in report["dependencies"]:
        name = re.sub(r"[-_.]+", "-", row["name"]).lower()
        if name in seen or name not in expected:
            raise ValueError("unexpected or duplicate audit dependency")
        seen.add(name)
        if "skip_reason" in row:
            skipped.append(name)
            continue
        if row["version"] != expected[name] or not isinstance(row["vulns"], list):
            raise ValueError("audit version or report mismatch")
        for vuln in row["vulns"]:
            findings.append({"name": name, "version": row["version"], "id": vuln["id"],
                             "fix_versions": vuln.get("fix_versions", [])})
    if seen != expected.keys():
        raise ValueError("incomplete audit coverage")
    if returncode not in (0, 1) or bool(returncode) != bool(findings):
        raise ValueError("inconsistent audit exit code")
    return {"status": "FAIL" if findings or skipped else "NO_KNOWN_FINDINGS",
            "audited": len(seen) - len(skipped), "expected": len(expected),
            "skipped": sorted(skipped), "findings": findings,
            "scope": "RESOLVED_PYPI_VERSIONS_ONLY", "sdk_audited": False}


def audit_plan(items: dict, scanner: Path) -> dict:
    # Only the already resolved, exact versions are sent to the advisory service.
    # No installation, resolution, source build, or automatic fix of target packages.
    lines = []
    for name, row in sorted(items.items()):
        line = f'{name}=={row["version"]} --hash=sha256:{row["sha256"]}'
        if not ROW.fullmatch(line):
            raise ValueError("invalid audit pin")
        lines.append(line)
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("PIP_", "PIP_AUDIT_"))}
    env["PIP_CONFIG_FILE"] = os.devnull
    with tempfile.TemporaryDirectory(prefix="tdk-candidate-audit-") as directory:
        path = Path(directory) / "requirements.txt"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        process = subprocess.run(
            [str(scanner.absolute()), "-I", "-m", "pip_audit", "--requirement", str(path),
             "--no-deps", "--disable-pip", "--require-hashes", "--strict",
             "--vulnerability-service", "pypi", "--format", "json", "--desc=off",
             "--aliases=off", "--progress-spinner=off", "--timeout", "15",
             "--cache-dir", str(Path(directory) / "cache")],
            env=env, capture_output=True, timeout=300, check=False,
        )
        if len(process.stdout) > 8 * 1024 * 1024:
            raise ValueError("oversized audit report")
        return review_audit(items, json.loads(process.stdout), process.returncode)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock", required=True, type=Path)
    parser.add_argument("--resolve", action="store_true", help="explicitly allow PyPI dry-run")
    parser.add_argument("--audit-python", type=Path, help="separate trusted pip-audit interpreter; requires --resolve")
    args = parser.parse_args()
    if args.audit_python and not args.resolve:
        parser.error("--audit-python requires --resolve")
    try:
        baseline = load_lock(args.lock.read_text(encoding="utf-8"))
        if args.resolve:
            result = resolve(baseline)
            result["sca"] = (audit_plan(result["items"], args.audit_python)
                             if args.audit_python else {"status": "NOT_VERIFIED"})
        else:
            result = {"status": "STATIC_PLAN", "wheel_sha256": WHEEL_SHA256,
                      "added_direct": sorted(DIRECT - baseline.keys()),
                      "approved_lock": False, "installed": False}
    except (ValueError, KeyError, TypeError, OSError, RuntimeError,
            subprocess.SubprocessError) as error:
        print("SDK_DEPENDENCY_PLAN " + json.dumps(
            {"status": "BLOCKED", "error_type": type(error).__name__}))
        return 1
    print("SDK_DEPENDENCY_PLAN " + json.dumps(result, sort_keys=True))
    return int(result.get("sca", {}).get("status") == "FAIL")


if __name__ == "__main__":
    raise SystemExit(main())
