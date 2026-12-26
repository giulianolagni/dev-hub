"""Configuração do Dev Hub, lida de `devhub.config.json`."""

import json
import os
import tempfile
from pathlib import Path

from pydantic import Field, PrivateAttr, ValidationError

from app.schemas import CamelModel

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = PROJECT_ROOT / "devhub.config.json"
WORKSPACE_ENV_VAR = "DEVHUB_WORKSPACE"


class ConfigError(Exception):
    """O arquivo de configuração existe, mas não pode ser lido ou é inválido."""


def _default_workspace_root() -> str:
    return str(Path(__file__).resolve().parents[3])


class DevHubConfig(CamelModel):
    """Configuração completa do Dev Hub."""

    workspace_root: str = Field(default_factory=_default_workspace_root, min_length=1)
    ignore_dirs: list[str] = Field(
        default_factory=lambda: [".git", "node_modules", ".venv", "__pycache__"]
    )
    release_repo_map: dict[str, str] = Field(
        default_factory=lambda: {
            "charruamotors-pro": "charruamotors-releases",
            "Concord": "Concord-Releases",
        }
    )
    remote_only_repos: list[str] = Field(
        default_factory=lambda: ["charruamotors-releases", "Concord-Releases"]
    )
    ollama_url: str = "http://127.0.0.1:11434"
    default_ollama_model: str = "gemma4:12b"
    github_cache_ttl_seconds: int = Field(default=300, ge=10, le=86400)

    # Valor de `workspaceRoot` anterior ao override por variável de ambiente.
    _file_workspace_root: str | None = PrivateAttr(default=None)

    @property
    def workspace_path(self) -> Path:
        """`workspaceRoot` absoluto; caminhos relativos partem da raiz do projeto."""
        return (PROJECT_ROOT / self.workspace_root).resolve()


def _env_workspace() -> str | None:
    return os.environ.get(WORKSPACE_ENV_VAR, "").strip() or None


def has_workspace_override() -> bool:
    """Indica se `DEVHUB_WORKSPACE` está sobrescrevendo o `workspaceRoot`."""
    return _env_workspace() is not None


def load_config(config_path: Path | None = None) -> DevHubConfig:
    """Carrega a configuração; usa os padrões se o arquivo não existir."""
    path = config_path or CONFIG_PATH
    try:
        # utf-8-sig: o PowerShell 5.1 grava arquivos com BOM.
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        config = DevHubConfig.model_validate(data)
    except FileNotFoundError:
        config = DevHubConfig()
    except (OSError, ValueError, ValidationError) as error:
        raise ConfigError(f"Configuração inválida em {path.name}: {error}") from error

    override = _env_workspace()
    if override:
        config._file_workspace_root = config.workspace_root
        config.workspace_root = override
    return config


def restore_file_workspace(config: DevHubConfig, config_path: Path | None = None) -> None:
    """Prepara uma configuração recebida pela API para `save_config`.

    Ela não sabe qual era o `workspaceRoot` do arquivo; sem isso, um GET seguido de PUT
    gravaria em disco o valor de `DEVHUB_WORKSPACE`.
    """
    try:
        config._file_workspace_root = load_config(config_path)._file_workspace_root
    except ConfigError:
        config._file_workspace_root = _default_workspace_root() if _env_workspace() else None


def save_config(config: DevHubConfig, config_path: Path | None = None) -> DevHubConfig:
    """Grava a configuração de forma atômica, sem persistir o override de ambiente."""
    path = config_path or CONFIG_PATH
    data = config.model_dump(by_alias=True)
    if config._file_workspace_root is not None and config.workspace_root == _env_workspace():
        data["workspaceRoot"] = config._file_workspace_root

    descriptor, temp_name = tempfile.mkstemp(dir=path.parent, prefix=".devhub-", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        os.replace(temp_name, path)
    finally:
        Path(temp_name).unlink(missing_ok=True)
    return config


def get_config() -> DevHubConfig:
    """Dependência da API: relê a configuração a cada requisição."""
    return load_config()
