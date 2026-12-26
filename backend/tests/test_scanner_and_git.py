import os
import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.config import DevHubConfig
from app.services import git_service
from app.services.scanner import (
    InvalidRepoNameError,
    RepoNotFoundError,
    discover_repos,
    resolve_repo_path,
)
from tests.helpers import commit, git, make_repo, write


def test_descoberta_de_repos(workspace: Path, config: DevHubConfig) -> None:
    make_repo(workspace, "beta", with_commit=False)
    make_repo(workspace, "Alfa", with_commit=False)
    make_repo(workspace, "node_modules", with_commit=False)
    (workspace / "sem-git").mkdir()
    write(workspace / "worktree" / ".git", "gitdir: /algum/lugar\n")
    write(workspace / "arquivo.txt")

    assert [repo.name for repo in discover_repos(config)] == ["Alfa", "beta", "worktree"]


def test_workspace_inexistente(tmp_path: Path) -> None:
    assert discover_repos(DevHubConfig(workspace_root=str(tmp_path / "nada"))) == []


@pytest.mark.parametrize("name", ["..", "../outro", "a/b", "a\\b", "a\0b", "", ".", "x..y"])
def test_nomes_invalidos(config: DevHubConfig, name: str) -> None:
    with pytest.raises(InvalidRepoNameError):
        resolve_repo_path(name, config)


@pytest.mark.parametrize("name", ["inexistente", "fora", "sem-git", "REPO"])
def test_repo_nao_descoberto(
    tmp_path: Path, workspace: Path, config: DevHubConfig, name: str
) -> None:
    make_repo(workspace, "repo", with_commit=False)
    make_repo(tmp_path, "fora", with_commit=False)
    (workspace / "sem-git").mkdir()

    with pytest.raises(RepoNotFoundError):
        resolve_repo_path(name, config)


def test_link_para_fora_do_workspace_e_ignorado(
    tmp_path: Path, workspace: Path, config: DevHubConfig
) -> None:
    outside = make_repo(tmp_path, "fora", with_commit=False)
    link = workspace / "atalho"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        # Sem privilégio de symlink no Windows: usa uma junção.
        _winapi = pytest.importorskip("_winapi")
        _winapi.CreateJunction(str(outside), str(link))

    assert discover_repos(config) == []
    with pytest.raises(RepoNotFoundError):
        resolve_repo_path("atalho", config)


@pytest.mark.parametrize("url", ["/api/repos/%2e%2e", "/api/repos/..%5Coutro/diff"])
def test_traversal_via_http(client: TestClient, url: str) -> None:
    response = client.get(url)

    assert response.status_code == 400
    assert response.json() == {"detail": "Nome de repositório inválido."}


def test_repo_inexistente_via_http(client: TestClient) -> None:
    assert client.get("/api/repos/nada").status_code == 404


def test_host_externo_e_rejeitado(client: TestClient) -> None:
    assert client.get("/api/repos", headers={"Host": "atacante.example"}).status_code == 400
    assert client.get("/api/repos", headers={"Host": "127.0.0.1:3333"}).status_code == 200


def test_repo_limpo(workspace: Path) -> None:
    repo = make_repo(workspace, "limpo")

    status = git_service.get_git_status(repo)

    assert (status.branch, status.is_detached_head, status.has_commits) == ("main", False, True)
    assert status.is_dirty is False
    assert status.status_short == []
    assert (status.has_upstream, status.ahead, status.behind) == (False, 0, 0)
    assert status.origin_url is None
    assert status.last_commit is not None
    assert status.last_commit.message == "commit inicial"
    assert status.last_commit.author == "Teste"
    assert status.last_commit.hash.startswith(status.last_commit.short_hash)


def test_repo_sujo_e_diff(workspace: Path) -> None:
    repo = make_repo(workspace, "sujo")
    commit(repo, "dois.txt", "a\n")
    write(repo / "README.md", "linha 1\npreparada\n")
    git(repo, "add", "README.md")
    write(repo / "README.md", "linha 1\npreparada\nsolta\n")
    write(repo / "dois.txt", "b\n")
    write(repo / "ação.txt", "novo\n")

    status = git_service.get_git_status(repo)
    diff = git_service.get_repo_diff(repo)

    assert status.is_dirty
    assert (status.staged_count, status.modified_count, status.untracked_count) == (1, 2, 1)
    assert sorted(status.status_short) == [" M dois.txt", "?? ação.txt", "MM README.md"]
    assert diff.diff.index("(staged)") < diff.diff.index("+preparada")
    assert diff.diff.index("(unstaged)") < diff.diff.index("+solta")
    assert diff.truncated is False
    assert diff.total_chars == len(diff.diff)


