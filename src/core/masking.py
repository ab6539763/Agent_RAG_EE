"""Sensitive data masking for structured logs."""

from __future__ import annotations

import re
from typing import Any

from src.core.security import SensitiveDataMasker

_SENSITIVE_KEY_PATTERN = re.compile(
    r"(api[_-]?key|secret|password|token|authorization|jwt|credential)",
    re.IGNORECASE,
)
_EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b")
_PHONE_PATTERN = re.compile(r"\b1[3-9]\d{9}\b")
_ID_CARD_PATTERN = re.compile(r"\b\d{17}[\dXx]\b")
_BEARER_PATTERN = re.compile(r"Bearer\s+[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE)
_SK_PATTERN = re.compile(r"\bsk-[A-Za-z0-9\-_]{10,}\b")
_MASK = "***REDACTED***"


class DefaultSensitiveDataMasker(SensitiveDataMasker):
    """Mask sensitive values in nested dicts, lists, and strings."""

    def mask(self, data: Any) -> Any:
        """Recursively redact sensitive fields and patterns."""
        if isinstance(data, dict):
            return {key: self._mask_key_value(key, value) for key, value in data.items()}
        if isinstance(data, list):
            return [self.mask(item) for item in data]
        if isinstance(data, tuple):
            return tuple(self.mask(item) for item in data)
        if isinstance(data, str):
            return self._mask_string(data)
        return data

    def _mask_key_value(self, key: str, value: Any) -> Any:
        if _SENSITIVE_KEY_PATTERN.search(key):
            return _MASK
        return self.mask(value)

    def _mask_string(self, value: str) -> str:
        masked = _BEARER_PATTERN.sub(f"Bearer {_MASK}", value)
        masked = _SK_PATTERN.sub(_MASK, masked)
        masked = _EMAIL_PATTERN.sub(_MASK, masked)
        masked = _PHONE_PATTERN.sub(_MASK, masked)
        masked = _ID_CARD_PATTERN.sub(_MASK, masked)
        return masked
