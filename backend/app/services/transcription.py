"""Transcription de la dictée (audio -> texte).

Moteurs (TRANSCRIPTION_MOTEUR dans .env) :
- "whisper_cpp" (par défaut) : whisper.cpp en local, gratuit, la voix ne sort pas du serveur.
  Installation : `brew install whisper-cpp ffmpeg` puis `scripts/telecharger_modele_whisper.sh`.
- "openai" : API Whisper d'OpenAI (payant, clé OPENAI_API_KEY).

L'audio reçu est converti par ffmpeg en WAV 16 kHz mono (le format attendu par Whisper),
dans un dossier temporaire effacé juste après. Ni l'audio ni le texte ne sont journalisés.
"""
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from app.config import settings

RACINE_BACKEND = Path(__file__).resolve().parents[2]
DUREE_MAX_S = 300  # 5 minutes de dictée au plus
DELAI_MAX_S = 180

# Vocabulaire du métier donné à Whisper : il écrit mieux les mots techniques
VOCABULAIRE = (
    "Devis de travaux : salle de bain, douche à l'italienne, receveur extra-plat, paroi vitrée, faïence, "
    "carrelage, étanchéité, natte SPEC, chauffe-eau, ballon, mitigeur, WC suspendu, bâti, évacuation, "
    "PER, cuivre, PVC, dépose, pose, mètres carrés, m², forfait, TVA."
)


class TranscriptionIndisponible(Exception):
    """Le moteur n'est pas installé ou pas configuré (message lisible pour l'artisan et le développeur)."""


class TranscriptionImpossible(Exception):
    """L'audio n'a pas pu être lu ou transcrit."""


@dataclass
class Etat:
    disponible: bool
    moteur: str
    message: str | None = None


def _chemin_modele() -> Path:
    p = Path(settings.whisper_modele)
    return p if p.is_absolute() else RACINE_BACKEND / p


def _binaire_whisper() -> str | None:
    for nom in (settings.whisper_binaire, "whisper-cli", "whisper-cpp"):
        if nom and shutil.which(nom):
            return shutil.which(nom)
    return None


def etat() -> Etat:
    moteur = settings.transcription_moteur
    if moteur == "openai":
        if not settings.openai_api_key:
            return Etat(False, moteur, "Clé OPENAI_API_KEY manquante dans le .env.")
        return Etat(True, moteur)
    if moteur != "whisper_cpp":
        return Etat(False, moteur, f"Moteur de transcription inconnu : {moteur}")
    if not shutil.which(settings.ffmpeg_binaire):
        return Etat(False, moteur, "ffmpeg n'est pas installé (brew install ffmpeg).")
    if not _binaire_whisper():
        return Etat(False, moteur, "whisper.cpp n'est pas installé (brew install whisper-cpp).")
    if not _chemin_modele().exists():
        return Etat(False, moteur, "Modèle Whisper absent : lancez backend/scripts/telecharger_modele_whisper.sh")
    return Etat(True, moteur)


def _lancer(commande: list[str], erreur: str) -> str:
    try:
        r = subprocess.run(commande, capture_output=True, text=True, timeout=DELAI_MAX_S, check=False)
    except subprocess.TimeoutExpired:
        raise TranscriptionImpossible("La transcription a pris trop de temps.")
    if r.returncode != 0:
        raise TranscriptionImpossible(erreur)
    return r.stdout


def _whisper_cpp(audio: bytes, extension: str) -> str:
    with tempfile.TemporaryDirectory(prefix="dicto-audio-") as dossier:
        source = Path(dossier) / f"dictee{extension}"
        wav = Path(dossier) / "dictee.wav"
        source.write_bytes(audio)
        _lancer(
            [settings.ffmpeg_binaire, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
             "-i", str(source), "-t", str(DUREE_MAX_S), "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)],
            "Enregistrement illisible. Réessayez.",
        )
        sortie = _lancer(
            [_binaire_whisper(), "-m", str(_chemin_modele()), "-f", str(wav), "-l", "fr",
             "-nt", "-np", "--prompt", VOCABULAIRE],
            "La transcription a échoué. Réessayez.",
        )
    return " ".join(ligne.strip() for ligne in sortie.splitlines() if ligne.strip())


def _openai(audio: bytes, extension: str) -> str:
    from openai import OpenAI

    client = OpenAI(api_key=settings.openai_api_key)
    res = client.audio.transcriptions.create(
        model="whisper-1", file=(f"dictee{extension}", audio), language="fr", prompt=VOCABULAIRE
    )
    return res.text.strip()


def transcrire(audio: bytes, extension: str) -> str:
    e = etat()
    if not e.disponible:
        raise TranscriptionIndisponible(e.message)
    texte = (_whisper_cpp if e.moteur == "whisper_cpp" else _openai)(audio, extension)
    if not texte:
        raise TranscriptionImpossible("Aucune parole détectée. Parlez plus près du micro et réessayez.")
    return texte
