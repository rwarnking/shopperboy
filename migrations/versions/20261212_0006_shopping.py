"""Shopping lists, purchase items and correction history.

Revision ID: 20261212_0006
Revises: 20261212_0005
"""

from alembic import op
import sqlalchemy as sa

revision = "20261212_0006"
down_revision = "20261212_0005"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "shopping_lists",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("household_id", sa.Integer(), sa.ForeignKey("households.id"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("archived", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
    )
    op.create_index("ix_shopping_lists_household", "shopping_lists", ["household_id"])
    op.create_table(
        "shopping_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("list_id", sa.Integer(), sa.ForeignKey("shopping_lists.id"), nullable=False),
        sa.Column("item_id", sa.Integer(), sa.ForeignKey("grocery_items.id")),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id")),
        sa.Column("category_id", sa.Integer(), sa.ForeignKey("grocery_categories.id"), nullable=False),
        sa.Column("quantity_micros", sa.BigInteger(), nullable=False),
        sa.Column("unit", sa.String(10), nullable=False),
        sa.Column("note", sa.String(500)),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("completed_at", sa.DateTime()),
        sa.Column("archived", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("(item_id IS NOT NULL AND product_id IS NULL) OR "
                           "(item_id IS NULL AND product_id IS NOT NULL)"),
        sa.CheckConstraint("quantity_micros > 0"),
        sa.CheckConstraint("unit IN ('count', 'package', 'g', 'kg', 'ml', 'l')"),
        sa.CheckConstraint("unit NOT IN ('count', 'package') OR quantity_micros % 1000000 = 0"),
    )
    op.create_index("ix_shopping_items_list_category", "shopping_items", ["list_id", "category_id"])
    op.create_table(
        "purchase_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("transaction_id", sa.Integer(), sa.ForeignKey("money_transactions.id"), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id")),
        sa.Column("item_id", sa.Integer(), sa.ForeignKey("grocery_items.id")),
        sa.Column("category_id", sa.Integer(), sa.ForeignKey("grocery_categories.id")),
        sa.Column("shopping_item_id", sa.Integer(), sa.ForeignKey("shopping_items.id")),
        sa.Column("description", sa.String(255), nullable=False),
        sa.Column("quantity_micros", sa.BigInteger(), nullable=False),
        sa.Column("unit", sa.String(10), nullable=False),
        sa.Column("unit_price_cents", sa.BigInteger()),
        sa.Column("total_cents", sa.BigInteger(), nullable=False),
        sa.Column("adjustment_cents", sa.BigInteger()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("quantity_micros > 0"),
        sa.CheckConstraint("total_cents >= 0"),
        sa.CheckConstraint("unit_price_cents IS NULL OR unit_price_cents >= 0"),
        sa.CheckConstraint("unit IN ('count', 'package', 'g', 'kg', 'ml', 'l')"),
        sa.CheckConstraint("unit NOT IN ('count', 'package') OR quantity_micros % 1000000 = 0"),
        sa.UniqueConstraint("shopping_item_id", name="uq_purchase_shopping_item"),
    )
    op.create_index("ix_purchase_product", "purchase_items", ["product_id"])
    op.create_index("ix_purchase_transaction", "purchase_items", ["transaction_id"])
    op.create_table(
        "purchase_revisions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("purchase_id", sa.Integer(), sa.ForeignKey("purchase_items.id"), nullable=False),
        sa.Column("previous", sa.JSON(), nullable=False),
        sa.Column("changed_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("changed_at", sa.DateTime(), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False),
    )
    op.create_index("ix_purchase_revisions_item", "purchase_revisions", ["purchase_id"])


def downgrade():
    op.drop_table("purchase_revisions")
    op.drop_table("purchase_items")
    op.drop_table("shopping_items")
    op.drop_table("shopping_lists")
