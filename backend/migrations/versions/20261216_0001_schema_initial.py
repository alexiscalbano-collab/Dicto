"""Schéma initial : toutes les tables de Dicto au 16/12/2026.

Révision : 0001
Précédente : aucune
Créée le : 2026-12-16 12:09:35.433531
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0001'
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('entreprises',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('nom', sa.String(length=200), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('forme_juridique', sa.String(length=40), nullable=True),
    sa.Column('capital', sa.String(length=40), nullable=True),
    sa.Column('adresse', sa.String(length=200), nullable=True),
    sa.Column('code_postal', sa.String(length=10), nullable=True),
    sa.Column('ville', sa.String(length=100), nullable=True),
    sa.Column('telephone', sa.String(length=30), nullable=True),
    sa.Column('email_contact', sa.String(length=254), nullable=True),
    sa.Column('siret', sa.String(length=14), nullable=True),
    sa.Column('immatriculation', sa.String(length=80), nullable=True),
    sa.Column('tva_intracom', sa.String(length=20), nullable=True),
    sa.Column('franchise_tva', sa.Boolean(), nullable=True),
    sa.Column('assurance_nom', sa.String(length=120), nullable=True),
    sa.Column('assurance_coordonnees', sa.String(length=200), nullable=True),
    sa.Column('assurance_contrat', sa.String(length=60), nullable=True),
    sa.Column('assurance_zone', sa.String(length=120), nullable=True),
    sa.Column('mediateur_nom', sa.String(length=120), nullable=True),
    sa.Column('mediateur_site', sa.String(length=200), nullable=True),
    sa.Column('validite_jours', sa.Integer(), nullable=True),
    sa.Column('devis_gratuit', sa.Boolean(), nullable=True),
    sa.Column('conditions_paiement', sa.String(length=300), nullable=True),
    sa.Column('gestion_dechets', sa.String(length=400), nullable=True),
    sa.Column('logo', sa.String(length=300), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('utilisateurs',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('entreprise_id', sa.Uuid(), nullable=False),
    sa.Column('email', sa.String(length=320), nullable=False),
    sa.Column('mot_de_passe', sa.String(length=255), nullable=False),
    sa.Column('role', sa.String(length=20), nullable=False),
    sa.Column('totp_secret', sa.String(length=255), nullable=True),
    sa.Column('totp_actif', sa.Boolean(), nullable=False),
    sa.Column('methode_2fa', sa.String(length=10), nullable=True),
    sa.Column('email_2fa', sa.String(length=320), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('utilisateurs', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_utilisateurs_email'), ['email'], unique=True)

    op.create_table('codes_email',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('utilisateur_id', sa.Uuid(), nullable=False),
    sa.Column('but', sa.String(length=20), nullable=False),
    sa.Column('email', sa.String(length=320), nullable=False),
    sa.Column('empreinte', sa.String(length=64), nullable=False),
    sa.Column('expire_le', sa.DateTime(timezone=True), nullable=False),
    sa.Column('tentatives', sa.Integer(), nullable=False),
    sa.Column('utilise', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['utilisateur_id'], ['utilisateurs.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('codes_email', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_codes_email_utilisateur_id'), ['utilisateur_id'], unique=False)

    op.create_table('devis',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('entreprise_id', sa.Uuid(), nullable=False),
    sa.Column('auteur_id', sa.Uuid(), nullable=True),
    sa.Column('numero', sa.String(length=20), nullable=False),
    sa.Column('statut', sa.String(length=20), nullable=False),
    sa.Column('titre', sa.String(length=120), nullable=False),
    sa.Column('client_nom', sa.String(length=120), nullable=False),
    sa.Column('client_adresse', sa.String(length=200), nullable=False),
    sa.Column('client_email', sa.String(length=254), nullable=True),
    sa.Column('delai', sa.String(length=200), nullable=True),
    sa.Column('envoye_le', sa.DateTime(timezone=True), nullable=True),
    sa.Column('envoye_a', sa.String(length=254), nullable=True),
    sa.Column('dictee', sa.Text(), nullable=False),
    sa.Column('taux_tva', sa.Float(), nullable=False),
    sa.Column('suggestions', sa.JSON(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['auteur_id'], ['utilisateurs.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('entreprise_id', 'numero')
    )
    with op.batch_alter_table('devis', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_devis_entreprise_id'), ['entreprise_id'], unique=False)

    op.create_table('documents',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('entreprise_id', sa.Uuid(), nullable=False),
    sa.Column('ajoute_par_id', sa.Uuid(), nullable=True),
    sa.Column('nom', sa.String(length=255), nullable=False),
    sa.Column('categorie', sa.String(length=20), nullable=False),
    sa.Column('extension', sa.String(length=10), nullable=False),
    sa.Column('taille', sa.Integer(), nullable=False),
    sa.Column('empreinte', sa.String(length=64), nullable=False),
    sa.Column('chemin', sa.String(length=500), nullable=False),
    sa.Column('texte', sa.Text(), nullable=True),
    sa.Column('nb_caracteres', sa.Integer(), nullable=False),
    sa.Column('nb_morceaux', sa.Integer(), nullable=True),
    sa.Column('version_index', sa.String(length=200), nullable=True),
    sa.Column('statut', sa.String(length=20), nullable=False),
    sa.Column('message', sa.String(length=300), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['ajoute_par_id'], ['utilisateurs.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('documents', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_documents_empreinte'), ['empreinte'], unique=False)
        batch_op.create_index(batch_op.f('ix_documents_entreprise_id'), ['entreprise_id'], unique=False)

    op.create_table('sessions',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('utilisateur_id', sa.Uuid(), nullable=False),
    sa.Column('appareil', sa.String(length=300), nullable=True),
    sa.Column('ip', sa.String(length=45), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('derniere_activite', sa.DateTime(timezone=True), nullable=False),
    sa.Column('revoquee', sa.Boolean(), nullable=False),
    sa.ForeignKeyConstraint(['utilisateur_id'], ['utilisateurs.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('sessions', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_sessions_utilisateur_id'), ['utilisateur_id'], unique=False)

    op.create_table('lignes_devis',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('devis_id', sa.Uuid(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('libelle', sa.String(length=200), nullable=False),
    sa.Column('quantite', sa.Float(), nullable=False),
    sa.Column('unite', sa.String(length=12), nullable=False),
    sa.Column('prix_unitaire_centimes', sa.Integer(), nullable=False),
    sa.Column('statut', sa.String(length=12), nullable=False),
    sa.Column('remarque', sa.String(length=300), nullable=True),
    sa.Column('source_document_id', sa.Uuid(), nullable=True),
    sa.Column('source_nom', sa.String(length=255), nullable=True),
    sa.Column('source_extrait', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['devis_id'], ['devis.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['source_document_id'], ['documents.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('lignes_devis', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_lignes_devis_devis_id'), ['devis_id'], unique=False)

    op.create_table('morceaux',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('document_id', sa.Uuid(), nullable=False),
    sa.Column('entreprise_id', sa.Uuid(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('contexte', sa.String(length=500), nullable=False),
    sa.Column('contenu', sa.Text(), nullable=False),
    sa.Column('vecteur', sa.LargeBinary(), nullable=False),
    sa.ForeignKeyConstraint(['document_id'], ['documents.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('morceaux', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_morceaux_document_id'), ['document_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_morceaux_entreprise_id'), ['entreprise_id'], unique=False)



def downgrade() -> None:
    with op.batch_alter_table('morceaux', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_morceaux_entreprise_id'))
        batch_op.drop_index(batch_op.f('ix_morceaux_document_id'))

    op.drop_table('morceaux')
    with op.batch_alter_table('lignes_devis', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_lignes_devis_devis_id'))

    op.drop_table('lignes_devis')
    with op.batch_alter_table('sessions', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_sessions_utilisateur_id'))

    op.drop_table('sessions')
    with op.batch_alter_table('documents', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_documents_entreprise_id'))
        batch_op.drop_index(batch_op.f('ix_documents_empreinte'))

    op.drop_table('documents')
    with op.batch_alter_table('devis', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_devis_entreprise_id'))

    op.drop_table('devis')
    with op.batch_alter_table('codes_email', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_codes_email_utilisateur_id'))

    op.drop_table('codes_email')
    with op.batch_alter_table('utilisateurs', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_utilisateurs_email'))

    op.drop_table('utilisateurs')
    op.drop_table('entreprises')
