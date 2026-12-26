"""Document versions, chunks and citations; titles for the sessions

Revision ID: 5d1c7a90e3b4
Revises: 409a8e2b2103
"""

import sqlalchemy as sa
from alembic import op

revision = "5d1c7a90e3b4"
down_revision = "409a8e2b2103"
branch_labels = None
depends_on = None

NOW = sa.text("CURRENT_TIMESTAMP")
STAMP = sa.DateTime(timezone=True)


def upgrade() -> None:
    tables = sa.inspect(op.get_bind()).get_table_names()
    _set_aside_unused_documents()
    if "sessions" in tables:
        _upgrade_conversations()
    else:
        _create_conversations()
    _create_documents()


def downgrade() -> None:
    for table in ("citations", "chunks", "document_versions", "documents"):
        op.drop_table(table)
    with op.batch_alter_table("messages") as batch:
        batch.drop_index("ix_messages_session_id_id")
        batch.drop_constraint("status", type_="check")
        batch.drop_constraint("role", type_="check")
        batch.drop_column("status")
        batch.add_column(sa.Column("deleted_at", STAMP, nullable=True))
        batch.add_column(sa.Column("version", sa.Integer, nullable=False, server_default="1"))
        for column in ("id", "session_id", "role", "created_at", "deleted_at"):
            batch.create_index(f"ix_messages_{column}", [column])
    with op.batch_alter_table("sessions") as batch:
        batch.drop_column("title")
        batch.add_column(sa.Column("deleted_at", STAMP, nullable=True))
        for column in ("session_id", "created_at", "deleted_at"):
            batch.create_index(f"ix_sessions_{column}", [column])
    _create_unused_documents()


def _set_aside_unused_documents() -> None:
    """The first version created this table and never wrote to it."""
    rows = op.get_bind().scalar(sa.text("SELECT count(*) FROM documents"))
    if rows:
        raise RuntimeError("The old 'documents' table has rows: rename it before upgrading")
    op.drop_table("documents")


def _upgrade_conversations() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    for table in ("messages", "sessions"):
        for index in inspector.get_indexes(table):
            if index["name"] != "ix_sessions_updated_at":
                op.drop_index(index["name"], table_name=table)
    op.execute(
        "DELETE FROM messages WHERE session_id NOT IN (SELECT session_id FROM sessions) "
        "OR role NOT IN ('user', 'assistant')"
    )
    with op.batch_alter_table("sessions") as batch:
        batch.drop_column("deleted_at")
        batch.add_column(sa.Column("title", sa.String(120), nullable=False, server_default=""))
    with op.batch_alter_table("messages") as batch:
        batch.drop_column("deleted_at")
        batch.drop_column("version")
        batch.add_column(
            sa.Column("status", sa.String(12), nullable=False, server_default="complete")
        )
        batch.create_check_constraint("role", "role IN ('user', 'assistant')")
        batch.create_check_constraint("status", "status IN ('complete', 'stopped')")
        batch.create_index("ix_messages_session_id_id", ["session_id", "id"])
    _title_sessions(bind)


def _title_sessions(bind: sa.Connection) -> None:
    first_questions = sa.text(
        "SELECT session_id, content FROM messages WHERE id IN "
        "(SELECT min(id) FROM messages WHERE role = 'user' GROUP BY session_id)"
    )
    titles = [
        {"id": session_id, "title": " ".join(content.split())[:80]}
        for session_id, content in bind.execute(first_questions)
    ]
    if titles:
        bind.execute(sa.text("UPDATE sessions SET title = :title WHERE session_id = :id"), titles)


def _create_conversations() -> None:
    op.create_table(
        "sessions",
        sa.Column("session_id", sa.String, primary_key=True),
        sa.Column("title", sa.String(120), nullable=False, server_default=""),
        sa.Column("created_at", STAMP, nullable=False, server_default=NOW),
        sa.Column("updated_at", STAMP, nullable=False, server_default=NOW),
    )
    op.create_index("ix_sessions_updated_at", "sessions", ["updated_at"])
    op.create_table(
        "messages",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "session_id",
            sa.String,
            sa.ForeignKey("sessions.session_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String, nullable=False),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("status", sa.String(12), nullable=False, server_default="complete"),
        sa.Column("metadata", sa.JSON),
        sa.Column("created_at", STAMP, nullable=False, server_default=NOW),
        sa.CheckConstraint("role IN ('user', 'assistant')", name="role"),
        sa.CheckConstraint("status IN ('complete', 'stopped')", name="status"),
    )
    op.create_index("ix_messages_session_id_id", "messages", ["session_id", "id"])


def _create_documents() -> None:
    op.create_table(
        "documents",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("filename", sa.String(255), nullable=False, unique=True),
        sa.Column("created_at", STAMP, nullable=False),
    )
    op.create_table(
        "document_versions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "document_id",
            sa.String(36),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("number", sa.Integer, nullable=False),
        sa.Column("is_current", sa.Boolean, nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("size_bytes", sa.BigInteger, nullable=False),
        sa.Column("pages", sa.Integer),
        sa.Column("chunk_count", sa.Integer, nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("error", sa.Text),
        sa.Column("index_signature", sa.String(200)),
        sa.Column("created_at", STAMP, nullable=False),
        sa.Column("indexed_at", STAMP),
        sa.UniqueConstraint("document_id", "number"),
        sa.CheckConstraint("status IN ('queued', 'processing', 'ready', 'failed')", name="status"),
    )
    op.create_index("ix_document_versions_status", "document_versions", ["status"])
    op.create_index(
        "uq_document_versions_current",
        "document_versions",
        ["document_id"],
        unique=True,
        sqlite_where=sa.text("is_current"),
        postgresql_where=sa.text("is_current"),
    )
    op.create_table(
        "chunks",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "version_id",
            sa.Integer,
            sa.ForeignKey("document_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ordinal", sa.Integer, nullable=False),
        sa.Column("page", sa.Integer),
        sa.Column("page_end", sa.Integer),
        sa.Column("section", sa.Text, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("embedding", sa.LargeBinary),
        sa.UniqueConstraint("version_id", "ordinal"),
    )
    op.create_table(
        "citations",
        sa.Column(
            "message_id",
            sa.Integer,
            sa.ForeignKey("messages.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("number", sa.Integer, primary_key=True),
        sa.Column("chunk_id", sa.Integer, sa.ForeignKey("chunks.id", ondelete="SET NULL")),
        sa.Column("quote_start", sa.Integer),
        sa.Column("quote_end", sa.Integer),
    )
    op.create_index("ix_citations_chunk_id", "citations", ["chunk_id"])


def _create_unused_documents() -> None:
    columns = {
        "filename": sa.String,
        "file_path": sa.String,
        "file_extension": sa.String,
        "file_size": sa.Integer,
    }
    op.create_table(
        "documents",
        sa.Column("id", sa.String, primary_key=True),
        *(sa.Column(name, kind, nullable=False) for name, kind in columns.items()),
        sa.Column("text_length", sa.Integer),
        sa.Column("chunks_count", sa.Integer),
        sa.Column("metadata", sa.Text),
        sa.Column("created_at", STAMP, nullable=False, server_default=NOW),
        sa.Column("updated_at", STAMP, nullable=False, server_default=NOW),
        sa.Column("deleted_at", STAMP),
        sa.Column("is_deleted", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
    )
    indexed = "id filename file_extension created_at updated_at deleted_at is_deleted".split()
    for column in indexed:
        op.create_index(f"ix_documents_{column}", "documents", [column])
