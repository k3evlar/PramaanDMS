"""Backup codes stored with Argon2id (Phase 16, ASVS V6.5.2).

user_backup_codes.code_hash grows from 64 to 255 characters to hold an Argon2id hash. Codes
stored before this as SHA-256 cannot be checked any more, so the upgrade marks every unused one
as used. Since the Phase 17 review a signed-in user renews their own codes (POST /auth/backup-codes,
with a code from the authenticator app).
The downgrade shortens the column again and retires the Argon2id codes the same way.

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-12
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None

RETIRE = ("UPDATE user_backup_codes SET used_at = CURRENT_TIMESTAMP WHERE used_at IS NULL")


def upgrade() -> None:
    with op.batch_alter_table('user_backup_codes') as b:
        b.alter_column('code_hash', existing_type=sa.String(length=64), type_=sa.String(length=255),
                       existing_nullable=False)
    op.execute(RETIRE)


def downgrade() -> None:
    op.execute(RETIRE)
    op.execute("UPDATE user_backup_codes SET code_hash = substr(code_hash, 1, 64)")
    with op.batch_alter_table('user_backup_codes') as b:
        b.alter_column('code_hash', existing_type=sa.String(length=255), type_=sa.String(length=64),
                       existing_nullable=False)
