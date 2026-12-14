import pytest

from tools.audit_environment import summarize


def test_audit_no_known_findings():
    result = summarize([{"name": "Example_Pkg", "version": "1.0"}],
                       {"dependencies": [{"name": "example-pkg", "version": "1.0", "vulns": []}]}, 0)
    assert result["status"] == "NO_KNOWN_FINDINGS"
    assert result["audited"] == result["installed"] == 1


def test_source_package_skip_remains_partial():
    result = summarize([{"name": "t-tech-investments", "version": "1.49.3"}],
                       {"dependencies": [{"name": "t-tech-investments", "skip_reason": "not found"}]}, 0)
    assert result["status"] == "PARTIAL"
    assert result["audited"] == 0
    assert result["skipped"] == {"t-tech-investments": "not found"}


def test_unexpected_skip_fails():
    result = summarize([{"name": "grpcio", "version": "1.0"}],
                       {"dependencies": [{"name": "grpcio", "skip_reason": "unavailable"}]}, 0)
    assert result["status"] == "FAIL"


def test_vulnerability_fails_even_without_fix():
    result = summarize([{"name": "example", "version": "1.0"}],
                       {"dependencies": [{"name": "example", "version": "1.0", "vulns": [
                           {"id": "synthetic-advisory", "fix_versions": []}]}]}, 1)
    assert result["status"] == "FAIL"
    assert len(result["findings"]) == 1


@pytest.mark.parametrize("report, code", [
    ({"dependencies": []}, 0),
    ({"dependencies": [{"name": "different", "version": "1.0", "vulns": []}]}, 0),
    ({"dependencies": [{"name": "example", "version": "2.0", "vulns": []}]}, 0),
    ({"dependencies": [{"name": "example", "version": "1.0", "vulns": []}]}, 1),
    ({"dependencies": [{"name": "example", "version": "1.0", "vulns": []}]}, 2),
    ({"dependencies": [{"name": "example", "version": "1.0", "vulns": []},
                       {"name": "EXAMPLE", "version": "1.0", "vulns": []}]}, 0),
])
def test_bad_audit_evidence_is_rejected(report, code):
    with pytest.raises(ValueError):
        summarize([{"name": "example", "version": "1.0"}], report, code)


def test_duplicate_advisory_ids_are_counted_once_without_losing_aliases():
    snapshot = [{"name": "example", "version": "1.0"}]
    report = {"dependencies": [{"name": "example", "version": "1.0", "vulns": [
        {"id": "A", "fix_versions": ["2.0"], "aliases": ["CVE-A"]},
        {"id": "A", "fix_versions": ["2.1"], "aliases": ["GHSA-A"]},
    ]}]}
    result = summarize(snapshot, report, 1)
    assert result["status"] == "FAIL"
    assert result["duplicate_advisories"] == 1
    assert result["findings"] == [{"name": "example", "version": "1.0", "id": "A",
                                  "fix_versions": ["2.0", "2.1"], "aliases": ["CVE-A", "GHSA-A"]}]


def test_security_floor_is_consistent_across_install_routes(tmp_path):
    import tomllib
    from pathlib import Path
    from tinvest_devkit.scaffold import scaffold_project

    root = Path(__file__).resolve().parents[1]
    expected = "setuptools>=84.1.0"
    metadata = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert expected in metadata["build-system"]["requires"]
    assert expected in metadata["project"]["dependencies"]
    assert expected in (root / "requirements.txt").read_text(encoding="utf-8").splitlines()
    result = scaffold_project("SecurityFloorDemo", destination=tmp_path)
    generated = tomllib.loads((result.project_path / "pyproject.toml").read_text(encoding="utf-8"))
    assert expected in generated["build-system"]["requires"]


def test_inventory_fingerprint_stable_for_order_and_normalized_names():
    from tools.audit_environment import snapshot_fingerprint
    first = [{"name": "Example_Pkg", "version": "1.0"}, {"name": "other", "version": "2.0"}]
    second = [{"name": "OTHER", "version": "2.0"}, {"name": "example-pkg", "version": "1.0"}]
    assert snapshot_fingerprint(first) == snapshot_fingerprint(second)
    assert len(snapshot_fingerprint(first)) == 64


def test_inventory_fingerprint_changes_with_version_or_membership():
    from tools.audit_environment import snapshot_fingerprint
    first = [{"name": "example", "version": "1.0"}]
    assert snapshot_fingerprint(first) != snapshot_fingerprint([{"name": "example", "version": "1.1"}])
    assert snapshot_fingerprint(first) != snapshot_fingerprint(first + [{"name": "other", "version": "1.0"}])
