import copy

import pytest

from tools.audit_source_advisories import (
    CONTROL_COMMIT, CONTROL_ID, REPO, check_context, make_queries, review_response, source_targets,
)

HEAD = "a" * 40
SDK = "b" * 40
URL = f"t-tech-investments @ https://github.com/Invest-SDK/invest-python/archive/{SDK}.zip"
DIGEST = "c" * 64
LOCK = URL + " --hash=sha256:" + DIGEST
PROJECT = {"project": {"dependencies": ["setuptools>=84.1.0", URL + "#sha256=" + DIGEST]}}
TARGETS = {"tinvest-devkit": HEAD, "t-tech-investments": SDK}


def good():
    return {"results": [{"vulns": [{"id": CONTROL_ID}]}, {}, {}]}


def test_exact_source_targets_and_query_order():
    assert source_targets(HEAD, "# pin\n" + LOCK + "\n", PROJECT) == TARGETS
    assert make_queries(TARGETS) == [{"commit": CONTROL_COMMIT}, {"commit": HEAD}, {"commit": SDK}]


@pytest.mark.parametrize("kind", ["bad-head", "zero-head", "extra-lock", "wrong-digest", "duplicate-commit"])
def test_source_pin_rejected(kind):
    head, lock, project = HEAD, LOCK, copy.deepcopy(PROJECT)
    if kind == "bad-head":
        head = "abcd"
    elif kind == "zero-head":
        head = "0" * 40
    elif kind == "extra-lock":
        lock += "\n" + LOCK
    elif kind == "wrong-digest":
        project["project"]["dependencies"][1] = URL + "#sha256=" + "d" * 64
    else:
        head = SDK
    with pytest.raises(ValueError):
        source_targets(head, lock, project)


def test_empty_target_results_keep_partial():
    result = review_response(TARGETS, good())
    assert result["status"] == "PARTIAL"
    assert result["query_status"] == "NO_KNOWN_FINDINGS"
    assert result["coverage_verified"] is False
    assert result["positive_control"] is True


def test_target_finding_fails_gate():
    report = good()
    report["results"][2] = {"vulns": [{"id": "OSV-example"}]}
    result = review_response(TARGETS, report)
    assert result["status"] == "FAIL"
    assert result["findings"] == [{"name": "t-tech-investments", "commit": SDK, "id": "OSV-example"}]


@pytest.mark.parametrize("kind", [
    "missing-control", "missing-result", "extra-result", "pagination", "invalid-id",
    "duplicate-id", "invalid-list", "unknown-field", "invalid-row",
])
def test_bad_osv_response_fails_closed(kind):
    report = good()
    rows = report["results"]
    if kind == "missing-control":
        rows[0] = {}
    elif kind == "missing-result":
        rows.pop()
    elif kind == "extra-result":
        rows.append({})
    elif kind == "pagination":
        rows[1] = {"next_page_token": "more"}
    elif kind == "invalid-id":
        rows[1] = {"vulns": [{"id": None}]}
    elif kind == "duplicate-id":
        rows[1] = {"vulns": [{"id": "A"}, {"id": "A"}]}
    elif kind == "invalid-list":
        rows[1] = {"vulns": {}}
    elif kind == "unknown-field":
        rows[1] = {"unexpected": True}
    else:
        rows[1] = None
    with pytest.raises(ValueError):
        review_response(TARGETS, report)


def test_ci_context():
    check_context({"GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": REPO, "GITHUB_SHA": HEAD}, HEAD)


@pytest.mark.parametrize("key,value", [
    ("GITHUB_ACTIONS", "false"), ("GITHUB_REPOSITORY", "another/repo"), ("GITHUB_SHA", SDK),
])
def test_other_context_rejected(key, value):
    env = {"GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": REPO, "GITHUB_SHA": HEAD}
    env[key] = value
    with pytest.raises(ValueError):
        check_context(env, HEAD)
