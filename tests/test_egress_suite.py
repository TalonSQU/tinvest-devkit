from types import SimpleNamespace

import pytest

from tools.egress_suite import SuiteEvidence, TLS_CASES
from tools.synthetic_tls import CERT_FILES, validate_directory


def test_prepared_directory_closed_set(tmp_path):
    for name in CERT_FILES:
        (tmp_path / name).write_bytes(b"synthetic")
    assert validate_directory(tmp_path) == tmp_path
    (tmp_path / "extra").write_bytes(b"extra")
    with pytest.raises(ValueError):
        validate_directory(tmp_path)


@pytest.mark.parametrize("kind", ["missing", "empty", "directory"])
def test_bad_prepared_directory(tmp_path, kind):
    for name in CERT_FILES:
        (tmp_path / name).write_bytes(b"synthetic")
    target = tmp_path / "good.pem"
    target.unlink()
    if kind == "empty":
        target.touch()
    elif kind == "directory":
        target.mkdir()
    with pytest.raises(ValueError):
        validate_directory(tmp_path)


def evidence():
    obj = SuiteEvidence()
    nodes = sorted(TLS_CASES) + [f"tests/test_base.py::test_{n}" for n in range(30)]
    obj.pytest_collection_finish(SimpleNamespace(items=[
        SimpleNamespace(nodeid=node) for node in nodes]))
    for node in nodes:
        obj.pytest_runtest_logreport(SimpleNamespace(
            nodeid=node, when="call", passed=True))
    return obj


def test_all_four_tls_and_baseline_required():
    assert evidence().verified(0)


@pytest.mark.parametrize("kind", ["missing-tls", "deselected-tls", "duplicate",
                                  "skipped", "xfail", "collection-skip", "exit-code", "short-baseline"])
def test_evidence_fails_closed(kind):
    obj = evidence()
    tls = sorted(TLS_CASES)[0]
    if kind == "missing-tls":
        obj.passed.remove(tls)
    elif kind == "deselected-tls":
        obj.passed.remove(tls)
        obj.collected.remove(tls)
    elif kind == "duplicate":
        obj.passed.append(tls)
    elif kind == "skipped":
        obj.pytest_runtest_logreport(SimpleNamespace(nodeid=tls, when="setup", passed=False))
    elif kind == "xfail":
        obj.pytest_runtest_logreport(SimpleNamespace(
            nodeid=tls, when="call", passed=True, wasxfail="expected failure"))
    elif kind == "collection-skip":
        obj.pytest_collectreport(SimpleNamespace(passed=False))
    elif kind == "short-baseline":
        obj.passed.pop()
        obj.collected.pop()
    assert not obj.verified(1 if kind == "exit-code" else 0)
