"""Integrity checkpoints (Phase 24).

One new table, integrity_checkpoints: a row each time a staff verify, a public check, the issue or download of a
QR-sealed copy, or the periodic re-check checked a document. Append-only for the app role: it loses UPDATE, DELETE
and TRUNCATE, like the custody log. Nothing else changes; reversible.

Written from app/investigate/models.py, then checked against Alembic autogenerate.

Revision ID: 0017
Revises: 0016
Create Date: 2026-11-27
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.db import UTCDateTime

revision = '0017'
down_revision = '0016'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('integrity_checkpoints',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('document_id', sa.Uuid(), nullable=False),
    sa.Column('document_version_id', sa.Uuid(), nullable=False),
    sa.Column('copy_id', sa.String(length=16), nullable=True),
    sa.Column('kind', sa.String(length=16), nullable=False),
    sa.Column('result', sa.String(length=12), nullable=False),
    sa.Column('detail', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('custody_event_id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=True),
    sa.Column('verification_id', sa.Uuid(), nullable=True),
    sa.Column('checked_at', UTCDateTime(timezone=True), nullable=False),
    sa.CheckConstraint("kind IN ('staff_verify', 'public_verify', 'copy_issue', 'download', 'export', 'periodic_recheck')", name=op.f('ck_integrity_checkpoints_kind')),
    sa.CheckConstraint("result IN ('equivalent', 'tampered', 'inconclusive')", name=op.f('ck_integrity_checkpoints_result')),
    sa.ForeignKeyConstraint(['custody_event_id'], ['custody_events.id'], name=op.f('fk_integrity_checkpoints_custody_event_id_custody_events')),
    sa.ForeignKeyConstraint(['document_id'], ['documents.id'], name=op.f('fk_integrity_checkpoints_document_id_documents')),
    sa.ForeignKeyConstraint(['document_version_id'], ['document_versions.id'], name=op.f('fk_integrity_checkpoints_document_version_id_document_versions')),
    sa.ForeignKeyConstraint(['verification_id'], ['candidates.id'], name=op.f('fk_integrity_checkpoints_verification_id_candidates')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_integrity_checkpoints'))
    )
    op.create_index(op.f('ix_integrity_checkpoints_checked_at'), 'integrity_checkpoints', ['checked_at'], unique=False)
    op.create_index(op.f('ix_integrity_checkpoints_copy_id'), 'integrity_checkpoints', ['copy_id'], unique=False)
    op.create_index(op.f('ix_integrity_checkpoints_document_id'), 'integrity_checkpoints', ['document_id'], unique=False)

    if op.get_bind().dialect.name == "postgresql":
        # The role is created by docker/postgres/init/01-roles.sh; skip quietly if it does not exist.
        op.execute("""
            DO $$
            BEGIN
              IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pramaan_app') THEN
                REVOKE UPDATE, DELETE, TRUNCATE ON integrity_checkpoints FROM pramaan_app;
              END IF;
            END $$;
        """)


def downgrade() -> None:
    op.drop_index(op.f('ix_integrity_checkpoints_document_id'), table_name='integrity_checkpoints')
    op.drop_index(op.f('ix_integrity_checkpoints_copy_id'), table_name='integrity_checkpoints')
    op.drop_index(op.f('ix_integrity_checkpoints_checked_at'), table_name='integrity_checkpoints')
    op.drop_table('integrity_checkpoints')
