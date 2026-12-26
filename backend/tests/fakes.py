"""Dublês do `gh` e do Ollama."""

import asyncio
import json
import shutil
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from app.services import ollama_service


def release(tag: str, *, draft: bool = False, assets: tuple[str, ...] = ()) -> dict[str, Any]:
    return {
        "tagName": tag,
        "name": f"Versão {tag}",
        "publishedAt": "2026-01-02T03:04:05Z",
        "url": f"https://github.com/o/r/releases/tag/{tag}",
        "isDraft": draft,
        "releaseAssets": {
            "nodes": [
                {"name": asset, "size": 10, "downloadUrl": f"https://exemplo.test/{asset}"}
                for asset in assets
            ]
        },
    }


def repository(
    slug: str,
    *,
    releases: tuple[dict[str, Any], ...] = (),
    tags: tuple[dict[str, Any], ...] = (),
    private: bool = False,
    issues: int = 0,
    prs: int = 0,
) -> dict[str, Any]:
    published = [item for item in releases if not item["isDraft"]]
    return {
        "url": f"https://github.com/{slug}",
        "visibility": "PRIVATE" if private else "PUBLIC",
        "isPrivate": private,
        "issues": {"totalCount": issues},
        "pullRequests": {"totalCount": prs},
        "latestRelease": published[0] if published else None,
        "releases": {"nodes": list(releases)},
        "refs": {"nodes": list(tags)},
    }


class FakeProcess:
    def __init__(self, code: int, stdout: str, stderr: str, delay: float = 0) -> None:
        self.returncode: int | None = None
        self.killed = False
        self._result = (code, stdout.encode(), stderr.encode())
        self._delay = delay

    async def communicate(self) -> tuple[bytes, bytes]:
        await asyncio.sleep(self._delay)
        code, stdout, stderr = self._result
        self.returncode = code
        return stdout, stderr

    def kill(self) -> None:
        self.killed = True

    async def wait(self) -> int:
        self.returncode = -9
        return self.returncode


class FakeGh:
    """Substitui o processo do `gh`, registrando cada chamada."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.login = "eu"
        self.repos: dict[str, dict[str, Any]] = {}
        self.failure: tuple[int, str] | None = None
        self.calls: list[tuple[str, ...]] = []
        self.kwargs: list[dict[str, Any]] = []
        monkeypatch.setattr(asyncio, "create_subprocess_exec", self._spawn)
        monkeypatch.setattr(shutil, "which", lambda name: f"C:/fake/{name}.exe")

    def add(self, slug: str, **options: Any) -> None:
        self.repos[slug] = repository(slug, **options)

    @property
    def queried(self) -> list[str]:
        """Slugs consultados via GraphQL, na ordem das chamadas."""
        return [self._slug(args) for args in self.calls if "graphql" in args]

    @staticmethod
    def _slug(args: tuple[str, ...]) -> str:
        fields = dict(arg.split("=", 1) for arg in args if arg.startswith(("owner=", "name=")))
        return f"{fields['owner']}/{fields['name']}"

    async def _spawn(self, *command: str, **kwargs: Any) -> FakeProcess:
        program, *args = command
        assert program == "gh"
        self.calls.append(tuple(args))
        self.kwargs.append(kwargs)
        if self.failure:
            code, stderr = self.failure
            return FakeProcess(code, "", stderr)
        if "user" in args:
            return FakeProcess(0, f"{self.login}\n", "")
        node = self.repos.get(self._slug(tuple(args)))
        if node is None:
            body = {"data": {"repository": None}, "errors": [{"type": "NOT_FOUND"}]}
            return FakeProcess(1, json.dumps(body), "gh: Could not resolve to a Repository")
        return FakeProcess(0, json.dumps({"data": {"repository": node}}), "")


def mock_ollama(
    monkeypatch: pytest.MonkeyPatch, handler: Callable[[httpx.Request], httpx.Response]
) -> None:
    monkeypatch.setattr(
        ollama_service,
        "build_client",
        lambda timeout: httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
