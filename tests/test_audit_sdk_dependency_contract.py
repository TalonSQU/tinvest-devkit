from email.parser import BytesParser

import pytest

from tools.audit_sdk_dependency_contract import compare_contract, constraint


def manifest():
    return {"project": {"name": "t-tech-investments", "requires-python": ">=3.8.1,<4"},
            "tool": {"poetry": {"name": "t-tech-investments", "dependencies": {
                "python": "^3.8.1", "requests": "^2.32.3",
                "pillow": [{"version": "^10.4.0", "python": "<3.11", "optional": True},
                           {"version": "^12.0.0", "python": ">=3.11", "optional": True}],
                "plot": {"version": "^0.12.8-beta.9", "optional": True}},
                "extras": {"all": ["plot"]}}}}


def meta(*requirements, extra="all", python=">=3.8.1,<4.0.0"):
    return BytesParser().parsebytes(("Name: t-tech-investments\nVersion: 1.55.1\n"
        f"Requires-Python: {python}\nProvides-Extra: {extra}\n"
        + "".join(f"Requires-Dist: {req}\n" for req in requirements) + "\n").encode())


BASE = ("requests>=2.32.3,<3.0.0", 'plot>=0.12.8b9,<0.13; extra == "all"')


def test_caret_zero_and_prerelease():
    assert constraint("^0.12.8-beta.9") == constraint(">=0.12.8b9,<0.13")
    assert str(constraint("^0.0.3")) == "<0.0.4,>=0.0.3"


def test_sampled_contract_match():
    r = compare_contract(manifest(), meta(*BASE), "1.55.1")
    assert r["status"] == "SAMPLED_CONTRACT_MATCH"
    assert not r["semantic_equivalence_proven"]
    assert not r["installed"]
    assert {row["extra"] for row in r["profiles"]} == {"", "all"}


def test_optional_promoted_on_both_sides_of_python_boundary():
    r = compare_contract(manifest(), meta(*BASE,
        'pillow>=10.4.0,<11; python_version < "3.11"',
        'pillow>=12,<13; python_version >= "3.11"'), "1.55.1")
    assert r["status"] == "DEPENDENCY_CONTRACT_MISMATCH"
    assert all(row["added"] == ["pillow"] for row in r["profiles"])


def test_constraint_and_extras_drift():
    r = compare_contract(manifest(), meta("requests>=2.32.3,<4", extra="other"), "1.55.1")
    assert not r["extras_match"]
    assert all(row["changed"] == ["requests"] for row in r["profiles"])


def test_python_contract_drift():
    r = compare_contract(manifest(), meta(*BASE, python=">=3.9,<4"), "1.55.1")
    assert not r["python_specifiers_match"]
    assert r["status"] == "DEPENDENCY_CONTRACT_MISMATCH"


@pytest.mark.parametrize("req", [
    'requests>=2.32.3; sys_platform == "win32"',
    "requests @ https://example.invalid/a.whl",
    "requests>=2.32.3",
])
def test_unsupported_or_overlapping_wheel_rows(req):
    with pytest.raises(ValueError):
        compare_contract(manifest(), meta(*BASE, req), "1.55.1")


@pytest.mark.parametrize("mutation", [
    lambda m: m["project"].update(dependencies=["requests"]),
    lambda m: m["tool"]["poetry"]["dependencies"].update(requests={"git": "invalid"}),
    lambda m: m["tool"]["poetry"]["dependencies"].update(requests="^2"),
    lambda m: m["tool"]["poetry"]["extras"].update(other=["missing"]),
    lambda m: m["tool"]["poetry"]["dependencies"].update(requests={"version": "2", "optional": "true"}),
])
def test_unsupported_source_forms(mutation):
    m = manifest()
    mutation(m)
    with pytest.raises(ValueError):
        compare_contract(m, meta(*BASE), "1.55.1")
