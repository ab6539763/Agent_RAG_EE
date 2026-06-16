"""Shared dependencies passed to LangGraph node execution."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from src.agents.state import AgentRunConfig
from src.core.auth import DefaultPermissionChecker
from src.core.prompt_guard import DefaultPromptGuard
from src.llm.provider import LLMProvider
from src.tools.registry import ToolRegistry


@dataclass
class GraphRuntime:
    """Runtime dependencies injected into agent graph nodes."""

    llm: LLMProvider
    tool_registry: ToolRegistry
    permission_checker: DefaultPermissionChecker
    prompt_guard: DefaultPromptGuard
    run_config: AgentRunConfig
    user_permissions: list[str] = field(default_factory=list)
    event_sink: list[Any] = field(default_factory=list)

    @property
    def tenant_id(self) -> str:
        return self.run_config.tenant_id

    @property
    def session_id(self) -> str:
        return self.run_config.session_id

    @property
    def user_id(self) -> str:
        return self.run_config.user_id
