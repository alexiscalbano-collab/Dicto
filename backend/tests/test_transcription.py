"""Transcription : vrai ffmpeg (s'il est installé) + faux whisper-cli qui renvoie un texte connu."""
import shutil
import stat
import subprocess
import sys

import pytest

from app.config import settings
from app.services import transcription
from tests.test_auth import auth, inscrire

TEXTE = "Salle de bain chez monsieur Martin, receveur 120 par 90."


@pytest.fixture
def faux_whisper(tmp_path, monkeypatch):
    """Installe un faux whisper-cli et un faux modèle ; le faux binaire vérifie qu'il reçoit bien un WAV."""
    binaire = tmp_path / "whisper-cli"
    binaire.write_text(
        f"#!{sys.executable}\n"
        "import sys\n"
        "f = sys.argv[sys.argv.index('-f') + 1]\n"
        "assert open(f, 'rb').read(4) == b'RIFF', 'pas un WAV'\n"
        "assert sys.argv[sys.argv.index('-l') + 1] == 'fr'\n"
        f"print('  {TEXTE}  ')\n"
    )
    binaire.chmod(binaire.stat().st_mode | stat.S_IEXEC)
    modele = tmp_path / "ggml-test.bin"
    modele.write_bytes(b"modele")
    monkeypatch.setattr(settings, "transcription_moteur", "whisper_cpp")
    monkeypatch.setattr(settings, "whisper_binaire", str(binaire))
    monkeypatch.setattr(settings, "whisper_modele", str(modele))
    return binaire


def son_webm(tmp_path, secondes=1) -> bytes:
    """Petit enregistrement webm/opus (comme Chrome), généré par ffmpeg."""
    sortie = tmp_path / "son.webm"
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=frequency=440:duration={secondes}",
         "-c:a", "libopus", str(sortie)],
        check=True,
    )
    return sortie.read_bytes()


def envoyer(client, token, contenu, type_audio="audio/webm"):
    return client.post("/devis/transcrire", files={"audio": ("dictee", contenu, type_audio)}, headers=auth(token))


ffmpeg_requis = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg non installé")


@ffmpeg_requis
def test_transcription_bout_en_bout(client, faux_whisper, tmp_path):
    token = inscrire(client)
    assert client.get("/devis/transcription/etat", headers=auth(token)).json()["disponible"] is True
    r = envoyer(client, token, son_webm(tmp_path))
    assert r.status_code == 200, r.text
    assert r.json() == {"transcription": TEXTE}


@ffmpeg_requis
def test_format_safari_mp4(client, faux_whisper, tmp_path):
    sortie = tmp_path / "son.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=duration=1", "-c:a", "aac", str(sortie)], check=True)
    token = inscrire(client)
    r = envoyer(client, token, sortie.read_bytes(), "audio/mp4;codecs=mp4a.40.2")
    assert r.status_code == 200 and r.json()["transcription"] == TEXTE


@ffmpeg_requis
def test_audio_illisible(client, faux_whisper):
    token = inscrire(client)
    r = envoyer(client, token, b"ceci n'est pas du son")
    assert r.status_code == 422 and "illisible" in r.json()["detail"]


def test_moteur_non_installe(client, monkeypatch):
    monkeypatch.setattr(settings, "transcription_moteur", "whisper_cpp")
    monkeypatch.setattr(settings, "whisper_binaire", "binaire-qui-n-existe-pas")
    monkeypatch.setattr(transcription.shutil, "which", lambda nom: "/usr/bin/ffmpeg" if nom == settings.ffmpeg_binaire else None)
    token = inscrire(client)
    etat = client.get("/devis/transcription/etat", headers=auth(token)).json()
    assert etat["disponible"] is False and "brew install whisper-cpp" in etat["message"]
    r = envoyer(client, token, b"\x1aE\xdf\xa3")
    assert r.status_code == 503 and "whisper" in r.json()["detail"]


def test_modele_absent(client, faux_whisper, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "whisper_modele", str(tmp_path / "absent.bin"))
    # ffmpeg simulé : ce test ne convertit pas d'audio (ffmpeg absent des serveurs de la CI)
    which = transcription.shutil.which
    monkeypatch.setattr(transcription.shutil, "which", lambda nom: "/usr/bin/ffmpeg" if nom == settings.ffmpeg_binaire else which(nom))
    token = inscrire(client)
    etat = client.get("/devis/transcription/etat", headers=auth(token)).json()
    assert etat["disponible"] is False and "telecharger_modele_whisper" in etat["message"]


def test_format_refuse_et_vide_et_trop_lourd(client, faux_whisper, monkeypatch):
    from app.routers import devis

    token = inscrire(client)
    assert envoyer(client, token, b"x", "video/mp4").status_code == 415
    assert envoyer(client, token, b"").status_code == 400
    monkeypatch.setattr(devis, "AUDIO_MAX_MO", 0)
    assert envoyer(client, token, b"xx").status_code == 413


def test_connexion_requise(client):
    assert client.post("/devis/transcrire", files={"audio": ("d", b"x", "audio/webm")}).status_code == 401


def test_mistral(client, monkeypatch):
    import httpx

    recues = []

    def gerer(requete: httpx.Request) -> httpx.Response:
        recues.append(requete)
        return httpx.Response(200, json={"model": "voxtral-mini-latest", "text": "  Douche à l'italienne.  ", "language": "fr"})

    monkeypatch.setattr(settings, "transcription_moteur", "mistral")
    monkeypatch.setattr(settings, "mistral_api_key", "cle-test")
    monkeypatch.setattr(transcription, "_transport", httpx.MockTransport(gerer))
    token = inscrire(client)
    assert client.get("/devis/transcription/etat", headers=auth(token)).json()["disponible"] is True
    r = envoyer(client, token, b"\x1aE\xdf\xa3audio")
    assert r.status_code == 200, r.text
    assert r.json()["transcription"] == "Douche à l'italienne."
    requete = recues[0]
    assert requete.url.host == "api.mistral.ai" and requete.url.path == "/v1/audio/transcriptions"
    assert requete.headers["authorization"] == "Bearer cle-test"
    assert b'name="model"' in requete.content and b"voxtral-mini-latest" in requete.content


def test_mistral_sans_cle(client, monkeypatch):
    monkeypatch.setattr(settings, "transcription_moteur", "mistral")
    monkeypatch.setattr(settings, "mistral_api_key", "")
    token = inscrire(client)
    etat = client.get("/devis/transcription/etat", headers=auth(token)).json()
    assert etat["disponible"] is False and "MISTRAL_API_KEY" in etat["message"]
