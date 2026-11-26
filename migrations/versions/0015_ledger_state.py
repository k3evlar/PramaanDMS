"""Sequencer state (M4 review fix).

One small table, `ledger_state`, so the sequencer remembers the highest custody event id it saw at
its previous run (it takes events up to that id, which replaces the clock-based settle window), and
when signing started to fail. The app role keeps UPDATE on it. Nothing else changes; reversible.

Revision ID: 0015
Revises: 0014
Create Date: 2026-11-27
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.db import UTCDateTime

revision = '0015'
down_revision = '0014'
branch_labels = None
depends_on = None

BIGINT = sa.BigInteger().with_variant(sa.Integer(), 'sqlite')


def upgrade() -> None:
    op.create_table('ledger_state',
    sa.Column('id', sa.Integer(), autoincrement=False, nullable=False),
    sa.Column('prev_max_id', BIGINT, nullable=False),
    sa.Column('last_clean_at', UTCDateTime(timezone=True), nullable=True),
    sa.Column('signing_failed_since', UTCDateTime(timezone=True), nullable=True),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ledger_state'))
    )


def downgrade() -> None:
    op.drop_table('ledger_state')
