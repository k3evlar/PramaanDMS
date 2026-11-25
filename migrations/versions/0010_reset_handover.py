"""Split-knowledge account reset and temporary passwords (Phase 17 review fixes).

users gets must_change_password and temp_password_expires_at: after a reset the temporary password
must be changed at the next sign-in and stops working after a day (ASVS V6.4.1).
approval_requests gets sealed_secret: the approver's half of a reset's temporary password, sealed
with the server secret between approval and execution, then cleared. Nothing else changes; the
migration is reversible.

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-25
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.db import UTCDateTime

revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('users') as b:
        b.add_column(sa.Column('must_change_password', sa.Boolean(), nullable=False, server_default=sa.false()))
        b.add_column(sa.Column('temp_password_expires_at', UTCDateTime(timezone=True), nullable=True))
    with op.batch_alter_table('approval_requests') as b:
        b.add_column(sa.Column('sealed_secret', sa.String(length=255), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('approval_requests') as b:
        b.drop_column('sealed_secret')
    with op.batch_alter_table('users') as b:
        b.drop_column('temp_password_expires_at')
        b.drop_column('must_change_password')
