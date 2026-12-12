"""Household media, activity and individual ratings.

Revision ID: 20261212_0010
Revises: 20261212_0009
"""

from alembic import op
import sqlalchemy as sa

revision = "20261212_0010"
down_revision = "20261212_0009"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "media_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("household_id", sa.Integer(), sa.ForeignKey("households.id"), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("parent_id", sa.Integer(), sa.ForeignKey("media_items.id")),
        sa.Column("number", sa.Integer()),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.String(2000)),
        sa.Column("release_year", sa.Integer()),
        sa.Column("duration_minutes", sa.Integer()),
        sa.Column("completed", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("kind IN ('movie', 'series', 'season', 'episode', 'book', 'game')"),
        sa.CheckConstraint("(kind IN ('season', 'episode') AND parent_id IS NOT NULL) OR "
                           "(kind NOT IN ('season', 'episode') AND parent_id IS NULL)"),
        sa.CheckConstraint("number IS NULL OR (kind IN ('season', 'episode') AND number > 0)"),
        sa.CheckConstraint("duration_minutes IS NULL OR duration_minutes > 0"),
        sa.CheckConstraint("release_year IS NULL OR (release_year >= 1 AND release_year <= 9999)"),
        sa.UniqueConstraint("parent_id", "number", name="uq_media_parent_number"),
    )
    op.create_index("ix_media_household_kind", "media_items", ["household_id", "kind"])
    op.create_index("ix_media_parent", "media_items", ["parent_id"])
    op.create_table(
        "media_activities",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("item_id", sa.Integer(), sa.ForeignKey("media_items.id"), nullable=False),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("request_key", sa.String(36), nullable=False, unique=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("activity_type", sa.String(10), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("progress_minutes", sa.Integer()),
        sa.Column("note", sa.String(2000)),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("activity_type IN ('watch', 'read', 'play')"),
        sa.CheckConstraint("duration_minutes > 0"),
        sa.CheckConstraint("progress_minutes IS NULL OR progress_minutes >= 0"),
    )
    op.create_index("ix_media_activity_item_time", "media_activities", ["item_id", "started_at"])
    op.create_table(
        "media_ratings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("item_id", sa.Integer(), sa.ForeignKey("media_items.id"), nullable=False),
        sa.UniqueConstraint("user_id", "item_id"),
    )
    op.create_table(
        "media_rating_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("rating_id", sa.Integer(), sa.ForeignKey("media_ratings.id"), nullable=False),
        sa.Column("value", sa.Integer(), nullable=False),
        sa.Column("comment", sa.String(2000)),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("created_timezone", sa.String(64), nullable=False),
        sa.Column("modified_at", sa.DateTime(), nullable=False),
        sa.Column("modified_timezone", sa.String(64), nullable=False),
        sa.CheckConstraint("value >= 0 AND value <= 10 AND value = CAST(value AS INTEGER)"),
    )
    op.create_index("ix_media_rating_entries_rating", "media_rating_entries", ["rating_id"])


def downgrade():
    op.drop_index("ix_media_rating_entries_rating", table_name="media_rating_entries")
    op.drop_table("media_rating_entries")
    op.drop_table("media_ratings")
    op.drop_index("ix_media_activity_item_time", table_name="media_activities")
    op.drop_table("media_activities")
    op.drop_index("ix_media_parent", table_name="media_items")
    op.drop_index("ix_media_household_kind", table_name="media_items")
    op.drop_table("media_items")
