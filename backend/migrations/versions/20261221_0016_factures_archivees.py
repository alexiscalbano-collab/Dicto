"""PDF des factures archivé à l'émission (chemin et empreinte SHA-256), version acquittée, Factur-X joint ou non.

Révision : 0016
Précédente : 0015
Créée le : 2026-12-21 21:11:06.589936
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0016'
down_revision: str | None = '0015'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('factures', schema=None) as batch_op:
        batch_op.add_column(sa.Column('pdf_chemin', sa.String(length=300), nullable=True))
        batch_op.add_column(sa.Column('pdf_empreinte', sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column('pdf_acquitte_chemin', sa.String(length=300), nullable=True))
        batch_op.add_column(sa.Column('facturx', sa.Boolean(), nullable=True))



def downgrade() -> None:
    with op.batch_alter_table('factures', schema=None) as batch_op:
        batch_op.drop_column('facturx')
        batch_op.drop_column('pdf_acquitte_chemin')
        batch_op.drop_column('pdf_empreinte')
        batch_op.drop_column('pdf_chemin')

