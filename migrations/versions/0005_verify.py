"""Verify (Phase 8).

One new table, candidates: the copies sent for verification. processing_jobs may now hold
verify jobs (kind 'verify', with the candidate). verdicts gain the candidate, the job that made
them and, for a re-run, the first verdict of the same copy. No column is dropped or retyped, so
the migration is reversible.

On PostgreSQL the app role loses UPDATE, DELETE and TRUNCATE on candidates and verdicts
(append-only, like the evidence tables in 0002). Other databases (SQLite in tests) skip that step.

Generated from the models with Alembic autogenerate, then reviewed. Batch mode keeps it working
on SQLite, which cannot alter constraints in place.

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-02
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy import Text
from sqlalchemy.dialects import postgresql

from app.db import UTCDateTime

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None

JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=Text()), 'postgresql')


def upgrade() -> None:
    op.create_table('candidates',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('document_version_id', sa.Uuid(), nullable=False),
    sa.Column('sha256', sa.String(length=64), nullable=False),
    sa.Column('files', JSON, nullable=False),
    sa.Column('page_count', sa.Integer(), nullable=False),
    sa.Column('declared_redacted', sa.Boolean(), nullable=False),
    sa.Column('created_by', sa.String(length=64), nullable=False),
    sa.Column('created_at', UTCDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['document_version_id'], ['document_versions.id'], name=op.f('fk_candidates_document_version_id_document_versions')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_candidates'))
    )
    op.create_index(op.f('ix_candidates_document_version_id'), 'candidates', ['document_version_id'], unique=False)

    with op.batch_alter_table('processing_jobs') as b:
        b.add_column(sa.Column('candidate_id', sa.Uuid(), nullable=True))
        b.create_index(b.f('ix_processing_jobs_candidate_id'), ['candidate_id'], unique=False)
        b.create_foreign_key(b.f('fk_processing_jobs_candidate_id_candidates'), 'candidates', ['candidate_id'], ['id'])
        b.drop_constraint(b.f('ck_processing_jobs_kind'), type_='check')
        b.create_check_constraint(b.f('ck_processing_jobs_kind'), "kind IN ('ocr', 'verify')")

    with op.batch_alter_table('verdicts') as b:
        b.add_column(sa.Column('candidate_id', sa.Uuid(), nullable=True))
        b.add_column(sa.Column('job_id', sa.Uuid(), nullable=True))
        b.add_column(sa.Column('rerun_of', sa.Uuid(), nullable=True))
        b.create_index(b.f('ix_verdicts_candidate_id'), ['candidate_id'], unique=False)
        b.create_index(b.f('ix_verdicts_rerun_of'), ['rerun_of'], unique=False)
        b.create_unique_constraint(b.f('uq_verdicts_job_id'), ['job_id'])
        b.create_foreign_key(b.f('fk_verdicts_candidate_id_candidates'), 'candidates', ['candidate_id'], ['id'])
        b.create_foreign_key(b.f('fk_verdicts_job_id_processing_jobs'), 'processing_jobs', ['job_id'], ['id'])
        b.create_foreign_key(b.f('fk_verdicts_rerun_of_verdicts'), 'verdicts', ['rerun_of'], ['id'])

    if op.get_bind().dialect.name == "postgresql":
        # The role is created by docker/postgres/init/01-roles.sh; skip quietly if it does not exist.
        op.execute("""
            DO $$
            BEGIN
              IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pramaan_app') THEN
                REVOKE UPDATE, DELETE, TRUNCATE ON candidates, verdicts FROM pramaan_app;
              END IF;
            END $$;
        """)


def downgrade() -> None:
    with op.batch_alter_table('verdicts') as b:
        b.drop_constraint(b.f('fk_verdicts_rerun_of_verdicts'), type_='foreignkey')
        b.drop_constraint(b.f('fk_verdicts_job_id_processing_jobs'), type_='foreignkey')
        b.drop_constraint(b.f('fk_verdicts_candidate_id_candidates'), type_='foreignkey')
        b.drop_constraint(b.f('uq_verdicts_job_id'), type_='unique')
        b.drop_index(b.f('ix_verdicts_rerun_of'))
        b.drop_index(b.f('ix_verdicts_candidate_id'))
        b.drop_column('rerun_of')
        b.drop_column('job_id')
        b.drop_column('candidate_id')

    with op.batch_alter_table('processing_jobs') as b:
        b.drop_constraint(b.f('ck_processing_jobs_kind'), type_='check')
        b.create_check_constraint(b.f('ck_processing_jobs_kind'), "kind = 'ocr'")
        b.drop_constraint(b.f('fk_processing_jobs_candidate_id_candidates'), type_='foreignkey')
        b.drop_index(b.f('ix_processing_jobs_candidate_id'))
        b.drop_column('candidate_id')

    op.drop_index(op.f('ix_candidates_document_version_id'), table_name='candidates')
    op.drop_table('candidates')
