"""Compare a closed set of same-workflow reports; does not rehash wheel bytes."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess

from tools.reproduce_wheel import SDK_HASH, TOOLS

TARGETS = {"ubuntu-latest": "Linux", "windows-latest": "Windows"}
REPLICAS = {"ubuntu-latest": (1, 2), "windows-latest": (1, 2, 3)}
PACKAGES = ("devkit", "sdk")
DIGEST = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def descriptor(row):
    require(isinstance(row, dict) and set(row) == {
        "filename", "sha256", "size_bytes", "entries"}, "invalid descriptor fields")
    name = row["filename"]
    require(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_.+-]+\.whl", name),
            "invalid wheel filename")
    require(isinstance(row["sha256"], str) and DIGEST.fullmatch(row["sha256"]),
            "invalid wheel digest")
    for key in ("size_bytes", "entries"):
        require(type(row[key]) is int and row[key] > 0, "invalid wheel size or entries")
    return row


def verify_row(row, target, replica, commit, epoch, run_id, attempt):
    require(isinstance(row, dict), "invalid report")
    expected = {"status": "PASS", "scope": "SAME_RUNNER_TWO_SOURCE_COPIES",
                "commit": commit, "source_date_epoch": epoch, "run_id": run_id,
                "run_attempt": attempt, "replica": replica, "os": TARGETS[target],
                "builder": TOOLS, "sdk_source_sha256": SDK_HASH}
    require(all(row.get(k) == v for k, v in expected.items()), "report context mismatch")
    require(type(row["replica"]) is int and type(row["source_date_epoch"]) is int,
            "invalid numeric context")
    for key in ("python", "machine", "image_os", "image_version"):
        value = row.get(key)
        require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.+-]{1,128}", value),
                "invalid runner environment")
    require(re.fullmatch(r"3\.11\.[0-9]+", row["python"]), "unexpected interpreter")
    require(row["machine"].lower() in {"x86_64", "amd64"}, "unexpected architecture")
    wheels = row.get("wheels")
    require(isinstance(wheels, dict) and set(wheels) == set(PACKAGES), "package set mismatch")
    result = {}
    for package in PACKAGES:
        pair = wheels[package]
        require(isinstance(pair, dict) and set(pair) == {"first", "second", "identical"},
                "invalid wheel comparison")
        a, b = descriptor(pair["first"]), descriptor(pair["second"])
        require(pair["identical"] is True and a == b, "same-runner mismatch")
        result[package] = a
    return result


def compare_reports(root, commit, epoch, run_id, attempt):
    require(isinstance(commit, str) and COMMIT.fullmatch(commit), "invalid commit")
    require(type(epoch) is int and epoch >= 315532800, "invalid epoch")
    require(all(isinstance(x, str) and re.fullmatch(r"[1-9][0-9]*", x)
                for x in (run_id, attempt)), "invalid run identity")
    expected_dirs = {f"wheel-repro-{attempt}-{target}-{replica}"
                     for target in TARGETS for replica in REPLICAS[target]}
    require({p.name for p in root.iterdir()} == expected_dirs, "report set mismatch")
    results = {}
    for target in TARGETS:
        rows, wheels = [], []
        for replica in REPLICAS[target]:
            folder = root / f"wheel-repro-{attempt}-{target}-{replica}"
            require(folder.is_dir() and not folder.is_symlink(), "invalid report directory")
            path = folder / "wheel-repro.json"
            require({p.name for p in folder.iterdir()} == {path.name}, "unexpected report files")
            require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 65536,
                    "invalid report file")
            row = json.loads(path.read_text(encoding="utf-8"))
            wheels.append(verify_row(row, target, replica, commit, epoch, run_id, attempt))
            rows.append(row)
        keys = ("python", "machine", "image_os", "image_version")
        # Only image revision drift is tolerated in the extra Windows replica.
        # All replicas still need identical package descriptors; at least two
        # must independently build under the exact same reported environment.
        require(all(all(row[key] == rows[0][key] for key in keys[:-1])
                    for row in rows), f"{target}: runner environment mismatch")
        require(all(wheel == wheels[0] for wheel in wheels),
                f"{target}: independent runner wheel mismatch")
        groups = {}
        for row in rows:
            signature = tuple(row[key] for key in keys)
            groups.setdefault(signature, []).append(row["replica"])
        matching = [group for group in groups.items() if len(group[1]) >= 2]
        require(len(matching) == 1, f"{target}: no unique matching runner pair")
        signature, members = matching[0]
        results[target] = {"environment": dict(zip(keys, signature)),
                           "wheels": wheels[0], "replicas": len(rows),
                           "matching_replicas": members,
                           "replica_environments": [
                               {"replica": row["replica"], **{key: row[key] for key in keys}}
                               for row in rows],
                           "image_version_drift": len(groups) > 1}
    return {"status": "PASS", "scope": "SAME_WORKFLOW_INDEPENDENT_RUNNER_REPORTS",
            "commit": commit, "source_date_epoch": epoch, "run_id": run_id,
            "run_attempt": attempt, "results": results, "wheel_bytes_rehashed": False,
            "cross_os_identity_required": False, "publisher_attestation": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path)
    args = parser.parse_args()
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    require(commit == os.environ["GITHUB_SHA"], "checkout SHA mismatch")
    epoch = int(subprocess.check_output(["git", "show", "-s", "--format=%ct", "HEAD"],
                                       text=True).strip())
    result = compare_reports(args.reports, commit, epoch, os.environ["GITHUB_RUN_ID"],
                             os.environ["GITHUB_RUN_ATTEMPT"])
    print("WHEEL_REPRO_INDEPENDENT " + json.dumps(result, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
