"""Users, households, sessions, invitations, and main-admin.

Revision ID: 20261212_0002
Revises: 20261212_0001
"""

from alembic import op
import sqlalchemy as sa

revision = "20261212_0002"
down_revision = "20261212_0001"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "households",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("merged_into_id", sa.Integer(), sa.ForeignKey("households.id")),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("username", sa.String(40), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("household_id", sa.Integer(), sa.ForeignKey("households.id"), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("is_admin", sa.Boolean(), nullable=False),
        sa.CheckConstraint("role IN ('read-only', 'read-and-write')", name="user_role_valid"),
    )
    op.create_table(
        "main_admin",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False, unique=True),
        sa.CheckConstraint("id = 1", name="main_admin_singleton"),
    )
    op.create_table(
        "login_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "household_invitations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source_id", sa.Integer(), sa.ForeignKey("households.id"), nullable=False),
        sa.Column("target_id", sa.Integer(), sa.ForeignKey("households.id"), nullable=False),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("status IN ('pending', 'accepted', 'cancelled')"),
        sa.CheckConstraint("source_id != target_id"),
    )
    op.create_index("ix_users_household_id", "users", ["household_id"])
    op.create_index("ix_login_sessions_user_id", "login_sessions", ["user_id"])
    op.create_index(
        "ix_invitations_source_status", "household_invitations", ["source_id", "status"]
    )
    op.create_index(
        "ix_invitations_target_status", "household_invitations", ["target_id", "status"]
    )


def downgrade():
    op.drop_table("household_invitations")
    op.drop_table("login_sessions")
    op.drop_table("main_admin")
    op.drop_table("users")
    op.drop_table("households")
