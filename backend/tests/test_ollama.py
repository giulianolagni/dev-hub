import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import DevHubConfig
from app.services import ollama_service
from app.services.ollama_service import OllamaRunRequest, build_context
from tests.fakes import mock_ollama
from tests.helpers import commit, git, make_repo, write

PRESET_IDS = ["summarize_changes", "suggest_commit", "audit_ai_docs", "review_readme", "custom"]


@pytest.fixture
def repo(workspace: Path) -> Path:
    path = make_repo(workspace, "api")
    commit(path, "CLAUDE.md", "regras do projeto\n", "docs: adiciona CLAUDE.md")
    write(path / "README.md", "linha alterada\n")
    return path


def context(config: DevHubConfig, preset: str, **options: Any) -> ollama_service.PromptContext:
    request = OllamaRunRequest(repo_name="api", model="m", preset=preset, **options)
    return build_context(config, request)


def body(preset: str = "summarize_changes", **extra: Any) -> dict[str, Any]:
    return {"repoName": "api", "model": "gemma4:12b", "preset": preset, **extra}


def events(response: httpx.Response) -> list[dict[str, Any]]:
    assert response.headers["content-type"].startswith("text/event-stream")
    blocks = [block for block in response.text.split("\n\n") if block]
    return [json.loads(block.removeprefix("data: ")) for block in blocks]


def ndjson(*lines: dict[str, Any]) -> httpx.Response:
    return httpx.Response(200, text="".join(f"{json.dumps(line)}\n" for line in lines))


def test_status_online_destaca_modelos(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    names = ["gemma4:12b", "qwen3.5:9b", "qwen3.5:9b-q4_K_M", "gemma4:12", "llama3:8b"]
    models = [
        {
            "name": name,
            "size": 7,
            "modified_at": "2026-01-01T00:00:00Z",
            "details": {"parameter_size": "12B", "family": "gemma"},
        }
        for name in names
    ]
    mock_ollama(monkeypatch, lambda request: httpx.Response(200, json={"models": models}))

    status = client.get("/api/ollama/status").json()

    assert status["online"] is True
    assert status["defaultModel"] == "gemma4:12b"
    assert [model["isHighlighted"] for model in status["models"]] == [
        True, True, True, False, False
    ]
    assert status["models"][0] == {
        "name": "gemma4:12b",
        "sizeBytes": 7,
        "modifiedAt": "2026-01-01T00:00:00Z",
        "parameterSize": "12B",
        "family": "gemma",
        "isHighlighted": True,
    }


def test_status_offline(client: TestClient) -> None:
    response = client.get("/api/ollama/status")

    assert response.status_code == 200
    assert response.json()["online"] is False
    assert response.json()["models"] == []
    assert "offline" in response.json()["error"]


@pytest.mark.parametrize("answer", [httpx.Response(500), httpx.Response(200, text="<html>")])
def test_status_de_servidor_estranho(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, answer: httpx.Response
) -> None:
    mock_ollama(monkeypatch, lambda request: answer)

    status = client.get("/api/ollama/status").json()

    assert status["online"] is False
    assert status["error"]


def test_presets(client: TestClient) -> None:
    presets = client.get("/api/ollama/presets").json()

    assert [preset["id"] for preset in presets] == PRESET_IDS
    assert presets[-1]["options"] == [
        "includeStatus", "includeDiff", "includeCommits", "includeClaudeMd"
    ]


@pytest.mark.parametrize(
    ("preset", "present", "absent"),
    [
        ("summarize_changes", ["### git status", "+linha alterada"], ["regras do projeto"]),
        ("suggest_commit", ["Conventional Commits", "+linha alterada"], ["regras do projeto"]),
        ("audit_ai_docs", ["### Últimos 15 commits", "regras do projeto"], ["### git diff"]),
        ("review_readme", ["### README.md", "linha alterada", "Sinais de stack"], ["+linha"]),
        ("custom", ["O que mudou?"], ["###"]),
    ],
)
def test_contexto_por_preset(
    config: DevHubConfig, repo: Path, preset: str, present: list[str], absent: list[str]
) -> None:
    result = context(config, preset, custom_prompt="O que mudou?")

    assert result.truncated is False
    assert all(text in result.prompt for text in present)
    assert not any(text in result.prompt for text in absent)


def test_contexto_custom_com_opcoes(config: DevHubConfig, repo: Path) -> None:
    prompt = context(
        config,
        "custom",
        custom_prompt="Explique",
        include_status=True,
        include_diff=True,
        include_commits=True,
        include_claude_md=True,
    ).prompt

    for title in ("git status", "git diff", "Últimos 10 commits", "CLAUDE.md"):
        assert f"### {title}" in prompt
    assert "commit inicial" in prompt


@pytest.mark.parametrize("preset", PRESET_IDS)
def test_contexto_de_repo_sem_commits(
    config: DevHubConfig, workspace: Path, preset: str
) -> None:
    make_repo(workspace, "api", with_commit=False)

    assert context(config, preset, custom_prompt="x", include_commits=True).prompt


def test_contexto_nao_modifica_o_repo(config: DevHubConfig, repo: Path) -> None:
    before = (git(repo, "status", "--porcelain"), (repo / ".git" / "index").read_bytes())

    for preset in PRESET_IDS:
        context(config, preset, custom_prompt="x", include_status=True, include_diff=True)

    assert (git(repo, "status", "--porcelain"), (repo / ".git" / "index").read_bytes()) == before


def test_diff_gigante_e_truncado(config: DevHubConfig, repo: Path) -> None:
    write(repo / "README.md", "conteúdo enorme\n" * 5_000)

    result = context(config, "summarize_changes")

    assert result.truncated is True
    assert "[... truncado]" in result.prompt
    assert len(result.prompt) < ollama_service.MAX_DIFF_CHARS + 1_000


def test_teto_total_preserva_a_instrucao(config: DevHubConfig, repo: Path) -> None:
    for name in ("CLAUDE.md", "GEMINI.md", "AGENTS.md"):
        write(repo / name, "x" * 20_000)

    audit = context(config, "audit_ai_docs")

    assert audit.truncated is True
    assert len(audit.prompt) <= ollama_service.MAX_CONTEXT_CHARS
    assert "Compare os documentos" in audit.prompt

    write(repo / "README.md", "y\n" * 20_000)
    custom = context(
        config,
        "custom",
        custom_prompt="p" * 50_000,
        include_diff=True,
        include_commits=True,
        include_claude_md=True,
    )
    assert custom.truncated is True
    assert len(custom.prompt) <= ollama_service.MAX_CONTEXT_CHARS


@pytest.mark.parametrize(
    ("name", "status"),
    [("..", 400), ("../fora", 400), ("a\\b", 400), ("C:/x", 400), ("nao-existe", 404)],
)
@pytest.mark.parametrize("route", ["run", "stream"])
def test_path_traversal(
    client: TestClient, repo: Path, route: str, name: str, status: int
) -> None:
    response = client.post(f"/api/ollama/{route}", json=body(repoName=name))

    assert response.status_code == status


@pytest.mark.parametrize("route", ["run", "stream"])
def test_custom_exige_prompt(client: TestClient, repo: Path, route: str) -> None:
    response = client.post(f"/api/ollama/{route}", json=body("custom", customPrompt="  "))

    assert response.status_code == 422


def test_run(client: TestClient, repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"response": "Resumo.", "done": True})

    mock_ollama(monkeypatch, handler)

    response = client.post("/api/ollama/run", json=body())

    assert response.json() == {
        "model": "gemma4:12b",
        "preset": "summarize_changes",
        "repoName": "api",
        "response": "Resumo.",
        "contextTruncated": False,
        "done": True,
    }
    assert sent[0]["stream"] is False
    assert sent[0]["options"] == {"num_ctx": ollama_service.NUM_CTX}
    assert "+linha alterada" in sent[0]["prompt"]


