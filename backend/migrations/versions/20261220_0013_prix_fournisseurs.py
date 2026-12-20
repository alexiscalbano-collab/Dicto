"""Prix fournisseurs : coefficient de marge, fournisseurs suivis, cache des prix internet et quota des recherches.

Révision : 0013
Précédente : 0012
Créée le : 2026-12-20 13:26:35.593531
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0013'
down_revision: str | None = '0012'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('prix_internet',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('cle', sa.String(length=64), nullable=False),
    sa.Column('article', sa.String(length=200), nullable=False),
    sa.Column('offres', sa.JSON(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('prix_internet', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_prix_internet_cle'), ['cle'], unique=False)
        batch_op.create_index(batch_op.f('ix_prix_internet_created_at'), ['created_at'], unique=False)

    op.create_table('recherches_prix',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('entreprise_id', sa.Uuid(), nullable=False),
    sa.Column('nb_articles', sa.Integer(), nullable=False),
    sa.Column('nb_recherches', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('recherches_prix', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_recherches_prix_entreprise_id'), ['entreprise_id'], unique=False)

    with op.batch_alter_table('entreprises', schema=None) as batch_op:
        batch_op.add_column(sa.Column('coef_marge', sa.Float(), nullable=True))
        batch_op.add_column(sa.Column('fournisseurs', sa.JSON(), nullable=True))



def downgrade() -> None:
    with op.batch_alter_table('entreprises', schema=None) as batch_op:
        batch_op.drop_column('fournisseurs')
        batch_op.drop_column('coef_marge')

    with op.batch_alter_table('recherches_prix', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_recherches_prix_entreprise_id'))

    op.drop_table('recherches_prix')
    with op.batch_alter_table('prix_internet', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_prix_internet_created_at'))
        batch_op.drop_index(batch_op.f('ix_prix_internet_cle'))

    op.drop_table('prix_internet')
