import hashlib
import io
import stat
import zipfile

import pytest

from tools.compare_sdk_source import ComparisonRejected, compare

COMMIT = "a" * 40
VERSION = "1.55.1"
DIST = f"t_tech_investments-{VERSION}.dist-info/"
CERT = "t_tech/invest/certs/RussianTrustedRootCA.pem"
MODULE = "t_tech/invest/__init__.py"
MANIFEST = b'''[project]
name = "t-tech-investments"
version = "1.55.1"
[tool.poetry]
name = "t-tech-investments"
version = "1.55.1"
packages = [{include = "t_tech"}]
exclude = ["t_tech/__init__.py"]
'''


def archives(*, source_change=None, wheel_change=None, comment=COMMIT, root=None, extra_zip=None):
    source = {"pyproject.toml": MANIFEST, "LICENSE": b"license", "README.md": b"readme",
              "t_tech/__init__.py": b"excluded", MODULE: b"raise AssertionError('not executed')\n",
              CERT: b"synthetic CA"}
    wheel = {MODULE: source[MODULE], CERT: source[CERT], DIST + "LICENSE": source["LICENSE"],
             DIST + "METADATA": b"Name: t-tech-investments\nVersion: 1.55.1\n\n",
             DIST + "WHEEL": b"Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
             DIST + "RECORD": b"separate check"}
    if source_change:
        source_change(source)
    if wheel_change:
        wheel_change(wheel)
    outputs = [io.BytesIO(), io.BytesIO()]
    with zipfile.ZipFile(outputs[0], "w") as archive:
        archive.comment = comment.encode()
        prefix = root or f"invest-python-{COMMIT}"
        for path, data in source.items():
            archive.writestr(prefix + "/" + path, data)
    with zipfile.ZipFile(outputs[1], "w") as archive:
        for path, data in wheel.items():
            archive.writestr(path, data)
        if extra_zip:
            extra_zip(archive)
    return tuple(output.getvalue() for output in outputs)


def check(raws):
    source, wheel = raws
    return compare(source, wheel, commit=COMMIT, version=VERSION,
                   source_digest=hashlib.sha256(source).hexdigest(),
                   wheel_digest=hashlib.sha256(wheel).hexdigest())


def test_match_does_not_attest_build_or_execute(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = check(archives())
    assert result["status"] == "SOURCE_CONTENT_MATCH"
    assert result["identical_package_files"] == result["common_package_files"] == 2
    assert result["source_build_attestation"] == "NOT_VERIFIED"
    assert result["record_check"] == "SEPARATE"
    assert result["installed"] is False
    assert not list(tmp_path.iterdir())


def test_certificate_difference_and_version_divergence():
    result = check(archives(source_change=lambda s: s.update({"pyproject.toml": MANIFEST.replace(b'1.55.1', b'1.51.0', 1)}),
                            wheel_change=lambda w: w.update({CERT: b"other CA"})))
    assert result["status"] == "SOURCE_CONTENT_MISMATCH"
    assert result["changed"] == result["tls_material_paths"] == [CERT]
    assert result["identical_package_files"] == 1
    assert result["versions_match"] is False


@pytest.mark.parametrize("change, field, expected", [
    (lambda w: w.pop(MODULE), "missing", [MODULE]),
    (lambda w: w.update({"other.py": b"extra"}), "extra", ["other.py"]),
    (lambda w: w.update({MODULE: b"changed"}), "changed", [MODULE]),
    (lambda w: w.update({DIST + "LICENSE": b"different"}), "license_match", False),
])
def test_content_mismatch(change, field, expected):
    result = check(archives(wheel_change=change))
    assert result["status"] == "SOURCE_CONTENT_MISMATCH"
    assert result[field] == expected


@pytest.mark.parametrize("kwargs", [
    {"comment": "b" * 40},
    {"root": "unrelated-root"},
    {"wheel_change": lambda w: w.pop(DIST + "WHEEL")},
    {"wheel_change": lambda w: w.update({DIST + "METADATA": b"Name: other\nVersion: 1.55.1\n"})},
    {"wheel_change": lambda w: w.update({"../escape.py": b"x"})},
    {"wheel_change": lambda w: w.update({MODULE.upper(): b"x"})},
    {"wheel_change": lambda w: w.update({MODULE + "/child": b"x"})},
    {"source_change": lambda s: s.update({"pyproject.toml": MANIFEST.replace(b'include = "t_tech"', b'include = "other"')})},
])
def test_rejected_archives(kwargs):
    with pytest.raises(ComparisonRejected):
        check(archives(**kwargs))


def test_hash_mismatch():
    source, wheel = archives()
    with pytest.raises(ComparisonRejected, match="SHA-256 mismatch"):
        compare(source, wheel, commit=COMMIT, version=VERSION, source_digest="0" * 64,
                wheel_digest=hashlib.sha256(wheel).hexdigest())


def test_special_file_rejected():
    link = zipfile.ZipInfo("link")
    link.create_system = 3
    link.external_attr = (stat.S_IFLNK | 0o777) << 16
    with pytest.raises(ComparisonRejected):
        check(archives(extra_zip=lambda z: z.writestr(link, b"target")))


def test_expanded_size_limit(monkeypatch):
    monkeypatch.setattr("tools.compare_sdk_source.MAX_ENTRY", 1)
    with pytest.raises(ComparisonRejected):
        check(archives())


def pep639(wheel):
    wheel[DIST + "licenses/LICENSE"] = wheel.pop(DIST + "LICENSE")
    wheel[DIST + "METADATA"] = (
        b"Metadata-Version: 2.4\nName: t-tech-investments\nVersion: 1.55.1\n"
        b"License-File: LICENSE\n\n"
    )


def test_pep639_license_exact_bytes():
    result = check(archives(wheel_change=pep639))
    assert result["status"] == "SOURCE_CONTENT_MATCH"
    assert result["wheel_license_path"] == DIST + "licenses/LICENSE"
    assert result["license_match"]


@pytest.mark.parametrize("case", ["missing", "ambiguous", "wrong_path", "old_metadata", "duplicate_field"])
def test_pep639_rejects_bad_license_contract(case):
    def mutate(wheel):
        pep639(wheel)
        if case == "missing":
            wheel.pop(DIST + "licenses/LICENSE")
        elif case == "ambiguous":
            wheel[DIST + "LICENSE"] = b"license"
        elif case == "wrong_path":
            wheel[DIST + "METADATA"] = wheel[DIST + "METADATA"].replace(b"License-File: LICENSE", b"License-File: OTHER")
        elif case == "old_metadata":
            wheel[DIST + "METADATA"] = wheel[DIST + "METADATA"].replace(b"2.4", b"2.3")
        else:
            wheel[DIST + "METADATA"] = wheel[DIST + "METADATA"].replace(b"License-File: LICENSE", b"License-File: LICENSE\nLicense-File: LICENSE")
    with pytest.raises(ComparisonRejected):
        check(archives(wheel_change=mutate))


def test_pep639_license_mismatch_not_normalized_away():
    def mutate(wheel):
        pep639(wheel)
        wheel[DIST + "licenses/LICENSE"] = b"other"
    result = check(archives(wheel_change=mutate))
    assert result["status"] == "SOURCE_CONTENT_MISMATCH"
    assert result["license_match"] is False
