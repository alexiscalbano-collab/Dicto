"""Appels au modèle de langage : rédaction du devis et réponses de l'assistant.

Trois moteurs (LLM_FOURNISSEUR dans .env) :
- "ollama" (par défaut) : modèle local (qwen2.5:7b), gratuit, rien ne sort du serveur.
- "groq" : API Groq, offre gratuite. Leurs conditions interdisent l'entraînement sur les données ;
  activer en plus « Zero Data Retention » dans console.groq.com → Settings → Data Controls.
- "claude" : API Anthropic. Les données envoyées par l'API ne servent pas à entraîner les modèles.

Le modèle ne fait que RÉDIGER. Les prix sont vérifiés et les totaux calculés par le code (services/devis.py).
"""
import json

import httpx

from app.config import settings

DELAI_S = 240  # un petit modèle local sur un portable peut être lent
GROQ_URL = "https://api.groq.com/openai/v1"
MOTEURS = ("ollama", "groq", "claude")

# Transport HTTP remplaçable dans les tests (httpx.MockTransport)
_transport: httpx.BaseTransport | None = None


class LLMIndisponible(Exception):
    """Moteur non lancé, mal configuré ou injoignable (message lisible)."""


class ReponseInvalide(Exception):
    """Le modèle a répondu, mais pas dans le format demandé."""


def etat() -> tuple[bool, str, str | None]:
    """(disponible, moteur, message si indisponible)"""
    moteur = settings.llm_fournisseur
    if moteur == "claude":
        if not settings.anthropic_api_key:
            return False, moteur, "Clé ANTHROPIC_API_KEY manquante dans le .env."
        return True, moteur, None
    if moteur == "groq":
        if not settings.groq_api_key:
            return False, moteur, "Clé GROQ_API_KEY manquante dans le .env."
        return True, moteur, None
    if moteur != "ollama":
        return False, moteur, f"Moteur inconnu : {moteur} ({', '.join(MOTEURS)})."
    try:
        with httpx.Client(transport=_transport, timeout=3) as client:
            modeles = [m["name"] for m in client.get(f"{settings.ollama_url}/api/tags").json().get("models", [])]
    except (httpx.HTTPError, ValueError):
        return False, moteur, "Ollama n'est pas lancé. Ouvrez l'appli Ollama (ou lancez « ollama serve »)."
    voulu = settings.ollama_modele
    if not any(m == voulu or m == f"{voulu}:latest" for m in modeles):
        return False, moteur, f"Modèle absent. Lancez : ollama pull {voulu}"
    return True, moteur, None


def _ollama(systeme: str, message: str, schema: dict | None) -> str:
    corps = {
        "model": settings.ollama_modele,
        "stream": False,
        "messages": [{"role": "system", "content": systeme}, {"role": "user", "content": message}],
        "options": {"temperature": 0, "num_ctx": 8192, "num_predict": 2000},
    }
    if schema:
        corps["format"] = schema  # sortie JSON contrainte par le schéma
    try:
        with httpx.Client(transport=_transport, timeout=DELAI_S) as client:
            r = client.post(f"{settings.ollama_url}/api/chat", json=corps)
    except httpx.TimeoutException:
        raise LLMIndisponible("Le modèle local a mis trop de temps à répondre.")
    except httpx.HTTPError:
        raise LLMIndisponible("Ollama n'est pas lancé. Ouvrez l'appli Ollama (ou lancez « ollama serve »).")
    if r.status_code == 404:
        raise LLMIndisponible(f"Modèle absent. Lancez : ollama pull {settings.ollama_modele}")
    if r.status_code != 200:
        raise LLMIndisponible(f"Ollama a répondu une erreur ({r.status_code}).")
    return r.json()["message"]["content"]


