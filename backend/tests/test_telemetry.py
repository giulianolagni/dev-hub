from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.services.telemetry_service import parse_cost, parse_int, parse_telemetry
from tests.helpers import make_repo, write

# Cópia do formato real de TELEMETRIA_DEV.md (linhas longas preservadas).
DEV_FORMAT = """# Telemetria

| Fase | Modelo / Effort | Turnos | Tokens (in / out / cache create / cache read) | Custo USD | Tempo | Commit |
| --- | --- | ---: | --- | ---: | ---: | --- |
| Fase 0 — Bootstrap | sonnet / high | 27 | 24 / 11.205 / 40.297 / 504.372 | $0.7534 | 2m54s | `8a705fc` |

## Resumo acumulado

- **Custo total:** $0.7534
"""  # noqa: E501

SPLIT_COLUMNS = """
| **Etapa** | Model | Esforço | Turns | Tokens | Cost | Duração | Hash |
|:---|---|---|---|---|---|---|---|
| **1** | opus | medium | 1.200 | 10k | US$ 1,20 | 1h | abc |
| Totalização | opus | low | 3 | - | **~$0.30** | - | - |
| **Total** | | | 1.203 | | $1.50 | | |
| Subtotal | | | 1 | | $9 | | |
| Acumulado | | | 1 | | $9 | | |

| Modelo | Turnos | Custo |
|---|---|---|
| opus | 1203 | $1.50 |
"""


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("$0.7534", 0.7534),
        ("US$ 1,20", 1.2),
        ("**$0.45**", 0.45),
        ("~$0.30", 0.3),
        ("0.50 USD", 0.5),
        ("$1.234,56", 1234.56),
        ("$1,234.56", 1234.56),
        ("R$ 5,00", None),
        ("—", None),
    ],
)
def test_parse_cost(text: str, expected: float | None) -> None:
    assert parse_cost(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"), [("27", 27), ("1.200", 1200), ("1,200", 1200), ("~30", 30), ("?", None)]
)
def test_parse_int(text: str, expected: int | None) -> None:
    assert parse_int(text) == expected


def test_formato_telemetria_dev() -> None:
    (entry,) = parse_telemetry(DEV_FORMAT, "devhub", "TELEMETRIA_DEV.md")

    assert entry.phase == "Fase 0 — Bootstrap"
    assert (entry.model, entry.effort, entry.turns) == ("sonnet", "high", 27)
    assert entry.tokens_raw == "24 / 11.205 / 40.297 / 504.372"
    assert entry.cost_usd == 0.7534
    assert (entry.duration_raw, entry.commit) == ("2m54s", "8a705fc")


def test_colunas_separadas_totais_e_resumo() -> None:
    first, second = parse_telemetry(SPLIT_COLUMNS, "r", "f.md")

    assert (first.phase, first.model, first.effort) == ("1", "opus", "medium")
    assert (first.turns, first.cost_usd, first.commit) == (1200, 1.2, "abc")
    assert (second.phase, second.cost_usd, second.tokens_raw) == ("Totalização", 0.3, None)


def test_tabela_so_por_modelo_e_aceita() -> None:
    content = "Modelo (Effort) | Custo\n---|---\nhaiku (low) | 0,10\n"

    (entry,) = parse_telemetry(content, "r", "f.md")

    assert (entry.model, entry.cost_usd) == ("haiku", 0.1)


@pytest.mark.parametrize(
    "content",
    [
        "",
        "# Só texto livre\n\n- Custo: $5\n| solto |\n",
        "| Métrica | Valor |\n|---|---|\n| x | 1 |\n",
        "```\n| Fase | Custo |\n|---|---|\n| exemplo | $9 |\n```\n",
        "| Fase | Custo |\n|---|---|\n",
        "|||\n|---|\n|",
    ],
)
def test_conteudo_sem_tabela_util(content: str) -> None:
    assert parse_telemetry(content, "r", "f.md") == []


def test_consolidacao_via_api(workspace: Path, client: TestClient) -> None:
    first = make_repo(workspace, "alfa", with_commit=False)
    second = make_repo(workspace, "beta", with_commit=False)
    third = make_repo(workspace, "gama", with_commit=False)
    write(first / "TELEMETRIA_DEV.md", DEV_FORMAT)
    write(second / "telemetria-extra.MD", SPLIT_COLUMNS)
    write(third / "TELEMETRIA.md", "texto livre")
    write(third / "docs" / "TELEMETRIA.md", DEV_FORMAT)  # fora da raiz

    response = client.get("/api/telemetry")

    assert response.status_code == 200
    body = response.json()
    assert body["totalCostUsd"] == pytest.approx(2.2534)
    assert body["totalTurns"] == 1230
    assert body["totalEntries"] == 3
    assert body["reposWithTelemetry"] == 2
    assert [item["repo"] for item in body["byProject"]] == ["beta", "alfa"]
    assert [item["model"] for item in body["byModel"]] == ["opus", "sonnet"]
    assert body["byModel"][0] == {"model": "opus", "costUsd": 1.5, "turns": 1203, "entries": 2}
    assert set(body["entries"][0]) == {
        "repo",
        "file",
        "phase",
        "model",
        "effort",
        "turns",
        "tokensRaw",
        "costUsd",
        "durationRaw",
        "commit",
    }
