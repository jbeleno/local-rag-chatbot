"""What the API receives and returns."""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, Field, StringConstraints

MAX_QUESTION = 5000

# PostgreSQL does not store the null character
Question = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUESTION),
    BeforeValidator(lambda v: v.replace("\0", "") if isinstance(v, str) else v),
]
SessionId = Annotated[
    str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]+$", min_length=1, max_length=200)
]
# An unknown mode answers from the documents, the option that sends nothing outside
Mode = Annotated[
    Literal["docs", "hybrid"], BeforeValidator(lambda v: v if v == "hybrid" else "docs")
]


ProviderId = Annotated[str, StringConstraints(pattern=r"^[a-z]{1,40}$")]
ModelId = Annotated[str, StringConstraints(pattern=r"^[!-~]{1,200}$")]


class QueryRequest(BaseModel):
    query: Question
    provider: ProviderId | None = Field(
        default=None, description="Who writes the answer. By default, the model of the settings"
    )
    model: ModelId | None = Field(default=None, description="By default, the usual of the provider")


class ChatMessageRequest(QueryRequest):
    session_id: SessionId
    mode: Mode = "docs"


class ChunkInfo(BaseModel):
    """A passage the model read. ``number`` is the one used by the ``[n]`` marks."""

    number: int
    content: str
    score: float = Field(description="Relevance from 0 to 1; higher is better")
    metadata: dict[str, Any]


class CitationInfo(BaseModel):
    """Where the documents say it. ``chunk_id`` is null if the document was deleted."""

    number: int
    chunk_id: int | None
    document_id: str | None = None
    filename: str | None = None
    version: int | None = None
    section: str = ""
    page: int | None = None
    quote: str = ""


class WebResultInfo(BaseModel):
    number: int
    title: str
    snippet: str
    url: str


class ResponderInfo(BaseModel):
    """Who wrote an answer."""

    provider: str
    name: str
    model: str
    sends_to: str | None = Field(
        description="Who received the question and the passages; null if they stayed here"
    )


class UsageInfo(BaseModel):
    """What the provider says that an answer spent."""

    input_tokens: int | None
    output_tokens: int | None
    cost: float | None = Field(description="In credits of the provider, if it returns it")
    is_cut: bool = Field(description="The answer reached the limit of tokens before its end")


class SourcesEvent(BaseModel):
    """First event of a stream: what the model is about to read."""

    relevant_chunks: list[ChunkInfo]
    web_results: list[WebResultInfo]
    answered_by: ResponderInfo | None = Field(description="Null when no model is asked")


class AnswerBase(BaseModel):
    answer: str
    relevant_chunks: list[ChunkInfo]
    query: str
    citations: list[CitationInfo]
    found: bool = Field(description="False when the documents do not contain the answer")
    unsupported: list[str] = Field(description="Figures of the answer that no source contains")
    answered_by: ResponderInfo | None = Field(description="Null when no model was asked")
    usage: UsageInfo | None


class QueryResponse(AnswerBase):
    sources: list[str] = Field(description="Ids of the documents used")


class QueryDocsResponse(QueryResponse):
    mode: str = "docs-only"


class QueryHybridResponse(AnswerBase):
    sources_docs: list[str]
    sources_web: list[str]
    web_results: list[WebResultInfo]
    mode: str = "hybrid"


class ChatMessageResponse(QueryResponse):
    session_id: str
    mode: str
    sources_web: list[str]
    web_results: list[WebResultInfo]


class DocumentInfo(BaseModel):
    id: str
    filename: str
    uploaded_at: datetime
    chunks_count: int
    file_size: int
    version: int = Field(description="Version that answers the questions")
    pages: int | None
    status: Literal["queued", "processing", "ready", "failed"] = Field(
        description="How the last upload went; the previous version answers until it is ready"
    )
    error: str | None = Field(description="Code of the reason when the status is failed")
    progress: float = Field(description="From 0 to 1 while the status is processing")


class DocumentListResponse(BaseModel):
    documents: list[DocumentInfo]
    total: int


class DocumentUploadResponse(BaseModel):
    status: Literal["processing", "unchanged"]
    document_id: str
    filename: str
    version: int
    chunks_created: int
    message: str


class DeleteDocumentResponse(BaseModel):
    status: str
    document_id: str
    message: str


class DocumentChunk(BaseModel):
    id: int
    ordinal: int
    section: str
    page: int | None
    text: str


class DocumentTextResponse(BaseModel):
    """The indexed text of a version, to read a citation in its place."""

    document_id: str
    filename: str
    version: int
    chunks: list[DocumentChunk]


class MessageInfo(BaseModel):
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime
    status: Literal["complete", "stopped"]
    citations: list[CitationInfo]
    metadata: dict[str, Any] | None


class ConversationHistoryResponse(BaseModel):
    session_id: str
    messages: list[MessageInfo]
    total: int


class ClearConversationResponse(BaseModel):
    status: str
    session_id: str
    message: str


class SessionInfo(BaseModel):
    session_id: str
    title: str
    created_at: datetime
    updated_at: datetime
    message_count: int


class SessionListResponse(BaseModel):
    sessions: list[SessionInfo]
    total: int


class CleanupResponse(BaseModel):
    status: str
    deleted_count: int
    message: str


class ErrorResponse(BaseModel):
    error: str = Field(description="Stable code, to translate or to branch on")
    detail: str = Field(description="Explanation in English")
