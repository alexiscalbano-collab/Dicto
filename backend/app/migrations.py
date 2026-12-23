"""Mise à jour du schéma de la base au démarrage, avec Alembic (dossier migrations/).

Les bases créées avant Alembic (sans table alembic_version) sont d'abord complétées
avec l'ancienne méthode, puis marquées comme étant à la version 0001.
"""
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect, text

from app.db import Base

INI = Path(__file__).resolve().parents[1] / "alembic.ini"
VERSION_INITIALE = "0001"

# Ce qui a été ajouté par les migrations après 0001. La reprise d'une base d'avant Alembic doit
# s'arrêter au schéma de 0001 : les migrations suivantes ajoutent ensuite le reste.
# À compléter quand une migration crée une table ou ajoute une colonne.
TABLES_APRES_0001 = {"identites_externes", "factures", "invitations", "journal_admin", "prix_internet", "recherches_prix"}
COLONNES_APRES_0001 = {
    ("utilisateurs", "conditions_acceptees_le"), ("utilisateurs", "conditions_version"),
    ("entreprises", "delai_paiement_jours"), ("entreprises", "metier"), ("entreprises", "clients_particuliers"),
    ("devis", "mention_exoneration"), ("lignes_devis", "taux_tva"),
    ("entreprises", "relances_auto"),
    *(("entreprises", c) for c in ("formule", "formule_offerte", "suspendue_le", "suspension_motif", "demarrage_masque",
                                         "coef_marge", "fournisseurs", "metier_precision")),
    ("utilisateurs", "email_verifie_le"),
    *((t, c) for t in ("devis", "factures") for c in ("langue", "traductions")),
    *(("factures", c) for c in ("pdf_chemin", "pdf_empreinte", "pdf_acquitte_chemin", "facturx")), ("devis", "relance_le"), ("factures", "relances"), ("factures", "relance_le"),
    *(("devis", c) for c in ("lien_empreinte", "lien_expire_le", "signe_le", "signe_par", "signe_ip", "signe_appareil",
                             "refuse_le", "refus_motif")),
}


def _config(connexion) -> Config:
    config = Config(str(INI))
    config.attributes["connection"] = connexion
    return config


def ajouter_colonnes_manquantes(engine: Engine) -> None:
    """Ancienne méthode, gardée uniquement pour reprendre les bases d'avant Alembic :
    crée les tables absentes et ajoute les colonnes facultatives manquantes, jusqu'au schéma de 0001."""
    tables = [t for t in Base.metadata.sorted_tables if t.name not in TABLES_APRES_0001]
    avant = set(inspect(engine).get_table_names())
    Base.metadata.create_all(engine, tables=tables)
    inspecteur = inspect(engine)
    with engine.begin() as conn:
        # Une table créée ici l'est d'après les modèles actuels : on retire ce que les migrations suivantes ajouteront
        for table, colonne in sorted(COLONNES_APRES_0001):
            if table not in avant and table not in TABLES_APRES_0001:
                conn.execute(text(f"ALTER TABLE {table} DROP COLUMN {colonne}"))
    inspecteur = inspect(engine)
    with engine.begin() as conn:
        for table in tables:
            colonnes = {c["name"] for c in inspecteur.get_columns(table.name)}
            for col in table.columns:
                if col.name not in colonnes and col.nullable and (table.name, col.name) not in COLONNES_APRES_0001:
                    type_sql = col.type.compile(dialect=engine.dialect)
                    conn.execute(text(f"ALTER TABLE {table.name} ADD COLUMN {col.name} {type_sql}"))


def mettre_a_jour_schema(engine: Engine) -> None:
    tables = set(inspect(engine).get_table_names())
    if tables and "alembic_version" not in tables:
        # Base existante d'avant Alembic : on la complète puis on la rattache à la version initiale
        ajouter_colonnes_manquantes(engine)
        with engine.begin() as connexion:
            command.stamp(_config(connexion), VERSION_INITIALE)
    with engine.begin() as connexion:
        command.upgrade(_config(connexion), "head")
