"""Field maps (Phase 7).

One new table, field_maps: the critical fields and narrative entities of one OCR result, with
their HMAC fingerprints. No existing table is changed (they are only referenced by foreign
keys). Downgrade drops exactly this table, so the migration is reversible.

On PostgreSQL the app role loses UPDATE, DELETE and TRUNCATE on field_maps (append-only, like
ocr_results in 0003). Other databases (SQLite in tests) skip that step.

Generated from the models with Alembic autogenerate, then reviewed.

Revision ID: 0004
Revises: 0003
Create Date: 2026-10-25
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy import Text
from sqlalchemy.dialects import postgresql

from app.db import UTCDateTime

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None

JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=Text()), 'postgresql')


def upgrade() -> None:
    op.create_table('field_maps',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('job_id', sa.Uuid(), nullable=False),
    sa.Column('document_version_id', sa.Uuid(), nullable=False),
    sa.Column('doc_type', sa.String(length=16), nullable=True),
    sa.Column('extractor_version', sa.String(length=8), nullable=False),
    sa.Column('rules_version', sa.String(length=8), nullable=False),
    sa.Column('fingerprint_version', sa.String(length=8), nullable=False),
    sa.Column('key_id', sa.String(length=32), nullable=False),
    sa.Column('field_count', sa.Integer(), nullable=False),
    sa.Column('entity_count', sa.Integer(), nullable=False),
    sa.Column('flags', JSON, nullable=False),
    sa.Column('record', JSON, nullable=False),
    sa.Column('created_at', UTCDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['document_version_id'], ['document_versions.id'], name=op.f('fk_field_maps_document_version_id_document_versions')),
    sa.ForeignKeyConstraint(['job_id'], ['processing_jobs.id'], name=op.f('fk_field_maps_job_id_processing_jobs')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_field_maps')),
    sa.UniqueConstraint('job_id', name=op.f('uq_field_maps_job_id'))
    )
    op.create_index(op.f('ix_field_maps_document_version_id'), 'field_maps', ['document_version_id'], unique=False)

    if op.get_bind().dialect.name == "postgresql":
        # The role is created by docker/postgres/init/01-roles.sh; skip quietly if it does not exist.
        op.execute("""
            DO $$
            BEGIN
              IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pramaan_app') THEN
                REVOKE UPDATE, DELETE, TRUNCATE ON field_maps FROM pramaan_app;
              END IF;
            END $$;
        """)


def downgrade() -> None:
    op.drop_index(op.f('ix_field_maps_document_version_id'), table_name='field_maps')
    op.drop_table('field_maps')
