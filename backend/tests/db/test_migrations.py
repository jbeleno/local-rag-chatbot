"""From the first schema to the current one, with data inside."""

import pytest
from alembic import command
from sqlalchemy import create_engine, inspect, text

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
                "(2, 's1', 'assistant', 'Dos euros.', '2026-01-02 03:04:06', 1),"
                "(3, 'huérfano', 'user', 'sin sesión', '2026-01-02 03:04:06', 1)"
            )
        )
    upgrade_database(database_url)
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT title FROM sessions")) == "¿Cuánto cuesta?"
        rows = connection.execute(text("SELECT content, status FROM messages ORDER BY id")).all()
    assert [tuple(row) for row in rows] == [
        ("¿Cuánto  cuesta?", "complete"),
        ("Dos euros.", "complete"),
    ]


def test_the_migration_can_be_undone(database_url, engine):
    upgrade_database(database_url)
    command.downgrade(alembic_config(database_url), FIRST)
    assert "chunks" not in inspect(engine).get_table_names()
    upgrade_database(database_url)
    assert "chunks" in inspect(engine).get_table_names()


OLD_TABLES = (
    "CREATE TABLE sessions (session_id VARCHAR PRIMARY KEY, created_at TIMESTAMP NOT NULL, "
    "updated_at TIMESTAMP NOT NULL, deleted_at TIMESTAMP)",
    "CREATE INDEX ix_sessions_updated_at ON sessions (updated_at)",
    "CREATE INDEX ix_sessions_deleted_at ON sessions (deleted_at)",
    "CREATE TABLE messages (id INTEGER PRIMARY KEY, session_id VARCHAR NOT NULL, "
    "role VARCHAR NOT NULL, content TEXT NOT NULL, metadata JSON, created_at TIMESTAMP NOT NULL, "
    "deleted_at TIMESTAMP, version INTEGER NOT NULL)",
    "CREATE INDEX ix_messages_deleted_at ON messages (deleted_at)",
)
