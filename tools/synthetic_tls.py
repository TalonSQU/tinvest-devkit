"""Generate ephemeral synthetic loopback TLS credentials; never use for production."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess

CERT_FILES = frozenset(("trusted.pem", "untrusted.pem", "good.pem", "good.key",
                        "wrong.pem", "wrong.key"))
CERT_ENV = "TDK_SYNTHETIC_TLS_DIR"


def validate_directory(root):
    root = Path(root)
    if not root.is_dir() or root.is_symlink():
        raise ValueError("invalid synthetic TLS directory")
    if {p.name for p in root.iterdir()} != CERT_FILES:
        raise ValueError("unexpected synthetic TLS file set")
    for path in root.iterdir():
        if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= 65536:
            raise ValueError("invalid synthetic TLS file")
    return root


def generate(root):
    openssl = shutil.which("openssl")
    if not openssl:
        raise RuntimeError("OpenSSL required")
    openssl = str(Path(openssl).resolve())
    root = Path(root)
    root.mkdir(mode=0o700)
    config = root / "synthetic.cnf"
    config.write_text(
        "[req]\nprompt = no\ndistinguished_name = dn\n"
        "[dn]\nCN = synthetic-test-only\n"
        "[ca]\nbasicConstraints = critical,CA:TRUE,pathlen:0\n"
        "keyUsage = critical,keyCertSign,cRLSign\nsubjectKeyIdentifier = hash\n"
        "[good]\nbasicConstraints = critical,CA:FALSE\n"
        "keyUsage = critical,digitalSignature,keyEncipherment\n"
        "extendedKeyUsage = serverAuth\nsubjectAltName = IP:127.0.0.1\n"
        "subjectKeyIdentifier = hash\nauthorityKeyIdentifier = keyid:always\n"
        "[wrong]\nbasicConstraints = critical,CA:FALSE\n"
        "keyUsage = critical,digitalSignature,keyEncipherment\n"
        "extendedKeyUsage = serverAuth\nsubjectAltName = IP:127.0.0.2\n"
        "subjectKeyIdentifier = hash\nauthorityKeyIdentifier = keyid:always\n",
        encoding="ascii",
    )
    env = dict(os.environ, OPENSSL_CONF=str(config))

    def run(*args):
        result = subprocess.run(
            [openssl, *args], cwd=root, env=env, capture_output=True,
            timeout=30, check=False,
        )
        if result.returncode:
            raise RuntimeError(f"OpenSSL {args[0]} failed: {result.returncode}")

    for name in ("trusted", "untrusted"):
        run("req", "-new", "-x509", "-newkey", "rsa:2048", "-nodes",
            "-sha256", "-days", "2", "-config", str(config),
            "-subj", f"/CN=tdk-synthetic-{name}-root", "-extensions", "ca", "-keyout", f"{name}.key",
            "-out", f"{name}.pem")
    for serial, name in enumerate(("good", "wrong"), start=10):
        run("req", "-new", "-newkey", "rsa:2048", "-nodes", "-sha256",
            "-config", str(config), "-subj", f"/CN=tdk-synthetic-{name}-leaf",
            "-keyout", f"{name}.key",
            "-out", f"{name}.csr")
        run("x509", "-req", "-in", f"{name}.csr", "-CA", "trusted.pem",
            "-CAkey", "trusted.key", "-set_serial", str(serial),
            "-days", "2", "-sha256", "-extfile", str(config),
            "-extensions", name, "-out", f"{name}.pem")

    # Independent strict positive checks before exercising either TLS client.
    for name, address in (("good", "127.0.0.1"), ("wrong", "127.0.0.2")):
        run("verify", "-x509_strict", "-purpose", "sslserver", "-verify_ip", address,
            "-CAfile", "trusted.pem", f"{name}.pem")

    for path in root.iterdir():
        if path.name not in CERT_FILES:
            path.unlink()
    return validate_directory(root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    generate(args.directory)
    print("SYNTHETIC_TLS_PREPARED 6", flush=True)


if __name__ == "__main__":
    main()
