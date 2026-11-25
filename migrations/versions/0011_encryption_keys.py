"""Wrapped data keys and the key-use log (Phase 18).

Two new tables: object_keys (one row per encrypted object, a new row per re-wrap) and key_usage
(every wrap, unwrap and re-wrap of a stored file's data key, and every rotation). Both are append-only for the app role:
it loses UPDATE, DELETE and TRUNCATE, like the custody log. Nothing else changes; reversible.

Written from app/crypto/models.py, then checked against Alembic autogenerate.

Revision ID: 0011
Revises: 0010
Create Date: 2026-11-25
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.db import UTCDateTime

revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('object_keys',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('bucket', sa.String(length=63), nullable=False),
    sa.Column('object_key', sa.String(length=512), nullable=False),
    sa.Column('version_id', sa.String(length=128), nullable=False),
    sa.Column('stored_key', sa.String(length=512), nullable=False),
    sa.Column('stored_version', sa.String(length=128), nullable=False),
    sa.Column('wrapped_key', sa.String(length=512), nullable=False),
    sa.Column('kek_name', sa.String(length=64), nullable=False),
    sa.Column('kek_version', sa.Integer(), nullable=False),
    sa.Column('alg', sa.String(length=16), nullable=False),
    sa.Column('ciphertext_sha256', sa.String(length=64), nullable=False),
    sa.Column('ciphertext_size', sa.BigInteger(), nullable=False),
    sa.Column('reason', sa.String(length=16), nullable=False),
    sa.Column('created_at', UTCDateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_object_keys'))
    )
    op.create_index('ix_object_keys_ref', 'object_keys', ['bucket', 'object_key', 'version_id'], unique=False)
    op.create_table('key_usage',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), sa.Identity(always=False), nullable=False),
    sa.Column('operation', sa.String(length=16), nullable=False),
    sa.Column('key_name', sa.String(length=64), nullable=False),
    sa.Column('key_version', sa.Integer(), nullable=True),
    sa.Column('bucket', sa.String(length=63), nullable=True),
    sa.Column('object_key', sa.String(length=512), nullable=True),
    sa.Column('purpose', sa.String(length=32), nullable=False),
    sa.Column('actor', sa.String(length=64), nullable=True),
    sa.Column('at', UTCDateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_key_usage'))
    )
    op.create_index(op.f('ix_key_usage_at'), 'key_usage', ['at'], unique=False)
    op.create_index(op.f('ix_key_usage_operation'), 'key_usage', ['operation'], unique=False)

    if op.get_bind().dialect.name == "postgresql":
        # The role is created by docker/postgres/init/01-roles.sh; skip quietly if it does not exist.
        op.execute("""
            DO $$
            BEGIN
              IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pramaan_app') THEN
                REVOKE UPDATE, DELETE, TRUNCATE ON object_keys, key_usage FROM pramaan_app;
              END IF;
            END $$;
        """)


def downgrade() -> None:
    op.drop_index(op.f('ix_key_usage_operation'), table_name='key_usage')
    op.drop_index(op.f('ix_key_usage_at'), table_name='key_usage')
    op.drop_table('key_usage')
    op.drop_index('ix_object_keys_ref', table_name='object_keys')
    op.drop_table('object_keys')
