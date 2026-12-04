"""Tests for the hardened LLM provider layer (instruction 12/14).

Real-mode provider behavior is tested against a mock HTTP transport (no real
API key or paid calls). Mock mode is verified to be explicitly labelled and
real-mode init never silently falls back.
"""

from __future__ import annotations

import json

import httpx
import pytest

from app.core.config import Settings
from app.providers.base import (
    ProviderOutputError, parse_json_object, validate_structured_output,
)
from app.providers.factory import build_provider
from app.providers.openai_compatible import OpenAICompatibleProvider, ProviderError
from app.providers.scripted import ScriptedProvider


def test_parse_json_object_strips_fences():
    assert parse_json_object('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json_object("not json") is None
    assert parse_json_object("[1,2]") is None  # only objects


def test_structured_output_schema_validation():
    schema = {
        "type": "object",
        "required": ["action"],
        "properties": {"action": {"type": "string"}},
    }
    assert validate_structured_output({"action": "go"}, schema) == {"action": "go"}
    with pytest.raises(ProviderOutputError):
        validate_structured_output({"wrong": 1}, schema)
    with pytest.raises(ProviderOutputError):
        validate_structured_output("a string", schema)


def test_mock_provider_labelled_and_streams():
    p = ScriptedProvider()
    assert p.provider_mode == "mock"
    assert p.capabilities.is_mock is True

    import asyncio

    async def run():
        r = await p.generate("sys", "user", response_schema={"type": "object"})
        assert r.provider_mode == "mock"
        assert r.token_estimated is True
        chunks = [c async for c in p.stream("sys", "user")]
        assert "".join(chunks) == r.content

    asyncio.run(run())


def test_factory_never_silently_falls_back():
    s = Settings(llm_provider="openai_compatible", llm_api_key=None,
                 llm_base_url="http://localhost")
    with pytest.raises(RuntimeError, match="silently fall back"):
        build_provider(s)


def test_factory_local_llm_mode():
    s = Settings(llm_provider="local_llm", llm_api_key=None,
                 llm_base_url="http://localhost:11434/v1")
    p = build_provider(s)
    assert p.provider_mode == "local_llm"


def test_openai_provider_tool_calls_and_tokens():
    """Real provider parses function calls + usage from a mocked HTTP response."""
    s = Settings(llm_provider="openai_compatible", llm_api_key="test-key",
                 llm_base_url="http://api.test/v1", llm_model="test-model")
    body = {
        "model": "test-model",
        "choices": [{
            "message": {
                "content": "",
                "tool_calls": [{
                    "id": "call_1",
                    "type": "function",
                    "function": {
                        "name": "retrieve_code_chunks",
                        "arguments": '{"query": "foo", "top_k": 5}',
                    },
                }],
            },
            "finish_reason": "tool_calls",
        }],
        "usage": {"prompt_tokens": 10, "completion_tokens": 4},
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer test-key"
        assert json.loads(request.content)["tools"] is not None
        return httpx.Response(200, json=body)

    transport = httpx.MockTransport(handler)

    import asyncio

    async def run():
        p = OpenAICompatibleProvider(s)
        await p._client.aclose()
        p._client = httpx.AsyncClient(
            base_url=s.llm_base_url, transport=transport,
            headers={"Authorization": "Bearer test-key",
                     "Content-Type": "application/json"},
        )
        r = await p.generate(
            "sys", "user", tools=[{"type": "function", "function": {"name": "x"}}]
        )
        assert r.provider_mode == "remote_llm"
        assert r.tool_calls[0].name == "retrieve_code_chunks"
        assert r.tool_calls[0].arguments["top_k"] == 5
        assert r.input_tokens == 10 and r.output_tokens == 4
        assert r.token_estimated is False
        await p.aclose()

    asyncio.run(run())


def test_openai_provider_error_classification():
    s = Settings(llm_provider="openai_compatible", llm_api_key="k",
                 llm_base_url="http://api.test/v1")
    import asyncio

    async def run():
        for status, category in [(401, "auth"), (403, "auth"), (429, "rate_limit"),
                                 (500, "server")]:
            def handler(request, status=status):
                return httpx.Response(status, text="err")

            p = OpenAICompatibleProvider(s)
            await p._client.aclose()
            p._client = httpx.AsyncClient(
                base_url=s.llm_base_url, transport=httpx.MockTransport(handler)
            )
            with pytest.raises(ProviderError) as ei:
                await p.generate("sys", "user")
            assert ei.value.category == category
            await p.aclose()

    asyncio.run(run())
