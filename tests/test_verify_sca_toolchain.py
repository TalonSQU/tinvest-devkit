import hashlib

import pytest

from tools.plan_sca_toolchain import ROOTS
from tools.verify_sca_toolchain import CONTROL_ID, load_lock, review_osv, verify_inventory


def test_lock_hash_and_inventory():
    raw = "".join(f"{n}=={v} --hash=sha256:{'a' * 64}\n" for n, v in ROOTS.items()).encode()
    pins = load_lock(raw, hashlib.sha256(raw).hexdigest(), len(ROOTS))
    assert pins == ROOTS
    verify_inventory(pins, [{"name": n, "version": v} for n, v in pins.items()])
    with pytest.raises(ValueError):
        load_lock(raw + b"\n", hashlib.sha256(raw).hexdigest(), len(ROOTS))


@pytest.mark.parametrize("rows", [[], [{"name": "pip", "version": "0"}],
                                  [{"name": "pip", "version": "1"}, {"name": "PIP", "version": "1"}]])
def test_inventory_rejects_missing_drift_duplicate(rows):
    with pytest.raises(ValueError):
        verify_inventory({"pip": "1"}, rows)


def test_osv_positive_control_and_findings():
    control = {"vulns": [{"id": CONTROL_ID}]}
    assert review_osv({"pip": "1"}, {"results": [control, {}]})["status"] == "NO_KNOWN_FINDINGS"
    result = review_osv({"pip": "1"}, {"results": [control, {"vulns": [{"id": "GHSA-test"}]}]})
    assert result["status"] == "FAIL"
    assert result["findings"] == [{"name": "pip", "version": "1", "id": "GHSA-test"}]


@pytest.mark.parametrize("results", [
    [], [{}, {}], [{"vulns": [{"id": CONTROL_ID}]}],
    [{"vulns": [{"id": CONTROL_ID}]}, {"next_page_token": "more"}],
    [{"vulns": [{"id": CONTROL_ID}]}, {"error": "failed"}],
    [{"vulns": [{"id": CONTROL_ID}]}, {"vulns": [{"id": "bad id"}]}],
])
def test_osv_fail_closed(results):
    with pytest.raises(ValueError):
        review_osv({"pip": "1"}, {"results": results})
