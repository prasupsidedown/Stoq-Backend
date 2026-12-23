from alembic import context
from sqlalchemy import create_engine

from app.core.config import get_settings

# Test mengirim URL lewat attributes; selain itu memakai DATABASE_URL.
url = context.config.attributes.get("url") or get_settings().sqlalchemy_url
engine = create_engine(url)
with engine.connect() as connection:
    context.configure(connection=connection, transaction_per_migration=True)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
