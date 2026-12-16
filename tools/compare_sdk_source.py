"""Compare pinned SDK source ZIP and wheel contents, without extraction or execution.

This narrow checker supports the observed T-Invest SDK Poetry layout. It does
not authenticate a Git commit, reproduce a build or approve TLS material.
Run the separate wheel RECORD audit as well.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import stat
import tomllib
import zipfile
from email.parser import BytesParser

MAX_ARCHIVE = 64 * 1024 * 1024
MAX_ENTRY = 16 * 1024 * 1024
MAX_FILES = 10000


class ComparisonRejected(Exception):
    pass


def read_archive(raw: bytes, digest: str, *, commit: str | None = None) -> dict[str, bytes]:
    if not re.fullmatch(r"[0-9a-f]{64}", digest) or len(raw) > MAX_ARCHIVE:
        raise ComparisonRejected("invalid archive pin or size")
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ComparisonRejected("archive SHA-256 mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        entries = archive.infolist()
        if len(entries) > MAX_FILES or sum(e.file_size for e in entries) > MAX_ARCHIVE:
            raise ComparisonRejected("expanded archive limit exceeded")
        if commit is not None and archive.comment != commit.encode("ascii"):
            raise ComparisonRejected("source ZIP comment differs from expected commit")
        files = {}
        seen = set()
        roots = set()
        for entry in entries:
            path = entry.filename.removesuffix("/")
            parts = path.split("/")
            mode = stat.S_IFMT(entry.external_attr >> 16)
            if (entry.orig_filename != entry.filename or "\\" in path or ":" in path
                    or any(p in ("", ".", "..") or p.endswith((".", " ")) for p in parts)
                    or any(ord(c) < 32 or ord(c) == 127 for c in path)
                    or path.casefold() in seen or entry.flag_bits & 1
                    or mode not in (0, stat.S_IFREG, stat.S_IFDIR)
                    or entry.file_size > MAX_ENTRY):
                raise ComparisonRejected("unsafe or unsupported ZIP entry")
            seen.add(path.casefold())
            roots.add(parts[0])
            if entry.is_dir():
                if entry.file_size or mode == stat.S_IFREG:
                    raise ComparisonRejected("invalid directory entry")
                continue
            if mode == stat.S_IFDIR:
                raise ComparisonRejected("invalid file entry")
            with archive.open(entry) as stream:
                data = stream.read(MAX_ENTRY + 1)
            if len(data) != entry.file_size or len(data) > MAX_ENTRY:
                raise ComparisonRejected("expanded entry size mismatch")
            files[path] = data
        folded_files = {name.casefold() for name in files}
        for path in seen:
            parts = path.split("/")
            if any("/".join(parts[:i]) in folded_files for i in range(1, len(parts))):
                raise ComparisonRejected("file used as directory")
        if commit is not None:
            allowed = {f"invest-python-{commit}", f"invest-python-{commit}-{commit}"}
            if len(roots) != 1 or not roots <= allowed or any("/" not in p for p in files):
                raise ComparisonRejected("unexpected source archive root")
            files = {path.split("/", 1)[1]: data for path, data in files.items()}
        return files


def compare(source_raw: bytes, wheel_raw: bytes, *, commit: str, version: str,
            source_digest: str, wheel_digest: str) -> dict:
    if not re.fullmatch(r"[0-9a-f]{40}", commit) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ComparisonRejected("exact commit and version required")
    source = read_archive(source_raw, source_digest, commit=commit)
    wheel = read_archive(wheel_raw, wheel_digest)
    manifest = tomllib.loads(source["pyproject.toml"].decode("utf-8"))
    poetry = manifest["tool"]["poetry"]
    project = manifest["project"]
    if (poetry["packages"] != [{"include": "t_tech"}]
            or poetry["exclude"] != ["t_tech/__init__.py"]
            or poetry["name"] != "t-tech-investments" or project["name"] != "t-tech-investments"):
        raise ComparisonRejected("unsupported source packaging layout")
    dist = f"t_tech_investments-{version}.dist-info/"
    expected_metadata = {dist + name for name in ("METADATA", "RECORD", "WHEEL")}
    if not expected_metadata <= wheel.keys():
        raise ComparisonRejected("required wheel metadata missing")
    metadata = BytesParser().parsebytes(wheel[dist + "METADATA"])
    # Narrow support for the two observed packaging layouts. PEP 639 requires
    # declared License-File paths under dist-info/licenses, not at dist-info root.
    candidates = {dist + "LICENSE", dist + "licenses/LICENSE"} & wheel.keys()
    if len(candidates) != 1:
        raise ComparisonRejected("missing or ambiguous wheel LICENSE")
    license_path = next(iter(candidates))
    if license_path == dist + "licenses/LICENSE":
        meta_version = metadata.get_all("Metadata-Version", [])
        if (len(meta_version) != 1 or not re.fullmatch(r"[0-9]+\.[0-9]+", meta_version[0])
                or tuple(map(int, meta_version[0].split("."))) < (2, 4)
                or metadata.get_all("License-File", []) != ["LICENSE"]):
            raise ComparisonRejected("unsupported PEP 639 license metadata")
    expected_metadata.add(license_path)
    wheel_info = BytesParser().parsebytes(wheel[dist + "WHEEL"])
    if (metadata.get_all("Name") != ["t-tech-investments"] or metadata.get_all("Version") != [version]
            or wheel_info.get_all("Tag") != ["py3-none-any"]
            or wheel_info.get_all("Root-Is-Purelib") != ["true"]):
        raise ComparisonRejected("unexpected wheel metadata identity")
    source_package = {p for p in source if p.startswith("t_tech/") and p != "t_tech/__init__.py"}
    wheel_package = set(wheel) - expected_metadata
    if not source_package:
        raise ComparisonRejected("empty source package")
    common = source_package & wheel_package
    changed = sorted(p for p in common if source[p] != wheel[p])
    missing = sorted(source_package - wheel_package)
    extra = sorted(wheel_package - source_package)
    license_match = source["LICENSE"] == wheel[license_path]
    versions_match = project["version"] == poetry["version"] == version
    match = not (changed or missing or extra) and license_match and versions_match
    return {
        "status": "SOURCE_CONTENT_MATCH" if match else "SOURCE_CONTENT_MISMATCH",
        "commit": commit, "source_sha256": source_digest, "wheel_sha256": wheel_digest,
        "source_files": len(source), "wheel_files": len(wheel),
        "common_package_files": len(common), "identical_package_files": len(common) - len(changed),
        "changed": changed, "missing": missing, "extra": extra,
        "tls_material_paths": [p for p in sorted(set(changed + missing + extra))
                               if p.lower().endswith((".pem", ".cer", ".crt", ".key"))],
        "license_match": license_match, "wheel_license_path": license_path,
        "source_project_version": project["version"],
        "source_poetry_version": poetry["version"], "wheel_version": version,
        "versions_match": versions_match, "wheel_generator": wheel_info.get("Generator"),
        "record_check": "SEPARATE", "source_build_attestation": "NOT_VERIFIED", "installed": False,
    }


def bounded_read(path: Path) -> bytes:
    with path.open("rb") as stream:
        return stream.read(MAX_ARCHIVE + 1)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--source-sha256", required=True)
    parser.add_argument("--wheel-sha256", required=True)
    args = parser.parse_args()
    try:
        result = compare(bounded_read(args.source), bounded_read(args.wheel),
                         commit=args.commit, version=args.version,
                         source_digest=args.source_sha256, wheel_digest=args.wheel_sha256)
    except (ComparisonRejected, OSError, ValueError, KeyError, TypeError, RuntimeError,
            zipfile.BadZipFile, NotImplementedError) as error:
        print("SDK_SOURCE_COMPARE " + json.dumps({"status": "REJECTED", "error_type": type(error).__name__,
              "reason": str(error) if isinstance(error, ComparisonRejected) else "invalid input"}))
        return 1
    print("SDK_SOURCE_COMPARE " + json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "SOURCE_CONTENT_MATCH" else 2


if __name__ == "__main__":
    raise SystemExit(main())
