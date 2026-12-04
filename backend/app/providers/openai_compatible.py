"""OpenAI-compatible HTTP provider (real LLM, no silent mock fallback).

Supports configurable Base URL / model / API key (env only), request timeout,
bounded retries with classification, function calling, structured JSON output
with JSON-Schema validation, streaming deltas, token accounting, and cooperative
cancellation via asyncio. Never substituted for scripted/mock mode.
"""

from __future__ import annotations

import json
from typing import Any, AsyncIterator

import httpx

from app.core.config import Settings
from app.providers.base import (
    LLMProvider,
    LLMResponse,
    ProviderCapabilities,
    ProviderOutputError,
    ToolCall,
    parse_json_object,
    validate_structured_output,
)


class ProviderError(Exception):
    def __init__(self, category: str, message: str):
        super().__init__(message)
        # auth | rate_limit | server | network | timeout | invalid_response | cancelled
        self.category = category


class OpenAICompatibleProvider(LLMProvider):
    capabilities = ProviderCapabilities(
        supports_function_calling=True,
        supports_structured_output=True,
        supports_streaming=True,
        reports_token_usage=True,
        is_mock=False,
    )
    provider_mode = "remote_llm"

    def __init__(self, settings: Settings, *, local: bool = False):
        self.settings = settings
        if local:
            self.provider_mode = "local_llm"
        if not settings.llm_base_url:
            raise ProviderError("auth", "No base URL configured")
        if not settings.llm_api_key and not local:
            raise ProviderError("auth", "No API key configured")
        headers = {"Content-Type": "application/json"}
        if settings.llm_api_key:
            headers["Authorization"] = f"Bearer {settings.llm_api_key}"
        self._client = httpx.AsyncClient(
            base_url=settings.llm_base_url,
            timeout=settings.llm_timeout_seconds,
            headers=headers,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    def _build_payload(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict[str, Any] | None,
        tools: list[dict[str, Any]] | None,
        temperature: float,
        stream: bool = False,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.settings.llm_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        if response_schema:
            payload["response_format"] = {"type": "json_object"}
        if stream:
            payload["stream"] = True
            payload["stream_options"] = {"include_usage": True}
        return payload

    @staticmethod
    def _classify(status: int) -> str:
        if status in (401, 403):
            return "auth"
        if status == 408:
            return "timeout"
        if status == 429:
            return "rate_limit"
        if status >= 500:
            return "server"
        return "invalid_response"

    def _parse_message(
        self,
        message: dict[str, Any],
        data: dict[str, Any],
        response_schema: dict[str, Any] | None,
    ) -> LLMResponse:
        content = message.get("content") or ""
        parsed: dict[str, Any] | None = None
        schema_valid: bool | None = None
        if response_schema:
            parsed = parse_json_object(content)
            if parsed is None:
                raise ProviderOutputError("model did not return a JSON object")
            validate_structured_output(parsed, response_schema)
            schema_valid = True
        tool_calls = [
            ToolCall(
                id=str(tc.get("id", "")),
                name=str((tc.get("function") or {}).get("name", "")),
                arguments=parse_json_object(
                    (tc.get("function") or {}).get("arguments", "{}")
                ) or {},
            )
            for tc in (message.get("tool_calls") or [])
        ]
        usage = data.get("usage") or {}
        return LLMResponse(
            content=content,
            parsed=parsed,
            input_tokens=int(usage.get("prompt_tokens", 0) or 0),
            output_tokens=int(usage.get("completion_tokens", 0) or 0),
            token_estimated=not bool(usage),
            model=str(data.get("model", self.settings.llm_model)),
            provider="openai_compatible",
            provider_mode=self.provider_mode,
            tool_calls=tool_calls,
            finish_reason=str(message.get("finish_reason", "") or ""),
            schema_valid=schema_valid,
        )

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict[str, Any] | None = None,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.0,
    ) -> LLMResponse:
        payload = self._build_payload(
            system_prompt, user_prompt, response_schema, tools, temperature
        )
        last_error: ProviderError | None = None
        for attempt in range(self.settings.llm_max_retries + 1):
            try:
                resp = await self._client.post("/chat/completions", json=payload)
                if resp.status_code >= 400:
                    category = self._classify(resp.status_code)
                    raise ProviderError(category, f"HTTP {resp.status_code}: {resp.text[:300]}")
                data = resp.json()
                message = (data.get("choices") or [{}])[0].get("message") or {}
                if not data.get("choices"):
                    raise ProviderOutputError("empty choices in response")
                return self._parse_message(message, data, response_schema)
            except ProviderOutputError as exc:
                raise ProviderError("invalid_response", str(exc)) from exc
            except ProviderError as exc:
                last_error = exc
                if exc.category in ("auth", "invalid_response", "rate_limit"):
                    raise
                # server / timeout: bounded retry
            except httpx.TimeoutException as exc:
                last_error = ProviderError("timeout", str(exc))
            except (httpx.HTTPError, KeyError, ValueError, json.JSONDecodeError) as exc:
                raise ProviderError("invalid_response", str(exc)) from exc
        raise last_error or ProviderError("server", "retries exhausted")

    async def stream(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict[str, Any] | None = None,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.0,
    ) -> AsyncIterator[str]:
        """Yield content deltas from an SSE chat-completion stream."""
        payload = self._build_payload(
            system_prompt, user_prompt, response_schema, tools, temperature, stream=True
        )
        try:
            async with self._client.stream(
                "POST", "/chat/completions", json=payload
            ) as resp:
                if resp.status_code >= 400:
                    category = self._classify(resp.status_code)
                    raise ProviderError(category, f"HTTP {resp.status_code}")
                async for line in resp.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    chunk = line[6:].strip()
                    if chunk == "[DONE]":
                        break
                    try:
                        data = json.loads(chunk)
                    except json.JSONDecodeError:
                        continue
                    delta = (data.get("choices") or [{}])[0].get("delta") or {}
                    text = delta.get("content")
                    if text:
                        yield text
        except httpx.TimeoutException as exc:
            raise ProviderError("timeout", str(exc)) from exc
        except httpx.HTTPError as exc:
            raise ProviderError("network", str(exc)) from exc
