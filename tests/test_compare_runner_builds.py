import copy
import json

import pytest

from tools.compare_runner_builds import compare_reports, SDK_HASH, TOOLS, TARGETS, REPLICAS

SHA = "a" * 40
EPOCH = 1700000000


def fixture_reports(root):
    for target, system in TARGETS.items():
        for replica in REPLICAS[target]:
            folder = root / f"wheel-repro-1-{target}-{replica}"
            folder.mkdir()
            wheels = {}
            for package in ("devkit", "sdk"):
                desc = {"filename": f"{package}-1-py3-none-any.whl",
                        "sha256": ("b" if system == "Linux" else "c") * 64,
                        "size_bytes": 100, "entries": 2}
                wheels[package] = {"first": desc, "second": copy.copy(desc), "identical": True}
            row = {"status": "PASS", "scope": "SAME_RUNNER_TWO_SOURCE_COPIES",
                   "commit": SHA, "source_date_epoch": EPOCH, "run_id": "42",
                   "run_attempt": "1", "replica": replica, "os": system,
                   "builder": TOOLS, "sdk_source_sha256": SDK_HASH, "wheels": wheels,
                   "python": "3.11.9", "machine": "AMD64", "image_os": target,
                   "image_version": "20261214.1"}
            (folder / "wheel-repro.json").write_text(json.dumps(row), encoding="utf-8")
    return root / "wheel-repro-1-ubuntu-latest-2" / "wheel-repro.json"


def compare(root):
    return compare_reports(root, SHA, EPOCH, "42", "1")


def test_matching_pairs_allow_different_cross_os_hashes(tmp_path):
    fixture_reports(tmp_path)
    result = compare(tmp_path)
    assert result["status"] == "PASS"
    assert result["results"]["ubuntu-latest"]["replicas"] == 3
    assert result["wheel_bytes_rehashed"] is False
    assert result["results"]["ubuntu-latest"]["wheels"] != result["results"]["windows-latest"]["wheels"]


@pytest.mark.parametrize("key,value", [
    ("commit", "d" * 40), ("source_date_epoch", 1700000001), ("run_attempt", "2"),
    ("run_id", "43"), ("replica", True), ("python", "3.11.10"),
    ("machine", "arm64"), ("os", "Windows"),
    ("builder", {}), ("sdk_source_sha256", "e" * 64), ("status", "FAIL"),
])
def test_context_mismatch(tmp_path, key, value):
    path = fixture_reports(tmp_path)
    row = json.loads(path.read_text())
    row[key] = value
    path.write_text(json.dumps(row))
    with pytest.raises(ValueError):
        compare(tmp_path)


@pytest.mark.parametrize("kind", ["cross-runner", "same-runner", "bad-hash", "bad-size"])
def test_wheel_mismatch(tmp_path, kind):
    path = fixture_reports(tmp_path)
    row = json.loads(path.read_text())
    pair = row["wheels"]["sdk"]
    if kind == "cross-runner":
        pair["first"]["sha256"] = pair["second"]["sha256"] = "e" * 64
    elif kind == "same-runner":
        pair["second"]["sha256"] = "e" * 64
    elif kind == "bad-hash":
        pair["first"]["sha256"] = pair["second"]["sha256"] = "invalid"
    else:
        pair["first"]["size_bytes"] = pair["second"]["size_bytes"] = True
    path.write_text(json.dumps(row))
    with pytest.raises(ValueError):
        compare(tmp_path)


@pytest.mark.parametrize("kind", ["missing", "extra"])
def test_closed_report_set(tmp_path, kind):
    path = fixture_reports(tmp_path)
    if kind == "missing":
        path.unlink()
        path.parent.rmdir()
    else:
        (tmp_path / "unexpected").mkdir()
    with pytest.raises(ValueError, match="report set"):
        compare(tmp_path)


def replica_row(root, target, replica):
    return root / f"wheel-repro-1-{target}-{replica}" / "wheel-repro.json"


def mutate_row(path, **updates):
    row = json.loads(path.read_text())
    row.update(updates)
    path.write_text(json.dumps(row))


@pytest.mark.parametrize("target", TARGETS)
@pytest.mark.parametrize("different", [1, 2, 3])
def test_rollout_preserves_same_image_pair(tmp_path, target, different):
    fixture_reports(tmp_path)
    mutate_row(replica_row(tmp_path, target, different), image_version="20261207.1")
    row = compare(tmp_path)["results"][target]
    assert row["replicas"] == 3
    assert row["matching_replicas"] == [n for n in (1, 2, 3) if n != different]
    assert len(row["replica_environments"]) == 3
    assert row["image_version_drift"] is True


@pytest.mark.parametrize("target", TARGETS)
def test_all_three_match(tmp_path, target):
    fixture_reports(tmp_path)
    row = compare(tmp_path)["results"][target]
    assert row["matching_replicas"] == [1, 2, 3]
    assert row["image_version_drift"] is False


@pytest.mark.parametrize("target", TARGETS)
def test_three_distinct_images_fail(tmp_path, target):
    fixture_reports(tmp_path)
    mutate_row(replica_row(tmp_path, target, 1), image_version="20261207.1")
    mutate_row(replica_row(tmp_path, target, 2), image_version="20261208.1")
    with pytest.raises(ValueError, match="matching runner pair"):
        compare(tmp_path)


@pytest.mark.parametrize("target", TARGETS)
def test_extra_replica_cannot_hide_wheel_mismatch(tmp_path, target):
    fixture_reports(tmp_path)
    path = replica_row(tmp_path, target, 3)
    row = json.loads(path.read_text())
    row["wheels"]["sdk"]["first"]["sha256"] = "d" * 64
    row["wheels"]["sdk"]["second"]["sha256"] = "d" * 64
    row["image_version"] = "other"
    path.write_text(json.dumps(row))
    with pytest.raises(ValueError, match="wheel mismatch"):
        compare(tmp_path)


@pytest.mark.parametrize("key,value", [
    ("python", "3.11.10"), ("machine", "x86_64"), ("image_os", "another"),
])
@pytest.mark.parametrize("target", TARGETS)
def test_extra_replica_cannot_hide_other_drift(tmp_path, key, value, target):
    fixture_reports(tmp_path)
    mutate_row(replica_row(tmp_path, target, 3), **{key: value})
    with pytest.raises(ValueError, match="environment mismatch"):
        compare(tmp_path)


@pytest.mark.parametrize("target", TARGETS)
def test_extra_replica_is_mandatory(tmp_path, target):
    fixture_reports(tmp_path)
    path = replica_row(tmp_path, target, 3)
    path.unlink()
    path.parent.rmdir()
    with pytest.raises(ValueError, match="report set"):
        compare(tmp_path)
