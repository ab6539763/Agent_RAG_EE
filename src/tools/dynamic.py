"""Dynamically registered tools (e.g. webhook handlers)."""

from __future__ import annotations

import time
from typing import Any

import httpx

from src.tools.base import BaseTool, ToolContext, ToolResult


class WebhookTool(BaseTool):
    """Tool that delegates execution to an external HTTP webhook."""

    def __init__(
        self,
        *,
        name: str,
        description: str,
        parameters_schema: dict[str, Any],
        required_permissions: list[str] | None = None,
        handler_url: str = "",
    ) -> None:
        self._name = name
        self._description = description
        self._parameters_schema = parameters_schema
        self._required_permissions = required_permissions or []
        self._handler_url = handler_url

    @property
    def name(self) -> str:
        return self._name

    @property
    def description(self) -> str:
        return self._description

    @property
    def parameters_schema(self) -> dict[str, Any]:
        return self._parameters_schema

    @property
    def required_permissions(self) -> list[str]:
        return self._required_permissions

    async def execute(self, args: dict[str, Any], context: ToolContext) -> ToolResult:
        if not self._handler_url:
            return ToolResult(success=False, error="Webhook URL not configured")

        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    self._handler_url,
                    json={
                        "args": args,
                        "context": {
                            "tenant_id": context.tenant_id,
                            "session_id": context.session_id,
                            "run_id": context.run_id,
                            "user_id": context.user.user_id,
                        },
                    },
                )
                response.raise_for_status()
                output = response.text
        except Exception as exc:
            return ToolResult(
                success=False,
                error=str(exc),
                duration_ms=(time.perf_counter() - start) * 1000,
            )

        return ToolResult(
            success=True,
            output=output,
            duration_ms=(time.perf_counter() - start) * 1000,
        )
