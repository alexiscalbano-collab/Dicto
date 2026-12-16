"""Connexion avec Google et Microsoft : comptes liés, mot de passe facultatif.

Révision : 0002
Précédente : 0001
Créée le : 2026-12-16 12:26:24.057419
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0002'
down_revision: str | None = '0001'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('identites_externes',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('utilisateur_id', sa.Uuid(), nullable=False),
    sa.Column('fournisseur', sa.String(length=20), nullable=False),
    sa.Column('sujet', sa.String(length=255), nullable=False),
    sa.Column('email', sa.String(length=320), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['utilisateur_id'], ['utilisateurs.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('fournisseur', 'sujet'),
    sa.UniqueConstraint('utilisateur_id', 'fournisseur')
    )
    with op.batch_alter_table('identites_externes', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_identites_externes_utilisateur_id'), ['utilisateur_id'], unique=False)

    with op.batch_alter_table('utilisateurs', schema=None) as batch_op:
        batch_op.alter_column('mot_de_passe',
               existing_type=sa.VARCHAR(length=255),
               nullable=True)



def downgrade() -> None:
    with op.batch_alter_table('utilisateurs', schema=None) as batch_op:
        batch_op.alter_column('mot_de_passe',
               existing_type=sa.VARCHAR(length=255),
               nullable=False)

    with op.batch_alter_table('identites_externes', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_identites_externes_utilisateur_id'))

    op.drop_table('identites_externes')
