"""Receipt confirmation and catalog proposal links.

Revision ID: 20261212_0009
Revises: 20261212_0008
"""

from alembic import op
import sqlalchemy as sa

revision = "20261212_0009"
down_revision = "20261212_0008"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "receipt_operations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("household_id", sa.Integer(), sa.ForeignKey("households.id"), nullable=False),
        sa.Column("request_key", sa.String(36), nullable=False, unique=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("transaction_id", sa.Integer(), sa.ForeignKey("money_transactions.id"),
                  nullable=False),
    )
    op.create_table(
        "receipt_proposals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("purchase_id", sa.Integer(), sa.ForeignKey("purchase_items.id"), nullable=False,
                  unique=True),
        sa.Column("proposal_id", sa.Integer(), sa.ForeignKey("catalog_proposals.id"), nullable=False),
    )
    op.create_index("ix_receipt_proposals_proposal", "receipt_proposals", ["proposal_id"])


def downgrade():
    op.drop_index("ix_receipt_proposals_proposal", table_name="receipt_proposals")
    op.drop_table("receipt_proposals")
    op.drop_table("receipt_operations")
