"""Rotas de configuração e teste de conexões."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app import config as app_config
from app.config import DevHubConfig, get_config
from app.schemas import CamelModel
from app.services.github_service import GitHubAuthStatus, clear_github_cache, get_gh_status
from app.services.ollama_service import OllamaStatus, get_ollama_status, is_http_url

router = APIRouter(prefix="/config", tags=["config"])
Config = Annotated[DevHubConfig, Depends(get_config)]


class ConfigResponse(CamelModel):
    config: DevHubConfig
    config_file_exists: bool
    workspace_env_override: bool
    resolved_workspace_path: str


class TestConnectionsRequest(CamelModel):
    ollama_url: str | None = None


class TestConnectionsResponse(CamelModel):
    github: GitHubAuthStatus
    ollama: OllamaStatus


def _config_response(config: DevHubConfig) -> ConfigResponse:
    return ConfigResponse(
        config=config,
        config_file_exists=app_config.CONFIG_PATH.is_file(),
        workspace_env_override=app_config.has_workspace_override(),
        resolved_workspace_path=str(config.workspace_path),
    )


def _require_http_url(url: str) -> None:
    if not is_http_url(url):
        raise HTTPException(
            status_code=422, detail="ollamaUrl deve começar com http:// ou https://."
        )


@router.get("")
def read_config(config: Config) -> ConfigResponse:
    """Configuração em vigor."""
    return _config_response(config)


@router.put("")
def update_config(payload: DevHubConfig) -> ConfigResponse:
    """Substitui a configuração gravada em `devhub.config.json`.

    Não depende de `get_config`, para também consertar um arquivo inválido.
    """
    _require_http_url(payload.ollama_url)
    app_config.restore_file_workspace(payload)
    try:
        app_config.save_config(payload)
    except OSError as error:
        raise HTTPException(
            status_code=500, detail=f"Falha ao gravar a configuração: {error}"
        ) from error
    clear_github_cache()
    return _config_response(app_config.load_config())


@router.post("/test-connections")
async def test_connections(
    config: Config, request: TestConnectionsRequest | None = None
) -> TestConnectionsResponse:
    """Testa `gh` e Ollama em paralelo; aceita uma `ollamaUrl` ainda não salva."""
    url = request.ollama_url if request else None
    if url is not None:
        _require_http_url(url)
    github, ollama = await asyncio.gather(
        get_gh_status(config, force_refresh=True), get_ollama_status(config, url)
    )
    return TestConnectionsResponse(github=github, ollama=ollama)
