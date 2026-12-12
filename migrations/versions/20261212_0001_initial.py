"""Initial application schema.

Revision ID: 20261212_0001
Revises:
Create Date: 2026-12-12
"""

from alembic import op
import sqlalchemy as sa


revision = "20261212_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "settings",
        sa.Column("key", sa.String(length=100), nullable=False),
        sa.Column("value", sa.String(length=255), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )


def downgrade():
    op.drop_table("settings")
