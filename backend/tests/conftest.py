"""Fixtures: tudo roda em `tmp_path`, sem tocar no workspace real."""

import asyncio
from collections.abc import Iterator
from pathlib import Path
from typing import NoReturn

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import DevHubConfig, get_config
from app.main import app
from app.services import github_service, ollama_service


def _offline(request: httpx.Request) -> NoReturn:
    raise httpx.ConnectError("Ollama bloqueado nos testes", request=request)


async def _no_subprocess(*args: object, **kwargs: object) -> NoReturn:
    raise AssertionError(f"Teste chamou um subprocesso real: {args[:3]}")


@pytest.fixture(autouse=True)
def isolated_services(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Nenhum teste alcança o `gh`, o Ollama ou o `devhub.config.json` reais."""
    github_service.clear_github_cache()
    monkeypatch.setattr(asyncio, "create_subprocess_exec", _no_subprocess)
    monkeypatch.setattr(
        ollama_service,
        "build_client",
        lambda timeout: httpx.AsyncClient(transport=httpx.MockTransport(_offline)),
    )
    monkeypatch.setattr("app.config.CONFIG_PATH", tmp_path / "devhub.config.json")


@pytest.fixture(autouse=True)
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Ignora a configuração de git da máquina e o override de workspace."""
    global_config = tmp_path / "gitconfig"
    global_config.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(global_config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.delenv("DEVHUB_WORKSPACE", raising=False)


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    path = tmp_path / "workspace"
    path.mkdir()
    return path


@pytest.fixture
def config(workspace: Path) -> DevHubConfig:
    return DevHubConfig(workspace_root=str(workspace))


@pytest.fixture
def client(config: DevHubConfig) -> Iterator[TestClient]:
    app.dependency_overrides[get_config] = lambda: config
    yield TestClient(app)
    app.dependency_overrides.clear()
