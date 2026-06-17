"""Security interfaces: authentication, authorization, and prompt injection protection."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, Field


class TokenPayload(BaseModel):
    """Decoded JWT token payload."""

    sub: str = Field(description="Subject (user ID)")
    tenant_id: str = Field(description="Tenant identifier for multi-tenancy")
    permissions: list[str] = Field(default_factory=list)
    exp: int | None = None


class AuthenticatedUser(BaseModel):
    """Represents an authenticated caller, from either API Key or JWT."""

    user_id: str
    tenant_id: str
    permissions: list[str] = Field(default_factory=list)
    auth_method: str = Field(description="api_key, jwt, or dev")


DEV_USER_PERMISSIONS = (
    "admin",
    "platform:access",
    "agent:run",
    "rag:read",
    "rag:write",
    "tools:use",
)


@runtime_checkable
class Authenticator(Protocol):
    """Protocol for authentication providers."""

    async def authenticate_api_key(self, api_key: str) -> AuthenticatedUser:
        """Validate an API key and return the associated user context.

        Raises:
            AuthenticationError: If the API key is invalid.
        """
        ...

    async def authenticate_jwt(self, token: str) -> AuthenticatedUser:
        """Validate a JWT token and return the decoded user context.

        Raises:
            AuthenticationError: If the token is invalid or expired.
        """
        ...

    def create_access_token(self, payload: TokenPayload) -> str:
        """Create a signed JWT access token."""
        ...


@runtime_checkable
class PermissionChecker(Protocol):
    """Protocol for checking user permissions against required scopes."""

    def has_permission(self, user: AuthenticatedUser, required: str) -> bool:
        """Return True if the user has the required permission."""
        ...

    def require_permission(self, user: AuthenticatedUser, required: str) -> None:
        """Raise AuthorizationError if the user lacks the required permission."""
        ...


class PromptGuardResult(BaseModel):
    """Result of prompt injection detection."""

    is_safe: bool
    risk_score: float = Field(ge=0.0, le=1.0, description="0=safe, 1=definitely injection")
    detected_patterns: list[str] = Field(default_factory=list)
    sanitized_input: str | None = Field(
        default=None,
        description="Sanitized input if modifications were applied",
    )


class PromptGuard(ABC):
    """Abstract base for prompt injection detection and input sanitization."""

    @abstractmethod
    def check(self, user_input: str) -> PromptGuardResult:
        """Analyze user input for prompt injection patterns.

        Args:
            user_input: Raw user message text.

        Returns:
            PromptGuardResult with safety assessment.
        """
        ...

    @abstractmethod
    def wrap_user_input(self, user_input: str) -> str:
        """Wrap user input with delimiters to separate from system prompt.

        Uses XML-style tags to create a clear boundary between
        trusted system instructions and untrusted user content.
        """
        ...

    @abstractmethod
    def wrap_tool_output(self, tool_name: str, output: str) -> str:
        """Wrap tool output as untrusted content for the LLM context."""
        ...


class SensitiveDataMasker(ABC):
    """Abstract base for redacting sensitive data from log messages."""

    @abstractmethod
    def mask(self, data: Any) -> Any:
        """Recursively mask sensitive fields in a data structure.

        Targets: API keys, JWTs, passwords, emails, phone numbers, ID cards.
        """
        ...
