"""Database session factory and repository base interfaces."""

from __future__ import annotations

from abc import ABC, abstractmethod
from contextlib import AbstractAsyncContextManager
from typing import Any, Generic, Protocol, TypeVar, runtime_checkable
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

T = TypeVar("T", bound=BaseModel)


class PaginationParams(BaseModel):
    """Standard pagination parameters."""

    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)


class PaginatedResult(BaseModel, Generic[T]):
    """Paginated query result wrapper."""

    items: list[T]
    total: int
    offset: int
    limit: int


@runtime_checkable
class DatabaseSessionFactory(Protocol):
    """Protocol for creating async database sessions."""

    def session(self) -> AbstractAsyncContextManager[AsyncSession]:
        """Yield an async SQLAlchemy session with automatic commit/rollback."""
        ...

    async def dispose(self) -> None:
        """Close the connection pool and release resources."""
        ...


class BaseRepository(ABC, Generic[T]):
    """Abstract base repository providing common CRUD operations.

    Concrete repositories in the infrastructure layer implement
    these methods against SQLAlchemy models.
    """

    @abstractmethod
    async def get_by_id(self, session: AsyncSession, entity_id: UUID) -> T | None:
        """Retrieve a single entity by its primary key."""
        ...

    @abstractmethod
    async def create(self, session: AsyncSession, entity: T) -> T:
        """Persist a new entity and return it with generated fields."""
        ...

    @abstractmethod
    async def update(self, session: AsyncSession, entity_id: UUID, data: dict[str, Any]) -> T:
        """Update an existing entity by ID."""
        ...

    @abstractmethod
    async def delete(self, session: AsyncSession, entity_id: UUID) -> bool:
        """Delete an entity by ID. Returns True if deleted."""
        ...

    @abstractmethod
    async def list(
        self,
        session: AsyncSession,
        *,
        pagination: PaginationParams,
        filters: dict[str, Any] | None = None,
    ) -> PaginatedResult[T]:
        """List entities with pagination and optional filters."""
        ...
