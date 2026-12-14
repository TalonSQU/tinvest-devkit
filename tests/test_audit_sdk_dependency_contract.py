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



def test_full_python_patch_marker_boundary():
    m = manifest()
    m["tool"]["poetry"]["dependencies"]["boundary"] = {"version": "^1.0.0", "python": ">=3.8.6,<3.11"}
    r = compare_contract(m, meta(*BASE, 'boundary>=1,<2; python_full_version >= "3.8.6" and python_version < "3.11"'), "1.55.1")
    assert r["status"] == "SAMPLED_CONTRACT_MATCH"
    counts = {row["python"]: row["source_count"] for row in r["profiles"] if not row["extra"]}
    assert counts["3.8.5"] + 1 == counts["3.8.6"]
    assert counts["3.10.0"] == counts["3.8.6"]
    assert counts["3.11.0"] == counts["3.8.5"]


@pytest.mark.parametrize("kind, expected", [("match", 0), ("drift", 2), ("bad_pin", 1)])
def test_cli_pinned_archives(tmp_path, monkeypatch, capsys, kind, expected):
    import hashlib
    import json
    import zipfile
    from tools.audit_sdk_dependency_contract import main

    commit = "a" * 40
    source = tmp_path / "source.zip"
    wheel = tmp_path / "sdk.whl"
    with zipfile.ZipFile(source, "w") as archive:
        archive.comment = commit.encode("ascii")
        archive.writestr(f"invest-python-{commit}/pyproject.toml", """[project]
name = "t-tech-investments"
requires-python = ">=3.8.1,<4"
[tool.poetry]
name = "t-tech-investments"
[tool.poetry.dependencies]
python = "^3.8.1"
requests = "^2.32.3"
pillow = {version = "^12.0.0", optional = true}
""")
    with zipfile.ZipFile(wheel, "w") as archive:
        metadata = ("Name: t-tech-investments\nVersion: 1.55.1\nRequires-Python: >=3.8.1,<4\n"
                    "Requires-Dist: requests>=2.32.3,<3\n")
        if kind == "drift":
            metadata += "Requires-Dist: pillow>=12,<13\n"
        archive.writestr("t_tech_investments-1.55.1.dist-info/METADATA", metadata + "\n")
    digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    monkeypatch.setattr("sys.argv", ["audit", str(source), str(wheel), "--commit", commit,
                                    "--version", "1.55.1", "--source-sha256", digest(source),
                                    "--wheel-sha256", "0" * 64 if kind == "bad_pin" else digest(wheel)])
    assert main() == expected
    raw = capsys.readouterr().out
    result = json.loads(raw.removeprefix("SDK_DEPENDENCY_CONTRACT "))
    assert result["status"] == {0: "SAMPLED_CONTRACT_MATCH", 2: "DEPENDENCY_CONTRACT_MISMATCH", 1: "REJECTED"}[expected]
