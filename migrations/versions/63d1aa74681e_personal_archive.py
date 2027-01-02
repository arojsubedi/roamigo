"""Store archive choices per account and plan."""

import sqlalchemy as sa
from alembic import op

revision = "63d1aa74681e"
down_revision = "5c14fc3687ae"


def upgrade() -> None:
    op.create_table(
        "plan_archives",
        sa.Column(
            "account_id",
            sa.Integer(),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "plan_id", sa.Integer(), sa.ForeignKey("plans.id", ondelete="CASCADE"), primary_key=True
        ),
    )


def downgrade() -> None:
    op.drop_table("plan_archives")
