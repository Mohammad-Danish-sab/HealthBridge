"""add medicine barcodes and expiry-tracked stock batches

Revision ID: 91d4a6c8e2f0
Revises: b7e5d4c2190a
Create Date: 2026-12-03
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "91d4a6c8e2f0"
down_revision: Union[str, None] = "b7e5d4c2190a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("medicines", sa.Column("barcode", sa.String(length=128), nullable=True))
    op.add_column("medicines", sa.Column("composition", sa.Text(), nullable=True))
    op.create_index("ix_medicines_barcode", "medicines", ["barcode"], unique=True)

    op.create_table(
        "medicine_batches",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("medicine_id", sa.Integer(), nullable=False),
        sa.Column("batch_number", sa.String(length=100), nullable=True),
        sa.Column("manufacturing_date", sa.Date(), nullable=True),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "quantity >= 0",
            name="ck_medicine_batches_quantity_nonnegative",
        ),
        sa.ForeignKeyConstraint(
            ["medicine_id"],
            ["medicines.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "medicine_id",
            "batch_number",
            name="uq_medicine_batches_number",
        ),
    )
    op.create_index("ix_medicine_batches_id", "medicine_batches", ["id"])
    op.create_index(
        "ix_medicine_batches_medicine_id",
        "medicine_batches",
        ["medicine_id"],
    )
    op.create_index(
        "ix_medicine_batches_expiry_date",
        "medicine_batches",
        ["expiry_date"],
    )

    op.create_table(
        "order_item_batches",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("order_item_id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "quantity > 0",
            name="ck_order_item_batches_quantity_positive",
        ),
        sa.ForeignKeyConstraint(
            ["order_item_id"],
            ["order_items.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["medicine_batches.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "order_item_id",
            "batch_id",
            name="uq_order_item_batches_allocation",
        ),
    )
    op.create_index("ix_order_item_batches_id", "order_item_batches", ["id"])
    op.create_index(
        "ix_order_item_batches_order_item_id",
        "order_item_batches",
        ["order_item_id"],
    )
    op.create_index(
        "ix_order_item_batches_batch_id",
        "order_item_batches",
        ["batch_id"],
    )

    connection = op.get_bind()
    existing_medicines = connection.execute(
        sa.text("SELECT id, stock_quantity FROM medicines")
    )
    for medicine_id, stock_quantity in existing_medicines:
        connection.execute(
            sa.text(
                """
                INSERT INTO medicine_batches
                    (medicine_id, batch_number, manufacturing_date, expiry_date, quantity)
                VALUES
                    (:medicine_id, :batch_number, NULL, NULL, :quantity)
                """
            ),
            {
                "medicine_id": medicine_id,
                "batch_number": f"LEGACY-{medicine_id}",
                "quantity": stock_quantity,
            },
        )


def downgrade() -> None:
    op.drop_index("ix_order_item_batches_batch_id", table_name="order_item_batches")
    op.drop_index(
        "ix_order_item_batches_order_item_id",
        table_name="order_item_batches",
    )
    op.drop_index("ix_order_item_batches_id", table_name="order_item_batches")
    op.drop_table("order_item_batches")
    op.drop_index(
        "ix_medicine_batches_expiry_date",
        table_name="medicine_batches",
    )
    op.drop_index(
        "ix_medicine_batches_medicine_id",
        table_name="medicine_batches",
    )
    op.drop_index("ix_medicine_batches_id", table_name="medicine_batches")
    op.drop_table("medicine_batches")
    op.drop_index("ix_medicines_barcode", table_name="medicines")
    op.drop_column("medicines", "composition")
    op.drop_column("medicines", "barcode")
