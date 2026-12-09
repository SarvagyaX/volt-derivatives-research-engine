from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    """SQLAlchemy declarative base class."""


def _ensure_sqlite_parent_dir(database_url: str) -> None:
    if database_url.startswith("sqlite:///") and not database_url.endswith(":memory:"):
        db_path = database_url.removeprefix("sqlite:///")
        if db_path and not db_path.startswith(":"):
            Path(db_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)


def _create_engine():
    settings = get_settings()
    if settings.database_url.startswith("sqlite"):
        _ensure_sqlite_parent_dir(settings.database_url)
        return create_engine(
            settings.database_url,
            connect_args={"check_same_thread": False},
            pool_pre_ping=True,
            future=True,
        )
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        future=True,
    )


engine = _create_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)


def init_db() -> None:
    """Create database tables if they do not exist and apply safe SQLite column additions."""
    from app.models import entities  # noqa: F401

    Base.metadata.create_all(bind=engine)
    if engine.dialect.name == "sqlite":
        with engine.begin() as conn:
            cols = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(dataset_records)")).fetchall()
            }
            if cols and "dataset_type" not in cols:
                conn.execute(
                    text(
                        "ALTER TABLE dataset_records ADD COLUMN dataset_type VARCHAR(40) DEFAULT 'historical_prices'"
                    )
                )
            if cols and "data_frequency" not in cols:
                conn.execute(
                    text(
                        "ALTER TABLE dataset_records ADD COLUMN data_frequency VARCHAR(40) DEFAULT 'daily'"
                    )
                )
            exp_cols = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(experiment_records)")).fetchall()
            }
            if exp_cols and "runtime_ms" not in exp_cols:
                conn.execute(text("ALTER TABLE experiment_records ADD COLUMN runtime_ms FLOAT"))


def get_db() -> Generator[Session, None, None]:
    """Yield a database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
