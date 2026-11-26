"""Transparency log (Phase 20).

Three new tables: ledger_leaves (one signed leaf per custody event, contiguous index), tree_heads
(a signed tree head after each batch) and ledger_alerts (problems the checker found, written once).
All three are append-only for the app role: it loses UPDATE, DELETE and TRUNCATE, like the custody
log. Nothing else changes; reversible.

Written from app/ledger/models.py, then checked against Alembic autogenerate.

Revision ID: 0013
Revises: 0012
Create Date: 2026-11-27
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.db import JSONType, UTCDateTime

revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None

BIGINT = sa.BigInteger().with_variant(sa.Integer(), 'sqlite')


def upgrade() -> None:
    op.create_table('ledger_leaves',
    sa.Column('leaf_index', BIGINT, autoincrement=False, nullable=False),
    sa.Column('custody_event_id', BIGINT, nullable=False),
    sa.Column('leaf_data', sa.Text(), nullable=False),
    sa.Column('leaf_hash', sa.String(length=64), nullable=False),
    sa.Column('signature', sa.String(length=200), nullable=False),
    sa.Column('key_name', sa.String(length=64), nullable=False),
    sa.Column('key_version', sa.Integer(), nullable=False),
    sa.Column('late', sa.Boolean(), nullable=False),
    sa.Column('sequenced_at', UTCDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['custody_event_id'], ['custody_events.id'], name=op.f('fk_ledger_leaves_custody_event_id_custody_events')),
    sa.PrimaryKeyConstraint('leaf_index', name=op.f('pk_ledger_leaves')),
    sa.UniqueConstraint('custody_event_id', name=op.f('uq_ledger_leaves_custody_event_id'))
    )
    op.create_table('tree_heads',
    sa.Column('id', BIGINT, sa.Identity(always=False), nullable=False),
    sa.Column('tree_size', BIGINT, nullable=False),
    sa.Column('root_hash', sa.String(length=64), nullable=False),
    sa.Column('head_time', UTCDateTime(timezone=True), nullable=False),
    sa.Column('key_name', sa.String(length=64), nullable=False),
    sa.Column('key_version', sa.Integer(), nullable=False),
    sa.Column('signature', sa.String(length=200), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_tree_heads')),
    sa.UniqueConstraint('tree_size', name=op.f('uq_tree_heads_tree_size'))
    )
    op.create_table('ledger_alerts',
    sa.Column('id', BIGINT, sa.Identity(always=False), nullable=False),
    sa.Column('kind', sa.String(length=40), nullable=False),
    sa.Column('fingerprint', sa.String(length=200), nullable=False),
    sa.Column('details', JSONType, nullable=False),
    sa.Column('first_seen', UTCDateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ledger_alerts')),
    sa.UniqueConstraint('fingerprint', name=op.f('uq_ledger_alerts_fingerprint'))
    )
    op.create_index(op.f('ix_ledger_alerts_kind'), 'ledger_alerts', ['kind'], unique=False)

    if op.get_bind().dialect.name == "postgresql":
        # The role is created by docker/postgres/init/01-roles.sh; skip quietly if it does not exist.
        op.execute("""
            DO $$
            BEGIN
              IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pramaan_app') THEN
                REVOKE UPDATE, DELETE, TRUNCATE ON ledger_leaves, tree_heads, ledger_alerts FROM pramaan_app;
              END IF;
            END $$;
        """)


def downgrade() -> None:
    op.drop_index(op.f('ix_ledger_alerts_kind'), table_name='ledger_alerts')
    op.drop_table('ledger_alerts')
    op.drop_table('tree_heads')
    op.drop_table('ledger_leaves')