def test_run_offline(client: TestClient, repo: Path) -> None:
    response = client.post("/api/ollama/run", json=body())

    assert response.status_code == 503
    assert "offline" in response.json()["detail"]


@pytest.mark.parametrize(
    ("answer", "status"),
    [
        (httpx.Response(404, json={"error": "model not found"}), 404),
        (httpx.Response(500), 502),
        (httpx.Response(200, json={}), 502),
    ],
)
def test_run_com_erro_do_ollama(
    client: TestClient,
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    answer: httpx.Response,
    status: int,
) -> None:
    mock_ollama(monkeypatch, lambda request: answer)

    assert client.post("/api/ollama/run", json=body()).status_code == status


def test_run_com_timeout(
    client: TestClient, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("lento", request=request)

    mock_ollama(monkeypatch, handler)

    assert client.post("/api/ollama/run", json=body()).status_code == 504


def test_stream(client: TestClient, repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    answer = ndjson(
        {"response": "Olá", "done": False},
        {"response": "", "thinking": "...", "done": False},
        {"response": " mundo", "done": False},
        {"response": "", "done": True},
    )
    mock_ollama(monkeypatch, lambda request: answer)

    response = client.post("/api/ollama/stream", json=body())

    assert events(response) == [
        {"type": "meta", "model": "gemma4:12b", "contextTruncated": False},
        {"type": "chunk", "content": "Olá", "done": False},
        {"type": "chunk", "content": " mundo", "done": False},
        {"type": "done", "done": True},
    ]


def test_stream_offline(client: TestClient, repo: Path) -> None:
    result = events(client.post("/api/ollama/stream", json=body()))

    assert [event["type"] for event in result] == ["meta", "error"]
    assert "offline" in result[-1]["message"]


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (httpx.Response(404), "não encontrado"),
        (ndjson({"error": "sem memória"}), "sem memória"),
        (ndjson({"response": "meio", "done": False}), "antes da hora"),
        (httpx.Response(200, text="lixo\n"), "inesperada"),
    ],
)
def test_stream_com_erro(
    client: TestClient,
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    answer: httpx.Response,
    message: str,
) -> None:
    mock_ollama(monkeypatch, lambda request: answer)

    last = events(client.post("/api/ollama/stream", json=body()))[-1]

    assert last["type"] == "error"
    assert message in last["message"]
