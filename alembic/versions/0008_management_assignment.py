"""Management role, patient assignment and phone country metadata.

Revision ID: 0008
Revises: 0007
"""
from collections.abc import Sequence
import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

def upgrade() -> None:
    op.drop_constraint(op.f("ck_users_role_valid"), "users", type_="check")
    op.create_check_constraint(
    op.f("ck_users_role_valid"),
    "users",
    "role IN ('doctor', 'admin', 'management')")
    op.add_column("patients", sa.Column("phone_country_code", sa.String(length=2), nullable=True))
    op.add_column("patients", sa.Column("assigned_doctor_id", sa.Uuid(), nullable=True))
    op.create_foreign_key("fk_patients_assigned_doctor_id_users", "patients", "users", ["assigned_doctor_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_patients_assigned_doctor_id", "patients", ["assigned_doctor_id"])

def downgrade() -> None:
    op.drop_constraint(op.f("ck_users_role_valid"), "users", type_="check")
    op.create_check_constraint(
    op.f("ck_users_role_valid"),
    "users",
    "role IN ('doctor', 'admin')")
    op.drop_column("patients", "assigned_doctor_id")
    op.drop_column("patients", "phone_country_code")
    op.drop_constraint("ck_users_role_valid", "users", type_="check")
    op.create_check_constraint("ck_users_role_valid", "users", "role IN ('doctor', 'admin')")
