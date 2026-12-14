"""Static dependency-contract comparison for the observed legacy Poetry SDK.

Only explicit Python-version/extra profiles are compared. Unsupported source
forms and marker variables fail closed. No SDK import, install or build.
A match is a sampled contract observation, not semantic equivalence or
publisher attestation. Run the separate RECORD/source-content checks.
"""
from __future__ import annotations

import argparse
from email.parser import BytesParser
import json
from pathlib import Path
import re
import tomllib
import zipfile

from packaging.markers import UndefinedComparison, UndefinedEnvironmentName
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import Version

from tools.compare_sdk_source import ComparisonRejected, bounded_read, read_archive

PROFILES = ("3.8.0", "3.8.1", "3.8.5", "3.8.6", "3.9.0", "3.10.0",
            "3.11.0", "3.12.0", "3.13.0", "3.14.0", "3.15.0", "4.0.0")
FIELDS = {"version", "python", "optional", "extras"}


def name_of(value):
    return str(canonicalize_name(value, validate=True))


def constraint(value):
    if not isinstance(value, str) or not value:
        raise ValueError("invalid version constraint")
    if value.startswith("^"):
        # Narrow caret profile: three release components, optional prerelease.
        raw = value[1:]
        if not re.fullmatch(r"\d+\.\d+\.\d+(?:-(?:alpha|beta|rc)\.\d+)?", raw):
            raise ValueError("unsupported caret constraint")
        version = Version(raw)
        parts = list(version.release)
        index = next((i for i, n in enumerate(parts) if n), len(parts) - 1)
        upper = parts[:index] + [parts[index] + 1] + [0] * (len(parts) - index - 1)
        value = f">={version},<{'.'.join(map(str, upper))}"
    elif value == "*":
        value = ""
    return SpecifierSet(value)


def unique_names(values):
    if not isinstance(values, list):
        raise ValueError("expected list of names")
    normalized = [name_of(value) for value in values]
    if len(set(normalized)) != len(normalized):
        raise ValueError("duplicate names")
    return set(normalized)


def source_contract(manifest):
    project, poetry = manifest["project"], manifest["tool"]["poetry"]
    if (name_of(project["name"]) != "t-tech-investments"
            or name_of(poetry["name"]) != "t-tech-investments"):
        raise ValueError("unsupported source identity")
    if ({"dependencies", "optional-dependencies"} & project.keys()
            or {"dependencies", "optional-dependencies", "requires-python"} & set(project.get("dynamic", []))):
        raise ValueError("mixed or dynamic PEP 621 dependency contract")
    raw = poetry["dependencies"]
    source_python = constraint(raw["python"])
    project_python = SpecifierSet(project["requires-python"])
    rows = {}
    for key, value in raw.items():
        if key == "python":
            continue
        name = name_of(key)
        if name in rows:
            raise ValueError("duplicate dependency")
        variants = value if isinstance(value, list) else [value]
        if not variants:
            raise ValueError("empty dependency variants")
        rows[name] = []
        for variant in variants:
            item = {"version": variant} if isinstance(variant, str) else variant
            if (not isinstance(item, dict) or set(item) - FIELDS
                    or type(item.get("optional", False)) is not bool):
                raise ValueError("unsupported Poetry dependency form")
            rows[name].append((constraint(item["version"]), constraint(item.get("python", "*")),
                               item.get("optional", False), unique_names(item.get("extras", []))))
    extras = {}
    for key, members in poetry.get("extras", {}).items():
        name = name_of(key)
        if name in extras:
            raise ValueError("duplicate extra")
        extras[name] = unique_names(members)
        if extras[name] - rows.keys():
            raise ValueError("unknown extra dependency")
    return source_python, project_python, rows, extras


def wheel_contract(metadata, version):
    if (metadata.get_all("Name") != ["t-tech-investments"]
            or metadata.get_all("Version") != [version]
            or len(metadata.get_all("Requires-Python", [])) != 1):
        raise ValueError("unexpected wheel identity or Python constraint")
    if metadata.defects:
        raise ValueError("malformed metadata")
    python = SpecifierSet(metadata["Requires-Python"])
    extras = unique_names(metadata.get_all("Provides-Extra", []))
    rows = []
    for value in metadata.get_all("Requires-Dist", []):
        req = Requirement(value)
        if req.url is not None:
            raise ValueError("unsupported direct dependency")
        if req.marker is not None:
            # packaging normalizes markers to quoted literals; reject every
            # environment variable outside our explicit profile.
            tokens = re.findall(r"[A-Za-z_][A-Za-z_0-9]*",
                                re.sub(r'"[^"]*"|\'[^\']*\'', "", str(req.marker)))
            if set(tokens) - {"python_version", "python_full_version", "extra", "and", "or", "not", "in"}:
                raise ValueError("unsupported marker variable")
        rows.append(req)
    return python, rows, extras


