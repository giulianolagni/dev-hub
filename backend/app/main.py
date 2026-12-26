"""Aplicação FastAPI do Dev Hub."""

from typing import Literal

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.config import ConfigError
from app.routers import repos, telemetry
from app.services.ai_context import DocNotFoundError, InvalidDocNameError
from app.services.git_service import GitError
from app.services.scanner import InvalidRepoNameError, RepoNotFoundError

APP_VERSION = "0.1.0"

ALLOWED_ORIGINS: list[str] = [
    "http://127.0.0.1:3333",
    "http://localhost:3333",
    "http://127.0.0.1:5173",
    "http://localhost:5173",
]
# Proteção contra DNS rebinding; `testserver` é o host do TestClient.
ALLOWED_HOSTS: list[str] = ["127.0.0.1", "localhost", "testserver"]

ERROR_STATUS: dict[type[Exception], int] = {
    InvalidRepoNameError: 400,
    InvalidDocNameError: 400,
    RepoNotFoundError: 404,
    DocNotFoundError: 404,
    GitError: 500,
    ConfigError: 500,
}


class HealthResponse(BaseModel):
    """Resposta da verificação de saúde do serviço."""

    status: Literal["ok"] = "ok"
    service: Literal["dev-hub"] = "dev-hub"
    version: str = APP_VERSION


app = FastAPI(title="Dev Hub API", version=APP_VERSION)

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


@app.get("/api/health")
def health() -> HealthResponse:
    """Informa que o serviço está no ar."""
    return HealthResponse()
