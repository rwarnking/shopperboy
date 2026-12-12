"""Household inventory and stock movement history.

Revision ID: 20261212_0007
Revises: 20261212_0006
"""

from alembic import op
import sqlalchemy as sa

revision = "20261212_0007"
down_revision = "20261212_0006"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "inventory_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("household_id", sa.Integer(), sa.ForeignKey("households.id"), nullable=False),
        sa.Column("item_id", sa.Integer(), sa.ForeignKey("grocery_items.id")),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id")),
        sa.Column("purchase_id", sa.Integer(), sa.ForeignKey("purchase_items.id")),
        sa.Column("shopping_item_id", sa.Integer(), sa.ForeignKey("shopping_items.id")),
        sa.Column("quantity_base", sa.BigInteger(), nullable=False),
        sa.Column("unit", sa.String(10), nullable=False),
        sa.Column("acquisition_date", sa.Date(), nullable=False),
        sa.Column("location", sa.String(20)),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("(item_id IS NOT NULL AND product_id IS NULL) OR "
                           "(item_id IS NULL AND product_id IS NOT NULL)"),
        sa.CheckConstraint("quantity_base >= 0 AND quantity_base <= 999999999999999999"),
        sa.CheckConstraint("unit IN ('count', 'package', 'g', 'kg', 'ml', 'l')"),
        sa.CheckConstraint("unit NOT IN ('count', 'package') OR quantity_base % 1000000 = 0"),
        sa.CheckConstraint("location IS NULL OR location IN "
                           "('pantry', 'refrigerator', 'freezer', 'bathroom', 'other')"),
        sa.UniqueConstraint("purchase_id", name="uq_inventory_purchase"),
        sa.UniqueConstraint("shopping_item_id", name="uq_inventory_shopping_item"),
    )
    op.create_index("ix_inventory_household", "inventory_entries", ["household_id"])
    op.create_table(
        "inventory_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("entry_id", sa.Integer(), sa.ForeignKey("inventory_entries.id"), nullable=False),
        sa.Column("request_key", sa.String(36), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("delta_base", sa.BigInteger(), nullable=False),
        sa.Column("quantity", sa.String(30), nullable=False),
        sa.Column("unit", sa.String(10), nullable=False),
        sa.Column("note", sa.String(500)),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.UniqueConstraint("request_key", name="uq_inventory_event_request"),
    )
    op.create_index("ix_inventory_events_entry", "inventory_events", ["entry_id"])


def downgrade():
    op.drop_table("inventory_events")
    op.drop_table("inventory_entries")
