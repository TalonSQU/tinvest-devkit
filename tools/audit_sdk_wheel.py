"""Verify the complete RECORD of a hash-pinned SDK wheel, without extracting or importing it."""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import hmac
import io
import json
import re
import stat
import zipfile
from pathlib import Path

from tools.probe_sdk import DIGEST, MAX_WHEEL, VERSION, ProbeRejected, inspect_wheel

MAX_ENTRY = 16 * 1024 * 1024
MAX_EXPANDED = 64 * 1024 * 1024
MAX_ENTRIES = 10000
ALGORITHMS = {"sha256", "sha384", "sha512"}


def audit(raw: bytes, version: str, expected_digest: str) -> dict:
    if not VERSION.fullmatch(version) or not DIGEST.fullmatch(expected_digest):
        raise ProbeRejected("exact version and lowercase SHA-256 required")
    if len(raw) > MAX_WHEEL:
        raise ProbeRejected("wheel size limit exceeded")
    metadata = inspect_wheel(raw, expected_digest, version)
    record = f"t_tech_investments-{version}.dist-info/RECORD"
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_ENTRIES:
                raise ProbeRejected("wheel entry limit exceeded")
            names = set()
            files = {}
            total = 0
            for entry in entries:
                name = entry.filename
                path = name.removesuffix("/")
                parts = path.split("/")
                if (not path or any(p in ("", ".", "..") for p in parts)
                        or "\\" in path or ":" in path
                        or any(ord(c) < 32 or ord(c) == 127 for c in path)
                        or any(p.endswith((".", " ")) for p in parts)):
                    raise ProbeRejected("unsafe archive path")
                folded = path.casefold()
                if folded in names:
                    raise ProbeRejected("duplicate or case-colliding archive path")
                names.add(folded)
                mode = stat.S_IFMT(entry.external_attr >> 16)
                if mode not in (0, stat.S_IFREG, stat.S_IFDIR) or entry.flag_bits & 1:
                    raise ProbeRejected("unsupported archive entry type")
                if entry.is_dir():
                    if entry.file_size or mode == stat.S_IFREG:
                        raise ProbeRejected("invalid directory entry")
                    continue
                if mode == stat.S_IFDIR or entry.file_size > MAX_ENTRY:
                    raise ProbeRejected("invalid or oversized file entry")
                total += entry.file_size
                if total > MAX_EXPANDED:
                    raise ProbeRejected("expanded wheel size limit exceeded")
                files[name] = entry
            folded_files = {name.casefold() for name in files}
            for name in names:
                parts = name.split("/")
                if any("/".join(parts[:i]) in folded_files for i in range(1, len(parts))):
                    raise ProbeRejected("file used as directory")
            if record not in files:
                raise ProbeRejected("RECORD missing")
            if any(name in files for name in (record + ".jws", record + ".p7s")):
                raise ProbeRejected("legacy RECORD signatures unsupported by this audit")
            with archive.open(files[record]) as source:
                record_bytes = source.read(MAX_ENTRY + 1)
            if len(record_bytes) != files[record].file_size or len(record_bytes) > MAX_ENTRY:
                raise ProbeRejected("invalid RECORD size")
            rows = csv.reader(io.StringIO(record_bytes.decode("utf-8"), newline=""), strict=True)
            seen = set()
            for row in rows:
                if len(row) != 3:
                    raise ProbeRejected("invalid RECORD row")
                name, digest, size = row
                if name in seen or name not in files:
                    raise ProbeRejected("duplicate or unknown RECORD path")
                seen.add(name)
                if name == record:
                    if digest or size:
                        raise ProbeRejected("RECORD self-entry must be unhashed")
                    continue
                algorithm, separator, value = digest.partition("=")
                if (not separator or algorithm not in ALGORITHMS
                        or not re.fullmatch(r"[A-Za-z0-9_-]+", value)
                        or size != str(files[name].file_size)):
                    raise ProbeRejected("invalid RECORD digest or size")
                hasher = hashlib.new(algorithm)
                count = 0
                with archive.open(files[name]) as source:
                    while chunk := source.read(65536):
                        count += len(chunk)
                        if count > files[name].file_size:
                            raise ProbeRejected("expanded file exceeds declared size")
                        hasher.update(chunk)
                actual = base64.urlsafe_b64encode(hasher.digest()).decode("ascii").rstrip("=")
                if count != files[name].file_size or not hmac.compare_digest(actual, value):
                    raise ProbeRejected("RECORD content mismatch")
            if seen != set(files):
                raise ProbeRejected("RECORD does not cover all archive files")
    except (zipfile.BadZipFile, RuntimeError, OSError, UnicodeError, csv.Error,
            NotImplementedError, ValueError) as exc:
        raise ProbeRejected("invalid wheel archive or RECORD") from exc
    return {
        "status": "RECORD_VERIFIED",
        "sha256": metadata["sha256"],
        "version": version,
        "files": len(files),
        "hashed_files": len(files) - 1,
        "expanded_bytes": total,
        "installed": False,
        "source_build_attestation": "NOT_VERIFIED",
        "security_approval": "NOT_VERIFIED",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("--version", required=True)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    try:
        expected_name = f"t_tech_investments-{args.version}-py3-none-any.whl"
        if args.wheel.name != expected_name:
            raise ProbeRejected("unexpected wheel filename")
        with args.wheel.open("rb") as source:
            raw = source.read(MAX_WHEEL + 1)
        result = audit(raw, args.version, args.sha256)
    except (ProbeRejected, OSError) as exc:
        result = {"status": "REJECTED",
                  "reason": str(exc) if isinstance(exc, ProbeRejected) else "file unavailable"}
        print("SDK_WHEEL_AUDIT " + json.dumps(result, sort_keys=True))
        return 1
    print("SDK_WHEEL_AUDIT " + json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
