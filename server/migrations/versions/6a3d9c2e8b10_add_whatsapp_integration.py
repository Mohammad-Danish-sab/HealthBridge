"""add whatsapp integration

Revision ID: 6a3d9c2e8b10
Revises: 1f4a8c2d6e90
Create Date: 2026-12-08
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "6a3d9c2e8b10"
down_revision: Union[str, None] = "1f4a8c2d6e90"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "whatsapp_verifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("phone_e164", sa.String(length=30), nullable=False),
        sa.Column("otp_hash", sa.String(length=128), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resend_available_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("user_id"),
    )
    op.create_index(
        "ix_whatsapp_verifications_user_id",
        "whatsapp_verifications",
        ["user_id"],
        unique=True,
    )

    op.create_table(
        "whatsapp_preferences",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("appointment_notifications", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("payment_notifications", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("prescription_notifications", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("medicine_reminders", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("follow_up_reminders", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("lab_report_notifications", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("general_notifications", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("promotional_notifications", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("user_id"),
    )
    op.create_index(
        "ix_whatsapp_preferences_user_id",
        "whatsapp_preferences",
        ["user_id"],
        unique=True,
    )

    op.create_table(
        "whatsapp_messages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("direction", sa.Enum("OUTBOUND", "INBOUND", name="whatsapp_message_direction"), nullable=False),
        sa.Column("status", sa.Enum("QUEUED", "SENT", "DELIVERED", "READ", "FAILED", name="whatsapp_message_status"), nullable=False),
        sa.Column("recipient_phone", sa.String(length=30), nullable=True),
        sa.Column("provider_message_id", sa.String(length=255), nullable=True),
        sa.Column("template_name", sa.String(length=255), nullable=True),
        sa.Column("message_type", sa.String(length=50), nullable=False),
        sa.Column("payload", sa.Text(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index(
        "ix_whatsapp_messages_provider_message_id",
        "whatsapp_messages",
        ["provider_message_id"],
    )
    op.create_index(
        "ix_whatsapp_messages_user_id",
        "whatsapp_messages",
        ["user_id"],
    )
    op.create_index(
        "ix_whatsapp_messages_created_at",
        "whatsapp_messages",
        ["created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_whatsapp_messages_created_at", table_name="whatsapp_messages")
    op.drop_index("ix_whatsapp_messages_user_id", table_name="whatsapp_messages")
    op.drop_index("ix_whatsapp_messages_provider_message_id", table_name="whatsapp_messages")
    op.drop_table("whatsapp_messages")
    op.drop_index("ix_whatsapp_preferences_user_id", table_name="whatsapp_preferences")
    op.drop_table("whatsapp_preferences")
    op.drop_index("ix_whatsapp_verifications_user_id", table_name="whatsapp_verifications")
    op.drop_table("whatsapp_verifications")
