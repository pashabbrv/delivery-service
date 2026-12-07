import sys

from loguru import logger

from config import settings


def configure_logging() -> None:
    """Send application logs to stderr using the configured severity level."""
    logger.remove()
    logger.add(
        sys.stderr,
        level=settings.log_level.upper(),
        backtrace=False,
        diagnose=False,
    )
