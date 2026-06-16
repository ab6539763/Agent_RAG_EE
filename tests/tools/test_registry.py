"""Tests for tool registry and built-in tools."""

from __future__ import annotations

import pytest

from src.core.auth import DefaultPermissionChecker
from src.core.exceptions import AgentPlatformError, ToolNotFoundError, ToolPermissionError
from src.core.security import AuthenticatedUser
from src.tools import DefaultToolRegistry, register_builtin_tools
from src.tools.base import ToolContext
from src.tools.builtin.calculator import CalculatorTool


@pytest.fixture
def registry() -> DefaultToolRegistry:
    """Empty tool registry."""
    return DefaultToolRegistry(DefaultPermissionChecker())


def test_register_and_get(registry: DefaultToolRegistry) -> None:
    """Registering a tool should make it retrievable."""
    tool = CalculatorTool()
    registry.register(tool)
    assert registry.get("calculator") is tool


def test_duplicate_register_raises(registry: DefaultToolRegistry) -> None:
    """Duplicate registration should raise conflict error."""
    registry.register(CalculatorTool())
    with pytest.raises(AgentPlatformError):
        registry.register(CalculatorTool())


def test_unregister(registry: DefaultToolRegistry) -> None:
    """Unregister should remove the tool."""
    registry.register(CalculatorTool())
    assert registry.unregister("calculator") is True
    assert registry.get("calculator") is None


@pytest.mark.asyncio
async def test_execute_calculator(registry: DefaultToolRegistry) -> None:
    """Calculator tool should evaluate expressions."""
    registry.register(CalculatorTool())
    user = AuthenticatedUser(
        user_id="u1",
        tenant_id="t1",
        permissions=["tools:use"],
        auth_method="jwt",
    )
    ctx = ToolContext(tenant_id="t1", user=user, session_id="s1", run_id="r1")
    result = await registry.execute("calculator", {"expression": "(2 + 3) * 4"}, ctx)
    assert result.success is True
    assert result.output == "20.0"


@pytest.mark.asyncio
async def test_execute_permission_denied(registry: DefaultToolRegistry) -> None:
    """Tool execution without permission should fail."""
    registry.register(CalculatorTool())
    user = AuthenticatedUser(
        user_id="u1",
        tenant_id="t1",
        permissions=[],
        auth_method="jwt",
    )
    ctx = ToolContext(tenant_id="t1", user=user, session_id="s1", run_id="r1")
    with pytest.raises(ToolPermissionError):
        await registry.execute("calculator", {"expression": "1+1"}, ctx)


@pytest.mark.asyncio
async def test_execute_not_found(registry: DefaultToolRegistry) -> None:
    """Unknown tool should raise ToolNotFoundError."""
    user = AuthenticatedUser(
        user_id="u1",
        tenant_id="t1",
        permissions=["tools:use"],
        auth_method="jwt",
    )
    ctx = ToolContext(tenant_id="t1", user=user, session_id="s1", run_id="r1")
    with pytest.raises(ToolNotFoundError):
        await registry.execute("missing", {}, ctx)


def test_register_builtin_tools(registry: DefaultToolRegistry) -> None:
    """Built-in tools should register without conflict."""
    register_builtin_tools(registry)
    tools = registry.list_tools(permissions=["tools:use"])
    names = {t.name for t in tools}
    assert "calculator" in names
    assert "current_time" in names
    assert "echo" in names
