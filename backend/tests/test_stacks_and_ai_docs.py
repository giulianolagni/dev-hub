from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.services.ai_context import MAX_DOC_BYTES, detect_ai_docs
from app.services.stack_detector import detect_stacks, parse_gradle_modules
from tests.helpers import commit, git, make_repo, write


def test_sem_stacks(tmp_path: Path) -> None:
    assert detect_stacks(tmp_path).model_dump(exclude_none=True) == {}


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ('include(":mobile", ":wear")\ninclude(":shared")', [":mobile", ":wear", ":shared"]),
        ('include(\n    ":mobile",\n    // ":velho",\n    ":wear",\n)', [":mobile", ":wear"]),
        ("include ':app', ':lib:core'", [":app", ":lib:core"]),
        ('includeBuild("build-logic")\n/* include(":x") */\ninclude("app")', [":app"]),
        ('url = "https://x/*"\ninclude(":app")\n/* fim */', [":app"]),
    ],
)
def test_parse_gradle(content: str, expected: list[str]) -> None:
    assert parse_gradle_modules(content) == expected


def test_android(tmp_path: Path) -> None:
    write(tmp_path / "settings.gradle.kts", 'include(":mobile", ":wear", ":shared")\n')

    android = detect_stacks(tmp_path).android

    assert android is not None
    assert android.modules == [":mobile", ":wear", ":shared"]


def test_supabase(tmp_path: Path) -> None:
    write(tmp_path / "supabase" / "migrations" / "0002_b.sql")
    write(tmp_path / "supabase" / "migrations" / "0001_a.sql")
    write(tmp_path / "supabase" / "functions" / "enviar-email" / "index.ts")
    write(tmp_path / "supabase" / "functions" / "_shared" / "util.ts")

    supabase = detect_stacks(tmp_path).supabase

    assert supabase is not None
    assert supabase.migrations == ["0001_a.sql", "0002_b.sql"]
    assert supabase.migrations_count == 2
    assert supabase.last_migration == "0002_b.sql"
    assert supabase.functions == ["enviar-email"]


def test_docker(tmp_path: Path) -> None:
    write(tmp_path / "Dockerfile")
    write(tmp_path / "compose.yml")

    docker = detect_stacks(tmp_path).docker

    assert docker is not None
    assert docker.files == ["Dockerfile", "compose.yml"]


def test_node_em_subpasta(tmp_path: Path) -> None:
    write(
        tmp_path / "frontend" / "package.json",
        '{"scripts": {"dev": "vite", "build": "tsc"},'
        ' "dependencies": {"react": "1", "next-themes": "1"},'
        ' "devDependencies": {"electron": "1", "vite": "1", "typescript": "5"}}',
    )
    write(tmp_path / "node_modules" / "package.json", '{"dependencies": {"vue": "1"}}')
    write(tmp_path / "dist" / "package.json", '{"dependencies": {"vue": "1"}}')

    node = detect_stacks(tmp_path).node

    assert node is not None
    assert node.manifests == ["frontend/package.json"]
    assert node.frameworks == ["React", "Electron", "Vite", "TypeScript"]
    assert node.scripts == ["dev", "build"]


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("pyproject.toml", '[project]\ndependencies = ["fastapi[all]>=0.1", "pydantic"]\n'),
        ("requirements.txt", "# web\nFastAPI==0.1\npydantic>=2\nflask-cors\n-r outro.txt\n"),
        ("pyproject.toml", '[tool.poetry.dependencies]\nfastapi = "*"\npydantic = "*"\n'),
    ],
)
def test_python(tmp_path: Path, name: str, content: str) -> None:
    write(tmp_path / name, content)

    python = detect_stacks(tmp_path).python

    assert python is not None
    assert python.frameworks == ["FastAPI", "Pydantic"]


def test_manifestos_malformados_nao_quebram(tmp_path: Path) -> None:
    write(tmp_path / "package.json", "{quebrado")
    write(tmp_path / "pyproject.toml", "[[[")

    stacks = detect_stacks(tmp_path)

    assert stacks.node is not None and stacks.node.frameworks == []
    assert stacks.python is not None and stacks.python.frameworks == []


