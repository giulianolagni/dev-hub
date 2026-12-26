"""Detecção de stacks na raiz e nas subpastas diretas de um repositório."""

import json
import re
import tomllib
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from app.schemas import CamelModel
from app.services.scanner import is_inside

MAX_MANIFEST_BYTES = 1_000_000

# Pastas geradas ou de terceiros, ignoradas além de `ignoreDirs`.
_GENERATED_DIRS = frozenset({"build", "dist", "out", "target", "vendor", "node_modules"})
_DOCKER_FILES = ("Dockerfile", "docker-compose.yml", "docker-compose.yaml", "compose.yml")
_NODE_FRAMEWORKS = {
    "react": "React",
    "electron": "Electron",
    "vite": "Vite",
    "next": "Next",
    "vue": "Vue",
    "typescript": "TypeScript",
}
_PYTHON_FRAMEWORKS = {
    "fastapi": "FastAPI",
    "django": "Django",
    "flask": "Flask",
    "pydantic": "Pydantic",
}
# Strings são capturadas junto para que `//` e `/*` dentro delas não virem comentário.
_GRADLE_TOKEN = re.compile(r"(\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*')|//[^\n]*|/\*.*?\*/", re.S)
_GRADLE_INCLUDE = re.compile(
    r"(?<![\w.])include(?!\w)\s*\(?\s*((?:[\"'][^\"'\n]*[\"']\s*,\s*)*[\"'][^\"'\n]*[\"'])"
)
_REQUIREMENT_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


class AndroidStack(CamelModel):
    modules: list[str]


class SupabaseStack(CamelModel):
    migrations_count: int
    last_migration: str | None
    migrations: list[str]
    functions: list[str]


class DockerStack(CamelModel):
    files: list[str]


class NodeStack(CamelModel):
    manifests: list[str]
    frameworks: list[str]
    scripts: list[str]


class PythonStack(CamelModel):
    manifests: list[str]
    frameworks: list[str]


class Stacks(CamelModel):
    """Cada campo é `null` quando a stack não foi detectada."""

    android: AndroidStack | None = None
    supabase: SupabaseStack | None = None
    docker: DockerStack | None = None
    node: NodeStack | None = None
    python: PythonStack | None = None


def _unique(values: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(values))


def _read_text(path: Path) -> str:
    try:
        with path.open("rb") as handle:
            return handle.read(MAX_MANIFEST_BYTES).decode("utf-8-sig", errors="replace")
    except OSError:
        return ""


def _list_dir(path: Path) -> list[Path]:
    try:
        return sorted(path.iterdir(), key=lambda entry: entry.name.casefold())
    except OSError:
        return []


def _search_dirs(repo_path: Path, ignore_dirs: Iterable[str]) -> list[Path]:
    ignored = _GENERATED_DIRS | {name.casefold() for name in ignore_dirs}
    subdirs = [
        entry
        for entry in _list_dir(repo_path)
        if entry.is_dir()
        and not entry.name.startswith(".")
        and entry.name.casefold() not in ignored
        and is_inside(entry, repo_path)
    ]
    return [repo_path, *subdirs]


def _find_files(repo_path: Path, directories: list[Path], names: Iterable[str]) -> list[Path]:
    return [
        directory / name
        for directory in directories
        for name in names
        if (directory / name).is_file() and is_inside(directory / name, repo_path)
    ]


def parse_gradle_modules(content: str) -> list[str]:
    """Extrai os módulos de todas as chamadas `include` (Kotlin DSL ou Groovy)."""
    code = _GRADLE_TOKEN.sub(lambda match: match[1] or " ", content)
    modules: list[str] = []
    for match in _GRADLE_INCLUDE.finditer(code):
        for name in re.findall(r"[\"']([^\"']+)[\"']", match[1]):
            modules.append(name if name.startswith(":") else f":{name}")
    return _unique(modules)


def _detect_android(repo_path: Path, directories: list[Path]) -> AndroidStack | None:
    files = _find_files(repo_path, directories, ("settings.gradle.kts", "settings.gradle"))
    if not files:
        return None
    modules = [module for file in files for module in parse_gradle_modules(_read_text(file))]
    return AndroidStack(modules=_unique(modules))


