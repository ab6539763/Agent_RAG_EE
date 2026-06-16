"""Built-in echo tool for testing and debugging."""

from __future__ import annotations

from typing import Any

from src.tools.base import BaseTool, ToolContext, ToolResult


class EchoTool(BaseTool):
    """Echo back the input text."""

    @property
    def name(self) -> str:
        return "echo"

    @property
    def description(self) -> str:
        return "Echo back the provided text. Useful for testing tool calling."

    @property
    def parameters_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "text": {
                    "type": "string",
                    "description": "Text to echo back",
                },
            },
            "required": ["text"],
        }

    @property
    def required_permissions(self) -> list[str]:
        return ["tools:use"]

    async def execute(self, args: dict[str, Any], context: ToolContext) -> ToolResult:
        """Echo the input text."""
        del context
        text = str(args.get("text", ""))
        return ToolResult(success=True, output=text)
