"""Base tool interface and result models."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, Field

from src.core.security import AuthenticatedUser


class ToolContext(BaseModel):
    """Execution context passed to every tool invocation."""

    tenant_id: str
    user: AuthenticatedUser
    session_id: str
    run_id: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class ToolResult(BaseModel):
    """Result of a tool execution."""

    success: bool = True
    output: str = ""
    error: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    duration_ms: float = 0.0


class BaseTool(ABC):
    """Abstract base class for all agent tools.

    Tools are stateless; all context is passed via ``ToolContext``.
    Each tool declares its name, description, JSON Schema parameters,
    and required permissions.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique tool identifier used in function calling."""
        ...

    @property
    @abstractmethod
    def description(self) -> str:
        """Human-readable description for the LLM."""
        ...

    @property
    @abstractmethod
    def parameters_schema(self) -> dict[str, Any]:
        """JSON Schema describing the tool's input parameters."""
        ...

    @property
    def required_permissions(self) -> list[str]:
        """Permissions required to invoke this tool. Empty means no restriction."""
        return []

    @abstractmethod
    async def execute(self, args: dict[str, Any], context: ToolContext) -> ToolResult:
        """Execute the tool with validated arguments.

        Args:
            args: Validated tool arguments matching parameters_schema.
            context: Execution context with user and session info.

        Returns:
            ToolResult with output or error.
        """
        ...

    def to_tool_definition(self) -> dict[str, Any]:
        """Convert to LLM function calling format."""
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters_schema,
        }
