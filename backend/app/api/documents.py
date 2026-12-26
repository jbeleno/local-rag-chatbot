"""Documents: upload, list, read and delete."""

from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app.api.dependencies import ServicesDep
from app.api.presenters import document_info
from app.api.schemas import (
    DeleteDocumentResponse,
    DocumentChunk,
    DocumentInfo,
    DocumentListResponse,
    DocumentTextResponse,
    DocumentUploadResponse,
    ErrorResponse,
)
from app.documents.library import DocumentSummary
from app.documents.validation import check_file, clean_filename, too_large
from app.services import Services

router = APIRouter(prefix="/api/documents", tags=["Documents"])

_MEDIA_TYPES = {"pdf": "application/pdf", "txt": "text/plain", "md": "text/plain"}


# Plain functions, not coroutines: FastAPI runs them in threads and the rest keeps answering
@router.post(
    "/upload",
    status_code=201,
    responses={400: {"model": ErrorResponse}, 413: {"model": ErrorResponse}},
)
def upload_document(
    services: ServicesDep, file: Annotated[UploadFile, File()]
) -> DocumentUploadResponse:
    """Store a PDF, DOCX, Markdown or TXT and index it in the background.

    A file with the name of an existing document becomes its next version.
    """
    limit = services.settings.max_upload_bytes
    if file.size is not None and file.size > limit:
        raise too_large(limit)
    filename = clean_filename(file.filename)
    data = file.file.read(limit + 1)
    check_file(filename, data, limit)
    added = services.library.add(filename, data)
    if added.needs_indexing:
        services.indexer.enqueue(added.version_id)
    return DocumentUploadResponse(
        status="processing" if added.needs_indexing else "unchanged",
        document_id=added.document_id,
        filename=filename,
        version=added.version,
        chunks_created=0,
        message="Document received. Processing continues in the background."
        if added.needs_indexing
        else "This document was already there with the same content.",
    )


@router.get("/list")
def list_documents(services: ServicesDep) -> DocumentListResponse:
    documents = [_info(services, d) for d in services.library.summaries()]
    return DocumentListResponse(documents=documents, total=len(documents))


@router.get("/{document_id}", responses={404: {"model": ErrorResponse}})
def get_document(services: ServicesDep, document_id: str) -> DocumentInfo:
    document = services.library.get(document_id)
    if document is None:
        raise _not_found(document_id)
    return _info(services, document)


@router.get("/{document_id}/text", responses={404: {"model": ErrorResponse}})
def read_document(
    services: ServicesDep, document_id: str, version: int | None = None
) -> DocumentTextResponse:
    """The indexed text, by default of the version that answers the questions."""
    document = services.library.get(document_id)
    found = services.library.chunks(document_id, version)
    if document is None or found is None:
        raise _not_found(document_id)
    number, chunks = found
    return DocumentTextResponse(
        document_id=document_id,
        filename=document.filename,
        version=number,
        chunks=[DocumentChunk.model_validate(c, from_attributes=True) for c in chunks],
    )


@router.get(
    "/{document_id}/file",
    response_class=FileResponse,
    responses={404: {"model": ErrorResponse}},
)
def download_document(
    services: ServicesDep, document_id: str, version: int | None = None
) -> FileResponse:
    """The original file. Only the formats a browser can show safely are opened inline."""
    found = services.library.original(document_id, version)
    if found is None:
        raise _not_found(document_id)
    path, filename = found
    media_type = _MEDIA_TYPES.get(path.suffix[1:])
    return FileResponse(
        path,
        filename=filename,
        media_type=media_type or "application/octet-stream",
        content_disposition_type="inline" if media_type else "attachment",
    )


@router.delete("/{document_id}", responses={404: {"model": ErrorResponse}})
def delete_document(services: ServicesDep, document_id: str) -> DeleteDocumentResponse:
    """Delete the document with all its versions, passages and files."""
    removed = services.library.delete(document_id)
    if removed is None:
        raise _not_found(document_id)
    return DeleteDocumentResponse(
        status="success",
        document_id=document_id,
        message=f"Document deleted successfully. {removed} chunks deleted.",
    )


def _info(services: Services, document: DocumentSummary) -> DocumentInfo:
    return document_info(document, services.indexer.progress(document.latest_version_id))


def _not_found(document_id: str) -> HTTPException:
    return HTTPException(404, f"Document with ID {document_id} not found")
