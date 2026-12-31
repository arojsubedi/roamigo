"""Add optional account display name"""

import sqlalchemy as sa
from alembic import op

revision = "9f1ae70ce3ca"
down_revision = "6ea8f2a21966"


def upgrade() -> None:
    op.add_column("accounts", sa.Column("display_name", sa.String(80), nullable=True))


def downgrade() -> None:
    op.drop_column("accounts", "display_name")
