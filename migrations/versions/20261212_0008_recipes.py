"""Recipes, meal calendar, cooking and recipe ratings.

Revision ID: 20261212_0008
Revises: 20261212_0007
"""

from alembic import op
import sqlalchemy as sa

revision = "20261212_0008"
down_revision = "20261212_0007"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "recipes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("household_id", sa.Integer(), sa.ForeignKey("households.id"), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("description", sa.String(2000)),
        sa.Column("instructions", sa.Text(), nullable=False),
        sa.Column("servings", sa.Integer(), nullable=False),
        sa.Column("preparation_minutes", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("servings > 0"),
        sa.CheckConstraint("preparation_minutes >= 0"),
    )
    op.create_index("ix_recipes_household", "recipes", ["household_id"])
    op.create_table(
        "recipe_ingredients",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("recipe_id", sa.Integer(), sa.ForeignKey("recipes.id"), nullable=False),
        sa.Column("item_id", sa.Integer(), sa.ForeignKey("grocery_items.id")),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id")),
        sa.Column("quantity_micros", sa.BigInteger(), nullable=False),
        sa.Column("unit", sa.String(10), nullable=False),
        sa.CheckConstraint("(item_id IS NOT NULL AND product_id IS NULL) OR "
                           "(item_id IS NULL AND product_id IS NOT NULL)"),
        sa.CheckConstraint("quantity_micros > 0"),
        sa.CheckConstraint("unit IN ('count', 'package', 'g', 'kg', 'ml', 'l')"),
        sa.CheckConstraint("unit NOT IN ('count', 'package') OR quantity_micros % 1000000 = 0"),
    )
    op.create_index("ix_recipe_ingredients_recipe", "recipe_ingredients", ["recipe_id"])
    op.create_table(
        "recipe_meals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("household_id", sa.Integer(), sa.ForeignKey("households.id"), nullable=False),
        sa.Column("recipe_id", sa.Integer(), sa.ForeignKey("recipes.id"), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("active_date", sa.Date()),
        sa.Column("people", sa.Integer(), nullable=False),
        sa.Column("cooked_at", sa.DateTime()),
        sa.Column("snapshot", sa.JSON()),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("people > 0"),
        sa.CheckConstraint("active_date IS NULL OR active_date = date"),
        sa.UniqueConstraint("household_id", "active_date", name="uq_meal_household_date"),
    )
    op.create_index("ix_meal_household", "recipe_meals", ["household_id"])
    op.create_table(
        "recipe_operations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("household_id", sa.Integer(), sa.ForeignKey("households.id"), nullable=False),
        sa.Column("request_key", sa.String(36), nullable=False, unique=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
    )
    op.create_table(
        "recipe_meal_revisions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("meal_id", sa.Integer(), sa.ForeignKey("recipe_meals.id"), nullable=False),
        sa.Column("previous", sa.JSON(), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("changed_at", sa.DateTime(), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False),
    )
    op.create_index("ix_recipe_meal_revisions_meal_id", "recipe_meal_revisions", ["meal_id"])
    op.create_table(
        "recipe_ratings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("recipe_id", sa.Integer(), sa.ForeignKey("recipes.id"), nullable=False),
        sa.UniqueConstraint("user_id", "recipe_id"),
    )
    op.create_table(
        "recipe_rating_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("rating_id", sa.Integer(), sa.ForeignKey("recipe_ratings.id"), nullable=False),
        sa.Column("value", sa.Integer(), nullable=False),
        sa.Column("comment", sa.String(2000)),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("modified_at", sa.DateTime(), nullable=False),
        sa.Column("created_timezone", sa.String(64), nullable=False),
        sa.Column("modified_timezone", sa.String(64), nullable=False),
        sa.CheckConstraint("value >= 0 AND value <= 10 AND value = CAST(value AS INTEGER)"),
    )


def downgrade():
    op.drop_table("recipe_rating_entries")
    op.drop_table("recipe_ratings")
    op.drop_table("recipe_meal_revisions")
    op.drop_table("recipe_operations")
    op.drop_table("recipe_meals")
    op.drop_table("recipe_ingredients")
    op.drop_table("recipes")
