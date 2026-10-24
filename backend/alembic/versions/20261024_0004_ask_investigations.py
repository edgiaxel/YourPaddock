"""ask paddock: follow-up link and validated answer payload

Revision ID: 0004
Revises: 0003
Create Date: 2026-10-24 15:10:00.000000+00:00
"""
import os
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("investigations", sa.Column("parent_id", sa.Uuid(), nullable=True))
    op.add_column(
        "investigations",
        sa.Column(
            "answer_payload",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )
    op.create_foreign_key(
        op.f("fk_investigations_parent_id_investigations"),
        "investigations",
        "investigations",
        ["parent_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_investigations_parent_id", "investigations", ["parent_id"])


def downgrade() -> None:
    if os.environ.get("ALLOW_DESTRUCTIVE_MIGRATIONS") != "1":
        raise RuntimeError(
            "Refusing to downgrade 0004: it drops investigation follow-up links and stored answers. "
            "Set ALLOW_DESTRUCTIVE_MIGRATIONS=1 only for a disposable database."
        )
    op.drop_index("ix_investigations_parent_id", table_name="investigations")
    op.drop_constraint(op.f("fk_investigations_parent_id_investigations"), "investigations", type_="foreignkey")
    op.drop_column("investigations", "answer_payload")
    op.drop_column("investigations", "parent_id")
