"""Configuration d'Alembic : la base et les modèles viennent de l'application."""
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from app import models  # noqa: F401  (enregistre les tables)
from app.config import settings
from app.db import Base

config = context.config
if config.config_file_name and not config.attributes.get("connection"):
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata
# SQLite ne sait pas modifier une colonne en place : Alembic recrée alors la table (« batch »)
OPTIONS = {"target_metadata": target_metadata, "compare_type": True, "render_as_batch": True}


def run_migrations_offline() -> None:
    context.configure(url=settings.database_url, literal_binds=True, **OPTIONS)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    # Au démarrage de l'API, la connexion est fournie par app/migrations.py
    connexion = config.attributes.get("connection")
    if connexion is not None:
        context.configure(connection=connexion, **OPTIONS)
        with context.begin_transaction():
            context.run_migrations()
        return
    moteur = create_engine(settings.database_url)
    with moteur.connect() as connexion:
        context.configure(connection=connexion, **OPTIONS)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
