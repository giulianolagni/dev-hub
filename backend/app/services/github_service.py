"""Cliente somente leitura do GitHub via `gh` CLI, com cache em memória.

Só dois comandos são montados aqui: `gh api user` e `gh api graphql` com a consulta
constante `_REPOSITORY_QUERY` (sem mutations). Nada passa por shell.
"""

import asyncio
import json
import os
import re
import shutil
import subprocess
import time
import weakref
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.config import DevHubConfig
from app.schemas import CamelModel
from app.services import git_service
from app.services.git_service import GitError
from app.services.scanner import discover_repos

GH_TIMEOUT_SECONDS = 15
KILL_WAIT_SECONDS = 5
MAX_CONCURRENT_GH = 4
MAX_RECENT_RELEASES = 5

_HOST = ("--hostname", "github.com")
_REPOSITORY_QUERY = """
query($owner: String!, $name: String!) {
  repository(owner: $owner, name: $name) {
    url
    visibility
    isPrivate
    issues(states: OPEN) { totalCount }
    pullRequests(states: OPEN) { totalCount }
    latestRelease { ...releaseFields }
    releases(first: 10, orderBy: {field: CREATED_AT, direction: DESC}) {
      nodes { ...releaseFields }
    }
    refs(refPrefix: "refs/tags/", first: 10,
         orderBy: {field: TAG_COMMIT_DATE, direction: DESC}) {
      nodes { name target { oid ... on Tag { target { oid } } } }
    }
  }
}
fragment releaseFields on Release {
  tagName
  name
  publishedAt
  url
  isDraft
  releaseAssets(first: 100) { nodes { name size downloadUrl } }
}
"""
_SLUG = re.compile(r"[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+")

NOT_INSTALLED = "GitHub CLI (gh) não encontrado. Instale em https://cli.github.com."
NOT_AUTHENTICATED = "gh não autenticado. Execute `gh auth login`."
OFFLINE = "Sem conexão com o GitHub."
TIMEOUT = "Tempo limite excedido ao consultar o GitHub."
RATE_LIMITED = "Limite de requisições da API do GitHub atingido. Tente novamente mais tarde."
FORBIDDEN = "Acesso negado pelo GitHub."
UNEXPECTED = "Resposta inesperada do GitHub."

_OFFLINE_MARKERS = (
    "error connecting to",
    "dial tcp",
    "no such host",
    "connection refused",
    "network is unreachable",
    "check your internet connection",
)


class GitHubError(Exception):
    """Falha ao consultar o GitHub; a mensagem, em PT-BR, pode ir para a interface."""


class GitHubAuthStatus(CamelModel):
    available: bool
    authenticated: bool
    username: str | None = None
    error: str | None = None


class ReleaseAsset(CamelModel):
    name: str
    size: int
    download_url: str


class ReleaseInfo(CamelModel):
    tag_name: str
    name: str | None
    published_at: str | None
    url: str
    assets: list[ReleaseAsset]


class TagInfo(CamelModel):
    name: str
    commit_sha: str


class GitHubRepoInfo(CamelModel):
    repo_slug: str | None = None
    url: str | None = None
    visibility: str | None = None
    is_private: bool | None = None
    open_issues_count: int | None = None
    open_prs_count: int | None = None
    latest_release: ReleaseInfo | None = None
    release_source_repo: str | None = None
    is_mapped_release_repo: bool = False
    cached_at: str | None = None
    error: str | None = None


class RemoteRepoInfo(CamelModel):
    configured_name: str
    slug: str | None = None
    url: str | None = None
    visibility: str | None = None
    is_private: bool | None = None
    latest_release: ReleaseInfo | None = None
    recent_releases: list[ReleaseInfo] = []
    recent_tags: list[TagInfo] = []
    cached_at: str | None = None
    error: str | None = None


class RepositoryData(CamelModel):
    """Retrato de um repositório no GitHub, como guardado no cache."""

    url: str
    visibility: str
    is_private: bool
    open_issues_count: int
    open_prs_count: int
    latest_release: ReleaseInfo | None
    recent_releases: list[ReleaseInfo]
    recent_tags: list[TagInfo]


@dataclass(frozen=True)
class _CacheEntry:
    fetched_at: float
    cached_at: str
    value: Any  # login (str), RepositoryData ou None (repositório inexistente)


