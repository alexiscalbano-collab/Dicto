from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import models  # noqa: F401  (enregistre les tables)
from app.config import settings, verifier_production
from app.db import Base, engine
from app.migrations import ajouter_colonnes_manquantes
from app.routers import assistant, auth, compte, devis, documents, entreprise, mes_devis


@asynccontextmanager
async def lifespan(app: FastAPI):
    erreurs = verifier_production(settings)
    if erreurs:
        raise RuntimeError("Configuration de production incomplète :\n- " + "\n- ".join(erreurs))
    # Crée les tables au démarrage. Plus tard : passer sur Alembic pour les migrations.
    Base.metadata.create_all(engine)
    ajouter_colonnes_manquantes(engine)
    yield


# En production, la documentation interactive de l'API n'est pas publiée
_docs = {} if not settings.production else {"docs_url": None, "redoc_url": None, "openapi_url": None}
app = FastAPI(title="Dicto API", version="0.1.0", lifespan=lifespan, **_docs)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(compte.router)
app.include_router(entreprise.router)
app.include_router(devis.router)
app.include_router(mes_devis.router)
app.include_router(documents.router)
app.include_router(assistant.router)


@app.get("/health")
def health():
    return {"status": "ok"}
