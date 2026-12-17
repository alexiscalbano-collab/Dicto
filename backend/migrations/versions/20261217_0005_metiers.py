"""Métier de l'entreprise (bâtiment, comptabilité, juridique, autre) et clientèle de particuliers.

Révision : 0005
Précédente : 0004
Créée le : 2026-12-17 12:30:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0005'
down_revision: str | None = '0004'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Vides pour les entreprises existantes : elles restent dans le bâtiment, avec des clients particuliers
    with op.batch_alter_table('entreprises', schema=None) as batch_op:
        batch_op.add_column(sa.Column('metier', sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column('clients_particuliers', sa.Boolean(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('entreprises', schema=None) as batch_op:
        batch_op.drop_column('clients_particuliers')
        batch_op.drop_column('metier')
