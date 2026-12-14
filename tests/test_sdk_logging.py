import logging
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from tinvest_devkit._sdk_logging import _safe_sdk_logging


def test_scoped_logger_sanitizes_before_direct_and_propagated_handlers(caplog):
    logger = logging.getLogger("t_tech.invest.logging")
    before = tuple(logger.filters)
    records = []

    class Capture(logging.Handler):
        def emit(self, record):
            records.append((record.getMessage(), record.exc_info, record.stack_info))

    handler = Capture()
    logger.addHandler(handler)
    try:
        with caplog.at_level(logging.INFO, logger=logger.name):
            with _safe_sdk_logging():
                try:
                    raise ValueError("synthetic-exception")
                except ValueError:
                    logger.exception("synthetic-detail %s", "synthetic-arg", stack_info=True)
                with _safe_sdk_logging():
                    logger.info("synthetic-nested")
                logger.warning("synthetic-outer")
            logger.info("outside scope")
    finally:
        logger.removeHandler(handler)
    assert records == [("T-Invest SDK request failed", None, None),
                       ("T-Invest SDK request event", None, None),
                       ("T-Invest SDK request event", None, None),
                       ("outside scope", None, None)]
    assert "synthetic-" not in caplog.text
    assert tuple(logger.filters) == before


def test_overlapping_threads_do_not_remove_filter_early(caplog):
    logger = logging.getLogger("t_tech.invest.logging")
    before = tuple(logger.filters)
    entered = Event()
    release = Event()

    def worker():
        with _safe_sdk_logging():
            entered.set()
            assert release.wait(5)
            logger.error("worker-private")

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(worker)
        try:
            assert entered.wait(5)
            with _safe_sdk_logging():
                logger.error("main-private")
            logger.error("outside thread scope")
        finally:
            release.set()
        future.result(timeout=5)
    assert "worker-private" not in caplog.text
    assert "main-private" not in caplog.text
    assert "outside thread scope" in caplog.text
    assert tuple(logger.filters) == before


def test_exception_restores_filter():
    logger = logging.getLogger("t_tech.invest.logging")
    before = tuple(logger.filters)
    with pytest.raises(RuntimeError):
        with _safe_sdk_logging():
            raise RuntimeError("synthetic")
    assert tuple(logger.filters) == before
