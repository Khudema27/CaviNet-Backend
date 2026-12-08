"""Doctor dashboard figures (M-02, FR-02.1 and FR-02.2)."""

import uuid
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models import Patient

from app.core.clock import as_utc
from app.schemas.dashboard import DashboardStats, RecentCase
from app.services import cases, patients

RECENT_CASES_LIMIT = 10  # FR-02.2


def stats(db: Session, doctor_id: uuid.UUID) -> DashboardStats:
    """FR-02.1, scoped to the signed-in doctor's assigned patients."""
    total = db.scalar(select(func.count()).select_from(Patient).where(Patient.assigned_doctor_id == doctor_id)) or 0
    return DashboardStats(total_patients=total, **cases.counts(db, assigned_doctor_id=doctor_id))


def recent_cases(db: Session, doctor_id: uuid.UUID, limit: int = RECENT_CASES_LIMIT) -> list[RecentCase]:
    """FR-02.2: newest first, at most `limit`."""
    return [
        RecentCase(
            case_id=case.id,
            patient_id=patient.id,
            patient_name=patient.full_name,
            uploaded_at=as_utc(case.created_at),
            status=case.status,
            result=case.result_label,
            result_is_demo=case.model_is_demo,
        )
        for case, patient in cases.recent_cases(db, limit, assigned_doctor_id=doctor_id)
    ]
