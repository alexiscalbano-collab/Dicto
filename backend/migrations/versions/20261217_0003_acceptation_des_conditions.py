"""Acceptation des conditions générales : date et version du texte accepté.

Révision : 0003
Précédente : 0002
Créée le : 2026-12-17 11:53:50.081536
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0003'
down_revision: str | None = '0002'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('utilisateurs', schema=None) as batch_op:
        batch_op.add_column(sa.Column('conditions_acceptees_le', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('conditions_version', sa.String(length=20), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('utilisateurs', schema=None) as batch_op:
        batch_op.drop_column('conditions_version')
        batch_op.drop_column('conditions_acceptees_le')
