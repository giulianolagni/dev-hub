"""Descoberta de repositórios e validação anti path-traversal."""

from pathlib import Path

from app.config import DevHubConfig


class InvalidRepoNameError(Exception):
    """Nome de repositório inválido ou tentativa de path traversal (HTTP 400)."""


class RepoNotFoundError(Exception):
    """Repositório não encontrado no workspace (HTTP 404)."""


def is_inside(path: Path, root: Path) -> bool:
    """Indica se `path`, já resolvidos links e junções, fica estritamente dentro de `root`."""
    try:
        resolved = path.resolve()
        resolved_root = root.resolve()
    except (OSError, RuntimeError):
        return False
    return resolved != resolved_root and resolved.is_relative_to(resolved_root)


def discover_repos(config: DevHubConfig) -> list[Path]:
    """Lista as subpastas diretas do workspace que contêm `.git`, em ordem alfabética."""
    root = config.workspace_path
    ignored = {name.casefold() for name in config.ignore_dirs}
    try:
        entries = list(root.iterdir())
    except OSError:
        return []

    repos: list[Path] = []
    for entry in entries:
        if entry.name.casefold() in ignored:
            continue
        try:
            is_repo = entry.is_dir() and (entry / ".git").exists()
        except OSError:
            continue
        if is_repo and is_inside(entry, root):
            repos.append(entry)
    return sorted(repos, key=lambda repo: (repo.name.casefold(), repo.name))


def resolve_repo_path(repo_name: str, config: DevHubConfig) -> Path:
    """Converte um nome vindo da API no caminho de um repositório descoberto."""
    if (
        repo_name in {"", "."}
        or ".." in repo_name
        or any(char in repo_name for char in ("/", "\\", "\0"))
    ):
        raise InvalidRepoNameError("Nome de repositório inválido.")

    for repo in discover_repos(config):
        if repo.name == repo_name:
            if not is_inside(repo, config.workspace_path):
                raise InvalidRepoNameError("Repositório fora do workspace.")
            return repo.resolve()
    raise RepoNotFoundError("Repositório não encontrado.")
