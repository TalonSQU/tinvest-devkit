import hashlib

import pytest

from tools.plan_sca_toolchain import ROOTS, review_report


TARGET = {"sys_platform": "win32", "python_version": "3.11",
          "platform_machine": "AMD64", "implementation_name": "cpython"}


def entry(name, version, requested=False):
    return {"metadata": {"name": name, "version": version}, "requested": requested,
            "is_direct": False, "is_yanked": False,
            "download_info": {"url": f"https://files.pythonhosted.org/packages/{name}-{version}-py3-none-any.whl",
                              "archive_info": {"hashes": {"sha256": "a" * 64}}}}


def report():
    return {"version": "1", "environment": TARGET.copy(), "pip_version": "26.3.1",
            "install": [entry(name, version, True) for name, version in ROOTS.items()] + [entry("rich", "1.0")]}


def test_deterministic_candidate_only():
    data = report()
    result = review_report(data, TARGET)
    data["install"].reverse()
    assert result == review_report(data, TARGET)
    assert result["packages"] == 4
    assert result["lock_sha256"] == hashlib.sha256(result["lock_text"].encode("ascii")).hexdigest()
    assert result["installed"] is result["approved_lock"] is False
    assert result["sca"] == "NOT_VERIFIED"


@pytest.mark.parametrize("mutate", [
    lambda d: d.update(version="2"),
    lambda d: d["environment"].update(python_version="3.14"),
    lambda d: d["install"].pop(0),
    lambda d: d["install"].append(d["install"][0]),
    lambda d: d["install"][0]["metadata"].update(version="2.10.0"),
    lambda d: d["install"][0].update(requested=False),
    lambda d: d["install"][-1].update(requested=True),
    lambda d: d["install"][0].update(is_direct=True),
    lambda d: d["install"][0].update(is_yanked=True),
    lambda d: d["install"][0]["download_info"].update(url="https://other.invalid/a.whl"),
    lambda d: d["install"][0]["download_info"].update(url="https://files.pythonhosted.org/a.tar.gz"),
    lambda d: d["install"][0]["download_info"]["archive_info"]["hashes"].update(sha256="0" * 64),
])
def test_rejects_bad_observations(mutate):
    data = report()
    mutate(data)
    with pytest.raises(ValueError):
        review_report(data, TARGET)
