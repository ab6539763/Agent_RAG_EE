"""Structured logging configuration using structlog."""

from __future__ import annotations

import logging
import sys
from typing import Any, Protocol, runtime_checkable

import structlog

from src.core.masking import DefaultSensitiveDataMasker


def _masking_processor(
    _logger: logging.Logger,
    _method_name: str,
    event_dict: dict[str, Any],
) -> dict[str, Any]:
    """Structlog processor that redacts sensitive data from log events."""
    masker = DefaultSensitiveDataMasker()
    return masker.mask(event_dict)  # type: ignore[return-value]


@runtime_checkable
class LoggerFactory(Protocol):
    """Protocol for creating configured structlog loggers."""

    def get_logger(self, name: str | None = None) -> structlog.stdlib.BoundLogger:
        """Return a bound structlog logger instance."""
        ...

    def configure(self, *, log_level: str, json_output: bool) -> None:
        """Configure global structlog settings."""
        ...


class StructlogLoggerFactory:
    """Production structlog logger factory with sensitive data masking."""

    def configure(self, *, log_level: str, json_output: bool) -> None:
        """Configure structlog and stdlib logging."""
        level = getattr(logging, log_level.upper(), logging.INFO)
        logging.basicConfig(
            format="%(message)s",
            stream=sys.stdout,
            level=level,
        )

        processors: list[Any] = [
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            _masking_processor,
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

    def get_logger(self, name: str | None = None) -> structlog.stdlib.BoundLogger:
        """Return a bound structlog logger."""
        return structlog.get_logger(name)


def setup_logging(*, log_level: str = "INFO", json_output: bool = False) -> None:
    """Configure structlog with sensitive data masking."""
    StructlogLoggerFactory().configure(log_level=log_level, json_output=json_output)
