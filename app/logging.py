"""structlog configuration (§2.7, §14 Phase 5).

One pipeline for the whole process: structlog's own loggers AND stdlib loggers
(uvicorn, SQLAlchemy, aiogram) render through the same formatter via
``ProcessorFormatter``, so aggregation sees one consistent format. Colored
``ConsoleRenderer`` in development, ``JSONRenderer`` everywhere else. Level comes
from ``LOG_LEVEL``. ``merge_contextvars`` is the first processor so a
``telegram_id``/``icao`` bound once at the start of a request/update appears on
every line without being passed around (§2.7).
"""

import logging
import sys

import structlog

from app.config import settings


def _build_renderer() -> "structlog.typing.Processor":
    """Colored console in development, JSON everywhere else."""
    if settings.is_development:
        return structlog.dev.ConsoleRenderer(colors=True)
    return structlog.processors.JSONRenderer()


def configure_logging() -> None:
    """Configure structlog + stdlib logging. Safe to call more than once."""
    level = logging.getLevelNamesMapping().get(settings.log_level.upper(), logging.INFO)

    # Shared by structlog's own chain and the foreign (stdlib) pre-chain, so a
    # log line looks the same whichever logger produced it.
    shared_processors: list[structlog.typing.Processor] = [
        structlog.contextvars.merge_contextvars,  # FIRST (§2.7)
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    renderer = _build_renderer()

    structlog.configure(
        processors=[
            *shared_processors,
            # hand off to the stdlib ProcessorFormatter for final rendering
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.make_filtering_bound_logger(level),
        cache_logger_on_first_use=True,
    )

    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared_processors,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            renderer,
        ],
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root = logging.getLogger()
    # Replace (not append) handlers so a second call never duplicates lines.
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)
