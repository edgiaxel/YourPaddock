"""initial schema

Creates every table in PROJECT_BRIEF.md section 8: sources, source_items,
source_item_versions, stories, story_items, claims, structured F1 data
(seasons, circuits, races, race_sessions, drivers, constructors, race_results,
driver_standings, constructor_standings), refresh_runs, investigations and
investigation_evidence.

Revision ID: 0001
Revises:
Create Date: 2026-10-23 18:42:22+00:00
"""
import os
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0001'
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # gen_random_uuid() is built in to PostgreSQL 13+ (Neon runs 14+); no extension needed.
    op.create_table('circuits',
    sa.Column('external_id', sa.Text(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('locality', sa.Text(), nullable=True),
    sa.Column('country', sa.Text(), nullable=True),
    sa.Column('latitude', sa.Numeric(precision=9, scale=6), nullable=True),
    sa.Column('longitude', sa.Numeric(precision=9, scale=6), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint('latitude IS NULL OR latitude BETWEEN -90 AND 90', name=op.f('ck_circuits_latitude_range')),
    sa.CheckConstraint('longitude IS NULL OR longitude BETWEEN -180 AND 180', name=op.f('ck_circuits_longitude_range')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_circuits')),
    sa.UniqueConstraint('external_id', name=op.f('uq_circuits_external_id'))
    )
    op.create_table('constructors',
    sa.Column('external_id', sa.Text(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('nationality', sa.Text(), nullable=True),
    sa.Column('url', sa.Text(), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_constructors')),
    sa.UniqueConstraint('external_id', name=op.f('uq_constructors_external_id'))
    )
    op.create_table('drivers',
    sa.Column('external_id', sa.Text(), nullable=False),
    sa.Column('code', sa.Text(), nullable=True),
    sa.Column('given_name', sa.Text(), nullable=False),
    sa.Column('family_name', sa.Text(), nullable=False),
    sa.Column('nationality', sa.Text(), nullable=True),
    sa.Column('url', sa.Text(), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint('code IS NULL OR char_length(code) = 3', name=op.f('ck_drivers_code_length')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_drivers')),
    sa.UniqueConstraint('external_id', name=op.f('uq_drivers_external_id'))
    )
    op.create_table('refresh_runs',
    sa.Column('trigger_type', sa.Text(), nullable=False),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('sources_attempted', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('items_discovered', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('items_new', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('items_updated', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('items_skipped', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('errors', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
    sa.Column('summary', sa.Text(), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint("status IN ('queued', 'running') OR finished_at IS NOT NULL", name=op.f('ck_refresh_runs_terminal_status_has_finished_at')),
    sa.CheckConstraint("status IN ('queued', 'running', 'success', 'partial_success', 'failed')", name=op.f('ck_refresh_runs_status')),
    sa.CheckConstraint("trigger_type IN ('manual', 'scheduled', 'startup')", name=op.f('ck_refresh_runs_trigger_type')),
    sa.CheckConstraint('finished_at IS NULL OR finished_at >= started_at', name=op.f('ck_refresh_runs_finished_after_started')),
    sa.CheckConstraint('sources_attempted >= 0 AND items_discovered >= 0 AND items_new >= 0 AND items_updated >= 0 AND items_skipped >= 0', name=op.f('ck_refresh_runs_counts_non_negative')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_refresh_runs'))
    )
    op.create_index('ix_refresh_runs_started_at', 'refresh_runs', ['started_at'], unique=False)
    op.create_index('ix_refresh_runs_status', 'refresh_runs', ['status'], unique=False)
    op.create_table('seasons',
    sa.Column('year', sa.SmallInteger(), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint('year BETWEEN 1950 AND 2200', name=op.f('ck_seasons_year_range')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_seasons')),
    sa.UniqueConstraint('year', name=op.f('uq_seasons_year'))
    )
    op.create_table('sources',
    sa.Column('slug', sa.Text(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('base_url', sa.Text(), nullable=False),
    sa.Column('source_type', sa.Text(), nullable=False),
    sa.Column('access_method', sa.Text(), nullable=False),
    sa.Column('enabled', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('terms_url', sa.Text(), nullable=True),
    sa.Column('terms_reviewed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('attribution_text', sa.Text(), nullable=True),
    sa.Column('owner', sa.Text(), nullable=True),
    sa.Column('rate_limit_seconds', sa.Numeric(), nullable=True),
    sa.Column('last_attempt_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_success_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_error', sa.Text(), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("access_method IN ('api', 'rss', 'html', 'browser')", name=op.f('ck_sources_access_method')),
    sa.CheckConstraint("source_type IN ('official', 'api', 'editorial', 'team', 'fia')", name=op.f('ck_sources_source_type')),
    sa.CheckConstraint('rate_limit_seconds IS NULL OR rate_limit_seconds >= 0', name=op.f('ck_sources_rate_limit_non_negative')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_sources')),
    sa.UniqueConstraint('slug', name=op.f('uq_sources_slug'))
    )
    op.create_table('stories',
    sa.Column('slug', sa.Text(), nullable=False),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('summary', sa.Text(), nullable=True),
    sa.Column('summary_model_provider', sa.Text(), nullable=True),
    sa.Column('summary_model_name', sa.Text(), nullable=True),
    sa.Column('summary_prompt_version', sa.Text(), nullable=True),
    sa.Column('summarized_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('category', sa.Text(), nullable=False),
    sa.Column('status', sa.Text(), server_default='developing', nullable=False),
    sa.Column('importance', sa.SmallInteger(), server_default=sa.text('3'), nullable=False),
    sa.Column('first_published_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("btrim(slug) <> ''", name=op.f('ck_stories_slug_not_blank')),
    sa.CheckConstraint("btrim(title) <> ''", name=op.f('ck_stories_title_not_blank')),
    sa.CheckConstraint("category IN ('technical', 'team_driver', 'fia_regulation', 'race_weekend', 'result', 'other')", name=op.f('ck_stories_category')),
    sa.CheckConstraint("status IN ('developing', 'confirmed', 'resolved', 'stale', 'disputed')", name=op.f('ck_stories_status')),
    sa.CheckConstraint('importance BETWEEN 1 AND 5', name=op.f('ck_stories_importance_range')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_stories')),
    sa.UniqueConstraint('slug', name=op.f('uq_stories_slug'))
    )
    op.create_index('ix_stories_category', 'stories', ['category'], unique=False)
    op.create_index('ix_stories_importance_last_updated_at', 'stories', ['importance', 'last_updated_at'], unique=False)
    op.create_index('ix_stories_last_updated_at', 'stories', ['last_updated_at'], unique=False)
    op.create_table('investigations',
    sa.Column('question', sa.Text(), nullable=False),
    sa.Column('story_id', sa.Uuid(), nullable=True),
    sa.Column('answer_markdown', sa.Text(), nullable=True),
    sa.Column('status', sa.Text(), server_default='running', nullable=False),
    sa.Column('model_provider', sa.Text(), nullable=True),
    sa.Column('model_name', sa.Text(), nullable=True),
    sa.Column('prompt_version', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint("btrim(question) <> ''", name=op.f('ck_investigations_question_not_blank')),
    sa.CheckConstraint("status IN ('running', 'completed', 'failed')", name=op.f('ck_investigations_status')),
    sa.ForeignKeyConstraint(['story_id'], ['stories.id'], name=op.f('fk_investigations_story_id_stories'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_investigations'))
    )
    op.create_index('ix_investigations_created_at', 'investigations', ['created_at'], unique=False)
    op.create_index('ix_investigations_story_id', 'investigations', ['story_id'], unique=False)
    op.create_table('races',
    sa.Column('season_id', sa.Uuid(), nullable=False),
    sa.Column('circuit_id', sa.Uuid(), nullable=True),
    sa.Column('external_id', sa.Text(), nullable=True),
    sa.Column('round_number', sa.SmallInteger(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('race_date', sa.Date(), nullable=False),
    sa.Column('official_url', sa.Text(), nullable=True),
    sa.Column('status', sa.Text(), server_default='scheduled', nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('source_id', sa.Uuid(), nullable=True),
    sa.Column('fetched_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("status IN ('scheduled', 'completed', 'cancelled', 'postponed')", name=op.f('ck_races_status')),
    sa.CheckConstraint('round_number >= 1', name=op.f('ck_races_round_number_positive')),
    sa.ForeignKeyConstraint(['circuit_id'], ['circuits.id'], name=op.f('fk_races_circuit_id_circuits'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['season_id'], ['seasons.id'], name=op.f('fk_races_season_id_seasons'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['source_id'], ['sources.id'], name=op.f('fk_races_source_id_sources'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_races')),
    sa.UniqueConstraint('season_id', 'external_id', name=op.f('uq_races_season_id_external_id')),
    sa.UniqueConstraint('season_id', 'round_number', name=op.f('uq_races_season_id_round_number'))
    )
    op.create_index('ix_races_circuit_id', 'races', ['circuit_id'], unique=False)
    op.create_index('ix_races_race_date', 'races', ['race_date'], unique=False)
    op.create_table('source_items',
    sa.Column('source_id', sa.Uuid(), nullable=False),
    sa.Column('external_id', sa.Text(), nullable=True),
    sa.Column('canonical_url', sa.Text(), nullable=False),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('author', sa.Text(), nullable=True),
    sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('first_seen_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('last_seen_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('content_hash', sa.Text(), nullable=False),
    sa.Column('normalized_text', sa.Text(), nullable=True),
    sa.Column('raw_metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('item_type', sa.Text(), nullable=True),
    sa.Column('language', sa.Text(), nullable=True),
    sa.Column('is_available', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint("btrim(canonical_url) <> ''", name=op.f('ck_source_items_canonical_url_not_blank')),
    sa.CheckConstraint("btrim(content_hash) <> ''", name=op.f('ck_source_items_content_hash_not_blank')),
    sa.CheckConstraint("btrim(title) <> ''", name=op.f('ck_source_items_title_not_blank')),
    sa.ForeignKeyConstraint(['source_id'], ['sources.id'], name=op.f('fk_source_items_source_id_sources'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_source_items')),
    sa.UniqueConstraint('source_id', 'canonical_url', name=op.f('uq_source_items_source_id_canonical_url'))
    )
    op.create_index('ix_source_items_content_hash', 'source_items', ['content_hash'], unique=False)
    op.create_index('ix_source_items_first_seen_at', 'source_items', ['first_seen_at'], unique=False)
    op.create_index('ix_source_items_item_type', 'source_items', ['item_type'], unique=False)
    op.create_index('ix_source_items_published_at', 'source_items', ['published_at'], unique=False)
    op.create_index('uq_source_items_source_id_external_id', 'source_items', ['source_id', 'external_id'], unique=True, postgresql_where=sa.text('external_id IS NOT NULL'))
    op.create_table('constructor_standings',
    sa.Column('race_id', sa.Uuid(), nullable=False),
    sa.Column('constructor_id', sa.Uuid(), nullable=False),
    sa.Column('position', sa.SmallInteger(), nullable=False),
    sa.Column('points', sa.Numeric(precision=7, scale=2), nullable=False),
    sa.Column('wins', sa.SmallInteger(), server_default='0', nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('source_id', sa.Uuid(), nullable=True),
    sa.Column('fetched_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint('points >= 0', name=op.f('ck_constructor_standings_points_non_negative')),
    sa.CheckConstraint('position >= 1', name=op.f('ck_constructor_standings_position_positive')),
    sa.CheckConstraint('wins >= 0', name=op.f('ck_constructor_standings_wins_non_negative')),
    sa.ForeignKeyConstraint(['constructor_id'], ['constructors.id'], name=op.f('fk_constructor_standings_constructor_id_constructors'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['race_id'], ['races.id'], name=op.f('fk_constructor_standings_race_id_races'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['source_id'], ['sources.id'], name=op.f('fk_constructor_standings_source_id_sources'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_constructor_standings')),
    sa.UniqueConstraint('race_id', 'constructor_id', name=op.f('uq_constructor_standings_race_id_constructor_id'))
    )
    op.create_index('ix_constructor_standings_constructor_id', 'constructor_standings', ['constructor_id'], unique=False)
    op.create_table('driver_standings',
    sa.Column('race_id', sa.Uuid(), nullable=False),
    sa.Column('driver_id', sa.Uuid(), nullable=False),
    sa.Column('position', sa.SmallInteger(), nullable=False),
    sa.Column('points', sa.Numeric(precision=7, scale=2), nullable=False),
    sa.Column('wins', sa.SmallInteger(), server_default='0', nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('source_id', sa.Uuid(), nullable=True),
    sa.Column('fetched_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint('points >= 0', name=op.f('ck_driver_standings_points_non_negative')),
    sa.CheckConstraint('position >= 1', name=op.f('ck_driver_standings_position_positive')),
    sa.CheckConstraint('wins >= 0', name=op.f('ck_driver_standings_wins_non_negative')),
    sa.ForeignKeyConstraint(['driver_id'], ['drivers.id'], name=op.f('fk_driver_standings_driver_id_drivers'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['race_id'], ['races.id'], name=op.f('fk_driver_standings_race_id_races'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['source_id'], ['sources.id'], name=op.f('fk_driver_standings_source_id_sources'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_driver_standings')),
    sa.UniqueConstraint('race_id', 'driver_id', name=op.f('uq_driver_standings_race_id_driver_id'))
    )
    op.create_index('ix_driver_standings_driver_id', 'driver_standings', ['driver_id'], unique=False)
    op.create_table('race_results',
    sa.Column('race_id', sa.Uuid(), nullable=False),
    sa.Column('driver_id', sa.Uuid(), nullable=False),
    sa.Column('constructor_id', sa.Uuid(), nullable=False),
    sa.Column('position', sa.SmallInteger(), nullable=True),
    sa.Column('points', sa.Numeric(precision=6, scale=2), server_default='0', nullable=False),
    sa.Column('status', sa.Text(), nullable=True),
    sa.Column('grid_position', sa.SmallInteger(), nullable=True),
    sa.Column('laps', sa.Integer(), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('source_id', sa.Uuid(), nullable=True),
    sa.Column('fetched_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint('grid_position IS NULL OR grid_position >= 0', name=op.f('ck_race_results_grid_position_non_negative')),
    sa.CheckConstraint('laps IS NULL OR laps >= 0', name=op.f('ck_race_results_laps_non_negative')),
    sa.CheckConstraint('points >= 0', name=op.f('ck_race_results_points_non_negative')),
    sa.CheckConstraint('position IS NULL OR position >= 1', name=op.f('ck_race_results_position_positive')),
    sa.ForeignKeyConstraint(['constructor_id'], ['constructors.id'], name=op.f('fk_race_results_constructor_id_constructors'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['driver_id'], ['drivers.id'], name=op.f('fk_race_results_driver_id_drivers'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['race_id'], ['races.id'], name=op.f('fk_race_results_race_id_races'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['source_id'], ['sources.id'], name=op.f('fk_race_results_source_id_sources'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_race_results')),
    sa.UniqueConstraint('race_id', 'driver_id', name=op.f('uq_race_results_race_id_driver_id'))
    )
    op.create_index('ix_race_results_constructor_id', 'race_results', ['constructor_id'], unique=False)
    op.create_index('ix_race_results_driver_id', 'race_results', ['driver_id'], unique=False)
    op.create_table('race_sessions',
    sa.Column('race_id', sa.Uuid(), nullable=False),
    sa.Column('session_type', sa.Text(), nullable=False),
    sa.Column('starts_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('status', sa.Text(), server_default='scheduled', nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('source_id', sa.Uuid(), nullable=True),
    sa.Column('fetched_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("session_type IN ('fp1', 'fp2', 'fp3', 'sprint_qualifying', 'sprint', 'qualifying', 'race')", name=op.f('ck_race_sessions_session_type')),
    sa.CheckConstraint("status IN ('scheduled', 'in_progress', 'completed', 'cancelled')", name=op.f('ck_race_sessions_status')),
    sa.ForeignKeyConstraint(['race_id'], ['races.id'], name=op.f('fk_race_sessions_race_id_races'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['source_id'], ['sources.id'], name=op.f('fk_race_sessions_source_id_sources'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_race_sessions')),
    sa.UniqueConstraint('race_id', 'session_type', name=op.f('uq_race_sessions_race_id_session_type'))
    )
    op.create_index('ix_race_sessions_starts_at', 'race_sessions', ['starts_at'], unique=False)
    op.create_table('source_item_versions',
    sa.Column('source_item_id', sa.Uuid(), nullable=False),
    sa.Column('content_hash', sa.Text(), nullable=False),
    sa.Column('observed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('change_summary', sa.Text(), nullable=True),
    sa.Column('normalized_text', sa.Text(), nullable=True),
    sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint("btrim(content_hash) <> ''", name=op.f('ck_source_item_versions_content_hash_not_blank')),
    sa.ForeignKeyConstraint(['source_item_id'], ['source_items.id'], name=op.f('fk_source_item_versions_source_item_id_source_items'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_source_item_versions')),
    sa.UniqueConstraint('source_item_id', 'content_hash', name=op.f('uq_source_item_versions_source_item_id_content_hash'))
    )
    op.create_index('ix_source_item_versions_source_item_id_observed_at', 'source_item_versions', ['source_item_id', 'observed_at'], unique=False)
    op.create_table('story_items',
    sa.Column('story_id', sa.Uuid(), nullable=False),
    sa.Column('source_item_id', sa.Uuid(), nullable=False),
    sa.Column('relationship', sa.Text(), server_default='supports', nullable=False),
    sa.Column('linked_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("relationship IN ('supports', 'contradicts', 'updates', 'context')", name=op.f('ck_story_items_relationship')),
    sa.ForeignKeyConstraint(['source_item_id'], ['source_items.id'], name=op.f('fk_story_items_source_item_id_source_items'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['story_id'], ['stories.id'], name=op.f('fk_story_items_story_id_stories'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('story_id', 'source_item_id', name=op.f('pk_story_items'))
    )
    op.create_index('ix_story_items_source_item_id', 'story_items', ['source_item_id'], unique=False)
    op.create_table('claims',
    sa.Column('source_item_id', sa.Uuid(), nullable=False),
    sa.Column('source_item_version_id', sa.Uuid(), nullable=True),
    sa.Column('story_id', sa.Uuid(), nullable=True),
    sa.Column('claim_text', sa.Text(), nullable=False),
    sa.Column('claim_hash', sa.Text(), nullable=False),
    sa.Column('claim_type', sa.Text(), nullable=False),
    sa.Column('confidence', sa.Numeric(precision=4, scale=3), nullable=True),
    sa.Column('evidence_excerpt', sa.Text(), nullable=True),
    sa.Column('entity_refs', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
    sa.Column('model_provider', sa.Text(), nullable=True),
    sa.Column('model_name', sa.Text(), nullable=True),
    sa.Column('prompt_version', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint("btrim(claim_text) <> ''", name=op.f('ck_claims_claim_text_not_blank')),
    sa.CheckConstraint("claim_type IN ('fact', 'analysis', 'rumour', 'prediction', 'unknown')", name=op.f('ck_claims_claim_type')),
    sa.CheckConstraint('confidence IS NULL OR confidence BETWEEN 0 AND 1', name=op.f('ck_claims_confidence_range')),
    sa.ForeignKeyConstraint(['source_item_id'], ['source_items.id'], name=op.f('fk_claims_source_item_id_source_items'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['source_item_version_id'], ['source_item_versions.id'], name=op.f('fk_claims_source_item_version_id_source_item_versions'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['story_id'], ['stories.id'], name=op.f('fk_claims_story_id_stories'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_claims')),
    sa.UniqueConstraint('source_item_id', 'claim_hash', name=op.f('uq_claims_source_item_id_claim_hash'))
    )
    op.create_index('ix_claims_claim_type', 'claims', ['claim_type'], unique=False)
    op.create_index('ix_claims_source_item_version_id', 'claims', ['source_item_version_id'], unique=False)
    op.create_index('ix_claims_story_id', 'claims', ['story_id'], unique=False)
    op.create_table('investigation_evidence',
    sa.Column('investigation_id', sa.Uuid(), nullable=False),
    sa.Column('citation_label', sa.Text(), nullable=False),
    sa.Column('source_item_id', sa.Uuid(), nullable=False),
    sa.Column('claim_id', sa.Uuid(), nullable=True),
    sa.Column('relevance_score', sa.Numeric(precision=6, scale=4), nullable=True),
    sa.Column('used_in_answer', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.CheckConstraint("btrim(citation_label) <> ''", name=op.f('ck_investigation_evidence_citation_label_not_blank')),
    sa.ForeignKeyConstraint(['claim_id'], ['claims.id'], name=op.f('fk_investigation_evidence_claim_id_claims'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['investigation_id'], ['investigations.id'], name=op.f('fk_investigation_evidence_investigation_id_investigations'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['source_item_id'], ['source_items.id'], name=op.f('fk_investigation_evidence_source_item_id_source_items'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('investigation_id', 'citation_label', name=op.f('pk_investigation_evidence')),
    sa.UniqueConstraint('investigation_id', 'source_item_id', name=op.f('uq_investigation_evidence_investigation_id_source_item_id'))
    )
    op.create_index('ix_investigation_evidence_claim_id', 'investigation_evidence', ['claim_id'], unique=False)
    op.create_index('ix_investigation_evidence_source_item_id', 'investigation_evidence', ['source_item_id'], unique=False)


def downgrade() -> None:
    # Dropping every table destroys all data. Require an explicit opt-in so this cannot
    # be run against a populated database (e.g. Neon) by accident.
    if os.environ.get("ALLOW_DESTRUCTIVE_MIGRATIONS") != "1":
        raise RuntimeError(
            "Refusing to downgrade 0001: it drops all tables and their data. "
            "Set ALLOW_DESTRUCTIVE_MIGRATIONS=1 only for a disposable database."
        )
    op.drop_index('ix_investigation_evidence_source_item_id', table_name='investigation_evidence')
    op.drop_index('ix_investigation_evidence_claim_id', table_name='investigation_evidence')
    op.drop_table('investigation_evidence')
    op.drop_index('ix_claims_story_id', table_name='claims')
    op.drop_index('ix_claims_source_item_version_id', table_name='claims')
    op.drop_index('ix_claims_claim_type', table_name='claims')
    op.drop_table('claims')
    op.drop_index('ix_story_items_source_item_id', table_name='story_items')
    op.drop_table('story_items')
    op.drop_index('ix_source_item_versions_source_item_id_observed_at', table_name='source_item_versions')
    op.drop_table('source_item_versions')
    op.drop_index('ix_race_sessions_starts_at', table_name='race_sessions')
    op.drop_table('race_sessions')
    op.drop_index('ix_race_results_driver_id', table_name='race_results')
    op.drop_index('ix_race_results_constructor_id', table_name='race_results')
    op.drop_table('race_results')
    op.drop_index('ix_driver_standings_driver_id', table_name='driver_standings')
    op.drop_table('driver_standings')
    op.drop_index('ix_constructor_standings_constructor_id', table_name='constructor_standings')
    op.drop_table('constructor_standings')
    op.drop_index('uq_source_items_source_id_external_id', table_name='source_items', postgresql_where=sa.text('external_id IS NOT NULL'))
    op.drop_index('ix_source_items_published_at', table_name='source_items')
    op.drop_index('ix_source_items_item_type', table_name='source_items')
    op.drop_index('ix_source_items_first_seen_at', table_name='source_items')
    op.drop_index('ix_source_items_content_hash', table_name='source_items')
    op.drop_table('source_items')
    op.drop_index('ix_races_race_date', table_name='races')
    op.drop_index('ix_races_circuit_id', table_name='races')
    op.drop_table('races')
    op.drop_index('ix_investigations_story_id', table_name='investigations')
    op.drop_index('ix_investigations_created_at', table_name='investigations')
    op.drop_table('investigations')
    op.drop_index('ix_stories_last_updated_at', table_name='stories')
    op.drop_index('ix_stories_importance_last_updated_at', table_name='stories')
    op.drop_index('ix_stories_category', table_name='stories')
    op.drop_table('stories')
    op.drop_table('sources')
    op.drop_table('seasons')
    op.drop_index('ix_refresh_runs_status', table_name='refresh_runs')
    op.drop_index('ix_refresh_runs_started_at', table_name='refresh_runs')
    op.drop_table('refresh_runs')
    op.drop_table('drivers')
    op.drop_table('constructors')
    op.drop_table('circuits')
