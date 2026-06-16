"""Built-in tools package."""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.tools.builtin.calculator import CalculatorTool
from src.tools.builtin.datetime_tool import CurrentTimeTool
from src.tools.builtin.echo import EchoTool

if TYPE_CHECKING:
    from src.tools.registry_impl import DefaultToolRegistry

__all__ = ["CalculatorTool", "CurrentTimeTool", "EchoTool", "register_builtin_tools"]


def register_builtin_tools(registry: DefaultToolRegistry) -> None:
    """Register all built-in tools with the given registry."""
    tools = [CalculatorTool(), CurrentTimeTool(), EchoTool()]
    for tool in tools:
        if registry.get(tool.name) is None:
            registry.register(tool)
