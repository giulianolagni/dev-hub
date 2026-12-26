"""Radar Git local e ações rápidas seguras.

Regras: nenhum subprocesso usa shell e apenas os subcomandos de `_ALLOWED_SUBCOMMANDS`
podem ser executados. Com exceção de `fetch`, todos são de leitura.
"""

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from app.schemas import CamelModel

READ_TIMEOUT_SECONDS = 15
FETCH_TIMEOUT_SECONDS = 30
MAX_DIFF_CHARS = 60_000

_ALLOWED_SUBCOMMANDS = frozenset(
    {"status", "rev-parse", "rev-list", "symbolic-ref", "log", "diff", "remote", "fetch"}
)
# Variáveis que fariam o git ignorar o repositório indicado por `-C`.
_REPO_ENV_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR")
_UNMERGED_CODES = frozenset({"DD", "AU", "UD", "UA", "DU", "AA", "UU"})
_GITHUB_URL = re.compile(
    r"^(?:(?:https?|git)://(?:[^@/]+@)?(?:www\.)?github\.com/"
    r"|ssh://(?:[^@/]+@)?(?:ssh\.)?github\.com(?::\d+)?/"
    r"|(?:[^@/:]+@)?github\.com:)"
    r"(?P<owner>[^/]+)/(?P<repo>[^/]+?)(?:\.git)?/?$",
    re.IGNORECASE,
)


class GitError(Exception):
    """Falha ao executar um comando git."""


class CommitInfo(CamelModel):
    hash: str
    short_hash: str
    message: str
    author: str
    date_iso: str


class GitStatus(CamelModel):
    branch: str | None
    is_detached_head: bool
    has_commits: bool
    is_dirty: bool
    modified_count: int
    staged_count: int
    untracked_count: int
    status_short: list[str]
    ahead: int
    behind: int
    has_upstream: bool
    last_commit: CommitInfo | None
    origin_url: str | None
    github_slug: str | None


class RepoDiff(CamelModel):
    status_short: list[str]
    diff: str
    truncated: bool
    total_chars: int


class FetchOutcome(CamelModel):
    success: bool
    message: str


def _git_env(repo_path: Path) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if key not in _REPO_ENV_VARS}
    env["GIT_OPTIONAL_LOCKS"] = "0"  # impede que `status` reescreva o índice
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GCM_INTERACTIVE"] = "never"
    # Uma pasta com `.git` corrompido não pode "subir" para um repositório pai.
    env["GIT_CEILING_DIRECTORIES"] = str(repo_path.parent)
    return env


def _redact(text: str) -> str:
    """Remove credenciais embutidas em URLs de mensagens do git."""
    return re.sub(r"(\w+://)[^/\s@]+@", r"\1", text)


