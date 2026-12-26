import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import PROJECT_ROOT, ConfigError, DevHubConfig, load_config, save_config


def test_defaults_quando_arquivo_nao_existe(tmp_path: Path) -> None:
    config = load_config(tmp_path / "devhub.config.json")

    assert config.workspace_path == PROJECT_ROOT.parent
    assert config.ignore_dirs == [".git", "node_modules", ".venv", "__pycache__"]
    assert config.release_repo_map["Concord"] == "Concord-Releases"
    assert config.remote_only_repos == ["charruamotors-releases", "Concord-Releases"]
    assert config.ollama_url == "http://127.0.0.1:11434"
    assert config.default_ollama_model == "gemma4:12b"
    assert config.github_cache_ttl_seconds == 300


def test_salva_em_camel_case_e_recarrega(tmp_path: Path) -> None:
    path = tmp_path / "devhub.config.json"
    original = DevHubConfig(workspace_root=str(tmp_path), github_cache_ttl_seconds=60)

    save_config(original, path)

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["workspaceRoot"] == str(tmp_path)
    assert data["githubCacheTtlSeconds"] == 60
    assert load_config(path) == original
    assert list(tmp_path.glob("*.tmp")) == []


def test_aceita_bom_e_config_parcial(tmp_path: Path) -> None:
    path = tmp_path / "devhub.config.json"
    path.write_text('{"defaultOllamaModel": "outro"}', encoding="utf-8-sig")

    config = load_config(path)

    assert config.default_ollama_model == "outro"
    assert config.github_cache_ttl_seconds == 300


def test_override_por_ambiente_nao_e_persistido(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "devhub.config.json"
    save_config(DevHubConfig(workspace_root="do-arquivo"), path)
    monkeypatch.setenv("DEVHUB_WORKSPACE", str(tmp_path))

    config = load_config(path)
    save_config(config, path)

    assert config.workspace_path == tmp_path.resolve()
    assert json.loads(path.read_text(encoding="utf-8"))["workspaceRoot"] == "do-arquivo"


def test_override_vazio_e_ignorado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEVHUB_WORKSPACE", "  ")

    assert load_config(tmp_path / "x.json").workspace_path == PROJECT_ROOT.parent


@pytest.mark.parametrize("ttl", [9, 86401])
def test_ttl_fora_dos_limites(ttl: int) -> None:
    with pytest.raises(ValidationError):
        DevHubConfig(github_cache_ttl_seconds=ttl)


@pytest.mark.parametrize("ttl", [10, 86400])
def test_ttl_nos_limites(ttl: int) -> None:
    assert DevHubConfig(github_cache_ttl_seconds=ttl).github_cache_ttl_seconds == ttl


@pytest.mark.parametrize("content", ["{quebrado", '{"githubCacheTtlSeconds": 1}'])
def test_arquivo_invalido_gera_erro_claro(tmp_path: Path, content: str) -> None:
    path = tmp_path / "devhub.config.json"
    path.write_text(content, encoding="utf-8")

    with pytest.raises(ConfigError):
        load_config(path)


def test_exemplo_versionado_e_valido() -> None:
    config = load_config(PROJECT_ROOT / "devhub.config.example.json")

    assert config.workspace_path == PROJECT_ROOT.parent
    assert config.model_copy(update={"workspace_root": ""}) == DevHubConfig().model_copy(
        update={"workspace_root": ""}
    )
