"""Criação de repositórios Git reais para os testes."""

import subprocess
from pathlib import Path


def git(repo: Path, *args: str) -> str:
    identity = ["-c", "user.name=Teste", "-c", "user.email=teste@example.com"]
    result = subprocess.run(
        ["git", *identity, "-C", str(repo), *args],
        check=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    return result.stdout


def write(path: Path, content: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")
    return path


def commit(repo: Path, name: str, content: str, message: str = "commit") -> None:
    write(repo / name, content)
    git(repo, "add", "--", name)
    git(repo, "commit", "-m", message)


def make_repo(parent: Path, name: str, *, with_commit: bool = True) -> Path:
    repo = parent / name
    repo.mkdir()
    git(repo, "init", "-b", "main")
    if with_commit:
        commit(repo, "README.md", "linha 1\n", "commit inicial")
    return repo
