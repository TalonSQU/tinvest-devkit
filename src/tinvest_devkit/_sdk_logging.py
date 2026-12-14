"""Limit raw SDK logging within synchronous devkit unary calls.

Do not change logger levels, handlers, global Sentry settings or other threads.
This is not a security sandbox; external log record factories/earlier filters
and exception consumers remain the application's responsibility.
"""
from __future__ import annotations

import logging
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from threading import RLock

_logger = logging.getLogger("t_tech.invest.logging")
_active = ContextVar("tinvest_devkit_safe_sdk_log", default=False)
_lock = RLock()
_users = 0


class _ScopedFilter(logging.Filter):
    def filter(self, record):
        if _active.get():
            record.msg = ("T-Invest SDK request failed" if record.levelno >= logging.ERROR
                          else "T-Invest SDK request event")
            record.args = ()
            record.exc_info = None
            record.exc_text = None
            record.stack_info = None
        return True


_filter = _ScopedFilter()


@contextmanager
def _safe_sdk_logging():
    global _users
    with _lock:
        if _users == 0:
            _logger.addFilter(_filter)
        _users += 1
    marker = _active.set(True)
    try:
        yield
    finally:
        _active.reset(marker)
        with _lock:
            _users -= 1
            if _users == 0:
                _logger.removeFilter(_filter)


def safe_sdk_call(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        with _safe_sdk_logging():
            return function(*args, **kwargs)
    return wrapped
