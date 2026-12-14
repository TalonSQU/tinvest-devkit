import json

import pytest

from tools.plan_sdk_candidate import DIRECT, REQUIREMENTS, load_lock, main, resolution_input, review_report


def entry(name, version="1.0", digest="a" * 64):
    return {
        "metadata": {"name": name, "version": version},
        "is_yanked": False,
        "is_direct": False,
        "download_info": {
            "url": f"https://files.pythonhosted.org/packages/{name}-{version}-py3-none-any.whl",
            "archive_info": {"hashes": {"sha256": digest}},
        },
    }


def report():
    return {"version": "1", "pip_version": "26.3.1",
            "install": [entry(name) for name in sorted(DIRECT | {"numpy", "pytest"})]}


def test_read_existing_lock_and_preserve_every_pin():
    baseline = load_lock("# existing\npytest==9.2.0 --hash=sha256:" + "a" * 64 + "\n")
    assert baseline == {"pytest": ("9.2.0", "a" * 64)}
    assert resolution_input(baseline).splitlines() == ["pytest==9.2.0", *REQUIREMENTS]


@pytest.mark.parametrize("text", [
    "",
    "pkg>=1",
    "pkg==1 --hash=sha256:" + "0" * 64,
    "t-tech-investments==1 --hash=sha256:" + "a" * 64,
    "pkg==1 --hash=sha256:" + "a" * 64 + "\npkg==1 --hash=sha256:" + "a" * 64,
    "--extra-index-url https://example.invalid",
])
def test_bad_baseline_rejected(text):
    with pytest.raises(ValueError):
        load_lock(text)


def test_review_report_distinguishes_direct_transitive_and_baseline():
    result = review_report(report(), {"pytest": ("1.0", "a" * 64)})
    assert result["added_direct"] == sorted(DIRECT)
    assert result["added_transitive"] == ["numpy"]
    assert result["baseline_packages"] == 1
    assert result["resolved_packages"] == len(DIRECT) + 2
    assert result["approved_lock"] is False
    assert result["installed"] is False


@pytest.mark.parametrize("mutate", [
    lambda data: data.update(version="2"),
    lambda data: data["install"].pop(),
    lambda data: data["install"].append(data["install"][0]),
    lambda data: data["install"][0].update(is_yanked=True),
    lambda data: data["install"][0].update(is_direct=True),
    lambda data: data["install"][0]["download_info"].update(url="https://example.invalid/a.whl"),
    lambda data: data["install"][0]["download_info"].update(url="https://files.pythonhosted.org/a.tar.gz"),
    lambda data: data["install"][0]["download_info"]["archive_info"]["hashes"].update(sha256="0" * 64),
])
def test_report_rejections(mutate):
    data = report()
    mutate(data)
    with pytest.raises(ValueError):
        review_report(data, {"pytest": ("1.0", "a" * 64)})


@pytest.mark.parametrize("baseline", [("2.0", "a" * 64), ("1.0", "b" * 64)])
def test_no_silent_version_or_artifact_change(baseline):
    with pytest.raises(ValueError, match="drift"):
        review_report(report(), {"pytest": baseline})


def test_default_mode_is_static(tmp_path, monkeypatch, capsys):
    lock = tmp_path / "lock.txt"
    lock.write_text("pytest==9.2.0 --hash=sha256:" + "a" * 64, encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["plan", "--lock", str(lock)])

    def forbidden(*args, **kwargs):
        pytest.fail("static plan must not execute a subprocess")

    monkeypatch.setattr("tools.plan_sdk_candidate.subprocess.run", forbidden)
    assert main() == 0
    data = json.loads(capsys.readouterr().out.removeprefix("SDK_DEPENDENCY_PLAN "))
    assert data["status"] == "STATIC_PLAN"
    assert data["added_direct"] == sorted(DIRECT)
    assert data["installed"] is False


@pytest.mark.parametrize("returncode, advisory, skipped, status", [
    (0, False, False, "NO_KNOWN_FINDINGS"),
    (1, True, False, "FAIL"),
    (0, False, True, "FAIL"),
])
def test_review_candidate_audit(returncode, advisory, skipped, status):
    from tools.plan_sdk_candidate import review_audit
    row = {"name": "Pillow", "version": "12.3.0", "vulns": []}
    if advisory:
        row["vulns"] = [{"id": "GHSA-example", "fix_versions": ["13.0.0"]}]
    if skipped:
        row = {"name": "Pillow", "skip_reason": "not indexed"}
    result = review_audit({"pillow": {"version": "12.3.0"}}, {"dependencies": [row]}, returncode)
    assert result["status"] == status
    assert result["sdk_audited"] is False


@pytest.mark.parametrize("rows, code", [
    ([], 0),
    ([{"name": "Pillow", "version": "13.0.0", "vulns": []}], 0),
    ([{"name": "Pillow", "version": "12.3.0", "vulns": []}], 1),
    ([{"name": "Pillow", "version": "12.3.0", "vulns": []}], 2),
    ([{"name": "Pillow", "version": "12.3.0", "vulns": [{"id": "GHSA-example"}]}], 0),
])
def test_candidate_audit_rejects_bad_evidence(rows, code):
    from tools.plan_sdk_candidate import review_audit
    with pytest.raises(ValueError):
        review_audit({"pillow": {"version": "12.3.0"}}, {"dependencies": rows}, code)


def test_cli_fails_on_findings(tmp_path, monkeypatch, capsys):
    lock = tmp_path / "lock.txt"
    lock.write_text("pytest==9.2.0 --hash=sha256:" + "a" * 64 + "\n", encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["plan", "--lock", str(lock), "--resolve", "--audit-python", "scanner"])
    monkeypatch.setattr("tools.plan_sdk_candidate.resolve", lambda baseline: {"items": {}, "approved_lock": False})
    monkeypatch.setattr("tools.plan_sdk_candidate.audit_plan", lambda items, scanner: {"status": "FAIL"})
    assert main() == 1
    assert '"status": "FAIL"' in capsys.readouterr().out
