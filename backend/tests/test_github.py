import asyncio
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import DevHubConfig
from app.services import github_service
from tests.fakes import FakeGh, FakeProcess, release
from tests.helpers import git, make_repo


@pytest.fixture
def gh(monkeypatch: pytest.MonkeyPatch) -> FakeGh:
    return FakeGh(monkeypatch)


def github_repo(workspace: Path, name: str, slug: str | None = None) -> Path:
    repo = make_repo(workspace, name)
    if slug:
        git(repo, "remote", "add", "origin", f"https://github.com/{slug}.git")
    return repo


def local(client: TestClient, **params: Any) -> dict[str, Any]:
    response = client.get("/api/github/repos", params=params)
    assert response.status_code == 200
    return response.json()


def test_status_autenticado(client: TestClient, gh: FakeGh) -> None:
    response = client.get("/api/github/status")

    assert response.json() == {
        "available": True,
        "authenticated": True,
        "username": "eu",
        "error": None,
    }
    assert gh.calls == [("api", "--hostname", "github.com", "user", "--jq", ".login")]
    assert gh.kwargs[0]["stdin"] == subprocess.DEVNULL
    assert "shell" not in gh.kwargs[0]


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        ((4, "To get started with GitHub CLI, please run: gh auth login"), "não autenticado"),
        ((1, "gh: Bad credentials (HTTP 401)"), "não autenticado"),
        ((1, "error connecting to api.github.com"), "Sem conexão"),
        ((1, "gh: API rate limit exceeded for user ID 1 (HTTP 403)"), "Limite de requisições"),
        ((1, "gh: Forbidden (HTTP 403)"), "Acesso negado"),
        ((1, "segredo ghp_abc"), "código 1"),
    ],
)
def test_status_com_falha(
    client: TestClient, gh: FakeGh, failure: tuple[int, str], message: str
) -> None:
    gh.failure = failure

    body = client.get("/api/github/status").json()

    assert body["available"] is True
    assert body["authenticated"] is False
    assert message in body["error"]
    assert "ghp_abc" not in body["error"]


def test_status_sem_gh_instalado(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: None)

    body = client.get("/api/github/status").json()

    assert body["available"] is False
    assert body["authenticated"] is False
    assert "não encontrado" in body["error"]


