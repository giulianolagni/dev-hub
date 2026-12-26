"""Rotas do Ollama local."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.config import DevHubConfig, get_config
from app.services import ollama_service
from app.services.ollama_service import (
    OllamaPreset,
    OllamaRunRequest,
    OllamaRunResponse,
    OllamaStatus,
    PromptContext,
)

router = APIRouter(prefix="/ollama", tags=["ollama"])
Config = Annotated[DevHubConfig, Depends(get_config)]


async def _context(config: DevHubConfig, request: OllamaRunRequest) -> PromptContext:
    if request.preset == "custom" and not (request.custom_prompt or "").strip():
        raise HTTPException(status_code=422, detail="Informe o prompt livre (customPrompt).")
    return await asyncio.to_thread(ollama_service.build_context, config, request)


@router.get("/status")
async def ollama_status(config: Config) -> OllamaStatus:
    """Estado do Ollama e modelos instalados."""
    return await ollama_service.get_ollama_status(config)


@router.get("/presets")
def ollama_presets() -> list[OllamaPreset]:
    """Presets de prompt disponíveis."""
    return list(ollama_service.PRESETS)


@router.post("/run")
async def ollama_run(request: OllamaRunRequest, config: Config) -> OllamaRunResponse:
    """Gera a resposta completa de uma vez."""
    context = await _context(config, request)
    response, done = await ollama_service.generate(config, request.model, context.prompt)
    return OllamaRunResponse(
        model=request.model,
        preset=request.preset,
        repo_name=request.repo_name,
        response=response,
        context_truncated=context.truncated,
        done=done,
    )


@router.post("/stream")
async def ollama_stream(request: OllamaRunRequest, config: Config) -> StreamingResponse:
    """Gera a resposta em streaming (SSE)."""
    # O contexto é montado antes do stream para que 400/404 virem status HTTP.
    context = await _context(config, request)
    return StreamingResponse(
        ollama_service.stream_events(config, request.model, context),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
