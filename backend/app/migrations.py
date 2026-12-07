"""Mini-migrations : ajoute les colonnes manquantes aux tables existantes.

create_all() crée les nouvelles tables mais ne modifie pas celles qui existent déjà.
Suffisant pour le dev ; passer à Alembic avant la mise en prod.
"""
from sqlalchemy import Engine, inspect, text

from app.db import Base


def ajouter_colonnes_manquantes(engine: Engine) -> None:
    inspecteur = inspect(engine)
    tables_existantes = set(inspecteur.get_table_names())
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if table.name not in tables_existantes:
                continue
            colonnes = {c["name"] for c in inspecteur.get_columns(table.name)}
            for col in table.columns:
                if col.name not in colonnes and col.nullable:
                    type_sql = col.type.compile(dialect=engine.dialect)
                    conn.execute(text(f'ALTER TABLE {table.name} ADD COLUMN {col.name} {type_sql}'))
