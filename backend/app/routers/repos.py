"""Rotas de repositórios.

Os handlers são `def` comuns: o FastAPI os executa em threads, pois o git bloqueia.
"""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.config import DevHubConfig, get_config
from app.schemas import CamelModel
from app.services import git_service
from app.services.ai_context import AiDocContent, AiDocInfo, detect_ai_docs, read_ai_doc
from app.services.git_service import GitError, GitStatus, RepoDiff
from app.services.scanner import discover_repos, resolve_repo_path
from app.services.stack_detector import Stacks, detect_stacks

MAX_WORKERS = 8

router = APIRouter(prefix="/repos", tags=["repos"])
Config = Annotated[DevHubConfig, Depends(get_config)]


class RepoSummary(CamelModel):
    name: str
    path: str
    git: GitStatus | None
    stacks: Stacks
    ai_docs: list[AiDocInfo]
    error: str | None = None


class RepoDetail(RepoSummary, RepoDiff):
    pass


class FetchResponse(CamelModel):
    success: bool
    message: str
    git: GitStatus | None


class ActionResponse(CamelModel):
    success: bool
    message: str


def _summarize(name: str, path: Path, config: DevHubConfig) -> RepoSummary:
    """Monta o resumo isolando falhas, para um repositório não derrubar a lista."""
    status: GitStatus | None = None
    stacks = Stacks()
    ai_docs: list[AiDocInfo] = []
    errors: list[str] = []
    try:
        status = git_service.get_git_status(path)
    except (GitError, OSError, ValueError) as error:
        errors.append(str(error))
    try:
        stacks = detect_stacks(path, config.ignore_dirs)
        ai_docs = detect_ai_docs(path)
    except (OSError, ValueError) as error:
        errors.append(str(error))
    return RepoSummary(
        name=name,
        path=str(path),
        git=status,
        stacks=stacks,
        ai_docs=ai_docs,
        error=" ".join(errors) or None,
    )


@router.get("")
def list_repos(config: Config) -> list[RepoSummary]:
    """Lista os repositórios do workspace."""
    repos = discover_repos(config)
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        return list(pool.map(lambda repo: _summarize(repo.name, repo, config), repos))


@router.get("/{repo_name}")
def repo_detail(repo_name: str, config: Config) -> RepoDetail:
    """Detalhes completos de um repositório, incluindo o diff."""
    path = resolve_repo_path(repo_name, config)
    summary = _summarize(repo_name, path, config)
    diff = RepoDiff(status_short=[], diff="", truncated=False, total_chars=0)
    if summary.git:
        try:
            diff = git_service.get_repo_diff(path)
        except GitError as error:
            summary.error = str(error)
    return RepoDetail(**dict(summary), **dict(diff))


@router.get("/{repo_name}/diff")
def repo_diff(repo_name: str, config: Config) -> RepoDiff:
    """Diff e status curto do repositório."""
    return git_service.get_repo_diff(resolve_repo_path(repo_name, config))


@router.get("/{repo_name}/ai-docs/{doc_name}")
def repo_ai_doc(repo_name: str, doc_name: str, config: Config) -> AiDocContent:
    """Conteúdo de um documento de contexto de IA."""
    return read_ai_doc(resolve_repo_path(repo_name, config), doc_name)


@router.post("/{repo_name}/fetch")
def repo_fetch(repo_name: str, config: Config) -> FetchResponse:
    """Executa `git fetch --prune` e devolve o status atualizado."""
    path = resolve_repo_path(repo_name, config)
    outcome = git_service.fetch_repo(path)
    try:
        status = git_service.get_git_status(path)
    except GitError:
        status = None
    return FetchResponse(success=outcome.success, message=outcome.message, git=status)


def _launch(action: Callable[[Path], None], path: Path, message: str) -> ActionResponse:
    try:
        action(path)
    except OSError as error:
        raise HTTPException(status_code=500, detail=f"Falha ao abrir: {error}") from error
    return ActionResponse(success=True, message=message)


@router.post("/{repo_name}/open-explorer")
def repo_open_explorer(repo_name: str, config: Config) -> ActionResponse:
    """Abre a pasta do repositório no Explorer."""
    path = resolve_repo_path(repo_name, config)
    return _launch(git_service.open_in_explorer, path, "Explorer aberto.")


@router.post("/{repo_name}/open-terminal")
def repo_open_terminal(repo_name: str, config: Config) -> ActionResponse:
    """Abre um terminal na pasta do repositório."""
    path = resolve_repo_path(repo_name, config)
    return _launch(git_service.open_in_terminal, path, "Terminal aberto.")
