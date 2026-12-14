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
