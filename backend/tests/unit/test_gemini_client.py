"""Unit tests for Gemini settings and resilient GeminiClient retry/parsing behavior."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from app.core.config import Settings
from app.services.ai.gemini_client import (
    GeminiClient,
    GeminiImageInput,
    GeminiNotConfiguredError,
    GeminiRateLimitError,
)


def test_default_model_supports_new_project_generation() -> None:
    settings = Settings(_env_file=None)
    assert settings.gemini_model == "gemini-3.5-flash-lite"
    assert GeminiClient(api_key="test-only").model == settings.gemini_model
    assert GeminiClient(api_key="test-only", model=" ").model == settings.gemini_model


def test_settings_loads_gemini_configuration(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "DATABASE_URL=sqlite:///./test.db",
                "GEMINI_API_KEY=AQ.sample-test-key-12345",
                "GEMINI_MODEL=gemini-2.5-flash",
                "GEMINI_MAX_RETRIES=4",
            ]
        ),
        encoding="utf-8",
    )
    settings = Settings(_env_file=env_file)
    assert settings.gemini_configured is True
    assert settings.gemini_api_key == "AQ.sample-test-key-12345"
    assert settings.gemini_model == "gemini-2.5-flash"
    assert settings.gemini_max_retries == 4

    empty_settings = Settings(_env_file=None, DATABASE_URL="sqlite:///./test.db", GEMINI_API_KEY="")
    assert empty_settings.gemini_configured is False


def test_gemini_client_raises_when_unconfigured() -> None:
    settings = Settings(_env_file=None, DATABASE_URL="sqlite:///./test.db", GEMINI_API_KEY="   ")
    with pytest.raises(GeminiNotConfiguredError) as exc_info:
        GeminiClient.from_settings(settings)
    assert exc_info.value.status_code == 503
    assert exc_info.value.code == "GEMINI_NOT_CONFIGURED"


def test_gemini_client_retries_on_429_and_parses_fenced_json() -> None:
    attempts: list[dict[str, str]] = []
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append({"key": request.headers.get("x-goog-api-key", ""), "url": str(request.url)})
        if len(attempts) == 1:
            return httpx.Response(
                429,
                headers={"Retry-After": "0.25"},
                json={"error": {"message": "Rate limit exceeded"}},
            )
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": "```json\n{\"ok\": true, \"items\": [1, 2]}\n```"}
                            ]
                        }
                    }
                ]
            },
        )

    client = GeminiClient(
        api_key="AQ.fake-secret-key",
        model="gemini-2.5-flash",
        max_retries=2,
        transport=httpx.MockTransport(handler),
        sleep_fn=sleeps.append,
    )
    result = client.generate_json(
        "Return json",
        images=[GeminiImageInput(data=b"\x89PNG\r\n\x1a\n", mime_type="image/png")],
    )

    assert result == {"ok": True, "items": [1, 2]}
    assert len(attempts) == 2
    assert attempts[0]["key"] == "AQ.fake-secret-key"
    assert "gemini-2.5-flash:generateContent" in attempts[0]["url"]
    assert sleeps == [0.25]


def test_gemini_client_raises_rate_limit_after_exhausting_retries() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429,
            json={"error": {"message": "Quota exhausted"}},
        )

    client = GeminiClient(
        api_key="AQ.fake-secret-key",
        max_retries=1,
        transport=httpx.MockTransport(handler),
        sleep_fn=lambda _s: None,
    )
    with pytest.raises(GeminiRateLimitError) as exc_info:
        client.generate_json(json.dumps({"test": 1}))
    assert exc_info.value.status_code == 429
    assert exc_info.value.code == "GEMINI_RATE_LIMITED"
