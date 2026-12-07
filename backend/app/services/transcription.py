"""Transcription audio → texte avec Whisper."""
from fastapi import UploadFile
from openai import OpenAI

from app.config import settings


async def transcrire(audio: UploadFile) -> str:
    client = OpenAI(api_key=settings.openai_api_key)
    data = await audio.read()
    res = client.audio.transcriptions.create(
        model="whisper-1",
        file=(audio.filename or "audio.webm", data),
        language="fr",
    )
    return res.text