def _detect_supabase(repo_path: Path, directories: list[Path]) -> SupabaseStack | None:
    found = False
    migrations: list[str] = []
    functions: list[str] = []
    for directory in directories:
        migrations_dir = directory / "supabase" / "migrations"
        functions_dir = directory / "supabase" / "functions"
        if migrations_dir.is_dir() and is_inside(migrations_dir, repo_path):
            found = True
            migrations += [
                entry.name
                for entry in _list_dir(migrations_dir)
                if entry.is_file() and entry.suffix.lower() == ".sql"
            ]
        if functions_dir.is_dir() and is_inside(functions_dir, repo_path):
            found = True
            # Pastas iniciadas por `_` (ex.: `_shared`) não são funções publicáveis.
            functions += [
                entry.name
                for entry in _list_dir(functions_dir)
                if entry.is_dir() and not entry.name.startswith(("_", "."))
            ]
    if not found:
        return None
    migrations.sort()
    return SupabaseStack(
        migrations_count=len(migrations),
        last_migration=migrations[-1] if migrations else None,
        migrations=migrations,
        functions=_unique(functions),
    )


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _detect_node(repo_path: Path, directories: list[Path]) -> NodeStack | None:
    files = _find_files(repo_path, directories, ("package.json",))
    if not files:
        return None
    packages: set[str] = set()
    scripts: list[str] = []
    for file in files:
        try:
            data = _as_dict(json.loads(_read_text(file)))
        except (ValueError, RecursionError):
            continue
        for key in ("dependencies", "devDependencies", "peerDependencies"):
            packages.update(_as_dict(data.get(key)))
        scripts += list(_as_dict(data.get("scripts")))
    return NodeStack(
        manifests=[file.relative_to(repo_path).as_posix() for file in files],
        frameworks=[label for name, label in _NODE_FRAMEWORKS.items() if name in packages],
        scripts=_unique(scripts),
    )


def _requirement_names(requirements: Any) -> set[str]:
    if not isinstance(requirements, list):
        return set()
    matches = (_REQUIREMENT_NAME.match(item) for item in requirements if isinstance(item, str))
    return {match[1].lower() for match in matches if match}


def _pyproject_packages(content: str) -> set[str]:
    try:
        data = tomllib.loads(content)
    except (tomllib.TOMLDecodeError, RecursionError):
        return set()
    project = _as_dict(data.get("project"))
    names = _requirement_names(project.get("dependencies"))
    for group in _as_dict(project.get("optional-dependencies")).values():
        names |= _requirement_names(group)
    for group in _as_dict(data.get("dependency-groups")).values():
        names |= _requirement_names(group)

    poetry = _as_dict(_as_dict(data.get("tool")).get("poetry"))
    tables = [poetry.get("dependencies"), poetry.get("dev-dependencies")]
    tables += [_as_dict(g).get("dependencies") for g in _as_dict(poetry.get("group")).values()]
    for table in tables:
        names.update(name.lower() for name in _as_dict(table))
    return names


def _detect_python(repo_path: Path, directories: list[Path]) -> PythonStack | None:
    files = _find_files(repo_path, directories, ("pyproject.toml", "requirements.txt"))
    if not files:
        return None
    packages: set[str] = set()
    for file in files:
        content = _read_text(file)
        if file.name == "pyproject.toml":
            packages |= _pyproject_packages(content)
        else:
            packages |= _requirement_names(content.splitlines())
    return PythonStack(
        manifests=[file.relative_to(repo_path).as_posix() for file in files],
        frameworks=[label for name, label in _PYTHON_FRAMEWORKS.items() if name in packages],
    )


def detect_stacks(repo_path: Path, ignore_dirs: Iterable[str] = ()) -> Stacks:
    """Detecta as stacks do repositório a partir dos seus manifestos."""
    directories = _search_dirs(repo_path, ignore_dirs)
    docker_files = _find_files(repo_path, directories, _DOCKER_FILES)
    return Stacks(
        android=_detect_android(repo_path, directories),
        supabase=_detect_supabase(repo_path, directories),
        docker=(
            DockerStack(files=[file.relative_to(repo_path).as_posix() for file in docker_files])
            if docker_files
            else None
        ),
        node=_detect_node(repo_path, directories),
        python=_detect_python(repo_path, directories),
    )
