"""Prevent a copied username from later inviting a different account."""

import sqlalchemy as sa
from alembic import op

revision = "5c14fc3687ae"
down_revision = "a56660ff230e"


def upgrade() -> None:
    op.create_table(
        "username_claims",
        sa.Column("username", sa.String(30), primary_key=True),
        sa.Column(
            "account_id",
            sa.Integer(),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
    )
    op.execute(
        "INSERT INTO username_claims (username, account_id) SELECT username, id FROM accounts WHERE username IS NOT NULL"
    )


def downgrade() -> None:
    op.drop_table("username_claims")
