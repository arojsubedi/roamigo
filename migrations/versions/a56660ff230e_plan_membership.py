"""Separate membership and contribution history from invitation links."""

import sqlalchemy as sa
from alembic import op

revision = "a56660ff230e"
down_revision = "f3caa451728c"


def upgrade() -> None:
    # The old private display name must never become public without confirmation.
    op.add_column("accounts", sa.Column("full_name", sa.String(80)))
    op.add_column(
        "shared_access", sa.Column("status", sa.String(10), nullable=False, server_default="joined")
    )
    op.alter_column("shared_access", "status", server_default=None)
    op.add_column(
        "shared_access",
        sa.Column(
            "token",
            sa.Uuid(),
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
            unique=True,
        ),
    )
    op.create_check_constraint(
        "membership_status", "shared_access", "status IN ('invited','joined','removed')"
    )
    op.drop_column("shared_access", "generation")
    op.create_index("ix_shared_access_plan_id", "shared_access", ["plan_id"])

    op.add_column(
        "questions", sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.execute("""UPDATE questions q SET archived = true WHERE q.author_id IS NULL
                 OR NOT EXISTS (SELECT FROM shares s WHERE s.plan_id=q.plan_id AND s.generation=q.generation)""")
    for table in ("ideas", "questions"):
        # Older links allowed the same retry ID in different generations.
        op.execute(f"""UPDATE {table} a SET submission_id=gen_random_uuid()
          WHERE EXISTS (SELECT FROM {table} b WHERE a.plan_id=b.plan_id
             AND a.submission_id=b.submission_id AND a.generation<b.generation)""")
        op.drop_column(table, "generation")
        op.create_unique_constraint(
            f"{table}_plan_id_submission_id_key", table, ["plan_id", "submission_id"]
        )


def downgrade() -> None:
    for table in ("ideas", "questions"):
        op.drop_constraint(f"{table}_plan_id_submission_id_key", table)
        op.add_column(
            table, sa.Column("generation", sa.Integer(), nullable=False, server_default="0")
        )
        op.execute(
            f"UPDATE {table} a SET generation=s.generation FROM shares s WHERE a.plan_id=s.plan_id"
        )
        op.create_unique_constraint(
            f"{table}_plan_id_generation_submission_id_key",
            table,
            ["plan_id", "generation", "submission_id"],
        )
    op.execute("UPDATE questions SET generation=0 WHERE archived")
    op.drop_column("questions", "archived")
    op.drop_index("ix_shared_access_plan_id", table_name="shared_access")
    op.execute("DELETE FROM shared_access WHERE status <> 'joined'")
    op.drop_column("shared_access", "status")
    op.drop_column("shared_access", "token")
    op.add_column("shared_access", sa.Column("generation", sa.Integer()))
    op.drop_column("accounts", "full_name")
