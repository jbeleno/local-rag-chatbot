"""Domain objects to API schemas."""

from collections.abc import Sequence

from app.answering.citations import Citation
from app.answering.service import Answer, Sources
from app.api.schemas import (
    ChunkInfo,
    CitationInfo,
    DocumentInfo,
    MessageInfo,
    SourcesEvent,
    WebResultInfo,
)
from app.db.models import Citation as CitationRow
from app.db.models import Message
from app.documents.library import DocumentSummary
from app.retrieval.store import Passage


def chunk_info(number: int, passage: Passage) -> ChunkInfo:
    return ChunkInfo(
        number=number,
        content=passage.text,
        score=round(passage.relevance, 4),
        metadata={
            "chunk_id": passage.chunk_id,
            "document_id": passage.document_id,
            "filename": passage.filename,
            "version": passage.version,
            "section": passage.section,
            "page": passage.page,
        },
    )


def sources_event(sources: Sources) -> SourcesEvent:
    first_web = len(sources.passages) + 1
    return SourcesEvent(
        relevant_chunks=[chunk_info(n, p) for n, p in enumerate(sources.passages, 1)],
        web_results=[
            WebResultInfo(number=n, title=r.title, snippet=r.snippet, url=r.url)
            for n, r in enumerate(sources.web_results, first_web)
        ],
    )


def citation_info(citation: Citation) -> CitationInfo:
    passage = citation.passage
    return CitationInfo(
        number=citation.number,
        chunk_id=passage.chunk_id,
        document_id=passage.document_id,
        filename=passage.filename,
        version=passage.version,
        section=passage.section,
        page=passage.page,
        quote=passage.text[citation.start : citation.end],
    )


def saved_citation_info(row: CitationRow) -> CitationInfo:
    chunk = row.chunk
    if chunk is None:
        return CitationInfo(number=row.number, chunk_id=None)
    version = chunk.version
    return CitationInfo(
        number=row.number,
        chunk_id=chunk.id,
        document_id=version.document_id,
        filename=version.document.filename,
        version=version.number,
        section=chunk.section,
        page=chunk.page,
        quote=chunk.text[row.quote_start : row.quote_end],
    )


def message_info(message: Message) -> MessageInfo:
    return MessageInfo.model_validate(
        {
            "role": message.role,
            "content": message.content,
            "created_at": message.created_at,
            "status": message.status,
            "citations": [saved_citation_info(row) for row in message.citations],
            "metadata": message.details,
        }
    )


def document_ids(answer: Answer) -> list[str]:
    """Documents behind the answer: the cited ones or, without citations, the ones read."""
    passages: Sequence[Passage] = [c.passage for c in answer.citations] or answer.sources.passages
    return list(dict.fromkeys(p.document_id for p in passages)) if answer.found else []


def document_info(document: DocumentSummary, progress: float) -> DocumentInfo:
    return DocumentInfo.model_validate(
        {
            "id": document.id,
            "filename": document.filename,
            "uploaded_at": document.uploaded_at,
            "chunks_count": document.chunk_count,
            "file_size": document.size_bytes,
            "version": document.version,
            "pages": document.pages,
            "status": document.status,
            "error": document.error,
            "progress": 1.0 if document.status == "ready" else round(progress, 2),
        }
    )
