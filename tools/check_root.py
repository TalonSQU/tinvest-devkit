"""Read-only, phase-aware inventory of the root of this Git checkout.

Names and types only; never opens file contents, follows child directories,
or deletes anything. It is not a recursive cleanup or a security sandbox.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import stat

FILES = frozenset({
    ".env.example", ".gitattributes", ".gitignore", "AGENTS.md", "AGENTS.en.md",
    "CHANGELOG.md", "CHANGELOG.en.md", "LICENSE", "MANIFEST.in", "README.md",
    "README.en.md", "constraints-build.txt", "constraints-ci.txt", "pyproject.toml",
    "pytest.ini", "requirements-dev.txt", "requirements.txt",
})
DIRECTORIES = frozenset({".github", "docs", "examples", "locks", "src", "tests", "tools"})
REQUIRED = {**{name: {"file"} for name in FILES},
            **{name: {"directory"} for name in DIRECTORIES},
            ".git": {"file", "directory"}}
PHASES = {
    "checkout": {},
    "installed": {"build": {"directory"}},
    "tested": {"build": {"directory"}, ".pytest_cache": {"directory"}},
    "built": {"build": {"directory"}, ".pytest_cache": {"directory"}, "dist": {"directory"}},
    "development": {"build": {"directory"}, ".pytest_cache": {"directory"},
                    "dist": {"directory"}, ".venv": {"directory"}, ".env": {"file"}},
}


def kind(info):
    if (stat.S_ISLNK(info.st_mode) or
            getattr(info, "st_file_attributes", 0) &
            getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)):
        return "link_or_reparse"
    if stat.S_ISREG(info.st_mode):
        return "file"
    if stat.S_ISDIR(info.st_mode):
        return "directory"
    return "special"


def inspect_root(root: Path, phase: str):
    allowed = REQUIRED | PHASES[phase]
    if kind(root.lstat()) != "directory":
        raise ValueError("root must be an ordinary directory")
    entries = {entry.name: entry for entry in root.iterdir()}
    missing = sorted(REQUIRED.keys() - entries.keys())
    unexpected = sorted(entries.keys() - allowed.keys())
    wrong_type = sorted(name for name in entries.keys() & allowed.keys()
                        if kind(entries[name].lstat()) not in allowed[name])
    return {"missing": missing, "unexpected": unexpected, "wrong_type": wrong_type}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=PHASES, default="development")
    parser.add_argument("--details", action="store_true",
                        help="include relative names; private local diagnosis only")
    args = parser.parse_args(argv)
    try:
        problems = inspect_root(Path(__file__).absolute().parents[1], args.phase)
    except (OSError, ValueError):
        print("ROOT_HYGIENE " + json.dumps({"status": "BLOCKED", "phase": args.phase}))
        return 2
    failed = any(problems.values())
    report = {"status": "FAIL" if failed else "PASS", "phase": args.phase,
              **{name: len(values) for name, values in problems.items()}}
    if args.details:
        report["details"] = problems
    print("ROOT_HYGIENE " + json.dumps(report, sort_keys=True))
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
