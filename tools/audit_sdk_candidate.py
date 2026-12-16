"""Read-only static audit of an exact GitHub SDK source snapshot and its tracked wheel.

No candidate imports, extraction, installation, build, credentials or registry fallback.
A completed observation is not a security or compatibility approval.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from tools.audit_sdk_dependency_contract import compare_archives
from tools.audit_sdk_wheel import audit
from tools.probe_sdk import ProbeRejected
from tools.compare_sdk_source import MAX_ARCHIVE, ComparisonRejected, compare, read_archive

REPO = "Invest-SDK/invest-python"
HEX40 = re.compile(r"[0-9a-f]{40}\Z")
VERSION = re.compile(r"\d+\.\d+\.\d+\Z")
MAX_TREE = 4 * 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ComparisonRejected("unexpected redirect")


def fetch_exact(url: str, limit: int) -> bytes:
    # Called only with the two fixed GitHub origins constructed below.
    opener = build_opener(ProxyHandler({}), NoRedirect())
    request = Request(url, headers={"User-Agent": "tinvest-devkit-source-audit/1"})
    with opener.open(request, timeout=30) as response:
        if response.status != 200 or response.geturl() != url:
            raise ComparisonRejected("unexpected response")
        raw = response.read(limit + 1)
    if len(raw) > limit:
        raise ComparisonRejected("response size limit exceeded")
    return raw


def blob_id(data: bytes) -> str:
    # Git object identity, not a modern cryptographic trust assertion.
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data,
                        usedforsecurity=False).hexdigest()


def verify_tree(files: dict[str, bytes], tree: dict, expected_tree: str) -> None:
    if (not HEX40.fullmatch(expected_tree) or tree.get("sha") != expected_tree
            or tree.get("truncated") is not False or not isinstance(tree.get("tree"), list)):
        raise ComparisonRejected("wrong or incomplete Git tree")
    entries = tree["tree"]
    if len(entries) > 20000:
        raise ComparisonRejected("Git tree entry limit exceeded")
    seen = set()
    blobs = {}
    for entry in entries:
        path = entry["path"]
        if (not isinstance(path, str) or any(p in ("", ".", "..") for p in path.split("/"))
                or "\\" in path or path in seen):
            raise ComparisonRejected("invalid or duplicate Git tree path")
        seen.add(path)
        if entry["type"] == "tree" and entry["mode"] == "040000":
            continue
        if entry["type"] != "blob" or entry["mode"] not in ("100644", "100755"):
            raise ComparisonRejected("unsupported Git tree entry")
        if not HEX40.fullmatch(entry["sha"]) or type(entry["size"]) is not int:
            raise ComparisonRejected("invalid Git blob identity")
        blobs[path] = entry
    if set(blobs) != set(files):
        raise ComparisonRejected("archive and Git tree membership differ")
    for path, entry in blobs.items():
        data = files[path]
        if len(data) != entry["size"] or blob_id(data) != entry["sha"]:
            raise ComparisonRejected("archive and Git blob bytes differ")


def observe(raw: bytes, tree: dict, *, commit: str, tree_sha: str,
            version: str, wheel_blob: str) -> dict:
    if not all(HEX40.fullmatch(v) for v in (commit, tree_sha, wheel_blob)) or not VERSION.fullmatch(version):
        raise ComparisonRejected("exact candidate identity required")
    source_digest = hashlib.sha256(raw).hexdigest()
    files = read_archive(raw, source_digest, commit=commit)
    verify_tree(files, tree, tree_sha)
    name = f"t_tech_investments-{version}-py3-none-any.whl"
    wheel = files[name]
    if blob_id(wheel) != wheel_blob:
        raise ComparisonRejected("tracked wheel blob differs from independent pin")
    wheel_digest = hashlib.sha256(wheel).hexdigest()
    record = audit(wheel, version, wheel_digest)
    print("SDK_CANDIDATE_RECORD " + json.dumps(record, sort_keys=True), flush=True)
    content = compare(raw, wheel, commit=commit, version=version,
                      source_digest=source_digest, wheel_digest=wheel_digest)
    print("SDK_CANDIDATE_CONTENT " + json.dumps(content, sort_keys=True), flush=True)
    dependencies = compare_archives(raw, wheel, commit=commit, version=version,
                                    source_digest=source_digest, wheel_digest=wheel_digest)
    return {
        "status": "STATIC_OBSERVED", "commit": commit, "tree": tree_sha, "version": version,
        "source_sha256": source_digest, "source_bytes": len(raw), "tree_blob_count": len(files),
        "wheel_blob": wheel_blob, "wheel_sha256": wheel_digest, "wheel_bytes": len(wheel),
        "tree_membership_and_blob_bytes": "MATCH", "record": record, "content": content,
        "dependency_contract": dependencies, "installed": False,
        "security_approval": "NOT_VERIFIED", "runtime_compatibility": "NOT_RUN",
        "source_build_attestation": "NOT_VERIFIED",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("commit", "tree-sha", "version", "wheel-blob"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    stage = "validate_pins"
    try:
        if not all(HEX40.fullmatch(v) for v in (args.commit, args.tree_sha, args.wheel_blob)):
            raise ComparisonRejected("invalid Git pin")
        if not VERSION.fullmatch(args.version):
            raise ComparisonRejected("invalid version")
        stage = "fetch_tree"
        tree = json.loads(fetch_exact(
            f"https://api.github.com/repos/{REPO}/git/trees/{args.tree_sha}?recursive=1", MAX_TREE))
        stage = "fetch_archive"
        raw = fetch_exact(f"https://codeload.github.com/{REPO}/zip/{args.commit}", MAX_ARCHIVE)
        print("SDK_CANDIDATE_INPUT " + json.dumps({"source_sha256": hashlib.sha256(raw).hexdigest(),
              "source_bytes": len(raw), "tree_sha": tree.get("sha"), "tree_truncated": tree.get("truncated")}), flush=True)
        stage = "verify_archive_and_contracts"
        result = observe(raw, tree, commit=args.commit, tree_sha=args.tree_sha,
                         version=args.version, wheel_blob=args.wheel_blob)
    except Exception as exc:
        # Report no remote body, local path, headers or credential details.
        print("SDK_CANDIDATE " + json.dumps({"status": "BLOCKED_OR_REJECTED",
              "stage": stage, "error_type": type(exc).__name__,
              "reason": str(exc) if isinstance(exc, (ComparisonRejected, ProbeRejected)) else "unavailable or invalid evidence",
              "installed": False,
              "security_approval": "NOT_VERIFIED"}), flush=True)
        return 2
    print("SDK_CANDIDATE " + json.dumps(result, sort_keys=True), flush=True)
    # Diagnostic completion only; discrepancies remain visible in individual statuses.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
