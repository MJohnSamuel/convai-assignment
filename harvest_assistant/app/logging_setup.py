"""Logging to logs/app.log (rotating) plus warnings on the console. Owner: Member 4."""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from harvest_assistant import config

_DONE = False


def setup_logging(level: int = logging.INFO) -> None:
    global _DONE
    if _DONE:
        return
    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger("harvest_assistant")
    root.setLevel(level)
    fh = RotatingFileHandler(config.LOG_DIR / "app.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root.addHandler(fh)
    ch = logging.StreamHandler()
    ch.setLevel(logging.WARNING)
    ch.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
    root.addHandler(ch)
    _DONE = True
