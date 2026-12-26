"""Aplicação FastAPI do Dev Hub."""

import mimetypes
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel
from starlette.datastructures import Headers
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.routing import Match, Route
from starlette.types import ASGIApp, Receive, Scope, Send

from app.config import PROJECT_ROOT, ConfigError
from app.routers import config_router, github, ollama, repos, telemetry
from app.services.ai_context import DocNotFoundError, InvalidDocNameError
from app.services.git_service import GitError
from app.services.ollama_service import (
    OllamaError,
    OllamaModelNotFoundError,
    OllamaOfflineError,
    OllamaTimeoutError,
)
from app.services.scanner import InvalidRepoNameError, RepoNotFoundError, is_inside

APP_VERSION = "0.1.0"
FRONTEND_DIST_DIR = PROJECT_ROOT / "frontend" / "dist"
# O Windows lê os tipos MIME do registro, que pode servir `.js` como texto puro; o navegador
# então recusa os módulos e a página fica em branco.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")

ALLOWED_ORIGINS: list[str] = [
    "http://127.0.0.1:3333",
    "http://localhost:3333",
    "http://127.0.0.1:5173",
    "http://localhost:5173",
]
# Proteção contra DNS rebinding; `testserver` é o host do TestClient.
ALLOWED_HOSTS: list[str] = ["127.0.0.1", "localhost", "testserver"]
MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

ERROR_STATUS: dict[type[Exception], int] = {
    InvalidRepoNameError: 400,
    InvalidDocNameError: 400,
    RepoNotFoundError: 404,
    DocNotFoundError: 404,
    GitError: 500,
    ConfigError: 500,
    OllamaError: 502,
    OllamaOfflineError: 503,
    OllamaTimeoutError: 504,
    OllamaModelNotFoundError: 404,
}


class HealthResponse(BaseModel):
    """Resposta da verificação de saúde do serviço."""

    status: Literal["ok"] = "ok"
    service: Literal["dev-hub"] = "dev-hub"
    version: str = APP_VERSION


class OriginGuardMiddleware:
    """Proteção CSRF: recusa requisições mutáveis vindas de uma origem não permitida.

    ASGI puro para não interferir nas respostas em streaming. Sem `Origin` (clientes
    locais que não são navegador) a requisição segue.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] in MUTATING_METHODS:
            origin = Headers(scope=scope).get("origin")
            if origin is not None and origin not in ALLOWED_ORIGINS:
                response = JSONResponse(
                    status_code=403, content={"detail": "Origem não permitida."}
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


app = FastAPI(title="Dev Hub API", version=APP_VERSION)

app.add_middleware(OriginGuardMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)
# Adicionado por último para ser o middleware mais externo.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)


def _handle_domain_error(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse(status_code=ERROR_STATUS[type(error)], content={"detail": str(error)})


for error_type in ERROR_STATUS:
    app.add_exception_handler(error_type, _handle_domain_error)

app.include_router(repos.router, prefix="/api")
app.include_router(telemetry.router, prefix="/api")
app.include_router(github.router, prefix="/api")
app.include_router(ollama.router, prefix="/api")
app.include_router(config_router.router, prefix="/api")


@app.get("/api/health")
def health() -> HealthResponse:
    """Informa que o serviço está no ar."""
    return HealthResponse()


def _find_static_file(path: str, dist_dir: Path) -> Path | None:
    """Arquivo de `dist_dir` correspondente ao caminho da URL, se existir dentro dele."""
    # Recusado antes de tocar no disco: caminhos absolutos ou UNC, unidades, ADS e NUL.
    if path.startswith("/") or any(char in path for char in ("\\", ":", "\0")):
        return None
    candidate = dist_dir / path
    try:
        if is_inside(candidate, dist_dir) and candidate.is_file():
            return candidate
    except (OSError, ValueError):
        return None
    return None


def spa_response(path: str) -> Response:
    """Serve um arquivo do build do frontend ou o `index.html` (rotas da SPA)."""
    dist_dir = FRONTEND_DIST_DIR
    index = dist_dir / "index.html"
    if not index.is_file():
        return PlainTextResponse(
            "Interface ainda não compilada. Rode `npm run build` na pasta frontend/.",
            status_code=503,
        )
    file = _find_static_file(path, dist_dir)
    if file is None and path.startswith("assets/"):
        return PlainTextResponse("Arquivo não encontrado.", status_code=404)
    if file is None or file.name == "index.html":
        # Sem cache, para um novo build valer já no próximo carregamento.
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return FileResponse(file)


class SpaRoute(Route):
    """Rota coringa do frontend que nunca casa com `/api` nem `/api/...`.

    Ficar fora da correspondência (em vez de responder 404) preserva os 404, 405 e
    redirecionamentos da API.
    """

    def matches(self, scope: Scope) -> tuple[Match, Scope]:
        match, child_scope = super().matches(scope)
        if match is not Match.NONE:
            path = child_scope["path_params"]["path"]
            if path == "api" or path.startswith("api/"):
                return Match.NONE, {}
        return match, child_scope


def serve_spa(request: Request) -> Response:
    """Entrega o frontend para `GET` e `HEAD` fora da API."""
    return spa_response(request.path_params["path"])


# Registrada por último: as rotas declaradas acima têm prioridade.
app.router.routes.append(SpaRoute("/{path:path}", serve_spa, methods=["GET", "HEAD"]))
