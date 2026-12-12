"""Recurring financial rules and occurrence identities.

Revision ID: 20261212_0005
Revises: 20261212_0004
"""

from alembic import op
import sqlalchemy as sa

revision = "20261212_0005"
down_revision = "20261212_0004"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "recurring_rules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("household_id", sa.Integer(), sa.ForeignKey("households.id"), nullable=False),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("money_accounts.id"), nullable=False),
        sa.Column("category_id", sa.Integer(), sa.ForeignKey("money_categories.id"), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("amount_cents", sa.BigInteger(), nullable=False),
        sa.Column("frequency", sa.String(10), nullable=False),
        sa.Column("day", sa.Integer(), nullable=False),
        sa.Column("month", sa.Integer(), nullable=False),
        sa.Column("time", sa.Time(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date()),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("next_slot", sa.Date(), nullable=False),
        sa.Column("effective_at", sa.DateTime()),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("kind IN ('income', 'expense')"),
        sa.CheckConstraint("frequency IN ('weekly', 'monthly', 'yearly')"),
        sa.CheckConstraint("amount_cents >= 0"),
        sa.CheckConstraint("day >= 1 AND day <= 31"),
        sa.CheckConstraint("month >= 1 AND month <= 12"),
    )
    op.create_index("ix_recurring_rules_household", "recurring_rules", ["household_id"])
    op.create_table(
        "recurring_occurrences",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("rule_id", sa.Integer(), sa.ForeignKey("recurring_rules.id"), nullable=False),
        sa.Column("frequency", sa.String(10), nullable=False),
        sa.Column("slot", sa.Date(), nullable=False),
        sa.Column("transaction_id", sa.Integer(), sa.ForeignKey("money_transactions.id")),
        sa.Column("skipped", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("rule_id", "frequency", "slot", name="uq_recurring_occurrence_slot"),
        sa.UniqueConstraint("transaction_id", name="uq_recurring_occurrence_transaction"),
        sa.CheckConstraint(
            "(skipped AND transaction_id IS NULL) OR "
            "(NOT skipped AND transaction_id IS NOT NULL)"
        ),
    )
    op.create_index("ix_recurring_occurrences_rule", "recurring_occurrences", ["rule_id"])


def downgrade():
    op.drop_table("recurring_occurrences")
    op.drop_table("recurring_rules")
