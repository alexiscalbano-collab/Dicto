"""Stockage des fichiers envoyés, sur disque.

Arborescence : <dossier_documents>/<entreprise_id>/<document_id>.<extension>
Les noms sont générés par l'appli : le nom envoyé par l'utilisateur n'est jamais utilisé
comme chemin (pas de traversée de répertoire possible).
"""
import shutil
import uuid
from pathlib import Path

from app.config import settings


def _racine() -> Path:
    return Path(settings.dossier_documents).resolve()


def chemin_relatif(entreprise_id: uuid.UUID, document_id: uuid.UUID, extension: str) -> str:
    return f"{entreprise_id}/{document_id}{extension}"


def chemin_absolu(chemin: str) -> Path:
    p = (_racine() / chemin).resolve()
    if _racine() not in p.parents:
        raise ValueError("Chemin de document invalide")
    return p


def enregistrer(chemin: str, contenu: bytes) -> None:
    p = chemin_absolu(chemin)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(contenu)


def supprimer(chemin: str) -> None:
    chemin_absolu(chemin).unlink(missing_ok=True)


def supprimer_entreprise(entreprise_id: uuid.UUID) -> None:
    """Efface tous les fichiers d'une entreprise (suppression de compte)."""
    shutil.rmtree(_racine() / str(entreprise_id), ignore_errors=True)
