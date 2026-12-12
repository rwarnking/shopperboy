"""Shared grocery catalog, proposals and personal ratings.

Revision ID: 20261212_0003
Revises: 20261212_0002
"""

from alembic import op
import sqlalchemy as sa

revision = "20261212_0003"
down_revision = "20261212_0002"
branch_labels = None
depends_on = None

SEED = {
    "Fruit": ["Apple", "Banana", "Orange", "Lemon", "Pear", "Grapes", "Strawberry"],
    "Vegetables": ["Tomato", "Potato", "Onion", "Carrot", "Cucumber", "Bell pepper",
                   "Broccoli", "Lettuce"],
    "Dairy and alternatives": ["Milk", "Yogurt", "Cheese", "Butter", "Cream",
                               "Plant-based milk"],
    "Meat, fish and alternatives": ["Chicken", "Minced meat", "Fish", "Tofu"],
    "Bakery": ["Bread", "Bread roll"],
    "Pantry": ["Pasta", "Rice", "Flour", "Sugar", "Salt", "Cooking oil", "Oats",
               "Canned tomatoes"],
    "Drinks": ["Water", "Coffee", "Tea", "Juice", "Cola"],
    "Other groceries": ["Egg", "Beans", "Lentils", "Nuts"],
}


def upgrade():
    op.create_table(
        "grocery_categories",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("name_key", sa.String(300), nullable=False, unique=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("merged_into_id", sa.Integer(), sa.ForeignKey("grocery_categories.id")),
    )
    op.create_table(
        "grocery_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("name_key", sa.String(300), nullable=False, unique=True),
        sa.Column("category_id", sa.Integer(), sa.ForeignKey("grocery_categories.id"), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
    )
    op.create_index("ix_grocery_items_category_id", "grocery_items", ["category_id"])
    op.create_table(
        "products",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("item_id", sa.Integer(), sa.ForeignKey("grocery_items.id"), nullable=False),
        sa.Column("brand", sa.String(100)),
        sa.Column("variant", sa.String(100)),
        sa.Column("package_info", sa.String(100)),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
    )
    op.create_index("ix_products_item_id", "products", ["item_id"])
    op.create_table(
        "catalog_proposals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("proposer_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("operation", sa.String(10), nullable=False),
        sa.Column("item_target_id", sa.Integer(), sa.ForeignKey("grocery_items.id")),
        sa.Column("product_target_id", sa.Integer(), sa.ForeignKey("products.id")),
        sa.Column("target_version", sa.Integer()),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("resolved_item_id", sa.Integer(), sa.ForeignKey("grocery_items.id")),
        sa.Column("resolved_product_id", sa.Integer(), sa.ForeignKey("products.id")),
        sa.Column("reviewed_by_id", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("created_timezone", sa.String(64), nullable=False),
        sa.Column("reviewed_at", sa.DateTime()),
        sa.Column("reviewed_timezone", sa.String(64)),
        sa.CheckConstraint("kind IN ('item', 'product')"),
        sa.CheckConstraint("operation IN ('create', 'update')"),
        sa.CheckConstraint("status IN ('pending', 'accepted', 'rejected')"),
        sa.CheckConstraint(
            "(operation = 'create' AND item_target_id IS NULL "
            "AND product_target_id IS NULL AND target_version IS NULL) OR "
            "(operation = 'update' AND target_version IS NOT NULL AND "
            "((kind = 'item' AND item_target_id IS NOT NULL "
            "AND product_target_id IS NULL) OR "
            "(kind = 'product' AND product_target_id IS NOT NULL "
            "AND item_target_id IS NULL)))"
        ),
        sa.CheckConstraint(
            "(resolved_item_id IS NULL OR kind = 'item') AND "
            "(resolved_product_id IS NULL OR kind = 'product')"
        ),
    )
    op.create_index("ix_proposals_owner_status", "catalog_proposals", ["proposer_id", "status"])
    op.create_table(
        "ratings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("item_id", sa.Integer(), sa.ForeignKey("grocery_items.id")),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id")),
        sa.CheckConstraint(
            "(item_id IS NOT NULL AND product_id IS NULL) OR "
            "(item_id IS NULL AND product_id IS NOT NULL)"
        ),
        sa.UniqueConstraint("user_id", "item_id"),
        sa.UniqueConstraint("user_id", "product_id"),
    )
    op.create_index("ix_ratings_user_id", "ratings", ["user_id"])
    op.create_table(
        "rating_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("rating_id", sa.Integer(), sa.ForeignKey("ratings.id"), nullable=False),
        sa.Column("value", sa.Integer(), nullable=False),
        sa.Column("comment", sa.String(2000)),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("created_timezone", sa.String(64), nullable=False),
        sa.Column("modified_at", sa.DateTime(), nullable=False),
        sa.Column("modified_timezone", sa.String(64), nullable=False),
        sa.CheckConstraint("value >= 0 AND value <= 10 AND value = CAST(value AS INTEGER)"),
    )
    op.create_index("ix_rating_entries_rating_time", "rating_entries", ["rating_id", "created_at"])
    op.create_table(
        "rating_observations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("rating_id", sa.Integer(), sa.ForeignKey("ratings.id"), nullable=False),
        sa.Column("entry_id", sa.Integer(), sa.ForeignKey("rating_entries.id"), nullable=False),
        sa.Column("value", sa.Integer(), nullable=False),
        sa.Column("comment", sa.String(2000)),
        sa.Column("recorded_at", sa.DateTime(), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.CheckConstraint("value >= 0 AND value <= 10 AND value = CAST(value AS INTEGER)"),
    )
    op.create_index(
        "ix_rating_observations_rating_time", "rating_observations", ["rating_id", "recorded_at"]
    )
    categories = sa.table(
        "grocery_categories", sa.column("id", sa.Integer), sa.column("name", sa.String),
        sa.column("name_key", sa.String), sa.column("active", sa.Boolean),
    )
    items = sa.table(
        "grocery_items", sa.column("id", sa.Integer), sa.column("name", sa.String),
        sa.column("name_key", sa.String), sa.column("category_id", sa.Integer),
        sa.column("active", sa.Boolean), sa.column("version", sa.Integer),
    )
    op.bulk_insert(categories, [
        {"name": name, "name_key": name.casefold(), "active": True}
        for name in SEED
    ])
    for category, names in SEED.items():
        for name in names:
            op.execute(
                sa.insert(items).from_select(
                    ["name", "name_key", "category_id", "active", "version"],
                    sa.select(
                        op.inline_literal(name), op.inline_literal(name.casefold()),
                        categories.c.id, op.inline_literal(True), op.inline_literal(1),
                    ).where(categories.c.name_key == op.inline_literal(category.casefold())),
                )
            )


def downgrade():
    op.drop_table("rating_observations")
    op.drop_table("rating_entries")
    op.drop_table("ratings")
    op.drop_table("catalog_proposals")
    op.drop_table("products")
    op.drop_table("grocery_items")
    op.drop_table("grocery_categories")
