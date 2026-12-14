import pytest
from tools.check_inventory import SDK, SDK_HASH, SDK_URL, expected_versions, compare_versions, artifact_ledger


def item(name, version, url, digest="a"*64, direct=False, yanked=False):
    return {"metadata": {"name": name, "version": version}, "is_direct": direct,
            "is_yanked": yanked, "download_info": {"url": url, "archive_info": {"hashes": {"sha256": digest}}}}


def report(*items):
    return {"version": "1", "install": list(items)}


def test_exact_constraints_and_markers():
    result = expected_versions('Demo_Pkg==1.0\nother==2; python_version < "2"\n', "0.1.15")
    assert result == {"demo-pkg": "1.0", "tinvest-devkit": "0.1.15"}


@pytest.mark.parametrize("line", ["example>=1", "example==1.*", "example==1\nEXAMPLE==1"])
def test_nonexact_or_duplicate_constraint_fails(line):
    with pytest.raises(ValueError):
        expected_versions(line, "0.1.15")


@pytest.mark.parametrize("actual", [[], [{"name": "example", "version": "2"}],
    [{"name": "example", "version": "1"}, {"name": "extra", "version": "1"}],
    [{"name": "example", "version": "1"}, {"name": "EXAMPLE", "version": "1"}]])
def test_inventory_drift_fails(actual):
    with pytest.raises(ValueError):
        compare_versions({"example": "1"}, actual)


def test_pypi_and_sdk_artifact_report():
    expected = {"example": "1", SDK: "1.49.3", "tinvest-devkit": "0.1.15"}
    ledger = artifact_ledger(expected, [report(item("example", "1", "https://files.pythonhosted.org/example.whl")),
        report(item(SDK, "1.49.3", SDK_URL, SDK_HASH, True))])
    assert ledger[SDK]["sha256"] == SDK_HASH
    assert len(ledger) == 2


@pytest.mark.parametrize("url,digest,yanked", [
    ("https://example.com/example.whl", "a"*64, False),
    ("https://files.pythonhosted.org/example.tar.gz", "a"*64, False),
    ("https://files.pythonhosted.org/example.whl", "bad", False),
    ("https://files.pythonhosted.org/example.whl", "a"*64, True)])
def test_bad_public_artifact_fails(url, digest, yanked):
    with pytest.raises(ValueError):
        artifact_ledger({"example": "1"}, [report(item("example", "1", url, digest, yanked=yanked))])


def test_sdk_hash_and_coverage_required():
    with pytest.raises(ValueError):
        artifact_ledger({SDK: "1.49.3"}, [report(item(SDK, "1.49.3", SDK_URL, "b"*64, True))])
    with pytest.raises(ValueError):
        artifact_ledger({SDK: "1.49.3"}, [report()])
