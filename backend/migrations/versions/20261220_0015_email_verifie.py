"""Adresse e-mail prouvée avant d'activer un compte. Les comptes existants (créés avant, hors production) sont considérés comme vérifiés.

Révision : 0015
Précédente : 0014
Créée le : 2026-12-20 22:10:04.940936
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0015'
down_revision: str | None = '0014'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('utilisateurs', schema=None) as batch_op:
        batch_op.add_column(sa.Column('email_verifie_le', sa.DateTime(timezone=True), nullable=True))
    # Comptes d'avant cette version (développement, aucun en production) : gardés actifs
    op.execute("UPDATE utilisateurs SET email_verifie_le = CURRENT_TIMESTAMP WHERE email_verifie_le IS NULL")


def downgrade() -> None:
    with op.batch_alter_table('utilisateurs', schema=None) as batch_op:
        batch_op.drop_column('email_verifie_le')

