"""Legal hold and archive (Phase 21).

Three new tables: legal_holds, legal_hold_releases (one row per release, pointing at the approved
two-person request) and archive_records (one per archived document). All three are append-only for
the app role: it loses UPDATE, DELETE and TRUNCATE, like the custody log. Nothing else changes;
reversible.

Written from app/custody/holds_models.py, then checked against Alembic autogenerate.

Revision ID: 0014
Revises: 0013
Create Date: 2026-11-27
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.db import UTCDateTime

revision = '0014'
down_revision = '0013'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('legal_holds',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('document_id', sa.Uuid(), nullable=False),
    sa.Column('placed_by', sa.String(length=64), nullable=False),
    sa.Column('role', sa.String(length=16), nullable=False),
    sa.Column('reason', sa.String(length=500), nullable=False),
    sa.Column('placed_at', UTCDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['document_id'], ['documents.id'], name=op.f('fk_legal_holds_document_id_documents')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_legal_holds'))
    )
    op.create_index(op.f('ix_legal_holds_document_id'), 'legal_holds', ['document_id'], unique=False)
    op.create_table('legal_hold_releases',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('hold_id', sa.Uuid(), nullable=False),
    sa.Column('approval_id', sa.Uuid(), nullable=False),
    sa.Column('released_by', sa.String(length=64), nullable=False),
    sa.Column('released_at', UTCDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['approval_id'], ['approval_requests.id'], name=op.f('fk_legal_hold_releases_approval_id_approval_requests')),
    sa.ForeignKeyConstraint(['hold_id'], ['legal_holds.id'], name=op.f('fk_legal_hold_releases_hold_id_legal_holds')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_legal_hold_releases')),
    sa.UniqueConstraint('hold_id', name=op.f('uq_legal_hold_releases_hold_id'))
    )
    op.create_table('archive_records',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('document_id', sa.Uuid(), nullable=False),
    sa.Column('approval_id', sa.Uuid(), nullable=False),
    sa.Column('archived_by', sa.String(length=64), nullable=False),
    sa.Column('reason', sa.String(length=500), nullable=False),
    sa.Column('archived_at', UTCDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['approval_id'], ['approval_requests.id'], name=op.f('fk_archive_records_approval_id_approval_requests')),
    sa.ForeignKeyConstraint(['document_id'], ['documents.id'], name=op.f('fk_archive_records_document_id_documents')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_archive_records')),
    sa.UniqueConstraint('document_id', name=op.f('uq_archive_records_document_id'))
    )

    if op.get_bind().dialect.name == "postgresql":
        # The role is created by docker/postgres/init/01-roles.sh; skip quietly if it does not exist.
        op.execute("""
            DO $$
            BEGIN
              IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pramaan_app') THEN
                REVOKE UPDATE, DELETE, TRUNCATE ON legal_holds, legal_hold_releases, archive_records FROM pramaan_app;
              END IF;
            END $$;
        """)


def downgrade() -> None:
    op.drop_table('archive_records')
    op.drop_table('legal_hold_releases')
    op.drop_index(op.f('ix_legal_holds_document_id'), table_name='legal_holds')
    op.drop_table('legal_holds')
