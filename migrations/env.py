from alembic import context

from app.config import Settings
from app.database.connection import make_engine
from app.database.models import Base


config = context.config


def run_migrations(connection):
    context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    context.configure(url="sqlite://", target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    connection = config.attributes.get("connection")
    if connection is not None:
        run_migrations(connection)
    else:
        engine = make_engine(Settings.load().database_path)
        try:
            with engine.connect() as connection:
                run_migrations(connection)
        finally:
            engine.dispose()
