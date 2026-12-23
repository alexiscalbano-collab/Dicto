"""Langue du client sur les devis et les factures (documents bilingues) et traductions des textes saisis.

Révision : 0017
Précédente : 0016
Créée le : 2026-12-23 18:30:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0017'
down_revision: str | None = '0016'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for table in ('devis', 'factures'):
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.add_column(sa.Column('langue', sa.String(length=5), server_default='fr', nullable=False))
            batch_op.add_column(sa.Column('traductions', sa.JSON(), nullable=True))


def downgrade() -> None:
    for table in ('factures', 'devis'):
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.drop_column('traductions')
            batch_op.drop_column('langue')
