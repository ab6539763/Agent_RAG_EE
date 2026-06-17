"""API test fixtures with mocked services."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from src.agents.events import AgentEvent
from src.agents.state import AgentRunResult
from src.api.container import AppContainer
from src.api.main import create_app
from src.api.schemas.agent import TaskResponse
from src.api.schemas.rag import DocumentResponse, SearchResponse
from src.core.auth import DefaultPermissionChecker, JWTAuthenticator
from src.core.config import Settings
from src.core.health import PlatformHealthChecker
from src.core.metrics import PrometheusMeter
from src.infrastructure.queue import TaskStatus
from src.llm.models import Message, MessageRole, TokenUsage
from src.rag.models import DocumentStatus
from src.platform.service import PlatformConsoleService
from src.service.container import ServiceContainer


@dataclass
class TestAppContainer(AppContainer):
    """App container with no-op lifecycle for API tests."""

    async def startup(self) -> None:
        return None

    async def shutdown(self) -> None:
        return None


@pytest.fixture
def mock_agent_service() -> AsyncMock:
    """Mock agent service with stream and run responses."""
    service = AsyncMock()
    run_id = uuid4()

    async def stream(*_args, **_kwargs) -> AsyncIterator[AgentEvent]:
        yield AgentEvent.run_started(run_id, "react")
        yield AgentEvent.token(run_id, "Hello from agent")
        yield AgentEvent.run_completed(run_id, TokenUsage(), 10.0)

    service.stream = stream
    service.run = AsyncMock(
        return_value=AgentRunResult(
            run_id=run_id,
            session_id="sess_test",
            answer="Hello from agent",
            messages=[Message(role=MessageRole.ASSISTANT, content="Hello from agent")],
            tool_results=[],
            iterations=1,
            token_usage={"input_tokens": 5, "output_tokens": 3},
            duration_ms=10.0,
        ),
    )
    service.build_run_config = MagicMock()
    return service


@pytest.fixture
def mock_rag_service() -> AsyncMock:
    """Mock RAG service."""
    service = AsyncMock()
    doc_id = uuid4()
    from datetime import UTC, datetime

    now = datetime.now(UTC)
    service.upload_document = AsyncMock(
        return_value=DocumentResponse(
            id=doc_id,
            filename="test.txt",
            content_type="text/plain",
            size_bytes=12,
            status=DocumentStatus.INDEXED,
            chunk_count=1,
            created_at=now,
        ),
    )
    service.search = AsyncMock(return_value=SearchResponse(query="test", chunks=[]))
    service.list_documents = AsyncMock(return_value=[])
    return service


@pytest.fixture
def mock_task_service() -> AsyncMock:
    """Mock task service."""
    from datetime import UTC, datetime

    service = AsyncMock()
    now = datetime.now(UTC)
    task_id = uuid4()
    service.submit = AsyncMock(
        return_value=TaskResponse(
            id=task_id,
            task_type="agent_run",
            status=TaskStatus.PENDING,
            retry_count=0,
            created_at=now,
            updated_at=now,
        ),
    )
    service.get_status = AsyncMock(
        return_value=TaskResponse(
            id=task_id,
            task_type="agent_run",
            status=TaskStatus.PENDING,
            retry_count=0,
            created_at=now,
            updated_at=now,
        ),
    )
    return service


@pytest.fixture
def test_container(
    settings: Settings,
    mock_agent_service: AsyncMock,
    mock_rag_service: AsyncMock,
    mock_task_service: AsyncMock,
) -> TestAppContainer:
    """Build a test application container."""
    infra = MagicMock()
    infra.settings = settings
    infra.authenticator = JWTAuthenticator(settings)
    infra.permission_checker = DefaultPermissionChecker()
    infra.health_checker = PlatformHealthChecker()
    infra.meter = PrometheusMeter()
    infra.tool_registry = MagicMock()
    infra.tool_registry.list_tools = MagicMock(return_value=[])
    infra.tool_registry.get = MagicMock(return_value=None)
    infra.tool_registry.register = MagicMock()

    services = ServiceContainer(
        agent_service=mock_agent_service,
        rag_service=mock_rag_service,
        task_service=mock_task_service,
    )

    platform_service = PlatformConsoleService(
        settings=settings,
        health_checker=infra.health_checker,
    )

    container = TestAppContainer(
        infra=infra,
        services=services,
        platform_service=platform_service,
    )
    return container


@pytest.fixture
async def client(settings: Settings, test_container: TestAppContainer) -> AsyncIterator[AsyncClient]:
    """HTTP client for API integration tests."""
    app = create_app(settings=settings, container=test_container)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client


@pytest.fixture
async def production_client(test_container):
    """HTTP client with production auth enforced (no dev auto-login)."""
    from httpx import ASGITransport

    from src.core.config import AppEnv, Settings

    original = test_container.infra.settings
    prod_settings = Settings(
        **{
            **original.model_dump(),
            "app_env": AppEnv.PRODUCTION,
            "allowed_api_keys": original.allowed_api_keys or ["test-api-key"],
        },
    )
    test_container.infra.settings = prod_settings

    app = create_app(settings=prod_settings, container=test_container)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client

    test_container.infra.settings = original


@pytest.fixture
def auth_headers() -> dict[str, str]:
    """API key auth headers for tests."""
    return {"X-API-Key": "test-api-key"}
