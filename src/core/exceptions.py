"""Custom exception hierarchy for the Agent Platform."""

from __future__ import annotations

from enum import StrEnum
from typing import Any


class ErrorCode(StrEnum):
    """Machine-readable error codes returned in API responses."""

    # General
    INTERNAL_ERROR = "INTERNAL_ERROR"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    NOT_FOUND = "NOT_FOUND"
    CONFLICT = "CONFLICT"

    # Auth
    UNAUTHORIZED = "UNAUTHORIZED"
    FORBIDDEN = "FORBIDDEN"
    INVALID_API_KEY = "INVALID_API_KEY"
    INVALID_TOKEN = "INVALID_TOKEN"

    # LLM
    LLM_ERROR = "LLM_ERROR"
    LLM_TIMEOUT = "LLM_TIMEOUT"
    LLM_RATE_LIMITED = "LLM_RATE_LIMITED"
    LLM_CIRCUIT_OPEN = "LLM_CIRCUIT_OPEN"

    # Agent
    AGENT_MAX_ITERATIONS = "AGENT_MAX_ITERATIONS"
    AGENT_EXECUTION_ERROR = "AGENT_EXECUTION_ERROR"

    # Tool
    TOOL_NOT_FOUND = "TOOL_NOT_FOUND"
    TOOL_EXECUTION_ERROR = "TOOL_EXECUTION_ERROR"
    TOOL_PERMISSION_DENIED = "TOOL_PERMISSION_DENIED"

    # Memory
    MEMORY_ERROR = "MEMORY_ERROR"
    SESSION_NOT_FOUND = "SESSION_NOT_FOUND"

    # RAG
    RAG_ERROR = "RAG_ERROR"
    DOCUMENT_NOT_FOUND = "DOCUMENT_NOT_FOUND"

    # Task
    TASK_NOT_FOUND = "TASK_NOT_FOUND"
    TASK_ALREADY_COMPLETED = "TASK_ALREADY_COMPLETED"
    TASK_APPROVAL_REQUIRED = "TASK_APPROVAL_REQUIRED"


class AgentPlatformError(Exception):
    """Base exception for all platform errors.

    Attributes:
        code: Machine-readable error code.
        message: Human-readable error message.
        details: Optional structured context for debugging.
        status_code: Suggested HTTP status code for API responses.
    """

    code: ErrorCode = ErrorCode.INTERNAL_ERROR
    status_code: int = 500

    def __init__(
        self,
        message: str,
        *,
        code: ErrorCode | None = None,
        details: dict[str, Any] | None = None,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        self.details = details or {}
        if status_code is not None:
            self.status_code = status_code

    def to_dict(self) -> dict[str, Any]:
        """Serialize the error for JSON API responses."""
        result: dict[str, Any] = {
            "code": self.code.value,
            "message": self.message,
        }
        if self.details:
            result["details"] = self.details
        return result


# --- Authentication & Authorization ---


class AuthenticationError(AgentPlatformError):
    """Raised when authentication fails."""

    code = ErrorCode.UNAUTHORIZED
    status_code = 401


class ValidationError(AgentPlatformError):
    """Raised when input validation fails at the service layer."""

    code = ErrorCode.VALIDATION_ERROR
    status_code = 422


class NotFoundError(AgentPlatformError):
    """Raised when a requested resource is not found."""

    code = ErrorCode.NOT_FOUND
    status_code = 404


class AuthorizationError(AgentPlatformError):
    """Raised when the user lacks required permissions."""

    code = ErrorCode.FORBIDDEN
    status_code = 403


# --- LLM ---


class LLMError(AgentPlatformError):
    """Raised when an LLM provider returns an error."""

    code = ErrorCode.LLM_ERROR
    status_code = 502


class LLMTimeoutError(LLMError):
    """Raised when an LLM request times out."""

    code = ErrorCode.LLM_TIMEOUT
    status_code = 504


class LLMRateLimitError(LLMError):
    """Raised when an LLM provider rate-limits the request."""

    code = ErrorCode.LLM_RATE_LIMITED
    status_code = 429


class CircuitBreakerOpenError(LLMError):
    """Raised when the circuit breaker is open for a given provider."""

    code = ErrorCode.LLM_CIRCUIT_OPEN
    status_code = 503


# --- Agent ---


class AgentError(AgentPlatformError):
    """Raised when agent execution fails."""

    code = ErrorCode.AGENT_EXECUTION_ERROR
    status_code = 500


class AgentMaxIterationsError(AgentError):
    """Raised when the agent exceeds its maximum iteration count."""

    code = ErrorCode.AGENT_MAX_ITERATIONS
    status_code = 422


# --- Tool ---


class ToolError(AgentPlatformError):
    """Base exception for tool-related errors."""

    code = ErrorCode.TOOL_EXECUTION_ERROR
    status_code = 500


class ToolNotFoundError(ToolError):
    """Raised when a requested tool is not registered."""

    code = ErrorCode.TOOL_NOT_FOUND
    status_code = 404


class ToolPermissionError(ToolError):
    """Raised when the caller lacks permission to use a tool."""

    code = ErrorCode.TOOL_PERMISSION_DENIED
    status_code = 403


# --- Memory ---


class MemoryError(AgentPlatformError):
    """Raised when a memory operation fails."""

    code = ErrorCode.MEMORY_ERROR
    status_code = 500


class SessionNotFoundError(MemoryError):
    """Raised when a session ID does not exist."""

    code = ErrorCode.SESSION_NOT_FOUND
    status_code = 404


# --- RAG ---


class RAGError(AgentPlatformError):
    """Raised when a RAG pipeline operation fails."""

    code = ErrorCode.RAG_ERROR
    status_code = 500


class DocumentNotFoundError(RAGError):
    """Raised when a document ID does not exist."""

    code = ErrorCode.DOCUMENT_NOT_FOUND
    status_code = 404


# --- Task ---


class TaskError(AgentPlatformError):
    """Raised when a background task operation fails."""

    code = ErrorCode.INTERNAL_ERROR
    status_code = 500


class TaskNotFoundError(TaskError):
    """Raised when a task ID does not exist."""

    code = ErrorCode.TASK_NOT_FOUND
    status_code = 404


class TaskApprovalRequiredError(TaskError):
    """Raised when an action requires pending human approval."""

    code = ErrorCode.TASK_APPROVAL_REQUIRED
    status_code = 409


class ConflictError(AgentPlatformError):
    """Raised when a resource conflict occurs."""

    code = ErrorCode.CONFLICT
    status_code = 409
