from alembic import context
from sqlalchemy import create_engine, pool

from app.core.config import Settings
from app.db.models import Base

config = context.config
url = config.get_main_option("sqlalchemy.url") or Settings().database_url
options = {"target_metadata": Base.metadata, "render_as_batch": url.startswith("sqlite")}

if context.is_offline_mode():
    context.configure(url=url, literal_binds=True, **options)
    with context.begin_transaction():
        context.run_migrations()
else:
    # A plain engine: with foreign keys on, SQLite would empty the child table
    # when a migration rebuilds its parent
    with create_engine(url, poolclass=pool.NullPool).connect() as connection:
        context.configure(connection=connection, **options)
        with context.begin_transaction():
            context.run_migrations()
