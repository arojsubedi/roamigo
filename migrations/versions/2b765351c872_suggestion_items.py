"""Link a suggestion to a stop while preserving its original retry identity."""

import sqlalchemy as sa
from alembic import op

revision = "2b765351c872"
down_revision = "5c0f1a02b682"


def upgrade() -> None:
    op.add_column("ideas", sa.Column("submitted_item_id", sa.Integer()))
    op.add_column("ideas", sa.Column("item_id", sa.Integer()))
    op.create_foreign_key("idea_item", "ideas", "items", ["item_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_ideas_item_id", "ideas", ["item_id"])


def downgrade() -> None:
    op.drop_column("ideas", "item_id")
    op.drop_column("ideas", "submitted_item_id")
