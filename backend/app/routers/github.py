"""Rotas de GitHub (somente leitura)."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends

from app.config import DevHubConfig, get_config
from app.schemas import CamelModel
from app.services import github_service
from app.services.github_service import GitHubAuthStatus, GitHubRepoInfo, RemoteRepoInfo

router = APIRouter(tags=["github"])
Config = Annotated[DevHubConfig, Depends(get_config)]


class CacheClearResponse(CamelModel):
    success: bool
    message: str


@router.get("/github/status")
async def github_status(config: Config, refresh: bool = False) -> GitHubAuthStatus:
    """Disponibilidade e autenticação do `gh`."""
    return await github_service.get_gh_status(config, refresh)


@router.get("/github/repos")
async def github_repos(config: Config, refresh: bool = False) -> dict[str, GitHubRepoInfo]:
    """Dados do GitHub de todos os repositórios locais, indexados pelo nome."""
    repos = await asyncio.to_thread(github_service.local_repo_slugs, config)
    return await github_service.get_repos_info(repos, config, refresh)


@router.get("/remote-repos")
async def remote_repos(config: Config, refresh: bool = False) -> list[RemoteRepoInfo]:
    """Repositórios acompanhados apenas no GitHub."""
    return await github_service.get_remote_repos(config, refresh)


@router.post("/github/cache/clear")
def github_cache_clear() -> CacheClearResponse:
    """Limpa o cache em memória das consultas ao GitHub."""
    github_service.clear_github_cache()
    return CacheClearResponse(success=True, message="Cache do GitHub limpo.")
