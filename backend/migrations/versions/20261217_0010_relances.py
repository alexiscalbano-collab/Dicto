"""Relances automatiques : réglage de l'entreprise et suivi sur les factures et les devis.

Révision : 0010
Précédente : 0009
Créée le : 2026-12-17 13:04:26.706183
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0010'
down_revision: str | None = '0009'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('devis', schema=None) as batch_op:
        batch_op.add_column(sa.Column('relance_le', sa.DateTime(timezone=True), nullable=True))

    with op.batch_alter_table('entreprises', schema=None) as batch_op:
        batch_op.add_column(sa.Column('relances_auto', sa.Boolean(), nullable=True))

    with op.batch_alter_table('factures', schema=None) as batch_op:
        batch_op.add_column(sa.Column('relances', sa.Integer(), server_default='0', nullable=False))
        batch_op.add_column(sa.Column('relance_le', sa.DateTime(timezone=True), nullable=True))



def downgrade() -> None:
    with op.batch_alter_table('factures', schema=None) as batch_op:
        batch_op.drop_column('relance_le')
        batch_op.drop_column('relances')

    with op.batch_alter_table('entreprises', schema=None) as batch_op:
        batch_op.drop_column('relances_auto')

    with op.batch_alter_table('devis', schema=None) as batch_op:
        batch_op.drop_column('relance_le')

