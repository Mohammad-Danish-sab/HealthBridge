"""fingerprint uploaded health documents for deduplication

Revision ID: 1f4a8c2d6e90
Revises: 8e2b6c4a1f90
Create Date: 2026-12-06
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "1f4a8c2d6e90"
down_revision: Union[str, None] = "8e2b6c4a1f90"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "health_documents",
        sa.Column("content_fingerprint", sa.String(length=64), nullable=True),
    )
    op.create_index(
        "uq_health_documents_patient_fingerprint",
        "health_documents",
        ["patient_id", "content_fingerprint"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(
        "uq_health_documents_patient_fingerprint",
        table_name="health_documents",
    )
    op.drop_column("health_documents", "content_fingerprint")
