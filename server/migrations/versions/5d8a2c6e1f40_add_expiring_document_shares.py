"""add expiring read-only medical document shares

Revision ID: 5d8a2c6e1f40
Revises: 3c7f1a9d2e50
Create Date: 2026-12-06
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "5d8a2c6e1f40"
down_revision: Union[str, None] = "3c7f1a9d2e50"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "medical_document_shares",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("document_id", sa.String(length=36), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("recipient", sa.String(length=200), nullable=True),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("access_count", sa.Integer(), nullable=False),
        sa.Column("last_accessed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["document_id"], ["health_documents.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["patient_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(
        "ix_medical_document_shares_id",
        "medical_document_shares",
        ["id"],
        unique=False,
    )
    op.create_index(
        "ix_medical_document_shares_document_id",
        "medical_document_shares",
        ["document_id"],
        unique=False,
    )
    op.create_index(
        "ix_medical_document_shares_patient_id",
        "medical_document_shares",
        ["patient_id"],
        unique=False,
    )
    op.create_index(
        "ix_medical_document_shares_token_hash",
        "medical_document_shares",
        ["token_hash"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_medical_document_shares_token_hash",
        table_name="medical_document_shares",
    )
    op.drop_index(
        "ix_medical_document_shares_patient_id",
        table_name="medical_document_shares",
    )
    op.drop_index(
        "ix_medical_document_shares_document_id",
        table_name="medical_document_shares",
    )
    op.drop_index("ix_medical_document_shares_id", table_name="medical_document_shares")
    op.drop_table("medical_document_shares")
