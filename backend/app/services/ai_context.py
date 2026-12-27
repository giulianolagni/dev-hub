"""Arquivos de contexto de IA (CLAUDE.md, GEMINI.md e AGENTS.md)."""

from datetime import UTC, datetime
from pathlib import Path

from app.schemas import CamelModel
from app.services.git_service import GitError, run_git
from app.services.scanner import is_inside

AI_DOC_NAMES: tuple[str, ...] = ("CLAUDE.md", "GEMINI.md", "AGENTS.md")
OUTDATED_THRESHOLD = 5
MAX_DOC_BYTES = 200 * 1024


class InvalidDocNameError(Exception):
    """Nome de documento fora da lista permitida (HTTP 400)."""


class DocNotFoundError(Exception):
    """Documento inexistente no repositório (HTTP 404)."""


class AiDocInfo(CamelModel):
    name: str
    size_bytes: int
    last_modified_iso: str
    commits_since_modified: int
    is_outdated: bool


class AiDocContent(AiDocInfo):
    content: str
    truncated: bool


def _commits_since_modified(repo_path: Path, name: str) -> int:
    """Commits feitos depois do último que tocou o arquivo; 0 se nunca foi commitado."""
    try:
        options = ("-n", "1", "--no-show-signature", "--format=%H")
        last = run_git(repo_path, "log", *options, "--", name)
        commit = last.stdout.strip()
        if last.returncode != 0 or not commit:
            return 0
        count = run_git(repo_path, "rev-list", "--count", f"{commit}..HEAD")
        return int(count.stdout.strip()) if count.returncode == 0 else 0
    except GitError:
        return 0


def _has_local_changes(repo_path: Path, name: str) -> bool:
    """Indica se o arquivo tem alterações não commitadas (staged ou unstaged)."""
    try:
        result = run_git(repo_path, "status", "--porcelain=v1", "--", name)
    except GitError:
        return False
    return result.returncode == 0 and bool(result.stdout.strip())


def _doc_info(repo_path: Path, name: str) -> AiDocInfo | None:
    path = repo_path / name
    # Um link simbólico apontando para fora do repositório não pode ser lido.
    if not path.is_file() or not is_inside(path, repo_path):
        return None
    try:
        stat = path.stat()
    except OSError:
        return None
    commits = _commits_since_modified(repo_path, name)
    return AiDocInfo(
        name=name,
        size_bytes=stat.st_size,
        last_modified_iso=datetime.fromtimestamp(stat.st_mtime, tz=UTC).isoformat(),
        commits_since_modified=commits,
        # Com edição local em andamento, o documento já está sendo atualizado.
        is_outdated=commits >= OUTDATED_THRESHOLD and not _has_local_changes(repo_path, name),
    )


def detect_ai_docs(repo_path: Path) -> list[AiDocInfo]:
    """Lista os documentos de contexto de IA presentes na raiz do repositório."""
    infos = (_doc_info(repo_path, name) for name in AI_DOC_NAMES)
    return [info for info in infos if info is not None]


def read_ai_doc(repo_path: Path, doc_name: str) -> AiDocContent:
    """Lê um documento permitido, limitado a `MAX_DOC_BYTES`."""
    if doc_name not in AI_DOC_NAMES:
        raise InvalidDocNameError("Documento não permitido.")
    info = _doc_info(repo_path, doc_name)
    if info is None:
        raise DocNotFoundError("Documento não encontrado.")
    try:
        with (repo_path / doc_name).open("rb") as handle:
            data = handle.read(MAX_DOC_BYTES + 1)
    except OSError as error:
        raise DocNotFoundError("Não foi possível ler o documento.") from error
    return AiDocContent(
        **info.model_dump(),
        content=data[:MAX_DOC_BYTES].decode("utf-8-sig", errors="replace"),
        truncated=len(data) > MAX_DOC_BYTES,
    )
