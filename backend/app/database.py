import logging
from typing import Generator, Tuple

from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

logger = logging.getLogger("knowly_ai")


class Base(DeclarativeBase):
    pass


if settings.database_url.startswith("postgresql"):
    connect_args = {"connect_timeout": 10}
elif settings.database_url.startswith("sqlite"):
    connect_args = {"check_same_thread": False}
else:
    connect_args = {}

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    connect_args=connect_args,
    future=True,
)

if settings.database_url.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _enable_sqlite_pragmas(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_database(target_engine=None) -> None:
    """Enable pgvector on PostgreSQL, create tables, and apply idempotent column upgrades."""
    active_engine = target_engine or engine

    if active_engine.dialect.name == "sqlite":
        with active_engine.begin() as conn:
            conn.execute(text("PRAGMA journal_mode=WAL"))

    if active_engine.dialect.name == "postgresql":
        with active_engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))

    Base.metadata.create_all(bind=active_engine)

    if active_engine.dialect.name == "postgresql":
        upgrade_statements = [
            "ALTER TABLE documents ADD COLUMN IF NOT EXISTS user_id VARCHAR(36) REFERENCES users(id) ON DELETE CASCADE",
            "ALTER TABLE documents ADD COLUMN IF NOT EXISTS page_count INTEGER",
            "ALTER TABLE documents ADD COLUMN IF NOT EXISTS word_count INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE documents ADD COLUMN IF NOT EXISTS chunk_count INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE documents ADD COLUMN IF NOT EXISTS processing_status VARCHAR(32) NOT NULL DEFAULT 'pending'",
            "ALTER TABLE documents ADD COLUMN IF NOT EXISTS processing_error TEXT",
            "ALTER TABLE documents ADD COLUMN IF NOT EXISTS processed_at TIMESTAMPTZ",
            "CREATE INDEX IF NOT EXISTS ix_documents_user_id ON documents (user_id)",
        ]
        with active_engine.begin() as conn:
            for stmt in upgrade_statements:
                conn.execute(text(stmt))

        if settings.embedding_dimensions <= 2000:
            try:
                with active_engine.begin() as conn:
                    conn.execute(
                        text(
                            "CREATE INDEX IF NOT EXISTS ix_document_chunks_embedding_hnsw "
                            "ON document_chunks USING hnsw (embedding vector_cosine_ops)"
                        )
                    )
            except SQLAlchemyError as exc:
                logger.warning(
                    "Skipping pgvector HNSW index creation (%s).",
                    exc.__class__.__name__,
                )


def check_db_connection() -> Tuple[bool, str | None]:
    """Verify PostgreSQL connectivity using a lightweight SELECT 1 probe."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, None
    except SQLAlchemyError as exc:
        return False, str(exc.__class__.__name__)
