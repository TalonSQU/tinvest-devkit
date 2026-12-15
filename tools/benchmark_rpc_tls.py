"""Compare sequential SDK RPC timings with synthetic TLS, not handshake timings."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import grpc
from t_tech.invest import channels as sdk_channels

from tools.benchmark_rpc import _run_benchmark
from tools.synthetic_tls import generate

POOLS = ("default", "local")


def validate_bounds(samples, repetitions):
    if (type(samples) is not int or not 1 <= samples <= 500
            or type(repetitions) is not int or not 1 <= repetitions <= 3):
        raise ValueError("samples must be 1..500 and repetitions 1..3")


class SyntheticTLS:
    def __init__(self, certs, trust, pool):
        if pool not in POOLS:
            raise ValueError("invalid subchannel pool")
        self.certs = certs
        self.trust = trust
        self.pool = pool

    def bind(self, server):
        credentials = grpc.ssl_server_credentials([(
            (self.certs / "good.key").read_bytes(),
            (self.certs / "good.pem").read_bytes(),
        )])
        return server.add_secure_port("127.0.0.1:0", credentials)

    def channel(self, target, options):
        return sdk_channels.create_channel(target=target, options=options)

    @contextmanager
    def guard(self, target):
        secure = grpc.secure_channel

        def resources(package):
            if package != "t_tech.invest.certs":
                raise RuntimeError("unexpected SDK trust resource")
            return self.trust

        def guarded(address, credentials, options=None, compression=None):
            options = list(options or ())
            forbidden = {"grpc.ssl_target_name_override", "grpc.default_authority",
                         "grpc.use_local_subchannel_pool", "grpc.enable_http_proxy"}
            if (address != target or ("grpc.enable_retries", 0) not in options
                    or any(key in forbidden for key, _ in options)):
                raise RuntimeError("unexpected TLS channel scope")
            options.append(("grpc.enable_http_proxy", 0))
            if self.pool == "local":
                options.append(("grpc.use_local_subchannel_pool", 1))
            return secure(address, credentials, options, compression)

        def forbid(*args, **kwargs):
            raise RuntimeError("insecure client channel forbidden")

        with patch.object(sdk_channels, "files", resources), patch.dict(
                "os.environ", {"SSL_TBANK_VERIFY": "true"}), patch.object(
                grpc, "secure_channel", guarded), patch.object(grpc, "insecure_channel", forbid):
            yield


def run_benchmark(samples=200, repetitions=2):
    validate_bounds(samples, repetitions)
    rows = {pool: [] for pool in POOLS}
    with TemporaryDirectory(prefix="tdk-tls-benchmark-") as directory:
        root = Path(directory)
        certs = generate(root / "certs")
        trust = root / "trust"
        trust.mkdir()
        (trust / "RussianTrustedRootCA.pem").write_bytes((certs / "trusted.pem").read_bytes())
        for repeat in range(repetitions):
            for pool in POOLS if repeat % 2 == 0 else POOLS[::-1]:
                result = _run_benchmark(samples, SyntheticTLS(certs, trust, pool))
                rows[pool].append(result)
    return {
        "scope": "SYNTHETIC_TLS_RPC_CHANNEL_REUSE",
        "samples_per_mode": samples, "repetitions": repetitions,
        "tls": True, "broker": False, "handshakes_counted": False,
        "pool_option": {"default": "not_set", "local": 1},
        "includes_client_server_cpu": True, "cert_generation_timed": False,
        "runs": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=200)
    parser.add_argument("--repetitions", type=int, default=2)
    args = parser.parse_args()
    print("RPC_TLS " + json.dumps(run_benchmark(args.samples, args.repetitions),
                                    sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
