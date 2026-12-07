"""Appels au LLM : génération de devis et réponses de l'assistant."""
import json

from anthropic import Anthropic

from app.config import settings

PROMPT_DEVIS = """Tu es un assistant qui rédige des devis pour un artisan.
Utilise UNIQUEMENT les prix présents dans les extraits de ses documents.
Si un prix manque, mets prix_unitaire à 0 et source à "à compléter".
Propose dans "suggestions" les postes souvent présents dans ses anciens devis similaires mais absents ici.
Réponds en JSON : {"titre": str, "lignes": [...], "suggestions": [...], "taux_tva": float}
Chaque ligne : {"libelle", "quantite", "unite", "prix_unitaire", "source"}."""


def _contexte_texte(contexte: list[dict]) -> str:
    return "\n\n".join(f"[{c.get('nom')}]\n{c.get('contenu')}" for c in contexte)


def _appel(systeme: str, message: str) -> str:
    client = Anthropic(api_key=settings.anthropic_api_key)
    res = client.messages.create(
        model="claude-sonnet-5-5",
        max_tokens=2000,
        system=systeme,
        messages=[{"role": "user", "content": message}],
    )
    return res.content[0].text


def generer_devis(transcription: str, contexte: list[dict]) -> dict:
    message = f"Documents de l'artisan :\n{_contexte_texte(contexte)}\n\nChantier dicté :\n{transcription}"
    return json.loads(_appel(PROMPT_DEVIS, message))


def repondre(question: str, contexte: list[dict]) -> dict:
    systeme = "Réponds en français, court, uniquement à partir des documents fournis. Cite la source."
    message = f"Documents :\n{_contexte_texte(contexte)}\n\nQuestion : {question}"
    return {"reponse": _appel(systeme, message), "sources": [c.get("nom") for c in contexte]}
