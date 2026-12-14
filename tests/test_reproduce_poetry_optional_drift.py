import pytest

from tools.reproduce_poetry_optional_drift import evaluate


def result(orphan=False):
    rows = {"requests": {"marker": None}, "colorama": {"marker": 'extra == "feature"'}}
    if orphan:
        rows["pillow"] = {"marker": None}
    return {"requirements": rows, "payload_sha256": "a" * 64}


def test_expected_differential():
    assert evaluate(result(True), result()) == "OPTIONAL_DRIFT_REPRODUCED"


@pytest.mark.parametrize("old,fixed", [(False, False), (True, True), (False, True)])
def test_no_expected_differential(old, fixed):
    assert evaluate(result(old), result(fixed)) == "HYPOTHESIS_NOT_REPRODUCED"


@pytest.mark.parametrize("mutation", [
    lambda r: r["requirements"].pop("requests"),
    lambda r: r["requirements"]["requests"].update(marker='extra == "feature"'),
    lambda r: r["requirements"]["colorama"].update(marker=None),
    lambda r: r.update(payload_sha256="b" * 64),
])
def test_control_rejected(mutation):
    old = result(True)
    mutation(old)
    with pytest.raises(ValueError):
        evaluate(old, result())
