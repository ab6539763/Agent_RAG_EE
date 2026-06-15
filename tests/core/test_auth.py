"""Tests for authentication and authorization."""

from __future__ import annotations

import pytest

from src.core.auth import DefaultPermissionChecker, JWTAuthenticator
from src.core.exceptions import AuthenticationError, AuthorizationError
from src.core.security import AuthenticatedUser, TokenPayload


@pytest.mark.asyncio
async def test_authenticate_valid_api_key(settings) -> None:
    """Valid API key should return authenticated user."""
    auth = JWTAuthenticator(settings)
    user = await auth.authenticate_api_key("test-api-key")
    assert user.auth_method == "api_key"
    assert "agent:run" in user.permissions


@pytest.mark.asyncio
async def test_authenticate_invalid_api_key(settings) -> None:
    """Invalid API key should raise AuthenticationError."""
    auth = JWTAuthenticator(settings)
    with pytest.raises(AuthenticationError):
        await auth.authenticate_api_key("wrong-key")


@pytest.mark.asyncio
async def test_jwt_roundtrip(settings) -> None:
    """JWT create and authenticate should roundtrip."""
    auth = JWTAuthenticator(settings)
    token = auth.create_access_token(
        TokenPayload(sub="user-1", tenant_id="tenant-1", permissions=["agent:run"]),
    )
    user = await auth.authenticate_jwt(token)
    assert user.user_id == "user-1"
    assert user.tenant_id == "tenant-1"
    assert user.auth_method == "jwt"


def test_permission_checker_wildcard() -> None:
    """Admin wildcard should grant all permissions."""
    checker = DefaultPermissionChecker()
    user = AuthenticatedUser(
        user_id="admin",
        tenant_id="t1",
        permissions=["*"],
        auth_method="jwt",
    )
    assert checker.has_permission(user, "anything:here")


def test_permission_checker_denied() -> None:
    """Missing permission should raise AuthorizationError."""
    checker = DefaultPermissionChecker()
    user = AuthenticatedUser(
        user_id="u1",
        tenant_id="t1",
        permissions=["rag:read"],
        auth_method="jwt",
    )
    with pytest.raises(AuthorizationError):
        checker.require_permission(user, "agent:run")
