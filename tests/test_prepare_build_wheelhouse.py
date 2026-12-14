import hashlib

import pytest

from tools.prepare_build_wheelhouse import parse_lock, verify_wheelhouse


def fixture(tmp_path):
    pins = {}
    for name in ("pip", "setuptools", "poetry-core"):
        raw = name.encode("ascii")
        digest = hashlib.sha256(raw).hexdigest()
        pins[name] = ("1.2.3", digest)
        (tmp_path / f"{name.replace('-', '_')}-1.2.3-py3-none-any.whl").write_bytes(raw)
    return pins


def test_exact_wheelhouse(tmp_path):
    pins = fixture(tmp_path)
    assert len(verify_wheelhouse(tmp_path, pins)) == 3
    lock = "\n".join(f"{n}=={v} --hash=sha256:{h}" for n, (v, h) in pins.items())
    assert parse_lock(lock) == pins


@pytest.mark.parametrize("kind", ["extra", "missing", "changed"])
def test_wheelhouse_mismatch(tmp_path, kind):
    pins = fixture(tmp_path)
    path = tmp_path / "pip-1.2.3-py3-none-any.whl"
    if kind == "extra":
        (tmp_path / "unexpected.whl").write_bytes(b"x")
    elif kind == "missing":
        path.unlink()
    else:
        path.write_bytes(b"modified")
    with pytest.raises(ValueError):
        verify_wheelhouse(tmp_path, pins)


@pytest.mark.parametrize("value", ["", "pip>=1.2.3", "pip==1.2.3 --hash=sha256:" + "0" * 64])
def test_bad_lock(value):
    with pytest.raises(ValueError):
        parse_lock(value)
