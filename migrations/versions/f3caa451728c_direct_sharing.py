"""Unique usernames and direct plan access."""

import sqlalchemy as sa
from alembic import op

revision = "f3caa451728c"
down_revision = "31ae27ce3938"


def upgrade() -> None:
    op.add_column("accounts", sa.Column("username", sa.String(30), unique=True))
    op.alter_column("shared_access", "generation", nullable=True)
    op.drop_constraint("shares_check", "shares")
    op.drop_constraint("active_questions", "shares")


def downgrade() -> None:
    op.execute("UPDATE shares SET suggestions = false, questions = false WHERE NOT active")
    op.create_check_constraint("active_questions", "shares", "active OR NOT questions")
    op.create_check_constraint("shares_check", "shares", "active OR NOT suggestions")
    op.execute("DELETE FROM shared_access WHERE generation IS NULL")
    op.alter_column("shared_access", "generation", nullable=False)
    op.drop_column("accounts", "username")
