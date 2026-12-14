"""Bounded unary transport for the exact pinned SDK; no SDK Client error-hub setup."""
from __future__ import annotations

import math
from collections import namedtuple
from contextlib import contextmanager
from dataclasses import dataclass

import grpc
from t_tech.invest.channels import create_channel
from t_tech.invest.metadata import get_metadata
from t_tech.invest.services import (
    InstrumentsService,
    MarketDataService,
    OperationsService,
    UsersService,
)

DEFAULT_RPC_TIMEOUT_SECONDS = 10.0


def validate_rpc_timeout(timeout: float) -> float:
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise ValueError("rpc_timeout_seconds must be finite and positive")
    try:
        valid = math.isfinite(timeout) and timeout > 0
    except OverflowError:
        valid = False
    if not valid:
        raise ValueError("rpc_timeout_seconds must be finite and positive")
    return float(timeout)


class _CallDetails(
    namedtuple("_CallDetails", (
        "method", "timeout", "metadata", "credentials",
        "wait_for_ready", "compression",
    )),
    grpc.ClientCallDetails,
):
    pass


class _DeadlineInterceptor(grpc.UnaryUnaryClientInterceptor):
    def __init__(self, timeout: float):
        self.timeout = validate_rpc_timeout(timeout)

    def intercept_unary_unary(self, continuation, client_call_details, request):
        details = client_call_details
        timeout = (
            self.timeout if details.timeout is None
            else min(self.timeout, details.timeout)
        )
        return continuation(_CallDetails(
            details.method, timeout, details.metadata, details.credentials,
            details.wait_for_ready, details.compression,
        ), request)


@dataclass(frozen=True, repr=False)
class _ReadServices:
    users: UsersService
    instruments: InstrumentsService
    market_data: MarketDataService
    operations: OperationsService


@contextmanager
def open_read_services(token: str, *, timeout: float = DEFAULT_RPC_TIMEOUT_SECONDS):
    """Reuse pinned SDK TLS, metadata and unary adapters without global Sentry init.

    The default path does not set up SDK streaming or order services. This is
    not a sandbox for other libraries, SDK logging or externally configured
    telemetry. The channel closes on initialization failure and normal exit.
    """
    deadline = _DeadlineInterceptor(timeout)
    # Application retry remains the only configured RPC retry policy.
    with create_channel(options=[("grpc.enable_retries", 0)]) as channel:
        intercepted = grpc.intercept_channel(channel, deadline)
        metadata = get_metadata(token)
        yield _ReadServices(
            users=UsersService(intercepted, metadata),
            instruments=InstrumentsService(intercepted, metadata),
            market_data=MarketDataService(intercepted, metadata),
            operations=OperationsService(intercepted, metadata),
        )
