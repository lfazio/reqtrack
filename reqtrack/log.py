"""Journalisation (SDD_REQTRACK_NFR_0080_a — exigence dérivée)."""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import guard, system

LOGGER_NAME = "reqtrack"
LOG_FILE = "reqtrack.log"
MAX_BYTES = 1_000_000
BACKUP_COUNT = 3

logger = logging.getLogger(LOGGER_NAME)


def setup_logging(verbose: bool = False, directory: Path | None = None) -> Path:
    """Configure le journal ``reqtrack`` et retourne le chemin du fichier journal."""
    directory = Path(directory) if directory else system.config_dir()
    directory.mkdir(parents=True, exist_ok=True)
    path = guard.check_writable(directory / LOG_FILE)
    for handler in list(logger.handlers):
        if getattr(handler, "_reqtrack", False):
            logger.removeHandler(handler)
            handler.close()
    handler = RotatingFileHandler(path, maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT,
                                  encoding="utf-8")
    handler._reqtrack = True  # type: ignore[attr-defined]
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s : %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)
    return path