def test_cache_ttl_refresh_e_limpeza(
    client: TestClient,
    config: DevHubConfig,
    workspace: Path,
    gh: FakeGh,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = [1000.0]
    monkeypatch.setattr(github_service, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    github_repo(workspace, "api", "dono/api")
    gh.add("dono/api", issues=1)

    first = local(client)["api"]
    gh.add("dono/api", issues=2)
    clock[0] += config.github_cache_ttl_seconds - 1
    cached = local(client)["api"]

    assert cached == first
    assert len(gh.calls) == 2  # login e repositório

    clock[0] += 2
    assert local(client)["api"]["openIssuesCount"] == 2
    assert len(gh.calls) == 4

    gh.add("dono/api", issues=3)
    assert local(client, refresh=True)["api"]["openIssuesCount"] == 3
    assert len(gh.calls) == 6

    gh.add("dono/api", issues=4)
    assert client.post("/api/github/cache/clear").json()["success"] is True
    assert local(client)["api"]["openIssuesCount"] == 4
    assert len(gh.calls) == 8


def test_falha_temporaria_nao_fica_em_cache(
    client: TestClient, workspace: Path, gh: FakeGh
) -> None:
    github_repo(workspace, "api", "dono/api")
    gh.add("dono/api")
    gh.failure = (1, "error connecting to api.github.com")

    assert "Sem conexão" in local(client)["api"]["error"]
    gh.failure = None

    assert local(client)["api"]["error"] is None


def test_repo_sem_remote_nao_chama_o_gh(client: TestClient, workspace: Path, gh: FakeGh) -> None:
    github_repo(workspace, "solto")

    info = local(client)["solto"]

    assert info["repoSlug"] is None
    assert info["error"] is None
    assert info["releaseSourceRepo"] is None
    assert gh.calls == []


def test_repo_com_release(client: TestClient, workspace: Path, gh: FakeGh) -> None:
    github_repo(workspace, "api", "dono/api")
    gh.add("dono/api", releases=(release("v2", assets=("app.exe",)),), issues=3, prs=2,
           private=True)

    info = local(client)["api"]

    assert info["repoSlug"] == "dono/api"
    assert info["url"] == "https://github.com/dono/api"
    assert info["visibility"] == "PRIVATE"
    assert info["isPrivate"] is True
    assert (info["openIssuesCount"], info["openPrsCount"]) == (3, 2)
    assert info["latestRelease"]["tagName"] == "v2"
    assert info["latestRelease"]["assets"] == [
        {"name": "app.exe", "size": 10, "downloadUrl": "https://exemplo.test/app.exe"}
    ]
    assert info["releaseSourceRepo"] == "dono/api"
    assert info["isMappedReleaseRepo"] is False
    assert info["cachedAt"]
    assert info["error"] is None


def test_repo_sem_release(client: TestClient, workspace: Path, gh: FakeGh) -> None:
    github_repo(workspace, "api", "dono/api")
    gh.add("dono/api")

    info = local(client)["api"]

    assert info["latestRelease"] is None
    assert info["error"] is None


def test_release_repo_map(
    client: TestClient, config: DevHubConfig, workspace: Path, gh: FakeGh
) -> None:
    config.release_repo_map["explicito"] = "org/publico"
    github_repo(workspace, "charruamotors-pro")
    github_repo(workspace, "Concord", "HugoPizzatto/Concord")
    github_repo(workspace, "explicito", "dono/explicito")
    gh.add("eu/charruamotors-releases", releases=(release("v1"),))
    gh.add("HugoPizzatto/Concord")
    gh.add("HugoPizzatto/Concord-Releases", releases=(release("v3"),))
    gh.add("dono/explicito", releases=(release("interna"),))
    gh.add("org/publico", releases=(release("v9"),))

    infos = local(client)

    expected = {
        "charruamotors-pro": ("eu/charruamotors-releases", "v1"),
        "Concord": ("HugoPizzatto/Concord-Releases", "v3"),
        "explicito": ("org/publico", "v9"),
    }
    for name, (source, tag) in expected.items():
        assert infos[name]["releaseSourceRepo"] == source
        assert infos[name]["latestRelease"]["tagName"] == tag
        assert infos[name]["isMappedReleaseRepo"] is True
        assert infos[name]["error"] is None
    assert infos["Concord"]["repoSlug"] == "HugoPizzatto/Concord"
    assert sum("user" in call for call in gh.calls) == 1


def test_repo_de_releases_inexistente_mantem_dados_do_principal(
    client: TestClient, workspace: Path, gh: FakeGh
) -> None:
    github_repo(workspace, "Concord", "dono/Concord")
    gh.add("dono/Concord", issues=5)

    info = local(client)["Concord"]

    assert info["openIssuesCount"] == 5
    assert info["latestRelease"] is None
    assert info["isMappedReleaseRepo"] is False
    assert "dono/Concord-Releases não encontrado" in info["error"]


@pytest.mark.parametrize("target", ["a/b/c", "dono/..", "dono/x?y=1", "{owner}/x"])
def test_slug_invalido_nao_chega_ao_gh(
    client: TestClient, config: DevHubConfig, workspace: Path, gh: FakeGh, target: str
) -> None:
    config.release_repo_map = {"api": target}
    config.remote_only_repos = [target]
    github_repo(workspace, "api")

    assert "inválido" in local(client)["api"]["error"]
    assert "inválida" in client.get("/api/remote-repos").json()[0]["error"]
    assert gh.queried == []


def test_remote_repos(
    client: TestClient, config: DevHubConfig, workspace: Path, gh: FakeGh
) -> None:
    config.remote_only_repos = ["concord-releases", "charruamotors-releases", "org/outro"]
    github_repo(workspace, "Concord", "HugoPizzatto/Concord")
    releases = (release("rascunho", draft=True),) + tuple(
        release(f"v{number}", assets=("app.zip",)) for number in range(7, 0, -1)
    )
    tags = (
        {"name": "v7", "target": {"oid": "objeto-tag", "target": {"oid": "commit-7"}}},
        {"name": "v6", "target": {"oid": "commit-6"}},
    )
    gh.add("HugoPizzatto/concord-releases", releases=releases, tags=tags)
    gh.add("eu/charruamotors-releases")

    response = client.get("/api/remote-repos")

    assert response.status_code == 200
    concord, charrua, missing = response.json()
    assert concord["configuredName"] == "concord-releases"
    assert concord["slug"] == "HugoPizzatto/concord-releases"
    assert concord["latestRelease"]["tagName"] == "v7"
    assert [item["tagName"] for item in concord["recentReleases"]] == [
        "v7", "v6", "v5", "v4", "v3"
    ]
    assert concord["recentReleases"][0]["assets"][0]["name"] == "app.zip"
    assert concord["recentTags"] == [
        {"name": "v7", "commitSha": "commit-7"},
        {"name": "v6", "commitSha": "commit-6"},
    ]
    assert charrua["slug"] == "eu/charruamotors-releases"
    assert charrua["latestRelease"] is None
    assert charrua["error"] is None
    assert missing["slug"] == "org/outro"
    assert "não encontrado" in missing["error"]


@pytest.mark.parametrize("installed", [True, False])
def test_degradacao_sem_gh(
    client: TestClient,
    workspace: Path,
    gh: FakeGh,
    monkeypatch: pytest.MonkeyPatch,
    installed: bool,
) -> None:
    github_repo(workspace, "Concord", "dono/Concord")
    gh.failure = (4, "gh auth login")
    if not installed:
        monkeypatch.setattr(shutil, "which", lambda name: None)

    info = local(client)["Concord"]
    remotes = client.get("/api/remote-repos")

    assert info["repoSlug"] == "dono/Concord"
    assert info["latestRelease"] is None
    assert info["error"]
    assert remotes.status_code == 200
    assert all(item["error"] for item in remotes.json())
    assert gh.queried == []


@pytest.mark.parametrize("stdout", ["<html>", '{"data": null}', '{"data": {"repository": {}}}'])
def test_resposta_inesperada_nao_derruba_a_api(
    client: TestClient, workspace: Path, monkeypatch: pytest.MonkeyPatch, stdout: str
) -> None:
    github_repo(workspace, "api", "dono/api")
    monkeypatch.setattr(shutil, "which", lambda name: "gh")

    async def spawn(*command: str, **kwargs: Any) -> FakeProcess:
        return FakeProcess(0, "eu" if "user" in command else stdout, "")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn)

    assert "Resposta inesperada" in local(client)["api"]["error"]


def test_timeout_mata_o_processo(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    process = FakeProcess(0, "eu", "", delay=5)
    monkeypatch.setattr(shutil, "which", lambda name: "gh")
    monkeypatch.setattr(github_service, "GH_TIMEOUT_SECONDS", 0.05)

    async def spawn(*command: str, **kwargs: Any) -> FakeProcess:
        return process

    monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn)

    body = client.get("/api/github/status").json()

    assert "Tempo limite" in body["error"]
    assert process.killed is True


@pytest.mark.skipif(sys.platform != "win32", reason="ProactorEventLoop só existe no Windows")
def test_funciona_no_selector_loop_do_uvicorn_reload(
    config: DevHubConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: "gh")

    async def spawn(*command: str, **kwargs: Any) -> FakeProcess:
        if isinstance(asyncio.get_running_loop(), asyncio.SelectorEventLoop):
            raise NotImplementedError
        return FakeProcess(0, "eu", "")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn)

    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        status = runner.run(github_service.get_gh_status(config))

    assert status.username == "eu"


