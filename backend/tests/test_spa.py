"""SPA servida pelo FastAPI e sintaxe do launcher do Windows."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from app import main
from app.config import PROJECT_ROOT

INDEX = "<!doctype html><title>Dev Hub de teste</title>"
SCRIPT = "console.log('dev-hub')"
SECRET = "SEGREDO-FORA-DO-DIST"
LAUNCHER = PROJECT_ROOT / "start-devhub.ps1"

client = TestClient(main.app)


@pytest.fixture
def dist(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "dist"
    (path / "assets").mkdir(parents=True)
    (path / "index.html").write_text(INDEX, encoding="utf-8")
    (path / "assets" / "app.js").write_text(SCRIPT, encoding="utf-8")
    (tmp_path / "CLAUDE.md").write_text(SECRET, encoding="utf-8")
    monkeypatch.setattr(main, "FRONTEND_DIST_DIR", path)
    return path


@pytest.mark.parametrize("url", ["/", "/index.html", "/config", "/repositórios", "/a/b/c", "/apis"])
def test_serve_index(dist: Path, url: str) -> None:
    response = client.get(url)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert response.headers["cache-control"] == "no-cache"
    assert response.text == INDEX


def test_serve_asset_como_javascript(dist: Path) -> None:
    response = client.get("/assets/app.js")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/javascript")
    assert response.text == SCRIPT


@pytest.mark.parametrize("url", ["/", "/config", "/assets/app.js"])
def test_head(dist: Path, url: str) -> None:
    response = client.head(url)

    assert response.status_code == 200
    assert response.content == b""


def test_asset_inexistente(dist: Path) -> None:
    assert client.get("/assets/nao-existe.js").status_code == 404


@pytest.mark.parametrize("url", ["/api", "/api/", "/api/nao-existe", "/api/assets/app.js"])
def test_api_inexistente_retorna_json(dist: Path, url: str) -> None:
    response = client.get(url)

    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}


def test_rotas_da_api_nao_mudam(dist: Path) -> None:
    assert client.get("/api/health").json()["service"] == "dev-hub"
    assert client.post("/api/nao-existe").status_code == 404
    assert client.get("/api/github/cache/clear").status_code == 405

    redirect = client.get("/api/telemetry/", follow_redirects=False)
    assert redirect.status_code == 307
    assert redirect.headers["location"].endswith("/api/telemetry")


@pytest.mark.parametrize(
    "url",
    [
        "/../CLAUDE.md",
        "/%2e%2e/CLAUDE.md",
        "/%2e%2e%2fCLAUDE.md",
        "/..%2fCLAUDE.md",
        "/..%5cCLAUDE.md",
        "/assets/%2e%2e/%2e%2e/CLAUDE.md",
        "/%00",
    ],
)
def test_path_traversal_por_http(dist: Path, url: str) -> None:
    response = client.get(url)

    assert response.status_code in {200, 404}
    assert SECRET not in response.text


def test_path_traversal_direto(dist: Path) -> None:
    """Sem a normalização de URL que o cliente HTTP faz antes de enviar."""
    secret = dist.parent / "CLAUDE.md"
    for path in ("../CLAUDE.md", "assets/../../CLAUDE.md", str(secret), secret.as_posix()):
        assert main._find_static_file(path, dist) is None, path


def assert_security_headers(response: Response) -> None:
    for name, value in main.SECURITY_HEADERS.items():
        assert response.headers.get_list(name) == [value], name


def test_cabecalhos_de_seguranca_esperados() -> None:
    assert main.SECURITY_HEADERS == {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
    }


@pytest.mark.parametrize(
    "url", ["/api/health", "/api/nao-existe", "/", "/config", "/assets/app.js", "/assets/x.js"]
)
def test_cabecalhos_de_seguranca(dist: Path, url: str) -> None:
    assert_security_headers(client.get(url))


def test_cabecalhos_de_seguranca_nas_recusas() -> None:
    host = client.get("/api/health", headers={"Host": "exemplo.com"})
    origin = client.post("/api/github/cache/clear", headers={"Origin": "http://exemplo.com"})
    preflight = client.options(
        "/api/health",
        headers={"Origin": main.ALLOWED_ORIGINS[0], "Access-Control-Request-Method": "GET"},
    )

    assert (host.status_code, origin.status_code, preflight.status_code) == (400, 403, 200)
    for response in (host, origin, preflight):
        assert_security_headers(response)


def test_cabecalhos_de_seguranca_no_erro_inesperado(monkeypatch: pytest.MonkeyPatch) -> None:
    def explode(path: str) -> None:
        raise RuntimeError("falha de teste")

    monkeypatch.setattr(main, "spa_response", explode)

    response = TestClient(main.app, raise_server_exceptions=False).get("/")

    assert response.status_code == 500
    assert_security_headers(response)


def test_sem_build(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main, "FRONTEND_DIST_DIR", tmp_path / "sem-build")

    response = client.get("/")

    assert response.status_code == 503
    assert "npm run build" in response.text
    assert client.get("/api/health").status_code == 200


@pytest.mark.skipif(sys.platform != "win32", reason="Requer o Windows PowerShell 5.1")
def test_sintaxe_do_launcher() -> None:
    # Sem BOM, o PowerShell 5.1 lê o arquivo como ANSI e corrompe os acentos.
    assert LAUNCHER.read_bytes().startswith(b"\xef\xbb\xbf")

    command = (
        "$tokens = $null; $errors = $null; "
        "[void][System.Management.Automation.Language.Parser]::ParseFile("
        "$env:DEVHUB_SCRIPT, [ref]$tokens, [ref]$errors); "
        "$errors | ForEach-Object { $_.ToString() }; exit $errors.Count"
    )
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
        env={**os.environ, "DEVHUB_SCRIPT": str(LAUNCHER)},
        capture_output=True,
        text=True,
        shell=False,
        timeout=60,
    )

    assert result.returncode == 0, result.stdout + result.stderr
