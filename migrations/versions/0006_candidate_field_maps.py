"""Candidate field maps (Phase 9).

One new table, candidate_field_maps: the field map of a copy, made by a verify job, so the change
view can show the copy's values next to the original's. Nothing else changes, so the migration
is reversible.

On PostgreSQL the app role loses UPDATE, DELETE and TRUNCATE on the new table (append-only, like
candidates and verdicts in 0005). Other databases (SQLite in tests) skip that step.

Generated from the models with Alembic autogenerate, then reviewed.

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-03
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy import Text
from sqlalchemy.dialects import postgresql

from app.db import UTCDateTime

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None

JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=Text()), 'postgresql')


def upgrade() -> None:
    op.create_table('candidate_field_maps',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('job_id', sa.Uuid(), nullable=False),
    sa.Column('candidate_id', sa.Uuid(), nullable=False),
    sa.Column('key_id', sa.String(length=32), nullable=False),
    sa.Column('record', JSON, nullable=False),
    sa.Column('created_at', UTCDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['candidate_id'], ['candidates.id'], name=op.f('fk_candidate_field_maps_candidate_id_candidates')),
    sa.ForeignKeyConstraint(['job_id'], ['processing_jobs.id'], name=op.f('fk_candidate_field_maps_job_id_processing_jobs')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_candidate_field_maps')),
    sa.UniqueConstraint('job_id', name=op.f('uq_candidate_field_maps_job_id'))
    )
    op.create_index(op.f('ix_candidate_field_maps_candidate_id'), 'candidate_field_maps', ['candidate_id'], unique=False)

    if op.get_bind().dialect.name == "postgresql":
        # The role is created by docker/postgres/init/01-roles.sh; skip quietly if it does not exist.
        op.execute("""
            DO $$
            BEGIN
              IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pramaan_app') THEN
                REVOKE UPDATE, DELETE, TRUNCATE ON candidate_field_maps FROM pramaan_app;
              END IF;
            END $$;
        """)


def downgrade() -> None:
    op.drop_index(op.f('ix_candidate_field_maps_candidate_id'), table_name='candidate_field_maps')
    op.drop_table('candidate_field_maps')
