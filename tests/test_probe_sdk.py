import hashlib
import io
import zipfile

import pytest

from tools.probe_sdk import (INDEX, ORIGIN, PREFIX, ProbeBlocked, ProbeRejected,
                             checked_url, inspect_wheel, select_wheel)

VERSION = "1.55.1"
NAME = f"t_tech_investments-{VERSION}-py3-none-any.whl"
DIGEST = "a" * 64
URL = f"{ORIGIN}{PREFIX}files/{DIGEST}/{NAME}"


def link(url):
    return f'<a href="{url}">{NAME}</a>'.encode()


def test_select_exact_registry_wheel():
    assert select_wheel(link(f"{URL}#sha256={DIGEST}"), VERSION) == (URL, DIGEST, NAME)


@pytest.mark.parametrize("url", [
    f"https://pypi.org/{NAME}#sha256={DIGEST}",
    f"http://opensource.tbank.ru{PREFIX}files/{DIGEST}/{NAME}#sha256={DIGEST}",
    f"{URL}",
    f"{URL}#sha256={'b'*64}",
    f"{URL}?token=unexpected#sha256={DIGEST}",
])
def test_untrusted_or_unhashed_wheel_rejected(url):
    with pytest.raises(ProbeRejected):
        select_wheel(link(url), VERSION)


def test_no_matching_wheel_blocks():
    with pytest.raises(ProbeBlocked):
        select_wheel(b"<html>No wheel</html>", VERSION)


def test_yanked_wheel_blocks():
    with pytest.raises(ProbeBlocked):
        select_wheel(f'<a href="{URL}#sha256={DIGEST}" data-yanked="reason">{NAME}</a>'.encode(), VERSION)


def test_conflicting_wheels_rejected():
    other = "b" * 64
    with pytest.raises(ProbeRejected):
        select_wheel(link(f"{URL}#sha256={DIGEST}") +
                     link(f"{ORIGIN}{PREFIX}files/{other}/{NAME}#sha256={other}"), VERSION)


def wheel(version=VERSION):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr(f"t_tech_investments-{VERSION}.dist-info/METADATA",
                         f"Metadata-Version: 2.4\nName: t-tech-investments\nVersion: {version}\nRequires-Python: >=3.11\nRequires-Dist: grpcio\n\n")
    return output.getvalue()


def test_inspect_only_metadata_and_hash():
    raw = wheel()
    result = inspect_wheel(raw, hashlib.sha256(raw).hexdigest(), VERSION)
    assert result["version"] == VERSION
    assert result["requires_dist"] == ["grpcio"]
    assert result["size_bytes"] == len(raw)


def test_digest_mismatch_rejected():
    with pytest.raises(ProbeRejected, match="SHA-256"):
        inspect_wheel(wheel(), DIGEST, VERSION)


def test_metadata_mismatch_rejected():
    raw = wheel("1.0.0")
    with pytest.raises(ProbeRejected, match="name/version"):
        inspect_wheel(raw, hashlib.sha256(raw).hexdigest(), VERSION)


def test_external_redirect_cannot_be_followed():
    from tools.probe_sdk import RegistryRedirect
    from urllib.request import Request
    with pytest.raises(ProbeRejected):
        RegistryRedirect().redirect_request(Request(INDEX), None, 302, "", {}, "https://pypi.org/simple/")


def test_malformed_archive_rejected():
    raw = b"not a wheel"
    with pytest.raises(ProbeRejected, match="invalid wheel"):
        inspect_wheel(raw, hashlib.sha256(raw).hexdigest(), VERSION)


def test_transport_diagnostics_are_typed_and_do_not_echo_raw_reason():
    import socket
    import ssl
    from urllib.error import URLError
    from tools.probe_sdk import transport_reason

    assert transport_reason(URLError(socket.gaierror(-2, "private-host"))) == "DNS code=-2"
    assert transport_reason(URLError(TimeoutError("private-url"))) == "TIMEOUT"
    assert transport_reason(URLError(ConnectionRefusedError(111, "private-host"))) == "CONNECTION_REFUSED code=111"
    assert transport_reason(URLError("https://user:private@example.invalid")) == "UNKNOWN_TRANSPORT"
    assert transport_reason(ssl.SSLError(1, "private-certificate")) == "TLS code=1"
