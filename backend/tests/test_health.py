import pytest
from fastapi.testclient import TestClient

from app.main import ALLOWED_ORIGINS, app

client = TestClient(app)


def test_health() -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "dev-hub", "version": "0.1.0"}


@pytest.mark.parametrize("origin", ALLOWED_ORIGINS)
def test_cors_permite_origem_local(origin: str) -> None:
    response = client.get("/api/health", headers={"Origin": origin})

    assert response.headers["access-control-allow-origin"] == origin


def test_cors_bloqueia_origem_externa() -> None:
    response = client.get("/api/health", headers={"Origin": "http://exemplo.com"})

    assert "access-control-allow-origin" not in response.headers
