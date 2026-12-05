"""add append-only medical document activity

Revision ID: 8e2b6c4a1f90
Revises: 5d8a2c6e1f40
Create Date: 2026-12-06
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "8e2b6c4a1f90"
down_revision: Union[str, None] = "5d8a2c6e1f40"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "health_document_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.String(length=36), nullable=True),
        sa.Column("document_name", sa.String(length=255), nullable=False),
        sa.Column("event_type", sa.String(length=30), nullable=False),
        sa.Column("summary", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["patient_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_health_document_events_id",
        "health_document_events",
        ["id"],
        unique=False,
    )
    op.create_index(
        "ix_health_document_events_patient_id",
        "health_document_events",
        ["patient_id"],
        unique=False,
    )
    op.create_index(
        "ix_health_document_events_document_id",
        "health_document_events",
        ["document_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_health_document_events_document_id",
        table_name="health_document_events",
    )
    op.drop_index(
        "ix_health_document_events_patient_id",
        table_name="health_document_events",
    )
    op.drop_index("ix_health_document_events_id", table_name="health_document_events")
    op.drop_table("health_document_events")
