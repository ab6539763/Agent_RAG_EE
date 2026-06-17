"""Authentication and authorization implementations."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from jose import JWTError, jwt

from src.core.config import Settings
from src.core.exceptions import AuthenticationError, AuthorizationError
from src.core.security import AuthenticatedUser, PermissionChecker, TokenPayload


class JWTAuthenticator:
    """API Key and JWT authentication backed by application settings."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def authenticate_api_key(self, api_key: str) -> AuthenticatedUser:
        """Validate an API key against the configured allowlist."""
        if api_key not in self._settings.allowed_api_keys:
            raise AuthenticationError("Invalid API key")
        return AuthenticatedUser(
            user_id=f"apikey:{api_key[:8]}",
            tenant_id="default",
            permissions=["agent:run", "rag:read", "rag:write", "tools:use", "platform:access", "admin"],
            auth_method="api_key",
        )

    async def authenticate_jwt(self, token: str) -> AuthenticatedUser:
        """Decode and validate a JWT access token."""
        try:
            payload = jwt.decode(
                token,
                self._settings.secret_key,
                algorithms=[self._settings.jwt_algorithm],
            )
        except JWTError as exc:
            raise AuthenticationError("Invalid or expired token") from exc

        sub = payload.get("sub")
        tenant_id = payload.get("tenant_id")
        if not sub or not tenant_id:
            raise AuthenticationError("Token missing required claims")

        permissions = payload.get("permissions", [])
        if not isinstance(permissions, list):
            permissions = []

        return AuthenticatedUser(
            user_id=str(sub),
            tenant_id=str(tenant_id),
            permissions=[str(p) for p in permissions],
            auth_method="jwt",
        )

    def create_access_token(self, payload: TokenPayload) -> str:
        """Create a signed JWT access token with expiration."""
        expire = datetime.now(UTC) + timedelta(minutes=self._settings.jwt_expire_minutes)
        claims = payload.model_dump(exclude_none=True)
        claims["exp"] = int(expire.timestamp())
        return jwt.encode(
            claims,
            self._settings.secret_key,
            algorithm=self._settings.jwt_algorithm,
        )


class DefaultPermissionChecker:
    """Permission checker supporting wildcard admin access."""

    def has_permission(self, user: AuthenticatedUser, required: str) -> bool:
        """Return True if user has the required permission or admin wildcard."""
        if "*" in user.permissions or "admin" in user.permissions:
            return True
        if required in user.permissions:
            return True
        # namespace wildcard, e.g. "agent:*" covers "agent:run"
        namespace = required.split(":", 1)[0] if ":" in required else required
        return f"{namespace}:*" in user.permissions

    def require_permission(self, user: AuthenticatedUser, required: str) -> None:
        """Raise AuthorizationError if permission is missing."""
        if not self.has_permission(user, required):
            raise AuthorizationError(
                f"Permission denied: {required}",
                details={"required": required, "user_id": user.user_id},
            )
