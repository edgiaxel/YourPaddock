"""refresh run source results

Adds refresh_run_sources: one row per source per refresh run, so a failed check, an empty
result, an unchanged result and a partial result are distinguishable and queryable.

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-23 18:59:24.694170+00:00
"""
import os
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0002'
down_revision: str | None = '0001'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('refresh_run_sources',
    sa.Column('refresh_run_id', sa.Uuid(), nullable=False),
    sa.Column('source_id', sa.Uuid(), nullable=False),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('finished_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('requests_made', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('items_discovered', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('items_new', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('items_updated', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('items_unchanged', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('items_invalid', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('error_kind', sa.Text(), nullable=True),
    sa.Column('error_message', sa.Text(), nullable=True),
    sa.Column('warnings', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint("(status IN ('failed', 'partial')) = (error_message IS NOT NULL)", name=op.f('ck_refresh_run_sources_error_message_iff_failed_or_partial')),
    sa.CheckConstraint("error_kind IS NULL OR error_kind IN ('network', 'timeout', 'http_status', 'rate_limited', 'blocked', 'parse', 'budget', 'internal', 'database')", name=op.f('ck_refresh_run_sources_error_kind')),
    sa.CheckConstraint("status IN ('success', 'no_changes', 'empty', 'partial', 'failed')", name=op.f('ck_refresh_run_sources_status')),
    sa.CheckConstraint('finished_at >= started_at', name=op.f('ck_refresh_run_sources_finished_after_started')),
    sa.CheckConstraint('items_discovered >= 0 AND items_new >= 0 AND items_updated >= 0 AND items_unchanged >= 0 AND items_invalid >= 0 AND requests_made >= 0', name=op.f('ck_refresh_run_sources_counts_non_negative')),
    sa.ForeignKeyConstraint(['refresh_run_id'], ['refresh_runs.id'], name=op.f('fk_refresh_run_sources_refresh_run_id_refresh_runs'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['source_id'], ['sources.id'], name=op.f('fk_refresh_run_sources_source_id_sources'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_refresh_run_sources')),
    sa.UniqueConstraint('refresh_run_id', 'source_id', name=op.f('uq_refresh_run_sources_refresh_run_id_source_id'))
    )
    op.create_index('ix_refresh_run_sources_source_id_started_at', 'refresh_run_sources', ['source_id', 'started_at'], unique=False)


def downgrade() -> None:
    if os.environ.get("ALLOW_DESTRUCTIVE_MIGRATIONS") != "1":
        raise RuntimeError(
            "Refusing to downgrade 0002: it drops refresh_run_sources and its history. "
            "Set ALLOW_DESTRUCTIVE_MIGRATIONS=1 only for a disposable database."
        )
    op.drop_index('ix_refresh_run_sources_source_id_started_at', table_name='refresh_run_sources')
    op.drop_table('refresh_run_sources')
