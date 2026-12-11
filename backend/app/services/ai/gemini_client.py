"""Resilient HTTP client for Google Gemini multimodal generation API."""

from __future__ import annotations

import base64
import json
import mimetypes
import re
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
from fastapi import status

from app.core.errors import AppError
from app.core.config import DEFAULT_GEMINI_MODEL, Settings

GEMINI_API_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
_RETRYABLE_STATUS_CODES: frozenset[int] = frozenset({429, 500, 502, 503, 504})
_FENCED_JSON_RE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL | re.IGNORECASE)


class GeminiServiceError(AppError):
    """Base error raised for Gemini API configuration or execution failures."""


class GeminiNotConfiguredError(GeminiServiceError):
    """Raised when Gemini features are invoked without GEMINI_API_KEY."""

    def __init__(
        self,
        detail: str = "LLM is not configured. Contact your administrator to enable analysis.",
    ) -> None:
        super().__init__(
            detail=detail,
            code="GEMINI_NOT_CONFIGURED",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )


class GeminiRateLimitError(GeminiServiceError):
    """Raised when Gemini API rate-limit retries are exhausted."""

    def __init__(self, detail: str = "LLM rate limit exceeded. Please retry shortly.") -> None:
        super().__init__(
            detail=detail,
            code="GEMINI_RATE_LIMITED",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )


@dataclass(frozen=True, slots=True)
class GeminiImageInput:
    """Image bytes and MIME type prepared for Gemini inlineData."""

    data: bytes
    mime_type: str

    @classmethod
    def from_path(cls, image_path: Path) -> GeminiImageInput:
        raw = image_path.read_bytes()
        guessed, _ = mimetypes.guess_type(str(image_path))
        mime_type = guessed if guessed in {"image/png", "image/jpeg", "image/webp"} else "image/png"
        return cls(data=raw, mime_type=mime_type)


def _strip_json_fences(raw_text: str) -> str:
    match = _FENCED_JSON_RE.match(raw_text)
    if match:
        return match.group(1).strip()
    return raw_text.strip()


def _parse_retry_after(header_val: str | None) -> float | None:
    if not header_val:
        return None
    try:
        seconds = float(header_val.strip())
    except ValueError:
        return None
    return max(0.0, min(seconds, 30.0))


def _extract_error_message(response: httpx.Response) -> str:
    try:
        payload = response.json()
        err = payload.get("error")
        if isinstance(err, dict) and err.get("message"):
            return str(err["message"])
    except Exception:
        pass
    return f"Gemini API returned HTTP {response.status_code}."


class GeminiClient:
    """Thin httpx-based Gemini REST client with retry/backoff and JSON parsing."""

    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_GEMINI_MODEL,
        timeout_seconds: float = 60.0,
        max_retries: int = 3,
        base_url: str = GEMINI_API_BASE_URL,
        transport: httpx.BaseTransport | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.api_key = api_key.strip()
        self.model = model.strip() or DEFAULT_GEMINI_MODEL
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.base_url = base_url.rstrip("/")
        self._transport = transport
        self._sleep = sleep_fn

    @classmethod
    def from_settings(cls, settings: Settings) -> GeminiClient:
        """Instantiate a GeminiClient from application settings or raise if unconfigured."""
        if not settings.gemini_configured:
            raise GeminiNotConfiguredError()
        return cls(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            timeout_seconds=settings.gemini_timeout_seconds,
            max_retries=settings.gemini_max_retries,
        )

    def _endpoint_url(self) -> str:
        model_name = self.model.removeprefix("models/")
        return f"{self.base_url}/models/{model_name}:generateContent"

    def generate_json(
        self,
        prompt: str,
        images: Sequence[GeminiImageInput] = (),
        *,
        temperature: float = 0.1,
    ) -> dict[str, Any]:
        """Send a multimodal prompt to Gemini and parse a JSON object response."""
        if not self.api_key:
            raise GeminiNotConfiguredError()

        request_body, headers = self._build_request(prompt, images, temperature)
        return self._send_request(request_body, headers)

    def _build_request(
        self, prompt: str, images: Sequence[GeminiImageInput], temperature: float
    ) -> tuple[dict[str, Any], dict[str, str]]:
        parts: list[dict[str, Any]] = [{"text": prompt}]
        for img in images:
            parts.append(
                {
                    "inlineData": {
                        "mimeType": img.mime_type,
                        "data": base64.b64encode(img.data).decode("ascii"),
                    }
                }
            )

        request_body = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "temperature": temperature,
                "responseMimeType": "application/json",
            },
        }
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self.api_key,
        }
        return request_body, headers

    def _error_message(self, response: httpx.Response) -> str:
        return _extract_error_message(response).replace(self.api_key, "[REDACTED]")

    def _send_request(
        self, request_body: dict[str, Any], headers: dict[str, str]
    ) -> dict[str, Any]:
        last_exc: Exception | None = None
        url = self._endpoint_url()

        with httpx.Client(timeout=self.timeout_seconds, transport=self._transport) as client:
            for attempt in range(self.max_retries + 1):
                try:
                    response = client.post(url, headers=headers, json=request_body)
                except httpx.HTTPError as exc:
                    last_exc = exc
                    if attempt < self.max_retries:
                        self._sleep(min(2.0**attempt, 8.0))
                        continue
                    raise GeminiServiceError(
                        "Failed to reach the LLM service. Please retry shortly.",
                        code="GEMINI_CONNECTION_ERROR",
                        status_code=status.HTTP_502_BAD_GATEWAY,
                    ) from exc

                if response.status_code == 200:
                    return self._decode_response_json(response)

                err_msg = self._error_message(response)
                if response.status_code in _RETRYABLE_STATUS_CODES and attempt < self.max_retries:
                    delay = _parse_retry_after(response.headers.get("Retry-After"))
                    if delay is None:
                        delay = min(1.5 * (2**attempt), 12.0)
                    self._sleep(delay)
                    continue

                if response.status_code == 429:
                    raise GeminiRateLimitError(err_msg)
                if response.status_code in {401, 403}:
                    raise GeminiServiceError(
                        "LLM authentication failed. Contact your administrator.",
                        code="GEMINI_AUTH_ERROR",
                        status_code=status.HTTP_502_BAD_GATEWAY,
                    )
                raise GeminiServiceError(
                    err_msg,
                    code="GEMINI_API_ERROR",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                )

        raise GeminiServiceError(
            "LLM request failed. Please retry shortly.",
            code="GEMINI_API_ERROR",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )

    @staticmethod
    def _decode_response_json(response: httpx.Response) -> dict[str, Any]:
        payload = response.json()
        candidates = payload.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            raise GeminiServiceError(
                "Gemini API returned no candidates.",
                code="GEMINI_EMPTY_RESPONSE",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )

        content = candidates[0].get("content", {})
        parts = content.get("parts", [])
        text_chunks = [
            str(part.get("text", ""))
            for part in parts
            if isinstance(part, dict) and part.get("text")
        ]
        raw_text = _strip_json_fences("\n".join(text_chunks))
        if not raw_text:
            raise GeminiServiceError(
                "Gemini API returned an empty response payload.",
                code="GEMINI_EMPTY_RESPONSE",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )

        try:
            parsed = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise GeminiServiceError(
                "Gemini API returned malformed JSON output.",
                code="GEMINI_INVALID_JSON",
                status_code=status.HTTP_502_BAD_GATEWAY,
            ) from exc

        if not isinstance(parsed, dict):
            raise GeminiServiceError(
                "Gemini API returned unexpected JSON structure (expected object).",
                code="GEMINI_INVALID_JSON",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )
        return parsed