def run_git(repo_path: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Executa um subcomando permitido; o código de retorno é avaliado por quem chama."""
    if not args or args[0] not in _ALLOWED_SUBCOMMANDS:
        raise ValueError(f"Subcomando git não permitido: {args[:1]}")
    try:
        if args[0] == "fetch":
            return _run_fetch(repo_path)
        command = [
            "git",
            "-c",
            "core.fsmonitor=false",
            "-c",
            "core.quotepath=false",
            # `diff` reescreve o índice mesmo com GIT_OPTIONAL_LOCKS=0.
            "-c",
            "diff.autoRefreshIndex=false",
            "-C",
            str(repo_path),
            *args,
        ]
        return subprocess.run(
            command,
            shell=False,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            encoding="utf-8",
            errors="replace",
            timeout=READ_TIMEOUT_SECONDS,
            env=_git_env(repo_path),
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise GitError(f"Tempo limite excedido em `git {args[0]}`.") from error
    except OSError as error:
        raise GitError(f"Não foi possível executar o git: {error}") from error


def _run_fetch(repo_path: Path) -> subprocess.CompletedProcess[str]:
    command = ["git", "-C", str(repo_path), "fetch", "--prune"]
    # Arquivo em vez de pipe: no Windows, processos filhos do git (ssh, https) seguram o
    # pipe aberto após o kill e o timeout deixaria de valer.
    with tempfile.TemporaryFile() as output:
        result = subprocess.run(
            command,
            shell=False,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            timeout=FETCH_TIMEOUT_SECONDS,
            env=_git_env(repo_path),
            check=False,
        )
        output.seek(0)
        text = output.read().decode("utf-8", errors="replace")
    return subprocess.CompletedProcess(command, result.returncode, stdout=text, stderr="")


def _git_output(repo_path: Path, *args: str) -> str:
    result = run_git(repo_path, *args)
    if result.returncode != 0:
        detail = _redact((result.stderr or "").strip()) or f"código {result.returncode}"
        raise GitError(f"`git {args[0]}` falhou: {detail}")
    return result.stdout


def _status_lines(repo_path: Path) -> list[str]:
    output = _git_output(repo_path, "status", "--porcelain=v1", "--untracked-files=normal")
    # Sem strip: o espaço inicial de " M arquivo" é significativo.
    return [line for line in output.split("\n") if line]


def _has_commits(repo_path: Path) -> bool:
    return run_git(repo_path, "rev-parse", "--verify", "-q", "HEAD").returncode == 0


def _last_commit(repo_path: Path) -> CommitInfo:
    output = _git_output(
        repo_path, "log", "-n", "1", "--no-show-signature", "--format=%H%x00%h%x00%s%x00%an%x00%aI"
    )
    full, short, message, author, date_iso = output.rstrip("\n").split("\0")
    return CommitInfo(
        hash=full, short_hash=short, message=message, author=author, date_iso=date_iso
    )


def _ahead_behind(repo_path: Path) -> tuple[int, int] | None:
    result = run_git(repo_path, "rev-list", "--left-right", "--count", "@{u}...HEAD")
    if result.returncode != 0:
        return None
    # Em `@{u}...HEAD`, a esquerda é o upstream (behind) e a direita é o HEAD (ahead).
    behind, ahead = (int(value) for value in result.stdout.split())
    return ahead, behind


def strip_url_credentials(url: str) -> str:
    """Remove usuário e token de URLs como `https://user:token@host/repo`."""
    if "://" not in url:
        return url
    parts = urlsplit(url)
    userinfo, separator, host = parts.netloc.rpartition("@")
    if not separator or (parts.scheme not in {"http", "https"} and ":" not in userinfo):
        return url
    return urlunsplit(parts._replace(netloc=host))


def extract_github_slug(url: str) -> str | None:
    """Extrai `owner/repo` de uma URL do GitHub (HTTPS ou SSH)."""
    match = _GITHUB_URL.match(url.strip())
    return f"{match['owner']}/{match['repo']}" if match else None


def _origin_url(repo_path: Path) -> str | None:
    result = run_git(repo_path, "remote", "get-url", "origin")
    url = result.stdout.strip()
    return strip_url_credentials(url) if result.returncode == 0 and url else None


def get_github_slug(repo_path: Path) -> str | None:
    """`owner/repo` do `origin`, sem coletar o restante do status."""
    url = _origin_url(repo_path)
    return extract_github_slug(url) if url else None


def get_recent_commits(repo_path: Path, limit: int) -> list[str]:
    """Uma linha por commit (hash, data, autor e assunto), do mais novo ao mais antigo."""
    if not _has_commits(repo_path):
        return []
    output = _git_output(
        repo_path,
        "log",
        "-n",
        str(limit),
        "--no-show-signature",
        "--date=short",
        "--format=%h %ad %an: %s",
    )
    return output.splitlines()


def get_git_status(repo_path: Path) -> GitStatus:
    """Coleta o estado local do repositório sem modificá-lo."""
    lines = _status_lines(repo_path)
    head = run_git(repo_path, "symbolic-ref", "--short", "-q", "HEAD")
    branch = head.stdout.strip() if head.returncode == 0 else None

    staged = modified = untracked = 0
    for line in lines:
        code = line[:2]
        if code == "??":
            untracked += 1
        elif code in _UNMERGED_CODES:
            modified += 1
        else:
            staged += code[0] != " "
            modified += code[1] != " "

    has_commits = _has_commits(repo_path)
    tracking = _ahead_behind(repo_path) if has_commits else None
    ahead, behind = tracking or (0, 0)
    origin_url = _origin_url(repo_path)

    return GitStatus(
        branch=branch,
        is_detached_head=branch is None,
        has_commits=has_commits,
        is_dirty=bool(lines),
        modified_count=modified,
        staged_count=staged,
        untracked_count=untracked,
        status_short=lines,
        ahead=ahead,
        behind=behind,
        has_upstream=tracking is not None,
        last_commit=_last_commit(repo_path) if has_commits else None,
        origin_url=origin_url,
        github_slug=extract_github_slug(origin_url) if origin_url else None,
    )


def get_repo_diff(repo_path: Path, max_chars: int = MAX_DIFF_CHARS) -> RepoDiff:
    """Retorna o diff staged e unstaged em seções separadas, truncado em `max_chars`."""
    options = ("--no-ext-diff", "--no-textconv", "--no-color")
    staged = _git_output(repo_path, "diff", "--cached", *options)
    unstaged = _git_output(repo_path, "diff", *options)

    sections: list[str] = []
    if staged:
        sections.append(f"### Alterações preparadas (staged)\n{staged}")
    if unstaged:
        sections.append(f"### Alterações não preparadas (unstaged)\n{unstaged}")
    full = "\n".join(sections)

    return RepoDiff(
        status_short=_status_lines(repo_path),
        diff=full[:max_chars],
        truncated=len(full) > max_chars,
        total_chars=len(full),
    )


def fetch_repo(repo_path: Path) -> FetchOutcome:
    """Executa `git fetch --prune`; falhas viram resultado, não exceção."""
    try:
        result = run_git(repo_path, "fetch", "--prune")
    except GitError as error:
        return FetchOutcome(success=False, message=str(error))
    output = _redact(result.stdout.strip())
    if result.returncode != 0:
        return FetchOutcome(success=False, message=output or "Falha no fetch.")
    return FetchOutcome(success=True, message=output or "Fetch concluído.")


def open_in_explorer(repo_path: Path) -> None:
    """Abre a pasta no Windows Explorer."""
    subprocess.Popen(["explorer.exe", str(repo_path)], shell=False)


def open_in_terminal(repo_path: Path) -> None:
    """Abre o Windows Terminal (ou o PowerShell) na pasta do repositório."""
    path = str(repo_path)
    # O wt.exe trata `;` como separador de comandos, mesmo dentro de um argumento.
    if ";" not in path and shutil.which("wt.exe"):
        try:
            subprocess.Popen(["wt.exe", "-d", path], shell=False)
            return
        except OSError:
            pass  # alias do wt.exe quebrado: usa o PowerShell
    subprocess.Popen(
        ["powershell.exe", "-NoExit"],
        cwd=path,
        shell=False,
        creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
    )
