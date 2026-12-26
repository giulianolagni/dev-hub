import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app import config as app_config
from app.main import ALLOWED_ORIGINS, app
from app.services import github_service
from tests.fakes import FakeGh, mock_ollama


@pytest.fixture
def api() -> TestClient:
    """Sem override de `get_config`: lê e grava o arquivo (redirecionado para `tmp_path`)."""
    return TestClient(app)


def payload(workspace: Path, **changes: Any) -> dict[str, Any]:
    return {"workspaceRoot": str(workspace), "githubCacheTtlSeconds": 60, **changes}


def saved() -> dict[str, Any]:
    return json.loads(app_config.CONFIG_PATH.read_text(encoding="utf-8"))


def test_get_sem_arquivo(api: TestClient) -> None:
    body = api.get("/api/config").json()

    assert body["configFileExists"] is False
    assert body["workspaceEnvOverride"] is False
    assert body["config"]["githubCacheTtlSeconds"] == 300
    assert body["resolvedWorkspacePath"] == str(app_config.PROJECT_ROOT.parent)


def test_put_persiste_e_limpa_o_cache(api: TestClient, workspace: Path) -> None:
    github_service._store("user", "antigo")

    response = api.put("/api/config", json=payload(workspace, defaultOllamaModel="outro"))

    assert response.status_code == 200
    assert response.json()["configFileExists"] is True
    assert response.json()["config"]["defaultOllamaModel"] == "outro"
    assert saved()["githubCacheTtlSeconds"] == 60
    assert api.get("/api/config").json() == response.json()
    assert github_service._cache == {}


@pytest.mark.parametrize(
    "changes",
    [
        {"ollamaUrl": "127.0.0.1:11434"},
        {"ollamaUrl": "file:///c:/x"},
        {"ollamaUrl": "http://"},
        {"ollamaUrl": "http://["},
        {"githubCacheTtlSeconds": 1},
        {"workspaceRoot": ""},
    ],
)
def test_put_invalido_nao_grava(
    api: TestClient, workspace: Path, changes: dict[str, Any]
) -> None:
    response = api.put("/api/config", json=payload(workspace, **changes))

    assert response.status_code == 422
    assert not app_config.CONFIG_PATH.exists()


def test_put_conserta_arquivo_invalido(api: TestClient, workspace: Path) -> None:
    app_config.CONFIG_PATH.write_text("{quebrado", encoding="utf-8")

    assert api.get("/api/config").status_code == 500
    assert api.put("/api/config", json=payload(workspace)).status_code == 200
    assert saved()["workspaceRoot"] == str(workspace)


@pytest.mark.parametrize("existing", ['{"workspaceRoot": "do-arquivo"}', "{quebrado", None])
def test_put_nao_grava_o_override_de_ambiente(
    api: TestClient,
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    existing: str | None,
) -> None:
    if existing:
        app_config.CONFIG_PATH.write_text(existing, encoding="utf-8")
    monkeypatch.setenv("DEVHUB_WORKSPACE", str(workspace))

    response = api.put("/api/config", json=payload(workspace))

    assert response.json()["workspaceEnvOverride"] is True
    assert response.json()["resolvedWorkspacePath"] == str(workspace.resolve())
    assert saved()["workspaceRoot"] != str(workspace)
    if existing and "do-arquivo" in existing:
        assert saved()["workspaceRoot"] == "do-arquivo"


def test_conexoes(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    gh = FakeGh(monkeypatch)
    urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        urls.append(str(request.url))
        return httpx.Response(200, json={"models": []})

    mock_ollama(monkeypatch, handler)

    api.post("/api/config/test-connections")
    response = api.post(
        "/api/config/test-connections", json={"ollamaUrl": "http://localhost:9999/"}
    )

    assert response.json()["github"]["username"] == "eu"
    assert response.json()["ollama"]["online"] is True
    assert response.json()["ollama"]["url"] == "http://localhost:9999/"
    assert urls == ["http://127.0.0.1:11434/api/tags", "http://localhost:9999/api/tags"]
    assert len(gh.calls) == 2  # o cache é ignorado nos dois testes
    assert not app_config.CONFIG_PATH.exists()


def test_conexoes_rejeita_url_sem_esquema(api: TestClient) -> None:
    response = api.post("/api/config/test-connections", json={"ollamaUrl": "localhost:1"})

    assert response.status_code == 422


@pytest.mark.parametrize("origin", ["https://evil.example", "null", "http://127.0.0.1:9999"])
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/api/github/cache/clear"),
        ("PUT", "/api/config"),
        ("PATCH", "/api/config"),
        ("DELETE", "/api/config"),
        ("POST", "/api/repos/x/open-terminal"),
    ],
)
def test_csrf_bloqueia_origem_externa(
    api: TestClient, workspace: Path, method: str, path: str, origin: str
) -> None:
    github_service._store("user", "intacto")

    response = api.request(method, path, json=payload(workspace), headers={"Origin": origin})

    assert response.status_code == 403
    assert response.json() == {"detail": "Origem não permitida."}
    assert not app_config.CONFIG_PATH.exists()
    assert github_service._cache


@pytest.mark.parametrize("origin", [None, *ALLOWED_ORIGINS])
def test_csrf_libera_origem_local(api: TestClient, workspace: Path, origin: str | None) -> None:
    headers = {"Origin": origin} if origin else {}

    assert api.put("/api/config", json=payload(workspace), headers=headers).status_code == 200
    assert api.post("/api/github/cache/clear", headers=headers).status_code == 200


def test_csrf_nao_afeta_leitura(api: TestClient) -> None:
    response = api.get("/api/health", headers={"Origin": "https://evil.example"})

    assert response.status_code == 200
