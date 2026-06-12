"""Tool management API schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ToolRegisterRequest(BaseModel):
    """Request to register a dynamic tool (for admin API)."""

    name: str = Field(min_length=1, max_length=64, pattern="^[a-z_][a-z0-9_]*$")
    description: str = Field(min_length=1, max_length=500)
    parameters_schema: dict[str, Any]
    required_permissions: list[str] = Field(default_factory=list)
    handler_url: str | None = Field(
        default=None,
        description="Webhook URL for external tool execution",
    )


class ToolResponse(BaseModel):
    """Tool metadata response."""

    name: str
    description: str
    parameters_schema: dict[str, Any]
    required_permissions: list[str] = Field(default_factory=list)


class ToolListResponse(BaseModel):
    """List of available tools."""

    tools: list[ToolResponse]
    total: int
