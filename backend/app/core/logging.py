import sys
from datetime import datetime

from loguru import logger

from app.core.config import settings


def configure_logging() -> None:
    """Structured logging: JSON in production, readable console in development.

    Every request/task should log with contextual fields (request_id, user_id,
    source, etc.) via ``logger.bind(...)`` rather than string interpolation,
    so logs stay grep-able and machine-parseable in production.
    """
    from app.core.time import IST

    logger.remove()
    # Log timestamps are India Standard Time regardless of the server's own clock zone.
    logger.configure(patcher=lambda record: record["extra"].update(ist=datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S")))
    if settings.ENVIRONMENT == "production":
        logger.add(sys.stdout, serialize=True, level="INFO", backtrace=False, diagnose=False)
    else:
        logger.add(
            sys.stdout,
            level="DEBUG",
            colorize=True,
            format="<green>{extra[ist]} IST</green> | <level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan> - <level>{message}</level>",
        )


__all__ = ["logger", "configure_logging"]
