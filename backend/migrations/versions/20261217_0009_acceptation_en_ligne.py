"""Acceptation du devis en ligne : lien secret et preuve de l'acceptation ou du refus.

Révision : 0009
Précédente : 0008
Créée le : 2026-12-17 12:57:36.271665
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0009'
down_revision: str | None = '0008'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('devis', schema=None) as batch_op:
        batch_op.add_column(sa.Column('lien_empreinte', sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column('lien_expire_le', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('signe_le', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('signe_par', sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column('signe_ip', sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column('signe_appareil', sa.String(length=300), nullable=True))
        batch_op.add_column(sa.Column('refuse_le', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('refus_motif', sa.String(length=500), nullable=True))



def downgrade() -> None:
    with op.batch_alter_table('devis', schema=None) as batch_op:
        batch_op.drop_column('refus_motif')
        batch_op.drop_column('refuse_le')
        batch_op.drop_column('signe_appareil')
        batch_op.drop_column('signe_ip')
        batch_op.drop_column('signe_par')
        batch_op.drop_column('signe_le')
        batch_op.drop_column('lien_expire_le')
        batch_op.drop_column('lien_empreinte')

