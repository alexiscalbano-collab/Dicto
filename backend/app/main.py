from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import models  # noqa: F401  (enregistre les tables)
from app.config import settings, verifier_production
from app.db import engine
from app.migrations import mettre_a_jour_schema
from app.routers import assistant, auth, compte, devis, documents, entreprise, mes_devis, sso


@asynccontextmanager
async def lifespan(app: FastAPI):
    erreurs = verifier_production(settings)
    if erreurs:
        raise RuntimeError("Configuration de production incomplète :\n- " + "\n- ".join(erreurs))
    # Applique les migrations Alembic en attente (dossier migrations/)
    mettre_a_jour_schema(engine)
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
app.include_router(sso.router)
app.include_router(compte.router)
app.include_router(entreprise.router)
app.include_router(devis.router)
app.include_router(mes_devis.router)
app.include_router(documents.router)
app.include_router(assistant.router)


@app.get("/health")
def health():
    return {"status": "ok"}