_cache: dict[str, _CacheEntry] = {}
# Um semáforo por event loop: um `asyncio.Semaphore` não pode ser compartilhado entre loops.
_semaphores: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore]" = (
    weakref.WeakKeyDictionary()
)


def clear_github_cache() -> None:
    """Descarta todas as respostas do GitHub guardadas em memória."""
    _cache.clear()


def _cached(key: str, ttl: int) -> _CacheEntry | None:
    entry = _cache.get(key)
    if entry and time.monotonic() - entry.fetched_at < ttl:
        return entry
    return None


def _store(key: str, value: Any) -> _CacheEntry:
    entry = _CacheEntry(time.monotonic(), datetime.now(tz=UTC).isoformat(), value)
    _cache[key] = entry
    return entry


def _semaphore() -> asyncio.Semaphore:
    loop = asyncio.get_running_loop()
    if loop not in _semaphores:
        _semaphores[loop] = asyncio.Semaphore(MAX_CONCURRENT_GH)
    return _semaphores[loop]


def _gh_env() -> dict[str, str]:
    removed = {"GH_DEBUG", "GH_FORCE_TTY", "CLICOLOR_FORCE"}
    env = {key: value for key, value in os.environ.items() if key not in removed}
    env["GH_PROMPT_DISABLED"] = "1"
    env["GH_NO_UPDATE_NOTIFIER"] = "1"
    env["NO_COLOR"] = "1"
    return env


async def _communicate(args: Sequence[str]) -> tuple[int, str, str]:
    process = await asyncio.create_subprocess_exec(
        "gh",
        *args,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=_gh_env(),
    )
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(), GH_TIMEOUT_SECONDS)
    finally:
        # Timeout ou requisição cancelada: o processo não pode ficar para trás.
        if process.returncode is None:
            try:
                process.kill()
                await asyncio.wait_for(process.wait(), KILL_WAIT_SECONDS)
            except (ProcessLookupError, TimeoutError):
                pass
    return (
        process.returncode or 0,
        stdout.decode("utf-8", errors="replace"),
        stderr.decode("utf-8", errors="replace"),
    )


def _communicate_on_proactor(args: Sequence[str]) -> tuple[int, str, str]:
    with asyncio.Runner(loop_factory=asyncio.ProactorEventLoop) as runner:
        return runner.run(_communicate(args))


async def _exec_gh(args: Sequence[str]) -> tuple[int, str, str]:
    async with _semaphore():
        try:
            try:
                return await _communicate(args)
            except NotImplementedError:
                # `uvicorn --reload` no Windows usa SelectorEventLoop, sem subprocessos.
                return await asyncio.to_thread(_communicate_on_proactor, args)
        except TimeoutError as error:
            raise GitHubError(TIMEOUT) from error
        except FileNotFoundError as error:
            raise GitHubError(NOT_INSTALLED) from error
        except OSError as error:
            raise GitHubError("Não foi possível executar o gh.") from error


def _failure_message(code: int, output: str) -> str:
    """Traduz a saída de erro do `gh` sem repassá-la para a interface."""
    text = output.lower()
    if code == 4 or "gh auth login" in text or "http 401" in text:
        return NOT_AUTHENTICATED
    if "rate limit" in text or "rate_limit" in text:
        return RATE_LIMITED
    if any(marker in text for marker in _OFFLINE_MARKERS):
        return OFFLINE
    if "http 403" in text or '"forbidden"' in text:
        return FORBIDDEN
    return f"Falha ao consultar o GitHub (código {code})."


async def _fetch_login(ttl: int, force_refresh: bool) -> str:
    entry = None if force_refresh else _cached("user", ttl)
    if entry:
        return entry.value
    code, stdout, stderr = await _exec_gh(("api", *_HOST, "user", "--jq", ".login"))
    if code != 0:
        raise GitHubError(_failure_message(code, stderr))
    login = stdout.strip()
    if not login:
        raise GitHubError(UNEXPECTED)
    return _store("user", login).value


async def get_gh_status(config: DevHubConfig, force_refresh: bool = False) -> GitHubAuthStatus:
    """Informa se o `gh` está instalado e autenticado, e com qual login."""
    if not shutil.which("gh"):
        return GitHubAuthStatus(available=False, authenticated=False, error=NOT_INSTALLED)
    try:
        login = await _fetch_login(config.github_cache_ttl_seconds, force_refresh)
    except GitHubError as error:
        return GitHubAuthStatus(available=True, authenticated=False, error=str(error))
    return GitHubAuthStatus(available=True, authenticated=True, username=login)


