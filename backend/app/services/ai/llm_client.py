"""OpenAI-compatible multimodal LLM client using the application's private credentials."""

from __future__ import annotations

import base64
import json
import time
from collections.abc import Callable, Sequence
from typing import Any

import httpx

from app.core.config import DEFAULT_LLM_BASE_URL, DEFAULT_LLM_MODEL, Settings
from app.services.ai.gemini_client import (
    GeminiClient,
    GeminiImageInput,
    GeminiNotConfiguredError,
    GeminiServiceError,
    _strip_json_fences,
)


class LlmClient(GeminiClient):
    """Share bounded retries with the legacy client, using Chat Completions on the new API."""

    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_LLM_MODEL,
        timeout_seconds: float = 60.0,
        max_retries: int = 3,
        base_url: str = DEFAULT_LLM_BASE_URL,
        transport: httpx.BaseTransport | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        super().__init__(
            api_key=api_key, model=model.strip() or DEFAULT_LLM_MODEL,
            timeout_seconds=timeout_seconds, max_retries=max_retries,
            base_url=base_url, transport=transport, sleep_fn=sleep_fn,
        )

    @classmethod
    def from_settings(cls, settings: Settings) -> GeminiClient:
        if settings.deepseek_configured:
            return cls(
                api_key=settings.deepseek_api_key,
                model=settings.llm_model,
                base_url=settings.deepseek_base_url,
                timeout_seconds=settings.llm_timeout_seconds,
                max_retries=settings.llm_max_retries,
            )
        if settings.gemini_configured:
            return GeminiClient.from_settings(settings)
        raise GeminiNotConfiguredError()

    def _endpoint_url(self) -> str:
        return f"{self.base_url}/chat/completions"

    def _build_request(
        self, prompt: str, images: Sequence[GeminiImageInput], temperature: float
    ) -> tuple[dict[str, Any], dict[str, str]]:
        content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        for image in images:
            encoded = base64.b64encode(image.data).decode("ascii")
            content.append({
                "type": "image_url",
                "image_url": {"url": f"data:{image.mime_type};base64,{encoded}"},
            })
        return {
            "model": self.model,
            "messages": [{"role": "user", "content": content}],
            "temperature": temperature,
            "response_format": {"type": "json_object"},
            "stream": False,
        }, {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }

    def _error_message(self, response: httpx.Response) -> str:
        # Provider diagnostics can contain credentials and names; never expose them to the UI.
        messages = {
            400: "LLM could not process this request. Contact your administrator.",
            401: "LLM authentication failed. Contact your administrator.",
            402: "LLM usage limit reached. Contact your administrator.",
            403: "LLM access denied. Contact your administrator.",
            404: "LLM is unavailable. Contact your administrator.",
            429: "LLM rate limit exceeded. Please retry shortly.",
        }
        return messages.get(response.status_code, "LLM request failed. Please retry shortly.")

    @staticmethod
    def _decode_response_json(response: httpx.Response) -> dict[str, Any]:
        try:
            payload = response.json()
            choices = payload.get("choices")
            if not isinstance(choices, list) or not choices:
                raise ValueError("Missing choices")
            choice = choices[0]
            if choice.get("finish_reason") == "length":
                raise ValueError("Truncated response")
            content = choice.get("message", {}).get("content")
            if not isinstance(content, str) or not content.strip():
                raise ValueError("Missing response content")
            parsed = json.loads(_strip_json_fences(content))
            if not isinstance(parsed, dict):
                raise ValueError("Expected JSON object")
            return parsed
        except (ValueError, TypeError, AttributeError, IndexError) as exc:
            raise GeminiServiceError(
                "LLM returned an invalid response. Please retry.",
                code="LLM_INVALID_RESPONSE",
                status_code=502,
            ) from exc
