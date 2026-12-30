"""Schedule ranges and link-scoped questions."""

import sqlalchemy as sa
from alembic import op

revision = "5c0f1a02b682"
down_revision = "9f1ae70ce3ca"


def upgrade() -> None:
    op.drop_column("plans", "zone")
    op.add_column("items", sa.Column("end_time", sa.Time()))
    op.create_check_constraint(
        "ordered_item_times",
        "items",
        "end_time IS NULL OR (start_time IS NOT NULL AND end_time > start_time)",
    )
    op.add_column(
        "shares", sa.Column("questions", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.alter_column("shares", "questions", server_default=None)
    op.create_check_constraint("active_questions", "shares", "active OR NOT questions")
    op.create_table(
        "questions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "plan_id", sa.Integer(), sa.ForeignKey("plans.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("generation", sa.Integer(), nullable=False),
        sa.Column("submission_id", sa.Uuid(), nullable=False),
        sa.Column("message", sa.String(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("topic", sa.String()),
        sa.Column("answer", sa.String()),
        sa.Column("answered_at", sa.DateTime(timezone=True)),
        sa.Column("closed", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("plan_id", "generation", "submission_id"),
        sa.CheckConstraint(
            "(topic IS NULL AND answer IS NULL AND answered_at IS NULL) OR "
            "(topic IS NOT NULL AND answer IS NOT NULL AND answered_at IS NOT NULL)",
            name="complete_answer",
        ),
    )


def downgrade() -> None:
    op.drop_table("questions")
    op.drop_constraint("active_questions", "shares")
    op.drop_column("shares", "questions")
    op.drop_constraint("ordered_item_times", "items")
    op.drop_column("items", "end_time")
    op.add_column("plans", sa.Column("zone", sa.String(100)))
