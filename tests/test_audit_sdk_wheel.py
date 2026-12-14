import base64
import csv
import hashlib
import io
import stat
import zipfile

import pytest

from tools.audit_sdk_wheel import audit
from tools.probe_sdk import ProbeRejected

VERSION = "1.55.1"
DIST = f"t_tech_investments-{VERSION}.dist-info"
RECORD = DIST + "/RECORD"
MODULE = "t_tech/invest/__init__.py"
METADATA = DIST + "/METADATA"


def make_wheel(*, alter=None, extra=None, change_rows=None):
    files = {
        METADATA: f"Metadata-Version: 2.4\nName: t-tech-investments\nVersion: {VERSION}\n\n".encode(),
        DIST + "/WHEEL": b"Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
        MODULE: b"raise AssertionError('must never import the SDK')\n",
    }
    rows = []
    for name, data in files.items():
        encoded = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
        rows.append([name, "sha256=" + encoded, str(len(data))])
    rows.append([RECORD, "", ""])
    if change_rows:
        change_rows(rows)
    record = io.StringIO(newline="")
    csv.writer(record).writerows(rows)
    files[RECORD] = record.getvalue().encode()
    if alter:
        alter(files)
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
        if extra:
            extra(archive)
    return output.getvalue()


def check(raw):
    return audit(raw, VERSION, hashlib.sha256(raw).hexdigest())


def test_complete_record_without_import_or_extraction(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = check(make_wheel())
    assert result["status"] == "RECORD_VERIFIED"
    assert result["files"] == 4
    assert result["hashed_files"] == 3
    assert result["installed"] is False
    assert result["source_build_attestation"] == "NOT_VERIFIED"
    assert result["security_approval"] == "NOT_VERIFIED"
    assert not list(tmp_path.iterdir())


def test_external_hash_mismatch():
    with pytest.raises(ProbeRejected, match="SHA-256"):
        audit(make_wheel(), VERSION, "0" * 64)


@pytest.mark.parametrize("change", [
    lambda rows: rows.pop(0),
    lambda rows: rows.append(rows[0]),
    lambda rows: rows.append(["missing.py", "sha256=abc", "1"]),
    lambda rows: rows[0].__setitem__(1, "md5=abc"),
    lambda rows: rows[0].__setitem__(2, "0001"),
    lambda rows: rows[-1].__setitem__(1, "sha256=abc"),
    lambda rows: rows[0].pop(),
])
def test_bad_record_rows_rejected(change):
    with pytest.raises(ProbeRejected):
        check(make_wheel(change_rows=change))


def test_tampered_content_same_length():
    with pytest.raises(ProbeRejected, match="content mismatch"):
        check(make_wheel(alter=lambda files: files.__setitem__(MODULE, b"x" * len(files[MODULE]))))


def test_missing_record_rejected():
    with pytest.raises(ProbeRejected, match="RECORD missing"):
        check(make_wheel(alter=lambda files: files.pop(RECORD)))


@pytest.mark.parametrize("name", ["../escape.py", "/root.py", "C:/file.py",
                                  "a\\b.py", MODULE.upper(), "a/../b.py",
                                  MODULE + "/child"])
def test_bad_archive_paths_rejected(name):
    with pytest.raises(ProbeRejected):
        check(make_wheel(extra=lambda archive: archive.writestr(name, b"x")))


def test_symlink_rejected():
    entry = zipfile.ZipInfo("link")
    entry.create_system = 3
    entry.external_attr = (stat.S_IFLNK | 0o777) << 16
    with pytest.raises(ProbeRejected, match="entry type"):
        check(make_wheel(extra=lambda archive: archive.writestr(entry, b"target")))


def test_archive_budget(monkeypatch):
    monkeypatch.setattr("tools.audit_sdk_wheel.MAX_EXPANDED", 1)
    with pytest.raises(ProbeRejected, match="expanded wheel size"):
        check(make_wheel())
