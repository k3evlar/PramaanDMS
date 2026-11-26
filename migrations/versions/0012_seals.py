"""Seals and their time-stamps (Phase 19).

Two new tables: seals (the signed intake record of each stored version, one per version) and
seal_timestamps (one row per time-stamp attempt). Both are append-only for the app role: it loses
UPDATE, DELETE and TRUNCATE, like the custody log. Nothing else changes; reversible.

Written from app/seal/models.py, then checked against Alembic autogenerate.

Revision ID: 0012
Revises: 0011
Create Date: 2026-11-26
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.db import JSONType, UTCDateTime

revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('seals',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('document_version_id', sa.Uuid(), nullable=False),
    sa.Column('record', JSONType, nullable=False),
    sa.Column('record_sha256', sa.String(length=64), nullable=False),
    sa.Column('signature', sa.String(length=200), nullable=False),
    sa.Column('algorithm', sa.String(length=16), nullable=False),
    sa.Column('key_name', sa.String(length=64), nullable=False),
    sa.Column('key_version', sa.Integer(), nullable=False),
    sa.Column('created_at', UTCDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['document_version_id'], ['document_versions.id'], name=op.f('fk_seals_document_version_id_document_versions')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_seals')),
    sa.UniqueConstraint('document_version_id', name='seal_document_version')
    )
    op.create_index(op.f('ix_seals_record_sha256'), 'seals', ['record_sha256'], unique=False)
    op.create_table('seal_timestamps',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), sa.Identity(always=False), nullable=False),
    sa.Column('seal_id', sa.Uuid(), nullable=False),
    sa.Column('status', sa.String(length=8), nullable=False),
    sa.Column('tsa_name', sa.String(length=200), nullable=False),
    sa.Column('tsa_url', sa.String(length=300), nullable=False),
    sa.Column('token', sa.Text(), nullable=True),
    sa.Column('gen_time', UTCDateTime(timezone=True), nullable=True),
    sa.Column('tsa_cert_sha256', sa.String(length=64), nullable=True),
    sa.Column('error', sa.String(length=200), nullable=True),
    sa.Column('created_at', UTCDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['seal_id'], ['seals.id'], name=op.f('fk_seal_timestamps_seal_id_seals')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_seal_timestamps'))
    )
    op.create_index(op.f('ix_seal_timestamps_seal_id'), 'seal_timestamps', ['seal_id'], unique=False)

    if op.get_bind().dialect.name == "postgresql":
        # The role is created by docker/postgres/init/01-roles.sh; skip quietly if it does not exist.
        op.execute("""
            DO $$
            BEGIN
              IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pramaan_app') THEN
                REVOKE UPDATE, DELETE, TRUNCATE ON seals, seal_timestamps FROM pramaan_app;
              END IF;
            END $$;
        """)


def downgrade() -> None:
    op.drop_index(op.f('ix_seal_timestamps_seal_id'), table_name='seal_timestamps')
    op.drop_table('seal_timestamps')
    op.drop_index(op.f('ix_seals_record_sha256'), table_name='seals')
    op.drop_table('seals')