def _claude(systeme: str, message: str, schema: dict | None) -> str:
    if not settings.anthropic_api_key:
        raise LLMIndisponible("Clé ANTHROPIC_API_KEY manquante dans le .env.")
    corps: dict = {
        "model": settings.claude_modele,
        "max_tokens": 4000,
        "temperature": 0,
        "system": systeme,
        "messages": [{"role": "user", "content": message}],
    }
    if schema:
        # Un « outil » obligatoire force une réponse qui suit exactement le schéma
        corps["tools"] = [{"name": "reponse", "description": "Réponse structurée", "input_schema": schema}]
        corps["tool_choice"] = {"type": "tool", "name": "reponse"}
    entetes = {"x-api-key": settings.anthropic_api_key, "anthropic-version": "2023-06-01"}
    try:
        with httpx.Client(transport=_transport, timeout=DELAI_S) as client:
            r = client.post("https://api.anthropic.com/v1/messages", json=corps, headers=entetes)
    except httpx.TimeoutException:
        raise LLMIndisponible("L'API Claude a mis trop de temps à répondre.")
    except httpx.HTTPError:
        raise LLMIndisponible("API Claude injoignable (connexion internet ?).")
    if r.status_code in (401, 403):
        raise LLMIndisponible("Clé ANTHROPIC_API_KEY refusée.")
    if r.status_code != 200:
        raise LLMIndisponible(f"L'API Claude a répondu une erreur ({r.status_code}).")
    for bloc in r.json().get("content", []):
        if schema and bloc.get("type") == "tool_use":
            return json.dumps(bloc.get("input"))
        if not schema and bloc.get("type") == "text":
            return bloc["text"]
    raise ReponseInvalide("Réponse vide.")


def schema_strict(schema: dict) -> dict:
    """Le mode strict des API compatibles OpenAI veut, pour chaque objet, toutes les propriétés
    obligatoires et aucune propriété en plus."""
    if not isinstance(schema, dict):
        return schema
    resultat = {cle: schema_strict(v) if isinstance(v, dict) else v for cle, v in schema.items()}
    if "properties" in resultat:
        resultat["properties"] = {k: schema_strict(v) for k, v in schema["properties"].items()}
        resultat["required"] = list(schema["properties"])
        resultat["additionalProperties"] = False
    if isinstance(schema.get("items"), dict):
        resultat["items"] = schema_strict(schema["items"])
    return resultat


def _groq(systeme: str, message: str, schema: dict | None) -> str:
    if not settings.groq_api_key:
        raise LLMIndisponible("Clé GROQ_API_KEY manquante dans le .env.")
    corps: dict = {
        "model": settings.groq_modele,
        "temperature": 0,
        "max_completion_tokens": 4000,
        "messages": [{"role": "system", "content": systeme}, {"role": "user", "content": message}],
    }
    if settings.groq_modele.startswith("openai/gpt-oss"):
        corps["reasoning_effort"] = "low"  # moins de « réflexion » : plus rapide, moins de jetons consommés
    if schema:
        corps["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "reponse", "strict": True, "schema": schema_strict(schema)},
        }
    entetes = {"Authorization": f"Bearer {settings.groq_api_key}"}
    try:
        with httpx.Client(transport=_transport, timeout=DELAI_S) as client:
            r = client.post(f"{GROQ_URL}/chat/completions", json=corps, headers=entetes)
    except httpx.TimeoutException:
        raise LLMIndisponible("L'IA a mis trop de temps à répondre. Réessayez.")
    except httpx.HTTPError:
        raise LLMIndisponible("Service d'IA injoignable. Réessayez dans un instant.")
    if r.status_code in (401, 403):
        raise LLMIndisponible("Clé GROQ_API_KEY refusée.")
    if r.status_code == 429:
        raise LLMIndisponible("Trop de demandes en ce moment (limite gratuite). Réessayez dans une minute.")
    if r.status_code == 400:
        raise ReponseInvalide("Réponse refusée par le service d'IA.")
    if r.status_code != 200:
        raise LLMIndisponible(f"Le service d'IA a répondu une erreur ({r.status_code}).")
    try:
        return r.json()["choices"][0]["message"]["content"] or ""
    except (ValueError, KeyError, IndexError, TypeError):
        raise ReponseInvalide("Réponse vide.")


def appeler(systeme: str, message: str, schema: dict | None = None) -> str:
    moteur = settings.llm_fournisseur
    if moteur == "ollama":
        return _ollama(systeme, message, schema)
    if moteur == "groq":
        return _groq(systeme, message, schema)
    if moteur == "claude":
        return _claude(systeme, message, schema)
    raise LLMIndisponible(f"Moteur inconnu : {moteur} ({', '.join(MOTEURS)}).")


def appeler_json(systeme: str, message: str, schema: dict) -> dict:
    """Appel avec réponse JSON ; un 2e essai si la 1re réponse est mal formée."""
    for essai in range(2):
        try:
            texte = appeler(systeme, message, schema)
        except ReponseInvalide:
            continue
        try:
            donnees = json.loads(texte)
            if isinstance(donnees, dict):
                return donnees
        except json.JSONDecodeError:
            pass
    raise ReponseInvalide("Le modèle n'a pas répondu au bon format.")
