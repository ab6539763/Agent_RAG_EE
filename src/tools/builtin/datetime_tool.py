"""Built-in tool returning the current UTC time."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from src.tools.base import BaseTool, ToolContext, ToolResult


class CurrentTimeTool(BaseTool):
    """Return the current UTC date and time."""

    @property
    def name(self) -> str:
        return "current_time"

    @property
    def description(self) -> str:
        return "Get the current UTC date and time in ISO 8601 format."

    @property
    def parameters_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {},
        }

    @property
    def required_permissions(self) -> list[str]:
        return ["tools:use"]

    async def execute(self, args: dict[str, Any], context: ToolContext) -> ToolResult:
        """Return current UTC timestamp."""
        del args, context
        now = datetime.now(UTC).isoformat()
        return ToolResult(success=True, output=now)
