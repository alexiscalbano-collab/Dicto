"""Mise en ligne : moteurs Groq (devis, assistant, dictée) et garde-fous de la configuration de production."""
import json

import httpx
import pytest

from app.config import Settings, settings, verifier_production
from app.services import llm, transcription
from tests.test_auth import auth, inscrire

SCHEMA = {
    "type": "object",
    "properties": {
        "titre": {"type": "string"},
        "lignes": {
            "type": "array",
            "items": {"type": "object", "properties": {"libelle": {"type": "string"}}, "required": ["libelle"]},
        },
    },
    "required": ["titre"],
}


def test_schema_strict_pour_les_api_compatibles_openai():
    s = llm.schema_strict(SCHEMA)
    assert s["additionalProperties"] is False and s["required"] == ["titre", "lignes"]
    item = s["properties"]["lignes"]["items"]
    assert item["additionalProperties"] is False and item["required"] == ["libelle"]
    assert "additionalProperties" not in SCHEMA  # le schéma d'origine n'est pas modifié


@pytest.fixture
def groq(monkeypatch):
    """Faux Groq : garde les requêtes, répond ce qu'on lui donne."""
    recues, reponses = [], []

    def gerer(request: httpx.Request):
        recues.append(request)
        statut, corps = reponses.pop(0)
        return httpx.Response(statut, json=corps)

    monkeypatch.setattr(settings, "llm_fournisseur", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "cle-test")
    monkeypatch.setattr(llm, "_transport", httpx.MockTransport(gerer))
    return recues, reponses


def test_groq_reponse_json(groq):
    recues, reponses = groq
    reponses.append((200, {"choices": [{"message": {"content": json.dumps({"titre": "Douche", "lignes": []})}}]}))
    assert llm.appeler_json("système", "message", SCHEMA) == {"titre": "Douche", "lignes": []}
    corps = json.loads(recues[0].content)
    assert recues[0].headers["Authorization"] == "Bearer cle-test"
    assert corps["model"] == settings.groq_modele and corps["temperature"] == 0
    assert corps["response_format"]["json_schema"]["strict"] is True
    assert corps["reasoning_effort"] == "low"


def test_groq_limite_gratuite_atteinte(groq):
    _, reponses = groq
    reponses.append((429, {"error": {"message": "rate limit"}}))
    with pytest.raises(llm.LLMIndisponible, match="une minute"):
        llm.appeler_json("système", "message", SCHEMA)


def test_groq_reponse_refusee_reessayee(groq):
    recues, reponses = groq
    reponses.append((400, {"error": {"message": "json_validate_failed"}}))
    reponses.append((200, {"choices": [{"message": {"content": "{\"titre\": \"Douche\", \"lignes\": []}"}}]}))
    assert llm.appeler_json("système", "message", SCHEMA)["titre"] == "Douche"
    assert len(recues) == 2


def test_groq_sans_cle(monkeypatch):
    monkeypatch.setattr(settings, "llm_fournisseur", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "")
    assert llm.etat() == (False, "groq", "Clé GROQ_API_KEY manquante dans le .env.")


def test_dictee_par_groq(client, monkeypatch):
    recues = []

    def gerer(request: httpx.Request):
        recues.append(request)
        return httpx.Response(200, json={"text": " Salle de bain chez madame Dupont. "})

    monkeypatch.setattr(settings, "transcription_moteur", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "cle-test")
    monkeypatch.setattr(transcription, "_transport", httpx.MockTransport(gerer))
    token = inscrire(client)
    r = client.post(
        "/devis/transcrire", headers=auth(token), files={"audio": ("dictee.mp4", b"\x00audio", "audio/mp4")}
    )
    assert r.status_code == 200 and r.json() == {"transcription": "Salle de bain chez madame Dupont."}
    envoi = recues[0].content
    assert b'name="language"' in envoi and b"whisper-large-v3-turbo" in envoi and b"dictee.mp4" in envoi


def test_dictee_groq_limite(client, monkeypatch):
    monkeypatch.setattr(settings, "transcription_moteur", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "cle-test")
    monkeypatch.setattr(transcription, "_transport", httpx.MockTransport(lambda r: httpx.Response(429, json={})))
    token = inscrire(client)
    r = client.post("/devis/transcrire", headers=auth(token), files={"audio": ("d.webm", b"x", "audio/webm")})
    assert r.status_code == 422 and "une minute" in r.json()["detail"]


def test_production_refuse_les_secrets_par_defaut():
    defaut = dict(jwt_secret="change-moi", data_encryption_key="", cookie_secure=False,
                  frontend_url="http://localhost:3000", database_url="sqlite:///./dicto.db")
    erreurs = verifier_production(Settings(_env_file=None, production=True, **defaut))
    assert len(erreurs) == 5
    bonne = Settings(
        _env_file=None, production=True, jwt_secret="a" * 64, data_encryption_key="cle", cookie_secure=True,
        frontend_url="https://dicto.duckdns.org", database_url="postgresql+psycopg://dicto:x@db:5432/dicto",
    )
    assert verifier_production(bonne) == []
    assert verifier_production(Settings(_env_file=None, **defaut)) == []  # en dev, rien n'est exigé
