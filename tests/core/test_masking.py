"""Tests for sensitive data masking."""

from __future__ import annotations

from src.core.masking import DefaultSensitiveDataMasker


def test_mask_api_key_in_dict() -> None:
    """Sensitive keys in dicts should be redacted."""
    masker = DefaultSensitiveDataMasker()
    result = masker.mask({"api_key": "sk-secret", "name": "test"})
    assert result["api_key"] == "***REDACTED***"
    assert result["name"] == "test"


def test_mask_email_in_string() -> None:
    """Emails in strings should be redacted."""
    masker = DefaultSensitiveDataMasker()
    result = masker.mask("Contact user@example.com for help")
    assert "user@example.com" not in result
    assert "***REDACTED***" in result


def test_mask_bearer_token() -> None:
    """Bearer tokens should be redacted."""
    masker = DefaultSensitiveDataMasker()
    result = masker.mask("Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.test")
    assert "eyJ" not in result
