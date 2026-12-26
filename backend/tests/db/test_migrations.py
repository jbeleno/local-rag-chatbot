"""From the first schema to the current one, with data inside."""

import pytest
from alembic import command, op
from sqlalchemy import create_engine, inspect, text

from app.conversations.store import ConversationStore
from app.db.database import Database
from app.db.migrate import alembic_config, upgrade_database

FIRST = "409a8e2b2103"


@pytest.fixture
def engine(database_url):
    engine = create_engine(database_url)
    yield engine
    engine.dispose()


def test_models_and_migrations_agree(database_url):
    upgrade_database(database_url)
    command.check(alembic_config(database_url))


def test_old_conversations_survive(database_url, engine):
    write_version_1(engine)
    upgrade_database(database_url)
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT title FROM sessions")) == "¿Cuánto cuesta?"
        rows = connection.execute(text("SELECT content, status FROM messages ORDER BY id")).all()
    assert [tuple(row) for row in rows] == [
        ("¿Cuánto  cuesta?", "complete"),
        ("Dos euros.", "complete"),
    ]


def test_an_old_conversation_can_be_deleted(database_url, engine):
    write_version_1(engine)
    upgrade_database(database_url)
    database = Database(database_url)
    ConversationStore(database).delete("s1")
    database.dispose()
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM messages")) == 0


@pytest.mark.parametrize(
    ("operation", "table"),
    [("create_table", "chunks"), ("batch_alter_table", "messages"), ("drop_table", "documents")],
)
def test_an_upgrade_cut_halfway_can_be_repeated(
    database_url, engine, monkeypatch, operation, table
):
    write_version_1(engine)
    run = getattr(op, operation)

    def cut(name, *args, **kwargs):
        result = run(name, *args, **kwargs)
        if name == table:
            raise KeyboardInterrupt
        return result

    with monkeypatch.context() as patch:
        patch.setattr(op, operation, cut)
        with pytest.raises(KeyboardInterrupt):
            upgrade_database(database_url)
    upgrade_database(database_url)
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM messages")) == 2


def test_what_is_deleted_after_an_upgrade_leaves_no_trace(settings, tmp_path):
    """Rebuilding a table leaves a copy of its rows in the free pages of the file."""
    if not settings.database_url.startswith("sqlite"):
        pytest.skip("SQLite keeps everything in a file that anyone can read")
    engine = create_engine(settings.database_url)
    write_version_1(engine)
    engine.dispose()
    upgrade_database(settings.database_url)
    database = Database(settings.database_url)
    ConversationStore(database).delete("s1")
    database.dispose()
    left = b"".join(path.read_bytes() for path in tmp_path.glob("memory.db*"))
    assert b"Dos euros" not in left


def write_version_1(engine):
    """Version 1 created its tables without Alembic."""
    with engine.begin() as connection:
        for statement in OLD_TABLES:
            connection.execute(text(statement))
        connection.execute(
            text(
                "INSERT INTO sessions (session_id, created_at, updated_at) VALUES "
                "('s1', '2026-01-02 03:04:05', '2026-01-02 03:04:05')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO messages (id, session_id, role, content, created_at, version) VALUES "
                "(1, 's1', 'user', '¿Cuánto  cuesta?', '2026-01-02 03:04:05', 1),"
                "(2, 's1', 'assistant', 'Dos euros.', '2026-01-02 03:04:06', 1)"
            )
        )
        if engine.dialect.name == "sqlite":
            # Version 1 did not turn on foreign keys: some messages lost their conversation
            connection.execute(
                text(
                    "INSERT INTO messages (id, session_id, role, content, created_at) VALUES "
                    "(3, 'huérfano', 'user', 'sin sesión', '2026-01-02 03:04:06')"
                )
            )


def test_the_migration_can_be_undone(database_url, engine):
    upgrade_database(database_url)
    command.downgrade(alembic_config(database_url), FIRST)
    assert "chunks" not in inspect(engine).get_table_names()
    upgrade_database(database_url)
    assert "chunks" in inspect(engine).get_table_names()


# As SQLAlchemy wrote them for the models of version 1
OLD_TABLES = (
    "CREATE TABLE sessions (session_id VARCHAR NOT NULL, "
    "created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL, "
    "updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL, "
    "deleted_at TIMESTAMP, PRIMARY KEY (session_id))",
    "CREATE INDEX ix_sessions_updated_at ON sessions (updated_at)",
    "CREATE INDEX ix_sessions_deleted_at ON sessions (deleted_at)",
    "CREATE TABLE messages (id INTEGER NOT NULL, session_id VARCHAR NOT NULL, "
    "role VARCHAR NOT NULL, content TEXT NOT NULL, metadata JSON, "
    "created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL, deleted_at TIMESTAMP, "
    "version INTEGER DEFAULT '1' NOT NULL, PRIMARY KEY (id), "
    "FOREIGN KEY(session_id) REFERENCES sessions (session_id) ON DELETE CASCADE)",
    "CREATE INDEX ix_messages_deleted_at ON messages (deleted_at)",
)
