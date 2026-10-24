"""news processing: item labels/extractions, entity links, grouping reasons, run analysis progress

Adds
* item_extractions: one processing result per item content version (reporting label decided by
  code, category, importance, optional model summary/provenance),
* item_entities: driver/constructor/race/regulation links resolved by code,
* story_items.link_reason/link_score: why the grouping step put an item in a story,
* refresh_runs phase + analysis counters so the UI can show refresh progress.

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-24 14:39:38.446627+00:00
"""
import os
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0003'
down_revision: str | None = '0002'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('item_entities',
    sa.Column('source_item_id', sa.Uuid(), nullable=False),
    sa.Column('entity_type', sa.Text(), nullable=False),
    sa.Column('entity_key', sa.Text(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('method', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("btrim(entity_key) <> ''", name=op.f('ck_item_entities_entity_key_not_blank')),
    sa.CheckConstraint("entity_type IN ('driver', 'constructor', 'race', 'regulation')", name=op.f('ck_item_entities_entity_type')),
    sa.CheckConstraint("method IN ('rule', 'model')", name=op.f('ck_item_entities_method')),
    sa.ForeignKeyConstraint(['source_item_id'], ['source_items.id'], name=op.f('fk_item_entities_source_item_id_source_items'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('source_item_id', 'entity_type', 'entity_key', name=op.f('pk_item_entities'))
    )
    op.create_index('ix_item_entities_type_key', 'item_entities', ['entity_type', 'entity_key'], unique=False)
    op.create_table('item_extractions',
    sa.Column('source_item_id', sa.Uuid(), nullable=False),
    sa.Column('source_item_version_id', sa.Uuid(), nullable=False),
    sa.Column('content_hash', sa.Text(), nullable=False),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('attempts', sa.SmallInteger(), server_default=sa.text('0'), nullable=False),
    sa.Column('label', sa.Text(), nullable=False),
    sa.Column('label_basis', sa.Text(), nullable=False),
    sa.Column('category', sa.Text(), nullable=False),
    sa.Column('category_from_model', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('importance', sa.SmallInteger(), nullable=False),
    sa.Column('summary', sa.Text(), nullable=True),
    sa.Column('model_reporting', sa.Text(), nullable=True),
    sa.Column('model_importance', sa.SmallInteger(), nullable=True),
    sa.Column('uncertainties', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
    sa.Column('model_provider', sa.Text(), nullable=True),
    sa.Column('model_name', sa.Text(), nullable=True),
    sa.Column('prompt_version', sa.Text(), nullable=True),
    sa.Column('latency_ms', sa.Integer(), nullable=True),
    sa.Column('extracted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('validation', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("btrim(label_basis) <> ''", name=op.f('ck_item_extractions_label_basis_not_blank')),
    sa.CheckConstraint("category IN ('technical', 'team_driver', 'fia_regulation', 'race_weekend', 'result', 'other')", name=op.f('ck_item_extractions_category')),
    sa.CheckConstraint("label IN ('official', 'confirmed', 'analysis', 'rumour')", name=op.f('ck_item_extractions_label')),
    sa.CheckConstraint("status <> 'completed' OR (model_provider IS NOT NULL AND model_name IS NOT NULL AND prompt_version IS NOT NULL AND extracted_at IS NOT NULL)", name=op.f('ck_item_extractions_completed_has_provenance')),
    sa.CheckConstraint("status IN ('pending', 'completed', 'failed', 'skipped')", name=op.f('ck_item_extractions_status')),
    sa.CheckConstraint('attempts >= 0', name=op.f('ck_item_extractions_attempts_non_negative')),
    sa.CheckConstraint('importance BETWEEN 1 AND 5', name=op.f('ck_item_extractions_importance_range')),
    sa.CheckConstraint('model_importance IS NULL OR model_importance BETWEEN 1 AND 5', name=op.f('ck_item_extractions_model_importance_range')),
    sa.ForeignKeyConstraint(['source_item_id'], ['source_items.id'], name=op.f('fk_item_extractions_source_item_id_source_items'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['source_item_version_id'], ['source_item_versions.id'], name=op.f('fk_item_extractions_source_item_version_id_source_item_versions'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_item_extractions')),
    sa.UniqueConstraint('source_item_id', 'content_hash', name=op.f('uq_item_extractions_source_item_id_content_hash')),
    sa.UniqueConstraint('source_item_version_id', name=op.f('uq_item_extractions_source_item_version_id'))
    )
    op.create_index('ix_item_extractions_label', 'item_extractions', ['label'], unique=False)
    op.create_index('ix_item_extractions_status', 'item_extractions', ['status'], unique=False)
    op.add_column('refresh_runs', sa.Column('phase', sa.Text(), nullable=True))
    op.add_column('refresh_runs', sa.Column('items_processed', sa.Integer(), server_default=sa.text('0'), nullable=False))
    op.add_column('refresh_runs', sa.Column('items_extracted', sa.Integer(), server_default=sa.text('0'), nullable=False))
    op.add_column('refresh_runs', sa.Column('extraction_failures', sa.Integer(), server_default=sa.text('0'), nullable=False))
    op.add_column('refresh_runs', sa.Column('extraction_pending', sa.Integer(), server_default=sa.text('0'), nullable=False))
    op.add_column('refresh_runs', sa.Column('analysis_error', sa.Text(), nullable=True))
    # Autogenerate does not emit CHECK constraints for existing tables; added by hand.
    op.create_check_constraint(
        op.f('ck_refresh_runs_phase'), 'refresh_runs',
        "phase IS NULL OR phase IN ('fetching', 'analysing', 'done')",
    )
    op.create_check_constraint(
        op.f('ck_refresh_runs_analysis_counts_non_negative'), 'refresh_runs',
        'items_processed >= 0 AND items_extracted >= 0 AND extraction_failures >= 0 AND extraction_pending >= 0',
    )
    op.add_column('story_items', sa.Column('link_reason', sa.Text(), nullable=True))
    op.add_column('story_items', sa.Column('link_score', sa.Numeric(precision=4, scale=3), nullable=True))


def downgrade() -> None:
    if os.environ.get("ALLOW_DESTRUCTIVE_MIGRATIONS") != "1":
        raise RuntimeError(
            "Refusing to downgrade 0003: it drops item_extractions and item_entities. "
            "Set ALLOW_DESTRUCTIVE_MIGRATIONS=1 only for a disposable database."
        )
    op.drop_column('story_items', 'link_score')
    op.drop_column('story_items', 'link_reason')
    op.drop_constraint(op.f('ck_refresh_runs_analysis_counts_non_negative'), 'refresh_runs', type_='check')
    op.drop_constraint(op.f('ck_refresh_runs_phase'), 'refresh_runs', type_='check')
    op.drop_column('refresh_runs', 'analysis_error')
    op.drop_column('refresh_runs', 'extraction_pending')
    op.drop_column('refresh_runs', 'extraction_failures')
    op.drop_column('refresh_runs', 'items_extracted')
    op.drop_column('refresh_runs', 'items_processed')
    op.drop_column('refresh_runs', 'phase')
    op.drop_index('ix_item_extractions_status', table_name='item_extractions')
    op.drop_index('ix_item_extractions_label', table_name='item_extractions')
    op.drop_table('item_extractions')
    op.drop_index('ix_item_entities_type_key', table_name='item_entities')
    op.drop_table('item_entities')
