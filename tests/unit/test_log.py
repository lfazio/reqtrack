"""TU_REQTRACK_0400_a (journalisation — exigence dérivée)."""
import logging
from logging.handlers import RotatingFileHandler

from reqtrack import log, system


def test_TU_REQTRACK_0400_a_levels_and_rotation(tmp_path):
    path = log.setup_logging(verbose=False, directory=tmp_path)
    assert path == tmp_path / "reqtrack.log" and log.logger.level == logging.INFO
    handlers = [h for h in log.logger.handlers if getattr(h, "_reqtrack", False)]
    assert len(handlers) == 1 and isinstance(handlers[0], RotatingFileHandler)
    assert (handlers[0].maxBytes, handlers[0].backupCount) == (1_000_000, 3)
    log.setup_logging(verbose=True, directory=tmp_path)
    assert log.logger.level == logging.DEBUG
    assert len([h for h in log.logger.handlers if getattr(h, "_reqtrack", False)]) == 1
    log.logger.debug("message de diagnostic é")
    for h in log.logger.handlers:
        h.flush()
    assert "message de diagnostic é" in path.read_text(encoding="utf-8")


def test_TU_REQTRACK_0400_a_default_directory():
    path = log.setup_logging()
    assert path.parent == system.config_dir()
