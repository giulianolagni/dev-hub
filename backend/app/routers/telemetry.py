"""Rota de telemetria consolidada."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.config import DevHubConfig, get_config
from app.services.scanner import discover_repos
from app.services.telemetry_service import TelemetrySummary, consolidate_telemetry

router = APIRouter(tags=["telemetry"])


@router.get("/telemetry")
def telemetry(config: Annotated[DevHubConfig, Depends(get_config)]) -> TelemetrySummary:
    """Telemetria de todos os `TELEMETRIA*.md` do workspace."""
    return consolidate_telemetry(discover_repos(config))
