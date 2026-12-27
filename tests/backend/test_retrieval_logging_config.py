"""Tests for the runtime logging configuration that exposes retrieval instrumentation."""

import logging

import backend.main  # noqa: F401 - configures root logging at import time


def test_root_logger_emits_instrumentation_info():
    # Uvicorn only configures its own loggers; the application root logger must
    # allow INFO/DEBUG so retrieval/orchestration/synthesis instrumentation is
    # not suppressed in live uvicorn logs.
    root = logging.getLogger()
    assert root.getEffectiveLevel() <= logging.INFO
    assert root.handlers, "root logger must have a handler to emit application logs"