def test_diff_truncado(workspace: Path) -> None:
    repo = make_repo(workspace, "grande")
    write(repo / "README.md", "x\n" * 40_000)

    diff = git_service.get_repo_diff(repo)

    assert diff.truncated
    assert len(diff.diff) == git_service.MAX_DIFF_CHARS
    assert diff.total_chars > git_service.MAX_DIFF_CHARS


def test_repo_sem_commits(workspace: Path) -> None:
    repo = make_repo(workspace, "vazio", with_commit=False)
    write(repo / "a.txt", "a\n")
    git(repo, "add", "a.txt")

    status = git_service.get_git_status(repo)

    assert (status.branch, status.has_commits, status.is_detached_head) == ("main", False, False)
    assert status.last_commit is None
    assert status.has_upstream is False
    assert status.staged_count == 1
    assert "+a" in git_service.get_repo_diff(repo).diff


def test_detached_head(workspace: Path) -> None:
    repo = make_repo(workspace, "solto")
    git(repo, "checkout", "--detach")

    status = git_service.get_git_status(repo)

    assert status.branch is None
    assert status.is_detached_head
    assert status.has_commits


def test_ahead_behind_e_fetch_prune(
    tmp_path: Path, workspace: Path, client: TestClient
) -> None:
    origin = tmp_path / "origin.git"
    origin.mkdir()
    git(origin, "init", "--bare", "-b", "main")
    repo = make_repo(workspace, "clone")
    git(repo, "remote", "add", "origin", str(origin))
    git(repo, "push", "-u", "origin", "main")
    git(repo, "push", "origin", "main:temporaria")
    git(repo, "fetch")

    other = tmp_path / "outro"
    git(tmp_path, "clone", str(origin), str(other))
    commit(other, "remoto1.txt", "1\n")
    commit(other, "remoto2.txt", "2\n")
    git(other, "push", "origin", "main")
    git(other, "push", "origin", "--delete", "temporaria")
    commit(repo, "local.txt", "l\n")

    response = client.post("/api/repos/clone/fetch")

    body = response.json()
    assert response.status_code == 200
    assert body["success"] is True
    assert body["git"]["hasUpstream"] is True
    assert (body["git"]["ahead"], body["git"]["behind"]) == (1, 2)
    assert "temporaria" not in git(repo, "branch", "-r")


def test_fetch_com_falha_retorna_resultado(
    tmp_path: Path, workspace: Path, client: TestClient
) -> None:
    repo = make_repo(workspace, "quebrado")
    git(repo, "remote", "add", "origin", str(tmp_path / "nao-existe"))

    response = client.post("/api/repos/quebrado/fetch")

    assert response.status_code == 200
    assert response.json()["success"] is False
    assert response.json()["message"]


def test_fetch_usa_exatamente_os_argumentos(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = MagicMock(return_value=subprocess.CompletedProcess([], 0))
    monkeypatch.setattr(git_service.subprocess, "run", run)

    git_service.fetch_repo(workspace)

    assert run.call_args.args[0] == ["git", "-C", str(workspace), "fetch", "--prune"]
    assert run.call_args.kwargs["shell"] is False
    assert run.call_args.kwargs["timeout"] == 30


def test_timeout_vira_resultado(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    run = MagicMock(side_effect=subprocess.TimeoutExpired("git", 30))
    monkeypatch.setattr(git_service.subprocess, "run", run)

    outcome = git_service.fetch_repo(workspace)

    assert outcome.success is False
    assert "Tempo limite" in outcome.message


@pytest.mark.parametrize("command", ["push", "reset", "checkout", "clean"])
def test_subcomandos_destrutivos_sao_recusados(workspace: Path, command: str) -> None:
    with pytest.raises(ValueError):
        git_service.run_git(workspace, command)


def test_leituras_nao_reescrevem_o_indice(workspace: Path) -> None:
    repo = make_repo(workspace, "intacto")
    readme = repo / "README.md"
    later = readme.stat().st_mtime + 10
    os.utime(readme, (later, later))  # só o mtime muda: o índice fica desatualizado
    index = repo / ".git" / "index"
    before = index.read_bytes()

    git_service.get_git_status(repo)
    diff = git_service.get_repo_diff(repo)

    assert index.read_bytes() == before
    assert (diff.diff, diff.total_chars) == ("", 0)


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/dono/projeto.git",
        "https://user:segredo@github.com/dono/projeto",
        "git@github.com:dono/projeto.git",
        "ssh://git@github.com/dono/projeto.git",
    ],
)
def test_github_slug_e_credenciais(workspace: Path, url: str) -> None:
    repo = make_repo(workspace, "gh")
    git(repo, "remote", "add", "origin", url)

    status = git_service.get_git_status(repo)

    assert status.github_slug == "dono/projeto"
    assert status.origin_url is not None
    assert "segredo" not in status.origin_url


