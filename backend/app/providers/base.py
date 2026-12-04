"""Provider-agnostic LLM interface.

Providers must NOT be assumed to share tool-calling / structured-output support.
Capabilities are declared explicitly. Token usage may be estimated and is
flagged when not reported by the provider.

Every provider declares a ``provider_mode``: mock | remote_llm | local_llm.
This label is surfaced in health/reports so a mock run is never mistaken for a
real-model result. There is no silent fallback: a failed real provider raises.
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, AsyncIterator

from jsonschema import ValidationError as SchemaValidationError
from jsonschema import validate as schema_validate


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class LLMResponse:
    content: str
    parsed: dict[str, Any] | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    token_estimated: bool = False
    model: str = ""
    provider: str = ""
    provider_mode: str = "mock"
    tool_calls: list[ToolCall] = field(default_factory=list)
    finish_reason: str = ""
    schema_valid: bool | None = None  # True/False when a schema was checked

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


@dataclass
class ProviderCapabilities:
    supports_function_calling: bool = False
    supports_structured_output: bool = False
    supports_streaming: bool = False
    reports_token_usage: bool = False
    is_mock: bool = False


class ProviderOutputError(Exception):
    """Raised when a provider output fails schema/JSON validation."""


def validate_structured_output(parsed: Any, schema: dict[str, Any] | None) -> Any:
    """Validate parsed JSON against a JSON Schema. Returns parsed on success.

    Raises ProviderOutputError on mismatch so callers can classify the failure
    instead of silently consuming malformed structured output.
    """
    if schema is None:
        return parsed
    if not isinstance(parsed, (dict, list)):
        raise ProviderOutputError("structured output is not a JSON object/array")
    try:
        schema_validate(instance=parsed, schema=schema)
    except SchemaValidationError as exc:
        raise ProviderOutputError(f"schema validation failed: {exc.message}") from exc
    return parsed


def parse_json_object(content: str) -> dict[str, Any] | None:
    """Best-effort JSON object parse with fenced-codeblock stripping."""
    text = content.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


class LLMProvider(ABC):
    capabilities: ProviderCapabilities = ProviderCapabilities()
    provider_mode: str = "mock"

    @abstractmethod
    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict[str, Any] | None = None,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.0,
    ) -> LLMResponse: ...

    async def stream(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict[str, Any] | None = None,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.0,
    ) -> AsyncIterator[str]:
        """Yield content deltas. Providers without streaming raise on iteration."""
        raise NotImplementedError(f"{self.name()} does not support streaming")
        yield ""  # pragma: no cover - makes this an async generator for typing

    def name(self) -> str:
        return self.__class__.__name__
