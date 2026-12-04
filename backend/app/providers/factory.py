"""Provider factory. Explicitly labels mock vs real mode; never silently falls back."""

from __future__ import annotations

from app.core.config import Settings
from app.core.logging import get_logger
from app.providers.base import LLMProvider
from app.providers.openai_compatible import OpenAICompatibleProvider
from app.providers.scripted import ScriptedProvider

logger = get_logger("provider_factory")


def build_provider(settings: Settings) -> LLMProvider:
    """Build the configured provider. Returns a provider exposing provider_mode.

    Modes: mock (scripted), remote_llm (OpenAI-compatible remote API),
    local_llm (user-run local OpenAI-compatible service at base_url).
    A real-mode init failure raises instead of degrading to mock.
    """
    if settings.llm_provider == "scripted":
        logger.warning("using_scripted_provider", reason="explicit scripted provider")
        return ScriptedProvider()
    if settings.is_mock_mode:
        # remote provider selected but no key -> cannot build a real provider.
        logger.error("real_provider_missing_credentials",
                     provider=settings.llm_provider)
        raise RuntimeError(
            f"provider={settings.llm_provider} selected but credentials are missing; "
            "refusing to silently fall back to mock"
        )
    local = settings.llm_provider == "local_llm"
    try:
        provider = OpenAICompatibleProvider(settings, local=local)
    except Exception as exc:
        logger.error("real_provider_init_failed", error=str(exc))
        raise
    logger.info("provider_ready", mode=provider.provider_mode, model=settings.llm_model)
    return provider
