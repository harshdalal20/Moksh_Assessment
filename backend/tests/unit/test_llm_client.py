"""Validate routing, multimodal wire format, retries, and safe LLM failures."""

import base64
import json

import httpx
import pytest

from app.core.config import DEFAULT_LLM_MODEL, Settings
from app.services.ai.gemini_client import GeminiClient, GeminiImageInput, GeminiServiceError
from app.services.ai.llm_client import LlmClient


def test_settings_prefers_new_llm_and_retains_legacy_fallback(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DEEPSEEK_API_KEY=test-only\n"
        f"DEEPSEEK_MODEL={DEFAULT_LLM_MODEL}\n"
        "GEMINI_API_KEY=legacy-test-only\n"
        "LLM_TIMEOUT_SECONDS=25\nLLM_MAX_RETRIES=1\n",
        encoding="utf-8",
    )
    settings = Settings(_env_file=env_file)
    client = LlmClient.from_settings(settings)
    assert isinstance(client, LlmClient)
    assert settings.llm_configured
    assert client.model == DEFAULT_LLM_MODEL
    assert client.timeout_seconds == 25
    assert client.max_retries == 1
    legacy = LlmClient.from_settings(Settings(_env_file=None, GEMINI_API_KEY="legacy-only"))
    assert type(legacy) is GeminiClient


def test_multimodal_request_retries_and_parses_json():
    requests = []
    sleeps = []

    def handler(request):
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(429, headers={"Retry-After": "0.1"}, json={"error": {"message": "busy"}})
        return httpx.Response(200, json={"choices": [{
            "message": {"content": '```json\n{"objects": []}\n```'},
            "finish_reason": "stop",
        }]})

    image = b"test-image-bytes"
    client = LlmClient(
        api_key="test-secret", transport=httpx.MockTransport(handler), sleep_fn=sleeps.append,
    )
    assert client.generate_json("Return JSON", [GeminiImageInput(image, "image/png")]) == {"objects": []}
    assert len(requests) == 2
    assert sleeps == [0.1]
    request = requests[-1]
    assert str(request.url) == "https://api.sandbase.ai/v1/chat/completions"
    assert request.headers["Authorization"] == "Bearer test-secret"
    assert "x-goog-api-key" not in request.headers
    body = json.loads(request.content)
    assert body["model"] == DEFAULT_LLM_MODEL
    assert body["response_format"] == {"type": "json_object"}
    content = body["messages"][0]["content"]
    assert content[0] == {"type": "text", "text": "Return JSON"}
    assert content[1]["image_url"]["url"] == "data:image/png;base64," + base64.b64encode(image).decode()


@pytest.mark.parametrize("status", [400, 401, 402, 403, 404, 429, 500])
def test_errors_do_not_expose_provider_or_credentials(status):
    attempts = []

    def handler(request):
        attempts.append(request)
        return httpx.Response(status, json={"error": {"message": "SandBase DeepSeek rejected test-secret"}})

    client = LlmClient(api_key="test-secret", max_retries=0, transport=httpx.MockTransport(handler))
    with pytest.raises(GeminiServiceError) as error:
        client.generate_json("Return JSON")
    assert "LLM" in error.value.detail
    assert not any(term in error.value.detail for term in ("SandBase", "DeepSeek", "test-secret"))
    assert len(attempts) == 1


@pytest.mark.parametrize("payload", [
    {"choices": []},
    {"choices": [{"message": {"content": "[]"}}]},
    {"choices": [{"message": {"content": "not JSON"}}]},
    {"choices": [{"message": {"content": ""}}]},
    {"choices": [{"message": {"content": "{}"}, "finish_reason": "length"}]},
    [],
])
def test_invalid_responses_raise_application_error(payload):
    client = LlmClient(api_key="test-secret", transport=httpx.MockTransport(
        lambda _: httpx.Response(200, json=payload),
    ))
    with pytest.raises(GeminiServiceError, match="LLM returned an invalid response") as error:
        client.generate_json("Return JSON")
    assert error.value.code == "LLM_INVALID_RESPONSE"
