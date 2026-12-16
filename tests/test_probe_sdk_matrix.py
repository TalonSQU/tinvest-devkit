import hashlib
import json
import sys
import pytest

from tools.probe_sdk import INDEX, PREFIX, ORIGIN, ProbeBlocked, ProbeRejected
from tools import probe_sdk_matrix
from tools.probe_sdk_matrix import KNOWN, discover, pem_fingerprints, sweep


def link(version, yanked=False):
    name = f"t_tech_investments-{version}-py3-none-any.whl"
    digest = "a" * 64
    marker = ' data-yanked="reason"' if yanked else ""
    return f'<a href="{ORIGIN}{PREFIX}files/{digest}/{name}#sha256={digest}"{marker}>wheel</a>'.encode()


def test_discovery_includes_known_missing_and_additional_stable_versions():
    versions, found = discover(link("1.52.0") + link("1.60.0", True) + link("1.49.2"))
    assert set(versions) == set(KNOWN) | {"1.52.0"}
    assert found == ["1.52.0"]


def test_unavailable_index_attempted_only_once():
    calls = []
    def fetch(*args):
        calls.append(args[0])
        raise ProbeBlocked("synthetic TLS")
    report = sweep(fetch)
    assert calls == [INDEX]
    assert report["index_status"] == "BLOCKED"
    assert report["discovered"] is None
    assert [r["version"] for r in report["rows"]] == list(KNOWN)
    assert all(r["status"] == "INDEX_UNAVAILABLE" for r in report["rows"])


def test_one_missing_artifact_does_not_hide_other_candidates():
    calls = []
    def fetch(url, *_):
        calls.append(url)
        if url == INDEX:
            return link("1.51.0") + link("1.55.0")
        raise ProbeBlocked("synthetic download failure")
    report = sweep(fetch)
    assert report["index_status"] == "OBSERVED"
    assert len(calls) == 3
    assert len(report["rows"]) == len(KNOWN)
    assert {r["version"]: r["status"] for r in report["rows"]} == {
        v: "BLOCKED" if v in ("1.51.0", "1.55.0") else "NOT_LISTED"
        for v in KNOWN
    }


def test_discovery_budget():
    with pytest.raises(ProbeRejected, match="budget"):
        discover(b"".join(link(f"2.0.{i}") for i in range(33)))


def test_pem_fingerprints_do_not_normalize_away_added_block():
    first = b"-----BEGIN CERTIFICATE-----\nMAE=\n-----END CERTIFICATE-----\n"
    second = b"-----BEGIN CERTIFICATE-----\nMAI=\n-----END CERTIFICATE-----\n"
    assert pem_fingerprints(first) == [hashlib.sha256(b"\x30\x01").hexdigest()]
    assert len(pem_fingerprints(first.replace(b"\n", b"\r\n") + second)) == 2


@pytest.mark.parametrize("data", [b"", b"not pem", b"-----BEGIN CERTIFICATE-----\n!!!!\n-----END CERTIFICATE-----", b"x" * 65537])
def test_bad_pem(data):
    with pytest.raises(ProbeRejected):
        pem_fingerprints(data)


@pytest.mark.parametrize("mode,expected,expected_status", [
    ("unavailable", 0, "BLOCKED"),
    ("invalid_index", 1, "REJECTED"),
    ("not_listed", 0, "OBSERVED"),
    ("invalid_wheel", 1, "OBSERVED"),
])
def test_cli_separates_diagnostic_block_and_rejection(monkeypatch, capsys, mode,
                                                     expected, expected_status):
    calls = []

    def fetch(url, *_):
        calls.append(url)
        if url == INDEX:
            if mode == "unavailable":
                raise ProbeBlocked("synthetic TLS")
            if mode == "invalid_index":
                return b"\xff"
            if mode == "not_listed":
                return b"<html></html>"
            return link("1.51.0") + link("1.55.0")
        if "1.51.0" in url:
            return b"wrong bytes"
        raise ProbeBlocked("synthetic download failure")

    monkeypatch.setattr(sys, "argv", ["probe_sdk_matrix"])
    monkeypatch.setattr(probe_sdk_matrix, "get_bytes", fetch)
    assert probe_sdk_matrix.main() == expected
    output = capsys.readouterr().out
    assert output.startswith("SDK_MATRIX ")
    report = json.loads(output.removeprefix("SDK_MATRIX "))
    assert report["index_status"] == expected_status
    assert report["security_approval"] == "NOT_VERIFIED"
    assert report["runtime_compatibility"] == "NOT_RUN"
    assert not report["installed"]
    statuses = {row["version"]: row["status"] for row in report["rows"]}
    assert set(statuses) == set(KNOWN)
    if mode == "invalid_index":
        assert set(statuses.values()) == {"INDEX_REJECTED"}
    elif mode == "unavailable":
        assert set(statuses.values()) == {"INDEX_UNAVAILABLE"}
    elif mode == "not_listed":
        assert set(statuses.values()) == {"NOT_LISTED"}
    else:
        assert statuses["1.51.0"] == "REJECTED"
        assert statuses["1.55.0"] == "BLOCKED"
        assert len(calls) == 3
