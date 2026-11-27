"""QR-sealed copies and public checks (Phase 23).

Five new tables: qr_copies, qr_copy_requests, qr_copy_decisions, public_checks and public_check_results.
All five are append-only for the app role: it loses UPDATE, DELETE and TRUNCATE, like the custody log.
Nothing else changes; reversible.

Written from app/verify/copies_models.py, then checked against Alembic autogenerate.

Revision ID: 0016
Revises: 0015
Create Date: 2026-11-27
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.db import UTCDateTime


revision = '0016'
down_revision = '0015'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('public_checks',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('ip_tag', sa.String(length=16), nullable=False),
    sa.Column('file_count', sa.Integer(), nullable=False),
    sa.Column('created_at', UTCDateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_public_checks')),
    sa.UniqueConstraint('token_hash', name=op.f('uq_public_checks_token_hash'))
    )
    op.create_index(op.f('ix_public_checks_created_at'), 'public_checks', ['created_at'], unique=False)
    op.create_index(op.f('ix_public_checks_ip_tag'), 'public_checks', ['ip_tag'], unique=False)
    op.create_table('qr_copy_requests',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('document_version_id', sa.Uuid(), nullable=False),
    sa.Column('requested_by', sa.String(length=64), nullable=False),
    sa.Column('reason', sa.String(length=500), nullable=False),
    sa.Column('requested_at', UTCDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['document_version_id'], ['document_versions.id'], name=op.f('fk_qr_copy_requests_document_version_id_document_versions')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_qr_copy_requests'))
    )
    op.create_index(op.f('ix_qr_copy_requests_document_version_id'), 'qr_copy_requests', ['document_version_id'], unique=False)
    op.create_table('qr_copies',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('copy_id', sa.String(length=16), nullable=False),
    sa.Column('document_version_id', sa.Uuid(), nullable=False),
    sa.Column('record_sha256', sa.String(length=64), nullable=False),
    sa.Column('key_version', sa.Integer(), nullable=False),
    sa.Column('signature', sa.String(length=200), nullable=False),
    sa.Column('payload', sa.String(length=400), nullable=False),
    sa.Column('storage_object_id', sa.Uuid(), nullable=False),
    sa.Column('pdf_sha256', sa.String(length=64), nullable=False),
    sa.Column('issued_by', sa.String(length=64), nullable=False),
    sa.Column('reason', sa.String(length=500), nullable=False),
    sa.Column('request_id', sa.Uuid(), nullable=True),
    sa.Column('custody_event_id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=True),
    sa.Column('issued_at', UTCDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['document_version_id'], ['document_versions.id'], name=op.f('fk_qr_copies_document_version_id_document_versions')),
    sa.ForeignKeyConstraint(['request_id'], ['qr_copy_requests.id'], name=op.f('fk_qr_copies_request_id_qr_copy_requests')),
    sa.ForeignKeyConstraint(['storage_object_id'], ['storage_objects.id'], name=op.f('fk_qr_copies_storage_object_id_storage_objects')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_qr_copies')),
    sa.UniqueConstraint('copy_id', name=op.f('uq_qr_copies_copy_id'))
    )
    op.create_index(op.f('ix_qr_copies_document_version_id'), 'qr_copies', ['document_version_id'], unique=False)
    op.create_table('public_check_results',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('check_id', sa.Uuid(), nullable=False),
    sa.Column('outcome', sa.String(length=24), nullable=False),
    sa.Column('copy_ref', sa.Uuid(), nullable=True),
    sa.Column('candidate_id', sa.Uuid(), nullable=True),
    sa.Column('created_at', UTCDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['candidate_id'], ['candidates.id'], name=op.f('fk_public_check_results_candidate_id_candidates')),
    sa.ForeignKeyConstraint(['check_id'], ['public_checks.id'], name=op.f('fk_public_check_results_check_id_public_checks')),
    sa.ForeignKeyConstraint(['copy_ref'], ['qr_copies.id'], name=op.f('fk_public_check_results_copy_ref_qr_copies')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_public_check_results')),
    sa.UniqueConstraint('check_id', name=op.f('uq_public_check_results_check_id'))
    )
    op.create_index(op.f('ix_public_check_results_copy_ref'), 'public_check_results', ['copy_ref'], unique=False)
    op.create_table('qr_copy_decisions',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('request_id', sa.Uuid(), nullable=False),
    sa.Column('decision', sa.String(length=8), nullable=False),
    sa.Column('decided_by', sa.String(length=64), nullable=False),
    sa.Column('note', sa.String(length=500), nullable=True),
    sa.Column('copy_ref', sa.Uuid(), nullable=True),
    sa.Column('decided_at', UTCDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['copy_ref'], ['qr_copies.id'], name=op.f('fk_qr_copy_decisions_copy_ref_qr_copies')),
    sa.ForeignKeyConstraint(['request_id'], ['qr_copy_requests.id'], name=op.f('fk_qr_copy_decisions_request_id_qr_copy_requests')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_qr_copy_decisions')),
    sa.UniqueConstraint('request_id', name=op.f('uq_qr_copy_decisions_request_id'))
    )

    if op.get_bind().dialect.name == "postgresql":
        # The role is created by docker/postgres/init/01-roles.sh; skip quietly if it does not exist.
        op.execute("""
            DO $$
            BEGIN
              IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pramaan_app') THEN
                REVOKE UPDATE, DELETE, TRUNCATE ON qr_copies, qr_copy_requests, qr_copy_decisions, public_checks, public_check_results FROM pramaan_app;
              END IF;
            END $$;
        """)


def downgrade() -> None:
    op.drop_table('qr_copy_decisions')
    op.drop_index(op.f('ix_public_check_results_copy_ref'), table_name='public_check_results')
    op.drop_table('public_check_results')
    op.drop_index(op.f('ix_qr_copies_document_version_id'), table_name='qr_copies')
    op.drop_table('qr_copies')
    op.drop_index(op.f('ix_qr_copy_requests_document_version_id'), table_name='qr_copy_requests')
    op.drop_table('qr_copy_requests')
    op.drop_index(op.f('ix_public_checks_ip_tag'), table_name='public_checks')
    op.drop_index(op.f('ix_public_checks_created_at'), table_name='public_checks')
    op.drop_table('public_checks')
