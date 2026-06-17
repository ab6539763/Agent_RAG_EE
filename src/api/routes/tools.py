"""Tool management API routes."""

from __future__ import annotations

from fastapi import APIRouter, status

from src.api.deps import CurrentUserDep, PermissionCheckerDep, ToolRegistryDep
from src.api.schemas.tool import ToolListResponse, ToolRegisterRequest, ToolResponse
from src.core.exceptions import ConflictError

router = APIRouter(prefix="/tools", tags=["tools"])


@router.get("", response_model=ToolListResponse)
async def list_tools(
    user: CurrentUserDep,
    tool_registry: ToolRegistryDep,
    permissions: PermissionCheckerDep,
) -> ToolListResponse:
    """List tools available to the current user."""
    permissions.require_permission(user, "tools:use")
    tools = tool_registry.list_tools(tenant_id=user.tenant_id, permissions=user.permissions)
    responses = [
        ToolResponse(
            name=tool.name,
            description=tool.description,
            parameters_schema=tool.parameters_schema,
            required_permissions=tool.required_permissions,
        )
        for tool in tools
    ]
    return ToolListResponse(tools=responses, total=len(responses))


@router.post("", response_model=ToolResponse, status_code=status.HTTP_201_CREATED)
async def register_tool(
    request: ToolRegisterRequest,
    user: CurrentUserDep,
    tool_registry: ToolRegistryDep,
    permissions: PermissionCheckerDep,
) -> ToolResponse:
    """Register a dynamic tool (admin only)."""
    permissions.require_permission(user, "admin")
    if tool_registry.get(request.name) is not None:
        raise ConflictError(f"Tool '{request.name}' already exists")

    from src.tools.dynamic import WebhookTool

    tool = WebhookTool(
        name=request.name,
        description=request.description,
        parameters_schema=request.parameters_schema,
        required_permissions=request.required_permissions,
        handler_url=request.handler_url or "",
    )
    tool_registry.register(tool)
    return ToolResponse(
        name=tool.name,
        description=tool.description,
        parameters_schema=tool.parameters_schema,
        required_permissions=tool.required_permissions,
    )
