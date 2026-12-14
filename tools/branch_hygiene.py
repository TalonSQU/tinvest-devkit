"""Owner-run remote branch hygiene; dry-run unless --apply is explicit.

No user checkout, worktree, local branch, tag or release is modified. Preserve
a self-contained bundle of all remote branch heads before any deletion.
GitHub native auto-delete is used for future merges, not a privileged workflow.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

REPO = "TalonSQU/tinvest-devkit"
SHA = re.compile(r"[0-9a-f]{40}")
GIT = ["git", "-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential"]
GH = ["gh", "api", "--hostname", "github.com"]


def run(argv, *, cwd=None, allow=(0,)):
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith("GIT_") and k.upper() != "GH_DEBUG"}
    env.update(GH_HOST="github.com", GH_PROMPT_DISABLED="1", GIT_TERMINAL_PROMPT="0",
               GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    p = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True,
                       encoding="utf-8", timeout=600, check=False)
    if p.returncode not in allow:
        raise RuntimeError(f"{argv[0]} operation failed (exit {p.returncode})")
    return p


def api(endpoint, pages=False):
    args = GH + [endpoint]
    if pages:
        args += ["--paginate", "--slurp"]
    value = json.loads(run(args).stdout)
    if pages:
        if not isinstance(value, list) or not all(isinstance(page, list) for page in value):
            raise ValueError("invalid paginated API response")
        return [row for page in value for row in page]
    return value


def snapshot():
    meta = api("repos/" + REPO)
    if (meta["full_name"] != REPO or meta["default_branch"] != "main"
            or not meta["permissions"]["admin"] or meta["archived"]):
        raise ValueError("canonical repository/admin identity not established")
    raw = api(f"repos/{REPO}/branches?per_page=100", pages=True)
    branches = {}
    for row in raw:
        name, sha = row["name"], row["commit"]["sha"]
        if name in branches or not SHA.fullmatch(sha) or type(row["protected"]) is not bool:
            raise ValueError("ambiguous branch snapshot")
        branches[name] = {"sha": sha, "protected": row["protected"]}
    if not branches.get("main", {}).get("protected"):
        raise ValueError("protected main not established")
    prs = api(f"repos/{REPO}/pulls?state=all&per_page=100", pages=True)
    if len({p["number"] for p in prs}) != len(prs):
        raise ValueError("duplicate PR")
    return branches, prs, meta["delete_branch_on_merge"]


def head_is_local(pr, name, sha):
    h = pr["head"]
    return ((h.get("repo") or {}).get("full_name") == REPO
            and h["ref"] == name and h["sha"] == sha)


def classify(branches, prs, ancestor, archive):
    main = branches["main"]["sha"]
    active = set()
    for pr in prs:
        if pr["state"] == "open":
            for side in ("head", "base"):
                ref = pr[side]
                if (ref.get("repo") or {}).get("full_name") == REPO:
                    active.add(ref["ref"])
    result = {}
    for name, row in sorted(branches.items()):
        sha = row["sha"]
        status = "REVIEW"
        if name == "main" or row["protected"]:
            status = "PROTECTED"
        elif name in active:
            status = "ACTIVE"
        else:
            exact = [pr for pr in prs if head_is_local(pr, name, sha) and pr["state"] == "closed"]
            merged = any(pr.get("merged_at") and pr["base"]["ref"] == "main"
                         and SHA.fullmatch(pr.get("merge_commit_sha") or "")
                         and ancestor(pr["merge_commit_sha"], main)
                         for pr in exact)
            if merged:
                status = "MERGED"
            elif any(not pr.get("merged_at") and archive.get(pr["number"]) == sha for pr in exact):
                status = "ARCHIVE_AUTHORIZED"
        result[name] = {"sha": sha, "status": status}
    return result


def refs(text):
    result = {}
    for line in text.splitlines():
        sha, ref = line.split(" ", 1)
        if ref.startswith("refs/heads/"):
            name = ref.removeprefix("refs/heads/")
            if name in result or not SHA.fullmatch(sha):
                raise ValueError("invalid Git refs")
            result[name] = sha
    return result


def archive_args(values):
    result = {}
    for value in values:
        number, sha = value.split(":", 1)
        if not number.isdecimal() or int(number) < 1 or not SHA.fullmatch(sha) or int(number) in result:
            raise ValueError("invalid archive authorization")
        result[int(number)] = sha
    return result


def push_args(plan):
    selected = [(name, row["sha"]) for name, row in plan.items()
                if row["status"] in {"MERGED", "ARCHIVE_AUTHORIZED"}]
    if not selected:
        return []
    if any(name == "main" for name, _ in selected):
        raise ValueError("protected main in deletion plan")
    return GIT + ["push", "--atomic",
                  *(f"--force-with-lease=refs/heads/{name}:{sha}" for name, sha in selected),
                  "origin", *(f":refs/heads/{name}" for name, _ in selected)]


def verify_recovery(bundle, work, expected):
    empty = work / "verify.git"
    run(GIT + ["init", "--bare", str(empty)])
    run(GIT + ["bundle", "verify", str(bundle)], cwd=empty)
    bundled = refs(run(GIT + ["bundle", "list-heads", str(bundle)], cwd=empty).stdout)
    if bundled != expected:
        raise ValueError("bundle does not cover all branch heads")
    restored = work / "restored.git"
    run(GIT + ["clone", "--bare", "--no-tags", str(bundle), str(restored)])
    run(GIT + ["fsck", "--full", "--no-reflogs"], cwd=restored)
    recovered = refs(run(GIT + ["for-each-ref", "--format=%(objectname) %(refname)", "refs/heads"],
                         cwd=restored).stdout)
    if recovered != expected:
        raise ValueError("restored refs differ")


def execute(args):
    archive = archive_args(args.archive_closed)
    branches, prs, auto = snapshot()
    with tempfile.TemporaryDirectory(prefix="tdk-branch-audit-") as work:
        clone = Path(work) / "snapshot.git"
        run(GIT + ["clone", "--bare", "--no-tags", f"https://github.com/{REPO}.git", str(clone)])
        local = refs(run(GIT + ["for-each-ref", "--format=%(objectname) %(refname)", "refs/heads"], cwd=clone).stdout)
        if local != {name: row["sha"] for name, row in branches.items()}:
            raise ValueError("snapshot changed during clone")
        def ancestor(older, newer):
            return run(GIT + ["merge-base", "--is-ancestor", older, newer],
                       cwd=clone, allow=(0, 1)).returncode == 0
        plan = classify(branches, prs, ancestor, archive)
        print(json.dumps({"repository": REPO, "auto_delete": auto, "plan": plan},
                         sort_keys=True), flush=True)
        if not args.apply:
            return
        if args.backup_dir is None:
            raise ValueError("--apply requires new --backup-dir")
        backup = args.backup_dir.resolve()
        backup.mkdir(parents=True, exist_ok=False)
        bundle = backup / "remote-branches.bundle"
        run(GIT + ["bundle", "create", str(bundle), "--all"], cwd=clone)
        verify_recovery(bundle, Path(work), local)
        with bundle.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        report = {"repository": REPO, "bundle_sha256": digest, "plan": plan,
                  "status": "BACKUP_VERIFIED_BEFORE_DELETE", "recovery_test": "BARE_CLONE_FSCK_EXACT_REFS"}
        (backup / "report.json").write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
        fresh, fresh_prs, _ = snapshot()
        if fresh != branches or classify(fresh, fresh_prs, ancestor, archive) != plan:
            raise ValueError("remote state changed; retain backup and rerun")
        run(["gh", "repo", "edit", REPO, "--delete-branch-on-merge=true"])
        # Fresh check again immediately before atomic compare-and-delete.
        fresh, fresh_prs, enabled = snapshot()
        if not enabled or fresh != branches or classify(fresh, fresh_prs, ancestor, archive) != plan:
            raise ValueError("remote state or setting changed")
        argv = push_args(plan)
        if argv:
            run(argv, cwd=clone)
        final, _, enabled = snapshot()
        expected = {name: row for name, row in branches.items()
                    if plan[name]["status"] not in {"MERGED", "ARCHIVE_AUTHORIZED"}}
        report.update(status="PASS" if final == expected and enabled else "REVIEW",
                      auto_delete=enabled, remaining=final,
                      deleted=sorted(branches.keys() - final.keys()))
        (backup / "report.json").write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
        print(json.dumps(report, sort_keys=True), flush=True)
        if report["status"] != "PASS":
            raise ValueError("post-delete state differs")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--backup-dir", type=Path)
    parser.add_argument("--archive-closed", action="append", default=[], metavar="PR:SHA")
    args = parser.parse_args()
    try:
        execute(args)
    except (ValueError, KeyError, TypeError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        print(json.dumps({"status": "BLOCKED", "error_type": type(error).__name__}))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
