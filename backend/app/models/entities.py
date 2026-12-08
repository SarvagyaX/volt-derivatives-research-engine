from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CalculationRecord(Base):
    """Persisted log of research calculations executed via the API."""

    __tablename__ = "calculation_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    category: Mapped[str] = mapped_column(String(40), index=True)
    title: Mapped[str] = mapped_column(String(160))
    summary: Mapped[str] = mapped_column(String(400))
    parameters_json: Mapped[str] = mapped_column(Text)
    result_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class DatasetRecord(Base):
    """Persisted metadata and validated observations for historical price or option-chain datasets."""

    __tablename__ = "dataset_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200))
    dataset_type: Mapped[str] = mapped_column(String(40), default="historical_prices", index=True)
    data_frequency: Mapped[str] = mapped_column(String(40), default="daily")
    source_description: Mapped[str] = mapped_column(String(500))
    data_mode: Mapped[str] = mapped_column(String(40), index=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    row_count: Mapped[int] = mapped_column(Integer)
    start_date: Mapped[str] = mapped_column(String(20))
    end_date: Mapped[str] = mapped_column(String(20))
    sha256_checksum: Mapped[str] = mapped_column(String(64), index=True)
    warnings_json: Mapped[str] = mapped_column(Text)
    observations_json: Mapped[str] = mapped_column(Text)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ExperimentRecord(Base):
    """Immutable registry record for reproducible quantitative research experiments."""

    __tablename__ = "experiment_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(160), index=True)
    category: Mapped[str] = mapped_column(String(60), index=True)
    model: Mapped[str] = mapped_column(String(80))
    parameters_json: Mapped[str] = mapped_column(Text)
    dataset_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    dataset_checksum: Mapped[str | None] = mapped_column(String(64), nullable=True)
    results_json: Mapped[str] = mapped_column(Text)
    diagnostics_json: Mapped[str] = mapped_column(Text)
    warnings_json: Mapped[str] = mapped_column(Text)
    software_version: Mapped[str] = mapped_column(String(40), default="1.0.0")
    seed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    runtime_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
