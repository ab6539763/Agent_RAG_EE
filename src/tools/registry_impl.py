"""Default tool registry with permission control and audit logging."""

from __future__ import annotations

import time
from typing import Any

import structlog

from src.core.auth import DefaultPermissionChecker
from src.core.exceptions import AgentPlatformError, ErrorCode, ToolError, ToolNotFoundError, ToolPermissionError
from src.llm.models import ToolDefinition
from src.tools.base import BaseTool, ToolContext, ToolResult
from src.tools.registry import ToolRegistry

logger = structlog.get_logger(__name__)


class DefaultToolRegistry(ToolRegistry):
    """In-memory tool registry with permission checks and structured audit logs."""

    def __init__(self, permission_checker: DefaultPermissionChecker | None = None) -> None:
        self._tools: dict[str, BaseTool] = {}
        self._permission_checker = permission_checker or DefaultPermissionChecker()

    def register(self, tool: BaseTool) -> None:
        """Register a tool instance."""
        if tool.name in self._tools:
            raise AgentPlatformError(
                f"Tool '{tool.name}' is already registered",
                code=ErrorCode.CONFLICT,
                status_code=409,
            )
        self._tools[tool.name] = tool
        logger.info("tool.registered", tool_name=tool.name)

    def unregister(self, name: str) -> bool:
        """Remove a tool by name."""
        if name not in self._tools:
            return False
        del self._tools[name]
        logger.info("tool.unregistered", tool_name=name)
        return True

    def get(self, name: str) -> BaseTool | None:
        """Get a tool by name."""
        return self._tools.get(name)

    def list_tools(
        self,
        *,
        tenant_id: str | None = None,
        permissions: list[str] | None = None,
    ) -> list[BaseTool]:
        """List tools filtered by user permissions."""
        del tenant_id  # reserved for future tenant-scoped tools
        tools = list(self._tools.values())
        if permissions is None:
            return tools
        return [
            tool
            for tool in tools
            if all(
                self._permission_checker.has_permission(
                    _perm_user(permissions),
                    perm,
                )
                for perm in tool.required_permissions
            )
        ]

    def get_tool_definitions(
        self,
        *,
        tool_names: list[str] | None = None,
        permissions: list[str] | None = None,
    ) -> list[ToolDefinition]:
        """Get LLM-compatible tool definitions."""
        available = self.list_tools(permissions=permissions)
        if tool_names is not None:
            name_set = set(tool_names)
            available = [t for t in available if t.name in name_set]
        return [
            ToolDefinition(
                name=tool.name,
                description=tool.description,
                parameters=tool.parameters_schema,
            )
            for tool in available
        ]

    async def execute(
        self,
        name: str,
        args: dict[str, object],
        context: ToolContext,
    ) -> ToolResult:
        """Execute a tool with permission checking and audit logging."""
        tool = self._tools.get(name)
        if tool is None:
            raise ToolNotFoundError(f"Tool '{name}' not found")

        for perm in tool.required_permissions:
            if not self._permission_checker.has_permission(context.user, perm):
                raise ToolPermissionError(
                    f"Permission denied for tool '{name}'",
                    details={"required": perm, "user_id": context.user.user_id},
                )

        start = time.perf_counter()
        try:
            result = await tool.execute(dict(args), context)
            duration_ms = (time.perf_counter() - start) * 1000
            result.duration_ms = duration_ms
            logger.info(
                "tool.executed",
                tool_name=name,
                success=result.success,
                duration_ms=duration_ms,
                tenant_id=context.tenant_id,
                run_id=context.run_id,
            )
            return result
        except ToolError:
            raise
        except Exception as exc:
            duration_ms = (time.perf_counter() - start) * 1000
            logger.error(
                "tool.execution_failed",
                tool_name=name,
                error=str(exc),
                duration_ms=duration_ms,
            )
            raise ToolError(
                f"Tool '{name}' execution failed: {exc}",
                details={"tool": name},
            ) from exc


def _perm_user(permissions: list[str]) -> Any:
    """Build a minimal AuthenticatedUser for permission filtering."""
    from src.core.security import AuthenticatedUser

    return AuthenticatedUser(
        user_id="filter",
        tenant_id="default",
        permissions=permissions,
        auth_method="internal",
    )
