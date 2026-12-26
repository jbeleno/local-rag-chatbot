import logging
import sqlite3
from typing import Any

from alembic import context
from sqlalchemy import Connection, Engine, create_engine, event, pool

from app.core.config import Settings
from app.db.models import Base

logger = logging.getLogger("app.db.migrate")

config = context.config
url = config.get_main_option("sqlalchemy.url") or Settings().database_url
is_sqlite = url.startswith("sqlite")
options: dict[str, Any] = {"target_metadata": Base.metadata, "render_as_batch": is_sqlite}


def create_plain_engine() -> Engine:
    """Without foreign keys: with them, rebuilding a parent table would empty its child."""
    engine = create_engine(url, poolclass=pool.NullPool)
    if is_sqlite:
        # Python's driver commits before each change of schema, and an upgrade cut halfway could
        # not be repeated. This way it is a single transaction
        event.listen(engine, "connect", lambda raw, _: setattr(raw, "isolation_level", None))
        event.listen(engine, "begin", lambda connection: connection.exec_driver_sql("BEGIN"))
    return engine


def erase_leftovers(connection: Connection) -> None:
    """Rebuilding a table leaves its old rows, deleted chats included, in the free pages."""
    try:
        connection.connection.cursor().execute("VACUUM")
    except sqlite3.OperationalError as error:
        logger.warning("The database could not be compacted: %s", error)


if context.is_offline_mode():
    context.configure(url=url, literal_binds=True, **options)
    with context.begin_transaction():
        context.run_migrations()
else:
    applied: list[Any] = []
    with create_plain_engine().connect() as connection:
        context.configure(
            connection=connection,
            transactional_ddl=True,
            on_version_apply=lambda **step: applied.append(step),
            **options,
        )
        with context.begin_transaction():
            context.run_migrations()
        if applied and is_sqlite:
            erase_leftovers(connection)
