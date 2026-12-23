"""Local FastAPI backend. No demo account is installed."""
import json
import sqlite3
from pathlib import Path

import httpx
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import accounts, security, tickets
from agent.local_agent import ollama_url
from app.store import Store, database_path
from security.ticket_security import start_detector
from security.thresholds import DEFAULTS


PREFIX = "/api/v1"
DASHBOARD = Path(__file__).resolve().parents[1] / "dashboard"
EVALUATION = DASHBOARD.parent / "ml" / "evaluation.json"


def ollama_status(client):
    """Check the local model inventory without generating or sending a prompt."""
    try:
        result = client.get(ollama_url() + "/api/tags", timeout=2.0)
        result.raise_for_status()
        models = result.json()["models"]
        if not isinstance(models, list):
            return "offline"
        return "ready" if any(m.get("name") == "qwen2.5:0.5b" for m in models) else "missing"
    except (httpx.HTTPError, ValueError, TypeError, KeyError, AttributeError):
        return "offline"



def create_app(db_path=None, *, ollama=None):
    @asynccontextmanager
    async def lifespan(api):
        store = Store(db_path or database_path())
        api.state.store = store
        api.state.ollama = ollama
        try:
            yield
        finally:
            store.close()

    ollama_url()
    api = FastAPI(title="AgentGuard AI", version="0.11.0", lifespan=lifespan,
                  description="Connectez-vous avec POST /api/v1/auth/login, puis copiez la valeur de `access_token` dans **Authorize**. Utilisez uniquement des tickets fictifs.")
    api.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

    @api.middleware("http")
    async def prevent_caching(request: Request, call_next):
        response = await call_next(request)
        if response.status_code in (403, 404) and hasattr(request.state, "actor"):
            route = request.scope.get("route")
            if route is not None:
                try:
                    path = route.path if route.path.startswith(PREFIX + '/') else PREFIX + route.path
                    await run_in_threadpool(request.app.state.store.log_denial, request.state.actor, path)
                except sqlite3.Error:
                    return JSONResponse({"detail": "Journal d’audit indisponible."}, status_code=503)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @api.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        # FastAPI's default payload could echo passwords or ticket contents.
        fields = [list(e["loc"][:2]) for e in exc.errors()]
        return JSONResponse({"detail": "Vérifiez les champs indiqués.", "fields": fields}, status_code=422)

    @api.exception_handler(sqlite3.Error)
    async def db_error(request, exc):
        return JSONResponse({"detail": "Base de données indisponible."}, status_code=503)

    @api.get("/health")
    def health(request: Request):
        request.app.state.store.one("SELECT 1")
        return {"database": "ok", "detector": "ready" if start_detector() else "unavailable"}

    @api.get("/", include_in_schema=False)
    @api.get("/dashboard", include_in_schema=False)
    def dashboard():
        return FileResponse(DASHBOARD / "index.html", headers={
            "Content-Security-Policy": "default-src 'self'; object-src 'none'; frame-ancestors 'none'; "
                                       "base-uri 'none'; form-action 'self'; style-src 'self' 'unsafe-inline'",
            "Referrer-Policy": "no-referrer",
        })

    api.mount("/assets", StaticFiles(directory=DASHBOARD / "assets"), name="assets")

    @api.get(PREFIX + "/evaluation", tags=["Services"])
    def evaluation():
        """Consulter les mesures hors ligne sans requête sur les tickets des utilisateurs."""
        try:
            report = json.loads(EVALUATION.read_text(encoding="utf-8"))
            if not isinstance(report, dict) or not report.get("version"):
                raise ValueError
        except (OSError, ValueError):
            return JSONResponse({"detail": "Rapport d’évaluation indisponible."}, status_code=503)
        return {"report": report, "active_version": start_detector(), "active_thresholds": vars(DEFAULTS)}

    @api.get(PREFIX + "/services", tags=["Services"])
    def services(request: Request):
        """Vérifier la disponibilité locale d'Ollama, de Qwen et du détecteur."""
        client = request.app.state.ollama
        if client is None:
            with httpx.Client(trust_env=False) as local:
                status = ollama_status(local)
        else:
            status = ollama_status(client)
        return {"ollama": status, "detector": "ready" if start_detector() else "unavailable"}

    for router in (accounts.router, tickets.router, security.router):
        api.include_router(router, prefix=PREFIX)
    return api


app = create_app()

