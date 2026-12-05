"""add patient digital health profiles

Revision ID: 3c7f1a9d2e50
Revises: 2a9c5e1f4b70
Create Date: 2026-12-06
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "3c7f1a9d2e50"
down_revision: Union[str, None] = "2a9c5e1f4b70"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "health_profiles",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("health_id", sa.String(length=20), nullable=False),
        sa.Column("phone", sa.String(length=30), nullable=True),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("gender", sa.String(length=40), nullable=True),
        sa.Column("blood_group", sa.String(length=3), nullable=True),
        sa.Column("emergency_contact_name", sa.String(length=200), nullable=True),
        sa.Column("emergency_contact_phone", sa.String(length=30), nullable=True),
        sa.Column("allergies", sa.Text(), nullable=True),
        sa.Column("conditions", sa.Text(), nullable=True),
        sa.Column("medications", sa.Text(), nullable=True),
        sa.Column("medical_history", sa.Text(), nullable=True),
        sa.Column("family_history", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("health_id"),
        sa.UniqueConstraint("user_id"),
    )
    op.create_index("ix_health_profiles_id", "health_profiles", ["id"], unique=False)
    op.create_index(
        "ix_health_profiles_user_id", "health_profiles", ["user_id"], unique=True
    )
    op.create_index(
        "ix_health_profiles_health_id", "health_profiles", ["health_id"], unique=True
    )


def downgrade() -> None:
    op.drop_index("ix_health_profiles_health_id", table_name="health_profiles")
    op.drop_index("ix_health_profiles_user_id", table_name="health_profiles")
    op.drop_index("ix_health_profiles_id", table_name="health_profiles")
    op.drop_table("health_profiles")
