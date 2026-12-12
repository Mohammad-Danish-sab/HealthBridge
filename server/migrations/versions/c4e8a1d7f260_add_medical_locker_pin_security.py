"""add medical locker pin and session security

Revision ID: c4e8a1d7f260
Revises: 2a9c5e1f4b70
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c4e8a1d7f260"
down_revision: Union[str, tuple[str, ...], None] = (
    "6a3d9c2e8b10",
    "7c8e2d4fa6b1",
)
depends_on = None
branch_labels: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "medical_locker_pins",
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("pin_hash", sa.String(length=255), nullable=False),
        sa.Column("failed_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["patient_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("patient_id"),
    )
    op.create_index(
        "ix_medical_locker_pins_patient_id",
        "medical_locker_pins",
        ["patient_id"],
        unique=False,
    )
    op.create_table(
        "medical_locker_sessions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["patient_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_medical_locker_sessions_id",
        "medical_locker_sessions",
        ["id"],
        unique=False,
    )
    op.create_index(
        "ix_medical_locker_sessions_patient_id",
        "medical_locker_sessions",
        ["patient_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_medical_locker_sessions_patient_id",
        table_name="medical_locker_sessions",
    )
    op.drop_index("ix_medical_locker_sessions_id", table_name="medical_locker_sessions")
    op.drop_table("medical_locker_sessions")
    op.drop_index(
        "ix_medical_locker_pins_patient_id",
        table_name="medical_locker_pins",
    )
    op.drop_table("medical_locker_pins")