def test_ai_docs_e_desatualizacao(workspace: Path) -> None:
    repo = make_repo(workspace, "docs")
    commit(repo, "CLAUDE.md", "# Claude\n")
    write(repo / "AGENTS.md", "# ainda não commitado\n")
    for number in range(4):
        commit(repo, f"f{number}.txt", "x\n")

    claude, agents = detect_ai_docs(repo)
    assert (claude.name, claude.commits_since_modified, claude.is_outdated) == (
        "CLAUDE.md",
        4,
        False,
    )
    assert (agents.name, agents.commits_since_modified, agents.is_outdated) == (
        "AGENTS.md",
        0,
        False,
    )

    commit(repo, "f4.txt", "x\n")
    claude = detect_ai_docs(repo)[0]
    assert (claude.commits_since_modified, claude.is_outdated) == (5, True)


def test_ai_doc_com_alteracoes_locais_nao_fica_desatualizado(workspace: Path) -> None:
    repo = make_repo(workspace, "docs")
    commit(repo, "CLAUDE.md", "# Claude\n")
    for number in range(5):
        commit(repo, f"f{number}.txt", "x\n")

    def state() -> tuple[int, bool]:
        (claude,) = detect_ai_docs(repo)
        return claude.commits_since_modified, claude.is_outdated

    # Alterações em outros arquivos não contam.
    write(repo / "README.md", "alterado\n")
    assert state() == (5, True)

    write(repo / "CLAUDE.md", "# Claude atualizado\n")
    assert state() == (5, False)  # unstaged

    git(repo, "add", "--", "CLAUDE.md")
    assert state() == (5, False)  # staged

    write(repo / "CLAUDE.md", "# Claude\n")
    git(repo, "add", "--", "CLAUDE.md")
    assert state() == (5, True)  # alteração desfeita


def test_ai_docs_em_repo_sem_commits(workspace: Path) -> None:
    repo = make_repo(workspace, "novo", with_commit=False)
    write(repo / "GEMINI.md", "g")

    (gemini,) = detect_ai_docs(repo)

    assert gemini.commits_since_modified == 0


def test_leitura_via_api(workspace: Path, client: TestClient) -> None:
    repo = make_repo(workspace, "docs")
    commit(repo, "CLAUDE.md", "# Instruções\n")

    response = client.get("/api/repos/docs/ai-docs/CLAUDE.md")
    summary = client.get("/api/repos").json()[0]

    assert response.status_code == 200
    body = response.json()
    assert body["content"] == "# Instruções\n"
    assert body["truncated"] is False
    assert set(body) == {
        "name",
        "sizeBytes",
        "lastModifiedIso",
        "commitsSinceModified",
        "isOutdated",
        "content",
        "truncated",
    }
    assert [doc["name"] for doc in summary["aiDocs"]] == ["CLAUDE.md"]


def test_leitura_limitada(workspace: Path, client: TestClient) -> None:
    repo = make_repo(workspace, "docs", with_commit=False)
    write(repo / "CLAUDE.md", "a" * (MAX_DOC_BYTES + 10))

    body = client.get("/api/repos/docs/ai-docs/CLAUDE.md").json()

    assert body["truncated"] is True
    assert len(body["content"]) == MAX_DOC_BYTES


@pytest.mark.parametrize(
    "doc", ["README.md", ".env", "claude.md", "%2e%2e", "..%5CCLAUDE.md", "CLAUDE.md%00"]
)
def test_doc_nao_permitido(workspace: Path, client: TestClient, doc: str) -> None:
    make_repo(workspace, "docs")

    assert client.get(f"/api/repos/docs/ai-docs/{doc}").status_code == 400


def test_doc_ausente(workspace: Path, client: TestClient) -> None:
    make_repo(workspace, "docs")

    assert client.get("/api/repos/docs/ai-docs/GEMINI.md").status_code == 404
