"""
utils/logger.py
────────────────────────────────────────────────────────────────
Centralized, structured logger using loguru.
Provides color-coded console output and optional file logging.
"""

import sys
try:
    from loguru import logger as _loguru_logger
    _use_loguru = True
except ImportError:
    _use_loguru = False

from utils.config import config


if _use_loguru:
    def setup_logger(log_file: str = None) -> None:
        _loguru_logger.remove()
        fmt = (
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
            "<level>{message}</level>"
        )
        _loguru_logger.add(sys.stderr, format=fmt, level=config.log_level, colorize=True)
        if log_file:
            _loguru_logger.add(log_file, format=fmt, level="DEBUG", rotation="10 MB")

    setup_logger()
    logger = _loguru_logger
else:
    import logging
    logging.basicConfig(
        level=getattr(logging, config.log_level, logging.INFO),
        format="%(asctime)s | %(levelname)-8s | %(name)s:%(funcName)s:%(lineno)d | %(message)s",
    )
    logger = logging.getLogger("recipe_health_ai")

__all__ = ["logger"]
