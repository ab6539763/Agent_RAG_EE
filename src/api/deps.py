"""FastAPI dependency injection for routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from src.api.container import AppContainer
from src.core.config import Settings, get_settings
from src.core.exceptions import AuthenticationError
from src.core.security import AuthenticatedUser, DEV_USER_PERMISSIONS
from src.service.agent_service import AgentService
from src.service.rag_service import RAGService
from src.service.task_service import TaskService
from src.core.auth import DefaultPermissionChecker
from src.core.health import PlatformHealthChecker
from src.core.metrics import PrometheusMeter
from src.core.security import Authenticator
from src.tools.registry import ToolRegistry


SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_container(request: Request) -> AppContainer:
    """Return the application container from app state."""
    container: AppContainer | None = getattr(request.app.state, "container", None)
    if container is None:
        msg = "Application container is not initialized"
        raise RuntimeError(msg)
    return container


ContainerDep = Annotated[AppContainer, Depends(get_container)]


async def get_current_user(request: Request, container: ContainerDep) -> AuthenticatedUser:
    """Authenticate via API key / JWT; development mode allows open access."""
    settings = container.settings
    api_key = request.headers.get(settings.api_key_header)
    if api_key:
        return await container.authenticator.authenticate_api_key(api_key)

    authorization = request.headers.get("Authorization", "")
    if authorization.startswith("Bearer "):
        token = authorization[7:].strip()
        if token:
            return await container.authenticator.authenticate_jwt(token)

    if settings.is_development:
        return AuthenticatedUser(
            user_id="dev-local",
            tenant_id="default",
            permissions=list(DEV_USER_PERMISSIONS),
            auth_method="dev",
        )

    raise AuthenticationError("Missing or invalid authentication credentials")


CurrentUserDep = Annotated[AuthenticatedUser, Depends(get_current_user)]


def get_agent_service(container: ContainerDep) -> AgentService:
    return container.agent_service


def get_rag_service(container: ContainerDep) -> RAGService:
    return container.rag_service


def get_task_service(container: ContainerDep) -> TaskService:
    return container.task_service


def get_tool_registry(container: ContainerDep) -> ToolRegistry:
    return container.tool_registry


def get_authenticator(container: ContainerDep) -> Authenticator:
    return container.authenticator


def get_permission_checker(container: ContainerDep) -> DefaultPermissionChecker:
    return container.permission_checker


def get_health_checker(container: ContainerDep) -> PlatformHealthChecker:
    return container.health_checker


def get_meter(container: ContainerDep) -> PrometheusMeter:
    return container.meter


AgentServiceDep = Annotated[AgentService, Depends(get_agent_service)]
RAGServiceDep = Annotated[RAGService, Depends(get_rag_service)]
TaskServiceDep = Annotated[TaskService, Depends(get_task_service)]
ToolRegistryDep = Annotated[ToolRegistry, Depends(get_tool_registry)]
PermissionCheckerDep = Annotated[DefaultPermissionChecker, Depends(get_permission_checker)]
HealthCheckerDep = Annotated[PlatformHealthChecker, Depends(get_health_checker)]
MeterDep = Annotated[PrometheusMeter, Depends(get_meter)]
