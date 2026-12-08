"""Longitudinal comparison with the most recent earlier completed CT case."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Case, User


def latest_previous_completed_case(db: Session, current: Case) -> Case | None:
    """Return the nearest earlier completed, non-stub case for this same patient."""
    return db.scalar(
        select(Case)
        .where(
            Case.patient_id == current.patient_id,
            Case.id != current.id,
            Case.status == "completed",
            Case.result_is_stub.is_(False),
            Case.probability_tb.is_not(None),
            Case.created_at < current.created_at,
        )
        .order_by(Case.created_at.desc(), Case.id.desc())
        .limit(1)
    )


def doctor_name_for(db: Session, case: Case) -> str | None:
    if not case.reviewed_by_id:
        return None
    doctor = db.get(User, case.reviewed_by_id)
    return doctor.full_name if doctor else None
