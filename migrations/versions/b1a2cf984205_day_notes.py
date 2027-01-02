"""One shared note per plan date, retained across range changes."""

import sqlalchemy as sa
from alembic import op

revision = "b1a2cf984205"
down_revision = "63d1aa74681e"


def upgrade() -> None:
    op.create_table(
        "day_notes",
        sa.Column(
            "plan_id", sa.Integer(), sa.ForeignKey("plans.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("note", sa.String(4000), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("day_notes")
