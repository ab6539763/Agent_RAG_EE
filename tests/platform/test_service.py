"""Tests for platform console service."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.core.config import Settings
from src.core.health import PlatformHealthChecker
from src.platform.service import PlatformConsoleService, _parse_coverage, _parse_pytest_summary


@pytest.fixture
def platform_service(settings: Settings) -> PlatformConsoleService:
    return PlatformConsoleService(
        settings=settings,
        health_checker=PlatformHealthChecker(),
    )


@pytest.mark.asyncio
async def test_get_overview(platform_service: PlatformConsoleService) -> None:
    overview = await platform_service.get_overview()
    assert overview.version == "0.1.0"
    assert overview.health_status == "healthy"


def test_parse_pytest_summary() -> None:
    output = "======================== 5 passed, 1 failed, 2 skipped in 1.2s ========================="
    passed, failed, errors, skipped = _parse_pytest_summary(output)
    assert passed == 5
    assert failed == 1
    assert skipped == 2


def test_parse_coverage() -> None:
    output = "TOTAL  3000  456  85%"
    assert _parse_coverage(output) == 85.0
