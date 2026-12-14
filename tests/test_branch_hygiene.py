import pytest

from tools.branch_hygiene import REPO, archive_args, classify, push_args, refs


def branch(sha, protected=False):
    return {"sha": sha, "protected": protected}


def pr(number, name, sha, *, state="closed", merged=False, base="main"):
    return {"number": number, "state": state, "merged_at": "date" if merged else None,
            "merge_commit_sha": "f" * 40 if merged else None,
            "head": {"repo": {"full_name": REPO}, "ref": name, "sha": sha},
            "base": {"repo": {"full_name": REPO}, "ref": base}}


def test_only_exact_accepted_or_explicit_archive():
    a, b, c, d = (x * 40 for x in "abcd")
    branches = {"main": branch(a, True), "merged": branch(b), "blocked": branch(c),
                "active": branch(d), "unknown": branch(d)}
    prs = [pr(1, "merged", b, merged=True), pr(2, "blocked", c), pr(3, "active", d, state="open")]
    plan = classify(branches, prs, lambda old, new: old == "f" * 40 and new == a, {2: c})
    assert {n: r["status"] for n, r in plan.items()} == {
        "main": "PROTECTED", "merged": "MERGED", "blocked": "ARCHIVE_AUTHORIZED",
        "active": "ACTIVE", "unknown": "REVIEW"}
    args = push_args(plan)
    assert "--atomic" in args
    assert f"--force-with-lease=refs/heads/merged:{b}" in args
    assert ":refs/heads/blocked" in args
    assert ":refs/heads/main" not in args and ":refs/heads/active" not in args


def test_open_base_and_changed_sha_protected():
    a, b = "a" * 40, "b" * 40
    branches = {"main": branch(a, True), "base": branch(b), "drift": branch(b),
                "no_ancestor": branch(b), "protected": branch(b, True)}
    prs = [pr(1, "base", b, merged=True), pr(2, "fork", b, state="open", base="base"),
           pr(3, "drift", a, merged=True), pr(4, "no_ancestor", b, merged=True),
           pr(5, "protected", b, merged=True)]
    plan = classify(branches, prs, lambda *_: False, {3: a})
    assert plan["base"]["status"] == "ACTIVE"
    assert plan["protected"]["status"] == "PROTECTED"
    assert plan["drift"]["status"] == plan["no_ancestor"]["status"] == "REVIEW"
    assert push_args(plan) == []


def test_refs_and_archive_authorizations():
    sha = "a" * 40
    assert refs(f"{sha} refs/heads/main\n{sha} HEAD\n") == {"main": sha}
    assert archive_args([f"35:{sha}"]) == {35: sha}
    with pytest.raises(ValueError):
        archive_args([f"35:{sha}", f"35:{sha}"])
    with pytest.raises(ValueError):
        refs(f"{sha} refs/heads/main\n{sha} refs/heads/main\n")



def test_bundle_recovery(tmp_path):
    from tools.branch_hygiene import GIT, run, verify_recovery

    source = tmp_path / "source"
    run(GIT + ["init", "-b", "main", str(source)])
    run(GIT + ["-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
               "commit", "--allow-empty", "-m", "initial"], cwd=source)
    run(GIT + ["branch", "archive"], cwd=source)
    run(GIT + ["checkout", "archive"], cwd=source)
    run(GIT + ["-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
               "commit", "--allow-empty", "-m", "unique"], cwd=source)
    run(GIT + ["checkout", "main"], cwd=source)
    expected = refs(run(GIT + ["for-each-ref", "--format=%(objectname) %(refname)", "refs/heads"],
                        cwd=source).stdout)
    assert expected["archive"] != expected["main"]
    bundle = tmp_path / "backup.bundle"
    run(GIT + ["bundle", "create", str(bundle), "--all"], cwd=source)
    verify_recovery(bundle, tmp_path, expected)
    assert (tmp_path / "restored.git").is_dir()
