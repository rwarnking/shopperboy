"""Household money accounts, transactions, transfers and corrections.

Revision ID: 20261212_0004
Revises: 20261212_0003
"""

from alembic import op
import sqlalchemy as sa

revision = "20261212_0004"
down_revision = "20261212_0003"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "money_accounts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("household_id", sa.Integer(), sa.ForeignKey("households.id"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("opening_cents", sa.BigInteger(), nullable=False),
        sa.Column("opening_date", sa.Date(), nullable=False),
        sa.Column("opening_timezone", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("kind IN ('bank', 'credit', 'cash')"),
    )
    op.create_index("ix_money_accounts_household", "money_accounts", ["household_id"])
    op.create_table(
        "money_settings",
        sa.Column("household_id", sa.Integer(), sa.ForeignKey("households.id"), primary_key=True),
        sa.Column("default_account_id", sa.Integer(), sa.ForeignKey("money_accounts.id")),
    )
    op.create_table(
        "money_account_revisions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("money_accounts.id"), nullable=False),
        sa.Column("previous", sa.JSON(), nullable=False),
        sa.Column("changed_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("changed_at", sa.DateTime(), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False),
    )
    op.create_index("ix_money_account_revision", "money_account_revisions", ["account_id"])
    op.create_table(
        "money_categories",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("household_id", sa.Integer(), sa.ForeignKey("households.id"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
    )
    op.create_index("ix_money_categories_household", "money_categories", ["household_id"])
    op.create_table(
        "money_transactions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("household_id", sa.Integer(), sa.ForeignKey("households.id"), nullable=False),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("money_accounts.id"), nullable=False),
        sa.Column("category_id", sa.Integer(), sa.ForeignKey("money_categories.id"), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("amount_cents", sa.BigInteger(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("time", sa.Time()),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("description", sa.String(255), nullable=False),
        sa.Column("source", sa.String(100), nullable=False),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("modified_at", sa.DateTime(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("kind IN ('income', 'expense')"),
        sa.CheckConstraint("amount_cents >= 0"),
    )
    op.create_index(
        "ix_money_transactions_household_date", "money_transactions", ["household_id", "date"]
    )
    op.create_table(
        "money_transaction_revisions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("transaction_id", sa.Integer(), sa.ForeignKey("money_transactions.id"),
                  nullable=False),
        sa.Column("previous", sa.JSON(), nullable=False),
        sa.Column("changed_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("changed_at", sa.DateTime(), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False),
    )
    op.create_index(
        "ix_money_revision_transaction", "money_transaction_revisions", ["transaction_id"]
    )
    op.create_table(
        "money_transfers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("household_id", sa.Integer(), sa.ForeignKey("households.id"), nullable=False),
        sa.Column("source_account_id", sa.Integer(), sa.ForeignKey("money_accounts.id"),
                  nullable=False),
        sa.Column("destination_account_id", sa.Integer(), sa.ForeignKey("money_accounts.id"),
                  nullable=False),
        sa.Column("amount_cents", sa.BigInteger(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("time", sa.Time()),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("description", sa.String(255)),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("source_account_id != destination_account_id"),
        sa.CheckConstraint("amount_cents >= 0"),
    )
    op.create_index(
        "ix_money_transfers_household_date", "money_transfers", ["household_id", "date"]
    )
    op.create_table(
        "money_transfer_revisions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("transfer_id", sa.Integer(), sa.ForeignKey("money_transfers.id"), nullable=False),
        sa.Column("previous", sa.JSON(), nullable=False),
        sa.Column("changed_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("changed_at", sa.DateTime(), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False),
    )
    op.create_index("ix_money_transfer_revision", "money_transfer_revisions", ["transfer_id"])


def downgrade():
    op.drop_table("money_transfer_revisions")
    op.drop_table("money_transfers")
    op.drop_table("money_transaction_revisions")
    op.drop_table("money_transactions")
    op.drop_table("money_categories")
    op.drop_table("money_account_revisions")
    op.drop_table("money_settings")
    op.drop_table("money_accounts")
