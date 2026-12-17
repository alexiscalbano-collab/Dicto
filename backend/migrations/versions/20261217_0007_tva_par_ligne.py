"""TVA par ligne : taux propre à une ligne, mention d'exonération (devis et facture).

Révision : 0007
Précédente : 0006
Créée le : 2026-12-17 12:46:46.116564
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0007'
down_revision: str | None = '0006'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('devis', schema=None) as batch_op:
        batch_op.add_column(sa.Column('mention_exoneration', sa.String(length=200), nullable=True))

    with op.batch_alter_table('factures', schema=None) as batch_op:
        batch_op.add_column(sa.Column('mention_exoneration', sa.String(length=200), nullable=True))

    with op.batch_alter_table('lignes_devis', schema=None) as batch_op:
        batch_op.add_column(sa.Column('taux_tva', sa.Float(), nullable=True))



def downgrade() -> None:
    with op.batch_alter_table('lignes_devis', schema=None) as batch_op:
        batch_op.drop_column('taux_tva')

    with op.batch_alter_table('factures', schema=None) as batch_op:
        batch_op.drop_column('mention_exoneration')

    with op.batch_alter_table('devis', schema=None) as batch_op:
        batch_op.drop_column('mention_exoneration')

