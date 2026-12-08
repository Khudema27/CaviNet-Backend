"""Patient records: management owns data entry; doctors see assigned patients only."""
import math
import uuid
from typing import Annotated
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import select
from app.api.deps import DbSession, DoctorUser, ManagementUser, require_doctor, require_management
from app.core.clock import as_utc
from app.models import AuditAction, Role, User
from app.services import audit
from app.schemas.patients import PatientCreate, PatientDetail, PatientOut, PatientPage, PatientUpdate, ScanSummary
from app.schemas.users import UserOut
from app.services import cases as cases_service, patients as patients_service
from app.services.patients import PAGE_SIZE, PatientSort, SortOrder
from app.services.errors import Forbidden, NotFound

router = APIRouter(prefix="/patients", tags=["patients"])

def _doctor_patient(db, patient_id: uuid.UUID, doctor: User):
    patient = patients_service.get_or_404(db, patient_id)
    if patient.assigned_doctor_id != doctor.id:
        raise NotFound("Patient not found.")
    return patient

@router.get("", response_model=PatientPage, dependencies=[Depends(require_doctor)])
def list_patients(doctor: DoctorUser, db: DbSession, q: Annotated[str | None, Query(max_length=120)] = None, sort: PatientSort = PatientSort.CREATED_AT, order: SortOrder = SortOrder.DESC, page: Annotated[int, Query(ge=1)] = 1) -> PatientPage:
    items, total = patients_service.list_patients(db, query=q, sort=sort, order=order, page=page, assigned_doctor_id=doctor.id)
    return PatientPage(items=[PatientOut.from_patient(x) for x in items], total=total, page=page, page_size=PAGE_SIZE, pages=max(1, math.ceil(total / PAGE_SIZE)))

@router.post("", response_model=PatientOut, status_code=status.HTTP_405_METHOD_NOT_ALLOWED, dependencies=[Depends(require_doctor)])
def doctor_cannot_create_patient() -> None:
    raise Forbidden("Patient registration is managed by the Management team.")

@router.get("/{patient_id}", response_model=PatientDetail, dependencies=[Depends(require_doctor)])
def get_patient(patient_id: uuid.UUID, doctor: DoctorUser, db: DbSession) -> PatientDetail:
    patient = _doctor_patient(db, patient_id, doctor)
    scans = [ScanSummary(id=c.id, uploaded_at=as_utc(c.created_at), status=c.status, result=c.result_label, result_is_demo=c.model_is_demo) for c in cases_service.cases_for_patient(db, patient)]
    return PatientDetail.from_patient(patient, scans=scans)

@router.patch("/{patient_id}", response_model=PatientOut, dependencies=[Depends(require_doctor)])
def doctor_cannot_edit_patient(patient_id: uuid.UUID, doctor: DoctorUser, db: DbSession) -> PatientOut:
    _doctor_patient(db, patient_id, doctor)
    raise Forbidden("Patient demographics are managed by the Management team.")

@router.delete("/{patient_id}", status_code=status.HTTP_403_FORBIDDEN, dependencies=[Depends(require_doctor)])
def doctor_cannot_delete_patient(patient_id: uuid.UUID, doctor: DoctorUser, db: DbSession) -> None:
    _doctor_patient(db, patient_id, doctor)
    raise Forbidden("Patient records can only be deleted by the Management team.")

management_router = APIRouter(prefix="/management", tags=["management"], dependencies=[Depends(require_management)])

@management_router.get("/doctors", response_model=list[UserOut])
def list_doctors(_: ManagementUser, db: DbSession):
    users = db.scalars(select(User).where(User.role == Role.DOCTOR, User.is_active.is_(True)).order_by(User.full_name)).all()
    return [UserOut.from_user(x) for x in users]

@management_router.get("/patients", response_model=PatientPage)
def management_list_patients(_: ManagementUser, db: DbSession, q: Annotated[str | None, Query(max_length=120)] = None, page: Annotated[int, Query(ge=1)] = 1):
    items, total = patients_service.list_patients(db, query=q, page=page)
    return PatientPage(items=[PatientOut.from_patient(x) for x in items], total=total, page=page, page_size=PAGE_SIZE, pages=max(1, math.ceil(total / PAGE_SIZE)))

@management_router.post("/patients", response_model=PatientOut, status_code=status.HTTP_201_CREATED)
def management_create_patient(body: PatientCreate, assigned_doctor_id: uuid.UUID, manager: ManagementUser, db: DbSession):
    doctor = db.get(User, assigned_doctor_id)
    if doctor is None or doctor.role != Role.DOCTOR or not doctor.is_active:
        raise NotFound("Active doctor not found.")
    return PatientOut.from_patient(patients_service.create_patient(db, manager, body, assigned_doctor_id=doctor.id))

@management_router.patch("/patients/{patient_id}", response_model=PatientOut)
def management_update_patient(patient_id: uuid.UUID, body: PatientUpdate, assigned_doctor_id: uuid.UUID, manager: ManagementUser, db: DbSession):
    patient = patients_service.get_or_404(db, patient_id)
    doctor = db.get(User, assigned_doctor_id)
    if doctor is None or doctor.role != Role.DOCTOR or not doctor.is_active:
        raise NotFound("Active doctor not found.")
    updated = patients_service.update_patient(db, manager, patient, body)
    if updated.assigned_doctor_id != doctor.id:
        updated.assigned_doctor_id = doctor.id
        audit.record(db, AuditAction.PATIENT_UPDATED, actor=manager, target_type="patient", target_id=str(updated.id), details={"fields": ["assigned_doctor_id"]})
        db.commit()
    db.refresh(updated)
    return PatientOut.from_patient(updated)
