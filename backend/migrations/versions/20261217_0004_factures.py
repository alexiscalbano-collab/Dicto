"""Factures émises à partir des devis ; délai de paiement de l'entreprise.

Révision : 0004
Précédente : 0003
Créée le : 2026-12-17 12:02:39.360268
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0004'
down_revision: str | None = '0003'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('factures',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('entreprise_id', sa.Uuid(), nullable=False),
    sa.Column('devis_id', sa.Uuid(), nullable=True),
    sa.Column('numero', sa.String(length=20), nullable=False),
    sa.Column('statut', sa.String(length=12), nullable=False),
    sa.Column('date_emission', sa.Date(), nullable=False),
    sa.Column('date_execution', sa.Date(), nullable=False),
    sa.Column('date_echeance', sa.Date(), nullable=False),
    sa.Column('date_paiement', sa.Date(), nullable=True),
    sa.Column('devis_numero', sa.String(length=20), nullable=False),
    sa.Column('titre', sa.String(length=120), nullable=False),
    sa.Column('client_nom', sa.String(length=120), nullable=False),
    sa.Column('client_adresse', sa.String(length=200), nullable=False),
    sa.Column('client_email', sa.String(length=254), nullable=True),
    sa.Column('client_siren', sa.String(length=14), nullable=True),
    sa.Column('taux_tva', sa.Float(), nullable=False),
    sa.Column('lignes', sa.JSON(), nullable=False),
    sa.Column('total_ht_centimes', sa.Integer(), nullable=False),
    sa.Column('total_tva_centimes', sa.Integer(), nullable=False),
    sa.Column('total_ttc_centimes', sa.Integer(), nullable=False),
    sa.Column('emetteur', sa.JSON(), nullable=False),
    sa.Column('envoye_le', sa.DateTime(timezone=True), nullable=True),
    sa.Column('envoye_a', sa.String(length=254), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['devis_id'], ['devis.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('devis_id'),
    sa.UniqueConstraint('entreprise_id', 'numero')
    )
    with op.batch_alter_table('factures', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_factures_entreprise_id'), ['entreprise_id'], unique=False)

    with op.batch_alter_table('entreprises', schema=None) as batch_op:
        batch_op.add_column(sa.Column('delai_paiement_jours', sa.Integer(), nullable=True))



def downgrade() -> None:
    with op.batch_alter_table('entreprises', schema=None) as batch_op:
        batch_op.drop_column('delai_paiement_jours')

    with op.batch_alter_table('factures', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_factures_entreprise_id'))

    op.drop_table('factures')
