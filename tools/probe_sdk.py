"""Read the public official SDK registry and verify a universal wheel, without installation.

This is registry/byte integrity evidence, not source-build attestation or
compatibility/security approval. No tokens, source builds or external fallback.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
import socket
import ssl
import zipfile
from email.parser import BytesParser
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ORIGIN = "https://opensource.tbank.ru"
PREFIX = "/api/v4/projects/238/packages/pypi/"
INDEX = ORIGIN + PREFIX + "simple/t-tech-investments/"
MAX_INDEX = 2 * 1024 * 1024
MAX_WHEEL = 32 * 1024 * 1024
MAX_METADATA = 1024 * 1024
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+\Z")
DIGEST = re.compile(r"[0-9a-f]{64}\Z")


class ProbeBlocked(Exception):
    """No suitable public artifact evidence is available."""


class ProbeRejected(Exception):
    """Untrusted or inconsistent artifact evidence."""


def checked_url(url: str) -> str:
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or parsed.netloc != "opensource.tbank.ru"
            or parsed.query or not parsed.path.startswith(PREFIX)
            or any(part in (".", "..") for part in parsed.path.split("/"))
            or "%" in parsed.path or "\\" in parsed.path):
        raise ProbeRejected("registry URL outside permitted origin/project")
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))


class RegistryRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        checked_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            values = dict(attrs)
            if values.get("href") and "data-yanked" not in values:
                self.links.append(values["href"])


def select_wheel(page: bytes, version: str) -> tuple[str, str, str]:
    if not VERSION.fullmatch(version):
        raise ProbeRejected("expected exact numeric release version")
    name = f"t_tech_investments-{version}-py3-none-any.whl"
    parser = Links()
    parser.feed(page.decode("utf-8"))
    candidates = set()
    for href in parser.links:
        absolute = urljoin(INDEX, href)
        parsed = urlsplit(absolute)
        if parsed.path.rsplit("/", 1)[-1] != name:
            continue
        url = checked_url(absolute)
        digest = parsed.fragment.removeprefix("sha256=")
        if not parsed.fragment.startswith("sha256=") or not DIGEST.fullmatch(digest):
            raise ProbeRejected("matching wheel lacks valid registry SHA-256")
        if parsed.path != f"{PREFIX}files/{digest}/{name}":
            raise ProbeRejected("registry path/hash mismatch")
        candidates.add((url, digest))
    if not candidates:
        raise ProbeBlocked("requested non-yanked universal wheel not listed")
    if len(candidates) != 1:
        raise ProbeRejected("conflicting wheel hashes or URLs")
    url, digest = candidates.pop()
    return url, digest, name


def inspect_wheel(raw: bytes, expected_digest: str, version: str) -> dict:
    digest = hashlib.sha256(raw).hexdigest()
    if digest != expected_digest:
        raise ProbeRejected("downloaded SHA-256 differs from registry")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            entries = archive.infolist()
            if len(entries) > 10000:
                raise ProbeRejected("wheel entry limit exceeded")
            names = [entry for entry in entries if entry.filename.endswith(".dist-info/METADATA")]
            expected_name = f"t_tech_investments-{version}.dist-info/METADATA"
            if len(names) != 1 or names[0].filename != expected_name:
                raise ProbeRejected("wheel metadata identity is ambiguous")
            if names[0].file_size > MAX_METADATA:
                raise ProbeRejected("metadata size limit exceeded")
            with archive.open(names[0]) as source:
                metadata = source.read(MAX_METADATA + 1)
            if len(metadata) > MAX_METADATA:
                raise ProbeRejected("metadata size limit exceeded")
    except (zipfile.BadZipFile, RuntimeError, OSError) as exc:
        raise ProbeRejected("invalid wheel archive") from exc
    parsed = BytesParser().parsebytes(metadata)
    if (parsed.get_all("Name") not in (["t-tech-investments"], ["t_tech_investments"])
            or parsed.get_all("Version") != [version]):
        raise ProbeRejected("wheel name/version does not match request")
    return {"sha256": digest, "size_bytes": len(raw), "name": parsed["Name"],
            "version": version, "requires_python": parsed.get("Requires-Python"),
            "requires_dist": parsed.get_all("Requires-Dist", [])}


def transport_reason(error: BaseException) -> str:
    """Return only a fixed category and numeric OS/verification code."""
    reason = error.reason if isinstance(error, URLError) else error
    if isinstance(reason, ssl.SSLCertVerificationError):
        category, number = "TLS_CERTIFICATE", reason.verify_code
    elif isinstance(reason, ssl.SSLError):
        category, number = "TLS", reason.errno
    elif isinstance(reason, socket.gaierror):
        category, number = "DNS", reason.errno
    elif isinstance(reason, TimeoutError):
        category, number = "TIMEOUT", reason.errno
    elif isinstance(reason, ConnectionRefusedError):
        category, number = "CONNECTION_REFUSED", reason.errno
    elif isinstance(reason, OSError):
        category, number = "OS_ERROR", reason.errno
    else:
        category, number = "UNKNOWN_TRANSPORT", None
    return category + (f" code={number}" if type(number) is int else "")


def get_bytes(url: str, limit: int, accept: str) -> bytes:
    url = checked_url(url)
    opener = build_opener(RegistryRedirect())
    try:
        with opener.open(Request(url, headers={"Accept": accept,
                         "User-Agent": "tinvest-devkit-artifact-probe/1"}),
                         timeout=10) as response:
            checked_url(response.geturl())
            result = response.read(limit + 1)
    except HTTPError as exc:
        raise ProbeBlocked(f"registry HTTP {exc.code}") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise ProbeBlocked(f"registry transport unavailable: {transport_reason(exc)}") from exc
    if len(result) > limit:
        raise ProbeRejected("registry response exceeds byte limit")
    return result


def probe(version: str) -> dict:
    if not VERSION.fullmatch(version):
        raise ProbeRejected("expected exact numeric release version")
    page = get_bytes(INDEX, MAX_INDEX, "text/html")
    url, digest, name = select_wheel(page, version)
    raw = get_bytes(url, MAX_WHEEL, "application/octet-stream")
    return {"status": "REGISTRY_BYTES_VERIFIED", "filename": name,
            "registry_url": url, "registry_sha256": digest,
            **inspect_wheel(raw, digest, version),
            "source_build_attestation": "NOT_VERIFIED",
            "installed": False}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True)
    parser.add_argument("--report-only", action="store_true",
                        help="report BLOCKED without failing a diagnostic workflow")
    args = parser.parse_args()
    try:
        result = probe(args.version)
        code = 0
    except ProbeBlocked as exc:
        result = {"status": "BLOCKED", "version": args.version, "reason": str(exc)}
        code = 0 if args.report_only else 2
    except (ProbeRejected, UnicodeError, ValueError) as exc:
        result = {"status": "REJECTED", "version": args.version, "reason": str(exc)}
        code = 1
    print("SDK_PROBE " + json.dumps(result, sort_keys=True), flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
