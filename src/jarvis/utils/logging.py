"""Loguru configuration for console and rotating local files."""

from __future__ import annotations

import sys
from pathlib import Path

from loguru import logger

from jarvis.config import LoggingSettings, PROJECT_ROOT


def configure_logging(settings: LoggingSettings) -> Path:
    """Configure logging and return the resolved log file path."""

    log_directory = settings.directory.expanduser()
    if not log_directory.is_absolute():
        log_directory = PROJECT_ROOT / log_directory
    log_directory = log_directory.resolve()
    log_directory.mkdir(parents=True, exist_ok=True)
    log_file = log_directory / "jarvis.log"

    logger.remove()
    logger.add(
        sys.stderr,
        level=settings.level.upper(),
        format="<green>{time:HH:mm:ss}</green> | <level>{level}</level> | {message}",
    )
    logger.add(
        log_file,
        level=settings.level.upper(),
        rotation=settings.rotation,
        retention=settings.retention,
        encoding="utf-8",
        enqueue=True,
        backtrace=False,
        diagnose=False,
    )
    return log_file
