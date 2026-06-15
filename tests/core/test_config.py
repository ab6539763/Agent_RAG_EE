"""Tests for application configuration."""

from __future__ import annotations

import os

import pytest

from src.core.config import AppEnv, Settings, get_settings


def test_settings_defaults(settings: Settings) -> None:
    """Settings should load with expected defaults."""
    assert settings.app_name == "agent-platform"
    assert settings.app_env == AppEnv.DEVELOPMENT
    assert settings.llm_default_model == "openai/gpt-4o-mini"
    assert len(settings.secret_key) >= 32


def test_settings_singleton() -> None:
    """get_settings should return cached instance."""
    os.environ["SECRET_KEY"] = "test-secret-key-for-unit-tests-32chars"
    get_settings.cache_clear()
    first = get_settings()
    second = get_settings()
    assert first is second


def test_parse_list_from_env() -> None:
    """Comma-separated env values should parse to lists."""
    os.environ["SECRET_KEY"] = "test-secret-key-for-unit-tests-32chars"
    os.environ["ALLOWED_API_KEYS"] = "key1,key2"
    get_settings.cache_clear()
    loaded = get_settings()
    assert loaded.allowed_api_keys == ["key1", "key2"]


def test_production_validation_rejects_default_secret() -> None:
    """Production must not use the default development secret."""
    os.environ.pop("ALLOWED_API_KEYS", None)
    with pytest.raises(ValueError, match="secret_key"):
        Settings(
            app_env=AppEnv.PRODUCTION,
            secret_key="change-me-to-a-random-secret-key",
            debug=False,
            allowed_api_keys=[],
        )