def add_active(result, name, spec, features):
    if name in result:
        raise ValueError("overlapping active dependency variants")
    result[name] = (spec, frozenset(features))


def active_source(rows, extras, python, extra):
    result = {}
    for name, variants in rows.items():
        for spec, py, optional, features in variants:
            if py.contains(python, prereleases=True) and (not optional or name in extras.get(extra, set())):
                add_active(result, name, spec, features)
    return result


def active_wheel(rows, python, extra):
    result = {}
    env = {"python_version": ".".join(python.split(".")[:2]),
           "python_full_version": python, "extra": extra}
    for req in rows:
        if req.marker is None or req.marker.evaluate(environment=env):
            add_active(result, name_of(req.name), req.specifier, {name_of(x) for x in req.extras})
    return result


def compare_contract(manifest, metadata, version):
    source_python, project_python, source, source_extras = source_contract(manifest)
    wheel_python, wheel, wheel_extras = wheel_contract(metadata, version)
    rows = []
    for python in PROFILES:
        if not (source_python.contains(python, prereleases=True)
                and wheel_python.contains(python, prereleases=True)):
            continue
        for extra in ["", *sorted(source_extras.keys() & wheel_extras)]:
            left = active_source(source, source_extras, python, extra)
            right = active_wheel(wheel, python, extra)
            rows.append({"python": python, "extra": extra, "source_count": len(left),
                         "wheel_count": len(right), "added": sorted(right.keys() - left.keys()),
                         "missing": sorted(left.keys() - right.keys()),
                         "changed": sorted(n for n in left.keys() & right.keys() if left[n] != right[n])})
    if not rows:
        raise ValueError("no overlapping sampled Python profiles")
    python_match = source_python == wheel_python == project_python
    extras_match = source_extras.keys() == wheel_extras
    mismatch = not python_match or not extras_match or any(
        row["added"] or row["missing"] or row["changed"] for row in rows)
    return {"status": "DEPENDENCY_CONTRACT_MISMATCH" if mismatch else "SAMPLED_CONTRACT_MATCH",
            "scope": "LEGACY_POETRY_PYTHON_AND_SINGLE_EXTRA_SAMPLES",
            "profiles": rows, "sampled_python_versions": list(PROFILES),
            "source_poetry_requires_python": str(source_python),
            "source_project_requires_python": str(project_python),
            "wheel_requires_python": str(wheel_python), "python_specifiers_match": python_match,
            "source_extras": sorted(source_extras), "wheel_extras": sorted(wheel_extras),
            "extras_match": extras_match, "installed": False, "source_build_attestation": "NOT_VERIFIED",
            "semantic_equivalence_proven": False, "record_check": "SEPARATE"}


def compare_archives(source, wheel, *, commit, version, source_digest, wheel_digest):
    if not re.fullmatch(r"[a-f0-9]{40}", commit) or not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("exact commit and version required")
    files = read_archive(source, source_digest, commit=commit)
    packed = read_archive(wheel, wheel_digest)
    manifest = tomllib.loads(files["pyproject.toml"].decode("utf-8"))
    metadata = BytesParser().parsebytes(packed[f"t_tech_investments-{version}.dist-info/METADATA"])
    return compare_contract(manifest, metadata, version) | {
        "commit": commit, "version": version, "source_sha256": source_digest, "wheel_sha256": wheel_digest}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("wheel", type=Path)
    for flag in ("commit", "version", "source-sha256", "wheel-sha256"):
        parser.add_argument("--" + flag, required=True)
    args = parser.parse_args()
    try:
        result = compare_archives(bounded_read(args.source), bounded_read(args.wheel),
                                  commit=args.commit, version=args.version,
                                  source_digest=args.source_sha256, wheel_digest=args.wheel_sha256)
    except (ComparisonRejected, ValueError, KeyError, TypeError, OSError, RuntimeError,
            zipfile.BadZipFile, NotImplementedError, UndefinedComparison, UndefinedEnvironmentName) as error:
        print("SDK_DEPENDENCY_CONTRACT " + json.dumps({"status": "REJECTED", "error_type": type(error).__name__}))
        return 1
    print("SDK_DEPENDENCY_CONTRACT " + json.dumps(result, sort_keys=True))
    return 2 if result["status"] == "DEPENDENCY_CONTRACT_MISMATCH" else 0


if __name__ == "__main__":
    raise SystemExit(main())