def is_valid_slug(slug: str) -> bool:
    """`owner/repo` sem caracteres que mudem o significado da consulta ou da URL."""
    return bool(_SLUG.fullmatch(slug)) and slug.split("/")[1] not in {".", ".."}


def _parse_release(node: dict[str, Any]) -> ReleaseInfo:
    return ReleaseInfo(
        tag_name=node["tagName"],
        name=node["name"],
        published_at=node["publishedAt"],
        url=node["url"],
        assets=[ReleaseAsset.model_validate(asset) for asset in node["releaseAssets"]["nodes"]],
    )


def _parse_repository(node: dict[str, Any]) -> RepositoryData:
    latest = node["latestRelease"]
    published = [release for release in node["releases"]["nodes"] if not release["isDraft"]]
    tags = [
        TagInfo(
            name=ref["name"],
            # Tags anotadas apontam para o objeto da tag; o commit está um nível abaixo.
            commit_sha=(ref["target"].get("target") or ref["target"])["oid"],
        )
        for ref in node["refs"]["nodes"]
    ]
    return RepositoryData(
        url=node["url"],
        visibility=node["visibility"],
        is_private=node["isPrivate"],
        open_issues_count=node["issues"]["totalCount"],
        open_prs_count=node["pullRequests"]["totalCount"],
        latest_release=_parse_release(latest) if latest else None,
        recent_releases=[_parse_release(node) for node in published[:MAX_RECENT_RELEASES]],
        recent_tags=tags,
    )


async def _fetch_repository(slug: str, ttl: int, force_refresh: bool) -> _CacheEntry:
    """Entrada de cache de um repositório; `value` é None quando ele não existe."""
    key = f"repo:{slug.casefold()}"
    entry = None if force_refresh else _cached(key, ttl)
    if entry:
        return entry
    owner, name = slug.split("/")
    # `-f` (texto puro): o `-F` interpretaria valores iniciados por `@` como arquivos.
    code, stdout, stderr = await _exec_gh(
        (
            "api",
            *_HOST,
            "graphql",
            "-f",
            f"query={_REPOSITORY_QUERY}",
            "-f",
            f"owner={owner}",
            "-f",
            f"name={name}",
        )
    )
    try:
        payload = json.loads(stdout) if stdout.strip() else {}
        errors = payload.get("errors") or []
        if any(item.get("type") == "NOT_FOUND" for item in errors):
            return _store(key, None)
        if code != 0 or errors:
            raise GitHubError(_failure_message(code, f"{stderr}\n{json.dumps(errors)}"))
        return _store(key, _parse_repository(payload["data"]["repository"]))
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        message = _failure_message(code, stderr) if code != 0 else UNEXPECTED
        raise GitHubError(message) from error


def _github_url(slug: str) -> str:
    return f"https://github.com/{slug}"


def _mapped_target(repo_name: str, config: DevHubConfig) -> str | None:
    target = config.release_repo_map.get(repo_name)
    if target is None:
        folded = repo_name.casefold()
        target = next(
            (
                value
                for key, value in config.release_repo_map.items()
                if key.casefold() == folded
            ),
            None,
        )
    return target.strip() if target else None


def _local_slug(repo_path: Any) -> str | None:
    try:
        return git_service.get_github_slug(repo_path)
    except (GitError, OSError, ValueError):
        return None


def local_repo_slugs(config: DevHubConfig) -> list[tuple[str, str | None]]:
    """`(nome, owner/repo do origin)` de cada repositório local. Bloqueia (usa git)."""
    repos = discover_repos(config)
    with ThreadPoolExecutor(max_workers=8) as pool:
        slugs = pool.map(_local_slug, repos)
        return [(repo.name, slug) for repo, slug in zip(repos, slugs, strict=True)]


