"""Factures d'acompte et avoirs : type, pourcentage, facture d'origine, acomptes déduits.

Révision : 0008
Précédente : 0007
Créée le : 2026-12-17 12:51:28.563274
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0008'
down_revision: str | None = '0007'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _colonnes(batch_op) -> None:
    batch_op.add_column(sa.Column('type', sa.String(length=10), nullable=False, server_default='facture'))
    batch_op.add_column(sa.Column('pourcentage', sa.Float(), nullable=True))
    batch_op.add_column(sa.Column('facture_origine_id', sa.Uuid(), nullable=True))
    batch_op.add_column(sa.Column('motif', sa.String(length=300), nullable=True))
    batch_op.add_column(sa.Column('acomptes_deduits', sa.JSON(), nullable=True))
    batch_op.add_column(sa.Column('reste_a_payer_centimes', sa.Integer(), nullable=True))
    batch_op.create_index(batch_op.f('ix_factures_devis_id'), ['devis_id'], unique=False)
    batch_op.create_index(batch_op.f('ix_factures_facture_origine_id'), ['facture_origine_id'], unique=False)
    batch_op.create_foreign_key('fk_factures_origine', 'factures', ['facture_origine_id'], ['id'], ondelete='SET NULL')


def upgrade() -> None:
    # Un devis peut maintenant avoir plusieurs factures (acomptes, facture, avoirs) : la contrainte d'unicité
    # sur devis_id disparaît. Elle n'a pas de nom sous SQLite : la table est recopiée sans elle.
    bind = op.get_bind()
    if bind.dialect.name == 'sqlite':
        table = sa.Table('factures', sa.MetaData(), autoload_with=bind)
        for contrainte in list(table.constraints):
            if isinstance(contrainte, sa.UniqueConstraint) and [c.name for c in contrainte.columns] == ['devis_id']:
                table.constraints.remove(contrainte)
        with op.batch_alter_table('factures', copy_from=table, recreate='always') as batch_op:
            _colonnes(batch_op)
    else:
        op.drop_constraint('factures_devis_id_key', 'factures', type_='unique')
        with op.batch_alter_table('factures', schema=None) as batch_op:
            _colonnes(batch_op)


def downgrade() -> None:
    with op.batch_alter_table('factures', schema=None) as batch_op:
        batch_op.drop_constraint('fk_factures_origine', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_factures_facture_origine_id'))
        batch_op.drop_index(batch_op.f('ix_factures_devis_id'))
        batch_op.drop_column('reste_a_payer_centimes')
        batch_op.drop_column('acomptes_deduits')
        batch_op.drop_column('motif')
        batch_op.drop_column('facture_origine_id')
        batch_op.drop_column('pourcentage')
        batch_op.drop_column('type')
        batch_op.create_unique_constraint('factures_devis_id_key', ['devis_id'])
