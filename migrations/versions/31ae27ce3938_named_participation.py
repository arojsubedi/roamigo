"""Account access and named contributions."""

import sqlalchemy as sa
from alembic import op

revision = "31ae27ce3938"
down_revision = "2b765351c872"


def upgrade() -> None:
    op.create_table(
        "shared_access",
        sa.Column(
            "account_id",
            sa.Integer(),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "plan_id", sa.Integer(), sa.ForeignKey("plans.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("generation", sa.Integer(), nullable=False),
    )
    for table in ("questions", "ideas"):
        op.add_column(table, sa.Column("author_id", sa.Integer(), sa.ForeignKey("accounts.id")))
    op.drop_constraint("complete_answer", "questions")
    op.create_check_constraint(
        "complete_answer", "questions", "(answer IS NULL) = (answered_at IS NULL)"
    )


def downgrade() -> None:
    op.drop_constraint("complete_answer", "questions")
    op.execute(
        "UPDATE questions SET topic = left(message, 200) WHERE topic IS NULL AND answer IS NOT NULL"
    )
    op.create_check_constraint(
        "complete_answer",
        "questions",
        "(topic IS NULL AND answer IS NULL AND answered_at IS NULL) OR (topic IS NOT NULL AND answer IS NOT NULL AND answered_at IS NOT NULL)",
    )
    for table in ("questions", "ideas"):
        op.drop_column(table, "author_id")
    op.drop_table("shared_access")
