import json
from dataclasses import asdict
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import CalculationRecord, DatasetRecord, ExperimentRecord
from app.schemas.api import DatasetMetadataSchema, RecentCalculationSchema
from app.services.data.datasets import ParsedDataset, ParsedOptionChainDataset


def record_calculation(
    db: Session,
    category: str,
    title: str,
    summary: str,
    parameters: dict[str, Any],
    result: dict[str, Any],
) -> None:
    """Persist a calculation entry for recent research history."""
    entry = CalculationRecord(
        category=category,
        title=title,
        summary=summary,
        parameters_json=json.dumps(parameters, default=str),
        result_json=json.dumps(result, default=str),
    )
    db.add(entry)
    db.commit()


def list_recent_calculations(db: Session, limit: int = 10) -> list[RecentCalculationSchema]:
    """Fetch most recent research calculations."""
    stmt = select(CalculationRecord).order_by(CalculationRecord.id.desc()).limit(limit)
    rows = db.execute(stmt).scalars().all()
    return [
        RecentCalculationSchema(
            id=row.id,
            category=row.category,
            title=row.title,
            summary=row.summary,
            created_at=row.created_at.isoformat(),
        )
        for row in rows
    ]


def save_dataset(db: Session, parsed: ParsedDataset | ParsedOptionChainDataset) -> DatasetRecord:
    """Persist a validated historical price or option-chain dataset."""
    if isinstance(parsed, ParsedOptionChainDataset):
        obs_payload = [asdict(obs) for obs in parsed.observations]
    else:
        obs_payload = [{"date": obs.date, "price": obs.price} for obs in parsed.observations]

    record = DatasetRecord(
        name=parsed.name,
        dataset_type=parsed.dataset_type,
        data_frequency=parsed.data_frequency,
        source_description=parsed.source_description,
        data_mode=parsed.data_mode,
        is_synthetic=parsed.is_synthetic,
        row_count=parsed.row_count,
        start_date=parsed.start_date,
        end_date=parsed.end_date,
        sha256_checksum=parsed.sha256_checksum,
        warnings_json=json.dumps(parsed.warnings),
        observations_json=json.dumps(obs_payload),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def to_dataset_metadata(record: DatasetRecord) -> DatasetMetadataSchema:
    return DatasetMetadataSchema(
        id=record.id,
        name=record.name,
        dataset_type=record.dataset_type,
        data_frequency=record.data_frequency,
        source_description=record.source_description,
        data_mode=record.data_mode,
        is_synthetic=record.is_synthetic,
        row_count=record.row_count,
        start_date=record.start_date,
        end_date=record.end_date,
        sha256_checksum=record.sha256_checksum,
        warnings=json.loads(record.warnings_json),
        uploaded_at=record.uploaded_at.isoformat(),
    )


def list_datasets(db: Session, limit: int = 50, dataset_type: str | None = None) -> list[DatasetMetadataSchema]:
    stmt = select(DatasetRecord)
    if dataset_type:
        stmt = stmt.where(DatasetRecord.dataset_type == dataset_type)
    stmt = stmt.order_by(DatasetRecord.id.desc()).limit(limit)
    rows = db.execute(stmt).scalars().all()
    return [to_dataset_metadata(row) for row in rows]


def get_dataset_by_id(db: Session, dataset_id: int) -> DatasetRecord | None:
    return db.get(DatasetRecord, dataset_id)


def count_datasets(db: Session) -> int:
    stmt = select(func.count()).select_from(DatasetRecord)
    return int(db.execute(stmt).scalar_one())


def save_experiment(
    db: Session,
    name: str,
    category: str,
    model: str,
    parameters: dict[str, Any],
    results: dict[str, Any],
    diagnostics: dict[str, Any] | None = None,
    warnings: list[str] | None = None,
    dataset_id: int | None = None,
    seed: int | None = None,
    runtime_ms: float | None = None,
) -> ExperimentRecord:
    """Create a new immutable research experiment entry in SQLite."""
    settings = get_settings()
    ds_checksum: str | None = None
    if dataset_id is not None:
        ds = db.get(DatasetRecord, dataset_id)
        if ds is None:
            raise ValueError(f"Referenced dataset_id={dataset_id} does not exist.")
        ds_checksum = ds.sha256_checksum

    record = ExperimentRecord(
        name=name.strip(),
        category=category.strip(),
        model=model.strip(),
        parameters_json=json.dumps(parameters, default=str),
        dataset_id=dataset_id,
        dataset_checksum=ds_checksum,
        results_json=json.dumps(results, default=str),
        diagnostics_json=json.dumps(diagnostics or {}, default=str),
        warnings_json=json.dumps(warnings or [], default=str),
        software_version=settings.app_version,
        seed=seed,
        runtime_ms=runtime_ms,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def list_experiments(db: Session, limit: int = 50, category: str | None = None) -> list[ExperimentRecord]:
    stmt = select(ExperimentRecord)
    if category:
        stmt = stmt.where(ExperimentRecord.category == category)
    stmt = stmt.order_by(ExperimentRecord.id.desc()).limit(limit)
    return list(db.execute(stmt).scalars().all())


def get_experiment_by_id(db: Session, experiment_id: int) -> ExperimentRecord | None:
    return db.get(ExperimentRecord, experiment_id)