async def test_no_maximo_quatro_processos_simultaneos(monkeypatch: pytest.MonkeyPatch) -> None:
    running: list[int] = [0, 0]  # atuais e pico

    class SlowProcess(FakeProcess):
        async def communicate(self) -> tuple[bytes, bytes]:
            running[0] += 1
            running[1] = max(running)
            result = await super().communicate()
            running[0] -= 1
            return result

    async def spawn(*command: str, **kwargs: Any) -> FakeProcess:
        return SlowProcess(0, "ok", "", delay=0.01)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn)

    await asyncio.gather(*(github_service._exec_gh(("api",)) for _ in range(12)))

    assert running == [0, 4]


@pytest.mark.parametrize("param", ["includeGithub", "include_github"])
def test_repos_com_github(client: TestClient, workspace: Path, gh: FakeGh, param: str) -> None:
    github_repo(workspace, "api", "dono/api")
    gh.add("dono/api", releases=(release("v1"),))

    listed = client.get("/api/repos", params={param: "true"}).json()
    detail = client.get("/api/repos/api", params={param: "true"}).json()

    assert listed[0]["github"]["latestRelease"]["tagName"] == "v1"
    assert detail["github"] == listed[0]["github"]
    assert detail["diff"] == ""


def test_repos_sem_github_por_padrao(client: TestClient, workspace: Path) -> None:
    github_repo(workspace, "api", "dono/api")

    # O fixture autouse faria o teste falhar se algum `gh` fosse executado.
    assert client.get("/api/repos").json()[0]["github"] is None
    assert client.get("/api/repos/api").json()["github"] is None
