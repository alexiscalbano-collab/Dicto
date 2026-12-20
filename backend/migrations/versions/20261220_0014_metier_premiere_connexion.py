"""Métier choisi à la première connexion : précision de l'activité (« paysagiste ») pour « Autre activité ».

Révision : 0014
Précédente : 0013
Créée le : 2026-12-20 13:41:38.894646
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0014'
down_revision: str | None = '0013'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('entreprises', schema=None) as batch_op:
        batch_op.add_column(sa.Column('metier_precision', sa.String(length=80), nullable=True))



def downgrade() -> None:
    with op.batch_alter_table('entreprises', schema=None) as batch_op:
        batch_op.drop_column('metier_precision')

