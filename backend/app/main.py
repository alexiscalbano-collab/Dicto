import asyncio
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import models  # noqa: F401  (enregistre les tables)
from app.config import settings, verifier_production
from app.db import SessionLocal, engine, get_db
from app.migrations import mettre_a_jour_schema
from app.routers import (
    acceptation,
    admin,
    assistant,
    auth,
    compte,
    demarrage,
    devis,
    documents,
    entreprise,
    equipe,
    factures,
    mes_devis,
    prix,
    sso,
)
from app.services import administration, alertes, relances


@asynccontextmanager
async def lifespan(app: FastAPI):
    erreurs = verifier_production(settings)
    if erreurs:
        raise RuntimeError("Configuration de production incomplète :\n- " + "\n- ".join(erreurs))
    # Applique les migrations Alembic en attente (dossier migrations/)
    mettre_a_jour_schema(engine)
    with SessionLocal() as db:
        administration.offrir_aux_admins(db)
    tache = asyncio.create_task(relances.boucle(SessionLocal)) if settings.relances_actives else None
    yield
    if tache:
        tache.cancel()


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
app.include_router(equipe.router)
app.include_router(entreprise.router)
app.include_router(devis.router)
app.include_router(mes_devis.router)
app.include_router(acceptation.router)
app.include_router(factures.router)
app.include_router(documents.router)
app.include_router(assistant.router)
app.include_router(admin.router)
app.include_router(demarrage.router)
app.include_router(prix.router)


@app.exception_handler(Exception)
async def erreur_inattendue(request: Request, exc: Exception):
    """Erreur non prévue : réponse sobre pour l'utilisateur, alerte e-mail pour l'éditeur."""
    route = getattr(request.scope.get("route"), "path", "inconnue")  # /devis/{devis_id}, jamais l'identifiant
    await run_in_threadpool(alertes.signaler, request.method, route, exc)
    return JSONResponse({"detail": "Erreur inattendue. Réessayez dans un instant."}, status_code=500)


@app.get("/health")
def health(db: Session = Depends(get_db)):
    """Pour la surveillance (UptimeRobot…) : 200 si l'API et la base répondent, sinon 503."""
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse({"status": "base indisponible"}, status_code=503)
    return {"status": "ok"}
