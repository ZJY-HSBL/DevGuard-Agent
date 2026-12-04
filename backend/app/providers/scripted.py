"""Scripted / Mock provider for offline, deterministic testing.

This provider NEVER contacts a real model. Every response is deterministic and
the system runs in clearly-labelled mock mode. Results must not be presented as
real Agent algorithm experiment results.
"""

from __future__ import annotations

import json
from typing import Any

from app.providers.base import (
    LLMProvider,
    LLMResponse,
    ProviderCapabilities,
)


class ScriptedProvider(LLMProvider):
    capabilities = ProviderCapabilities(
        supports_function_calling=False,
        supports_structured_output=True,
        supports_streaming=True,  # deterministic streaming for offline demos
        reports_token_usage=False,
        is_mock=True,
    )
    provider_mode = "mock"

    def __init__(self, script: dict[str, str] | None = None):
        # script maps a "prompt tag" to a JSON string response.
        self.script = script or {}

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict[str, Any] | None = None,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.0,
    ) -> LLMResponse:
        content = self._decide(user_prompt, tools)
        parsed = None
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError:
            pass
        # Token usage is estimated and flagged — never presented as real usage.
        est_in = len(system_prompt) // 4 + len(user_prompt) // 4
        est_out = len(content) // 4
        return LLMResponse(
            content=content,
            parsed=parsed,
            input_tokens=est_in,
            output_tokens=est_out,
            token_estimated=True,
            model="scripted-mock",
            provider="scripted",
            provider_mode="mock",
        )

    async def stream(self, system_prompt, user_prompt, response_schema=None,
                     tools=None, temperature=0.0):
        """Yield the deterministic mock content in chunks (clearly labelled mock)."""
        content = self._decide(user_prompt, tools)
        for i in range(0, len(content), 64):
            yield content[i:i + 64]

    def _decide(self, user_prompt: str, tools: list[dict[str, Any]] | None) -> str:
        for tag, response in self.script.items():
            if tag in user_prompt:
                return response

        def decision(action: str, tool: str = "", arguments: dict | None = None,
                     expected: str = "", summary: str = "") -> str:
            return json.dumps({
                "action": action,
                "tool_name": tool,
                "arguments": arguments or {},
                "evidence_refs": [],
                "expected_result": expected,
                "short_decision_summary": summary,
            })

        # Deterministic, state-aware progression for offline demos. This is a
        # scripted mock, NEVER presented as real model reasoning.
        def flag(name: str) -> bool:
            return f"'{name}': True" in user_prompt or f'"{name}": true' in user_prompt.lower()
        has_baseline = flag("has_baseline")
        has_search = flag("has_search")
        import re as _re
        m = _re.search(r"'candidates':\s*(\d+)", user_prompt)
        candidates_count = int(m.group(1)) if m else 0
        has_patch = flag("has_patch")

        if not has_baseline and not flag("baseline_attempted"):
            return decision("execute_tool", "run_baseline_tests",
                            expected="collect baseline test evidence",
                            summary="mock: collect baseline tests first")
        if not has_search:
            return decision("execute_tool", "retrieve_code_chunks",
                            {"query": "def function return", "top_k": 5},
                            expected="gather real code hits with line numbers via hybrid retrieval",
                            summary="mock: gather source evidence before localizing")
        if candidates_count == 0:
            return decision("localize_fault",
                            expected="rank candidate defect locations from evidence",
                            summary="mock: localize faults from gathered evidence")
        if not has_patch:
            return decision("generate_patch",
                            expected="produce a minimal candidate patch",
                            summary="mock: attempt candidate patch from evidence")
        if has_patch and not has_baseline:
            return decision("finalize_task", summary="mock: test environment unavailable; no repair claim")
        return decision("verify_patch",
                        expected="verify patch against tests deterministically",
                        summary="mock: verify candidate patch")
