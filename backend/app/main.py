"""Aplicação FastAPI do Dev Hub."""

from typing import Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

APP_VERSION = "0.1.0"

ALLOWED_ORIGINS: list[str] = [
    "http://127.0.0.1:3333",
    "http://localhost:3333",
    "http://127.0.0.1:5173",
    "http://localhost:5173",
]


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


@app.get("/api/health")
def health() -> HealthResponse:
    """Informa que o serviço está no ar."""
    return HealthResponse()
