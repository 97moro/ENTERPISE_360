"""Logging configuration shared by the API and the Streamlit app.

Two formats:
* ``console`` (default) - one readable line per record, for a developer's terminal;
* ``json`` - one JSON object per line, for a container log collector.

Set ``E360_LOG_FORMAT=json`` and ``E360_LOG_LEVEL=INFO`` in the environment.
"""
from __future__ import annotations

import json
import logging
import os
import sys


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in ("path", "method", "status", "ms", "dataset", "rows"):
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: str | None = None) -> None:
    level = (level or os.environ.get("E360_LOG_LEVEL", "INFO")).upper()
    fmt = os.environ.get("E360_LOG_FORMAT", "console").lower()

    handler = logging.StreamHandler(sys.stdout)
    if fmt == "json":
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)-7s %(name)s | %(message)s", "%H:%M:%S"))
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(getattr(logging, level, logging.INFO))
    # uvicorn installs its own handlers; keep one line per request instead of two.
    for name in ("uvicorn", "uvicorn.error"):
        logging.getLogger(name).handlers = []
        logging.getLogger(name).propagate = True
