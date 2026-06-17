"""RAG document and search API routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, File, Form, UploadFile, status

from src.api.deps import CurrentUserDep, PermissionCheckerDep, RAGServiceDep
from src.api.schemas.common import PaginatedResponse
from src.api.schemas.rag import DocumentResponse, SearchRequest, SearchResponse

router = APIRouter(prefix="/rag", tags=["rag"])


@router.post("/documents", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    user: CurrentUserDep,
    rag_service: RAGServiceDep,
    permissions: PermissionCheckerDep,
    file: UploadFile = File(...),
    metadata: str | None = Form(default=None),
) -> DocumentResponse:
    """Upload and ingest a document into the RAG index."""
    permissions.require_permission(user, "rag:write")
    import json

    parsed_metadata: dict[str, object] | None = None
    if metadata:
        parsed_metadata = json.loads(metadata)

    content = await file.read()
    return await rag_service.upload_document(
        content,
        file.filename or "upload",
        file.content_type or "application/octet-stream",
        user.tenant_id,
        parsed_metadata,
    )


@router.post("/search", response_model=SearchResponse)
async def search(
    request: SearchRequest,
    user: CurrentUserDep,
    rag_service: RAGServiceDep,
    permissions: PermissionCheckerDep,
) -> SearchResponse:
    """Search the RAG index."""
    permissions.require_permission(user, "rag:read")
    return await rag_service.search(request, user.tenant_id)


@router.get("/documents/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: UUID,
    user: CurrentUserDep,
    rag_service: RAGServiceDep,
    permissions: PermissionCheckerDep,
) -> DocumentResponse:
    """Get document metadata by ID."""
    permissions.require_permission(user, "rag:read")
    return await rag_service.get_document(document_id, user.tenant_id)


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: UUID,
    user: CurrentUserDep,
    rag_service: RAGServiceDep,
    permissions: PermissionCheckerDep,
) -> None:
    """Delete a document and its index."""
    permissions.require_permission(user, "rag:write")
    await rag_service.delete_document(document_id, user.tenant_id)


@router.get("/documents", response_model=PaginatedResponse[DocumentResponse])
async def list_documents(
    user: CurrentUserDep,
    rag_service: RAGServiceDep,
    permissions: PermissionCheckerDep,
    offset: int = 0,
    limit: int = 20,
) -> PaginatedResponse[DocumentResponse]:
    """List documents for the current tenant."""
    permissions.require_permission(user, "rag:read")
    items = await rag_service.list_documents(user.tenant_id, offset=offset, limit=limit)
    return PaginatedResponse(items=items, total=len(items), offset=offset, limit=limit)
