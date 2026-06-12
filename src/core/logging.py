"""Structured logging configuration using structlog."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

import structlog


@runtime_checkable
class LoggerFactory(Protocol):
    """Protocol for creating configured structlog loggers."""

    def get_logger(self, name: str | None = None) -> structlog.stdlib.BoundLogger:
        """Return a bound structlog logger instance."""
        ...

    def configure(self, *, log_level: str, json_output: bool) -> None:
        """Configure global structlog settings.

        Args:
            log_level: Logging level string (DEBUG, INFO, etc.).
            json_output: If True, emit JSON; otherwise console-friendly format.
        """
        ...


def setup_logging(*, log_level: str = "INFO", json_output: bool = False) -> None:
    """Configure structlog with processors for the Agent Platform.

    This is a placeholder configuration function. Phase 2 will provide
    the full implementation with sensitive data masking integration.
    """
    processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
    ]

    if json_output:
        processors.append(structlog.processors.JSONRenderer())
    else:
        processors.append(structlog.dev.ConsoleRenderer())

    structlog.configure(
        processors=processors,
        wrapper_class=structlog.stdlib.BoundLogger,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )
