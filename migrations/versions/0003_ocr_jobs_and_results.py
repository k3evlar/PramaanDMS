"""OCR jobs and results (Phase 6).

Two new tables, processing_jobs and ocr_results. No existing table is changed (they are only
referenced by foreign keys). Downgrade drops exactly these two tables, so the migration is
reversible.

On PostgreSQL the app role loses DELETE and TRUNCATE on processing_jobs (a job changes state
but is never removed) and UPDATE, DELETE and TRUNCATE on ocr_results (append-only, like the
evidence tables in 0002). Other databases (SQLite in tests) skip that step.

Generated from the models with Alembic autogenerate, then reviewed.

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-24
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy import Text
from sqlalchemy.dialects import postgresql

from app.db import UTCDateTime

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('processing_jobs',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('kind', sa.String(length=16), nullable=False),
    sa.Column('document_version_id', sa.Uuid(), nullable=False),
    sa.Column('input_key', sa.String(length=64), nullable=False),
    sa.Column('engine', sa.String(length=32), nullable=False),
    sa.Column('status', sa.String(length=24), nullable=False),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('error', sa.String(length=500), nullable=True),
    sa.Column('created_by', sa.String(length=64), nullable=False),
    sa.Column('created_at', UTCDateTime(timezone=True), nullable=False),
    sa.Column('started_at', UTCDateTime(timezone=True), nullable=True),
    sa.Column('finished_at', UTCDateTime(timezone=True), nullable=True),
    sa.CheckConstraint("kind = 'ocr'", name=op.f('ck_processing_jobs_kind')),
    sa.CheckConstraint("status IN ('queued', 'running', 'done', 'failed', 'low_quality_input')", name=op.f('ck_processing_jobs_status')),
    sa.ForeignKeyConstraint(['document_version_id'], ['document_versions.id'], name=op.f('fk_processing_jobs_document_version_id_document_versions')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_processing_jobs')),
    sa.UniqueConstraint('kind', 'document_version_id', 'input_key', name='job_input')
    )
    op.create_index(op.f('ix_processing_jobs_document_version_id'), 'processing_jobs', ['document_version_id'], unique=False)
    op.create_table('ocr_results',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('job_id', sa.Uuid(), nullable=False),
    sa.Column('document_version_id', sa.Uuid(), nullable=False),
    sa.Column('engine', sa.String(length=32), nullable=False),
    sa.Column('engine_version', sa.String(length=200), nullable=False),
    sa.Column('schema_version', sa.String(length=8), nullable=False),
    sa.Column('status', sa.String(length=24), nullable=False),
    sa.Column('page_count', sa.Integer(), nullable=False),
    sa.Column('word_count', sa.Integer(), nullable=False),
    sa.Column('derived_keys', sa.JSON().with_variant(postgresql.JSONB(astext_type=Text()), 'postgresql'), nullable=False),
    sa.Column('record', sa.JSON().with_variant(postgresql.JSONB(astext_type=Text()), 'postgresql'), nullable=False),
    sa.Column('created_at', UTCDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['document_version_id'], ['document_versions.id'], name=op.f('fk_ocr_results_document_version_id_document_versions')),
    sa.ForeignKeyConstraint(['job_id'], ['processing_jobs.id'], name=op.f('fk_ocr_results_job_id_processing_jobs')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ocr_results')),
    sa.UniqueConstraint('job_id', name=op.f('uq_ocr_results_job_id'))
    )
    op.create_index(op.f('ix_ocr_results_document_version_id'), 'ocr_results', ['document_version_id'], unique=False)

    if op.get_bind().dialect.name == "postgresql":
        # The role is created by docker/postgres/init/01-roles.sh; skip quietly if it does not exist.
        op.execute("""
            DO $$
            BEGIN
              IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pramaan_app') THEN
                REVOKE DELETE, TRUNCATE ON processing_jobs FROM pramaan_app;
                REVOKE UPDATE, DELETE, TRUNCATE ON ocr_results FROM pramaan_app;
              END IF;
            END $$;
        """)


def downgrade() -> None:
    op.drop_index(op.f('ix_ocr_results_document_version_id'), table_name='ocr_results')
    op.drop_table('ocr_results')
    op.drop_index(op.f('ix_processing_jobs_document_version_id'), table_name='processing_jobs')
    op.drop_table('processing_jobs')