@pytest.mark.parametrize(
    "url", ["https://gitlab.com/dono/projeto", "https://github.com.evil.io/dono/projeto"]
)
def test_url_que_nao_e_github(url: str) -> None:
    assert git_service.extract_github_slug(url) is None


def test_lista_e_detalhe_via_api(workspace: Path, client: TestClient) -> None:
    repo = make_repo(workspace, "api")
    write(repo / "README.md", "mudou\n")
    write(workspace / "corrompido" / ".git" / "HEAD", "lixo")

    listing = client.get("/api/repos")
    detail = client.get("/api/repos/api").json()
    diff = client.get("/api/repos/api/diff").json()

    assert listing.status_code == 200
    first, broken = listing.json()
    assert set(first) == {"name", "path", "git", "stacks", "aiDocs", "error", "github"}
    assert first["github"] is None
    assert first["git"]["isDirty"] is True
    assert first["git"]["modifiedCount"] == 1
    assert first["git"]["lastCommit"]["shortHash"]
    assert first["error"] is None
    assert broken["name"] == "corrompido"
    assert broken["git"] is None
    assert broken["error"]
    assert detail["statusShort"] == [" M README.md"]
    assert "+mudou" in detail["diff"]
    assert set(diff) == {"statusShort", "diff", "truncated", "totalChars"}


@pytest.fixture
def popen(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    mock = MagicMock()
    monkeypatch.setattr(git_service.subprocess, "Popen", mock)
    return mock


@pytest.fixture
def plain_repo(workspace: Path) -> Path:
    """Repo sem git real: com `Popen` simulado, nenhum comando pode ser executado."""
    write(workspace / "meu repo & cia" / ".git" / "HEAD")
    return (workspace / "meu repo & cia").resolve()


def test_open_explorer(client: TestClient, plain_repo: Path, popen: MagicMock) -> None:
    response = client.post(f"/api/repos/{plain_repo.name}/open-explorer")

    assert response.status_code == 200
    popen.assert_called_once_with(["explorer.exe", str(plain_repo)], shell=False)


def test_open_terminal_com_wt(
    client: TestClient, plain_repo: Path, popen: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(git_service.shutil, "which", lambda _: "C:/wt.exe")

    client.post(f"/api/repos/{plain_repo.name}/open-terminal")

    popen.assert_called_once_with(["wt.exe", "-d", str(plain_repo)], shell=False)


@pytest.mark.parametrize("wt_path", [None, "C:/wt.exe"])
def test_open_terminal_fallback_powershell(
    client: TestClient,
    plain_repo: Path,
    popen: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    wt_path: str | None,
) -> None:
    monkeypatch.setattr(git_service.shutil, "which", lambda _: wt_path)
    if wt_path:  # wt.exe encontrado, mas falha ao iniciar
        popen.side_effect = [OSError("alias quebrado"), MagicMock()]

    response = client.post(f"/api/repos/{plain_repo.name}/open-terminal")

    assert response.status_code == 200
    assert popen.call_args.args[0] == ["powershell.exe", "-NoExit"]
    assert popen.call_args.kwargs["cwd"] == str(plain_repo)
    assert popen.call_args.kwargs["shell"] is False


def test_terminal_com_ponto_e_virgula_evita_wt(
    workspace: Path, popen: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(git_service.shutil, "which", lambda _: "C:/wt.exe")

    git_service.open_in_terminal(workspace / "a;b")

    assert popen.call_args.args[0] == ["powershell.exe", "-NoExit"]


def test_acao_em_repo_inexistente_nao_abre_nada(client: TestClient, popen: MagicMock) -> None:
    assert client.post("/api/repos/nada/open-terminal").status_code == 404
    popen.assert_not_called()