async def _repo_info(
    repo_name: str,
    slug: str | None,
    config: DevHubConfig,
    status: GitHubAuthStatus,
    force_refresh: bool,
) -> GitHubRepoInfo:
    info = GitHubRepoInfo(repo_slug=slug, url=_github_url(slug) if slug else None)
    target = _mapped_target(repo_name, config)
    if not slug and not target:
        return info
    if not status.authenticated:
        info.error = status.error
        return info

    release_slug = slug
    if target:
        owner = slug.split("/")[0] if slug else status.username
        release_slug = target if "/" in target else f"{owner}/{target}"

    ttl = config.github_cache_ttl_seconds
    errors: list[str] = []
    timestamps: list[str] = []

    async def fetch(wanted: str, label: str) -> RepositoryData | None:
        if not is_valid_slug(wanted):
            errors.append(f"{label} inválido: {wanted}.")
            return None
        try:
            entry = await _fetch_repository(wanted, ttl, force_refresh)
        except GitHubError as error:
            errors.append(str(error))
            return None
        timestamps.append(entry.cached_at)
        if entry.value is None:
            errors.append(f"{label} {wanted} não encontrado no GitHub ou sem acesso.")
        return entry.value

    main = await fetch(slug, "Repositório") if slug else None
    if main:
        info.url = main.url
        info.visibility = main.visibility
        info.is_private = main.is_private
        info.open_issues_count = main.open_issues_count
        info.open_prs_count = main.open_prs_count

    if release_slug:
        info.release_source_repo = release_slug
        differs = not slug or release_slug.casefold() != slug.casefold()
        release = await fetch(release_slug, "Repositório de releases") if differs else main
        if release:
            info.latest_release = release.latest_release
            info.is_mapped_release_repo = differs and release.latest_release is not None

    info.cached_at = min(timestamps, default=None)
    info.error = " ".join(dict.fromkeys(errors)) or None
    return info


async def get_repos_info(
    repos: Sequence[tuple[str, str | None]], config: DevHubConfig, force_refresh: bool = False
) -> dict[str, GitHubRepoInfo]:
    """Dados do GitHub para cada `(nome, slug)` local, em paralelo."""
    status = GitHubAuthStatus(available=False, authenticated=False)
    # Sem remote nem mapeamento, não há por que chamar o `gh`.
    if any(slug or _mapped_target(name, config) for name, slug in repos):
        status = await get_gh_status(config, force_refresh)
    infos = await asyncio.gather(
        *(_repo_info(name, slug, config, status, force_refresh) for name, slug in repos)
    )
    return {name: info for (name, _), info in zip(repos, infos, strict=True)}


def _remote_slug(
    entry: str,
    local: Sequence[tuple[str, str | None]],
    config: DevHubConfig,
    username: str | None,
) -> str | None:
    if "/" in entry:
        return entry
    for name, slug in local:
        target = _mapped_target(name, config)
        if slug and target and target.casefold() == entry.casefold():
            return f"{slug.split('/')[0]}/{entry}"
    return f"{username}/{entry}" if username else None


async def _remote_info(
    configured: str,
    slug: str | None,
    config: DevHubConfig,
    status: GitHubAuthStatus,
    force_refresh: bool,
) -> RemoteRepoInfo:
    info = RemoteRepoInfo(configured_name=configured, slug=slug)
    if slug and not is_valid_slug(slug):
        info.error = f"Entrada inválida em remoteOnlyRepos: {configured}."
        return info
    if slug:
        info.url = _github_url(slug)
    if not slug or not status.authenticated:
        info.error = status.error
        return info
    try:
        entry = await _fetch_repository(slug, config.github_cache_ttl_seconds, force_refresh)
    except GitHubError as error:
        info.error = str(error)
        return info

    info.cached_at = entry.cached_at
    data: RepositoryData | None = entry.value
    if data is None:
        info.error = f"Repositório {slug} não encontrado no GitHub ou sem acesso."
        return info
    info.url = data.url
    info.visibility = data.visibility
    info.is_private = data.is_private
    info.latest_release = data.latest_release
    info.recent_releases = data.recent_releases
    info.recent_tags = data.recent_tags
    return info


async def get_remote_repos(
    config: DevHubConfig, force_refresh: bool = False
) -> list[RemoteRepoInfo]:
    """Dados dos repositórios configurados em `remoteOnlyRepos`."""
    entries = [entry.strip() for entry in config.remote_only_repos if entry.strip()]
    if not entries:
        return []
    status = await get_gh_status(config, force_refresh)
    local: list[tuple[str, str | None]] = []
    if any("/" not in entry for entry in entries):
        local = await asyncio.to_thread(local_repo_slugs, config)
    return list(
        await asyncio.gather(
            *(
                _remote_info(
                    entry,
                    _remote_slug(entry, local, config, status.username),
                    config,
                    status,
                    force_refresh,
                )
                for entry in entries
            )
        )
    )
