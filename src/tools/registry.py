"""Tool registry interface for dynamic tool management."""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.llm.models import ToolDefinition
from src.tools.base import BaseTool, ToolContext, ToolResult


class ToolRegistry(ABC):
    """Abstract tool registry supporting dynamic registration and permission control."""

    @abstractmethod
    def register(self, tool: BaseTool) -> None:
        """Register a tool instance.

        Raises:
            Conflict: If a tool with the same name already exists.
        """
        ...

    @abstractmethod
    def unregister(self, name: str) -> bool:
        """Remove a tool by name. Returns True if it existed."""
        ...

    @abstractmethod
    def get(self, name: str) -> BaseTool | None:
        """Get a tool by name, or None if not registered."""
        ...

    @abstractmethod
    def list_tools(
        self,
        *,
        tenant_id: str | None = None,
        permissions: list[str] | None = None,
    ) -> list[BaseTool]:
        """List tools filtered by tenant and user permissions."""
        ...

    @abstractmethod
    def get_tool_definitions(
        self,
        *,
        tool_names: list[str] | None = None,
        permissions: list[str] | None = None,
    ) -> list[ToolDefinition]:
        """Get LLM-compatible tool definitions for the given tools."""
        ...

    @abstractmethod
    async def execute(
        self,
        name: str,
        args: dict[str, object],
        context: ToolContext,
    ) -> ToolResult:
        """Execute a tool by name with permission checking and audit logging.

        Args:
            name: Registered tool name.
            args: Tool arguments.
            context: Execution context.

        Raises:
            ToolNotFoundError: If the tool is not registered.
            ToolPermissionError: If the user lacks required permissions.
            ToolError: On execution failure.
        """
        ...
