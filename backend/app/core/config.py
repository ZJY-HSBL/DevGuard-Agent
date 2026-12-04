"""Central application configuration.

All secrets are read from environment variables. Nothing sensitive is hardcoded
or persisted in the database in plaintext.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment / .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Project ---
    app_name: str = "DevGuard-Agent"
    environment: Literal["dev", "test", "prod"] = "dev"
    debug: bool = False

    # --- Storage ---
    data_dir: Path = Field(default=Path("data"))
    database_url: str = "sqlite+aiosqlite:///./data/devguard.db"
    # Persistent LangGraph checkpoint store (enables service-restart recovery).
    checkpoint_persistent: bool = True
    checkpoint_db: str | None = None  # defaults to <data_dir>/checkpoints.sqlite

    # --- LLM Provider (secrets from env only) ---
    llm_provider: Literal["openai_compatible", "scripted", "local_llm"] = "scripted"
    llm_base_url: str | None = None
    llm_model: str = "gpt-4o-mini"
    llm_api_key: str | None = Field(default=None, repr=False)
    llm_timeout_seconds: int = 60
    llm_max_retries: int = 2

    # --- Agent execution budget ---
    max_agent_steps: int = 40
    max_tool_calls: int = 60
    max_patch_attempts: int = 5
    max_same_failure_repeats: int = 2
    tool_timeout_seconds: int = 120
    task_timeout_seconds: int = 900
    token_budget: int | None = None

    # --- Background task execution ---
    max_concurrent_tasks: int = 2  # bounded single-node worker pool

    # --- Retrieval ---
    retrieval_top_k: int = 8
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_enabled: bool = False  # degraded to keyword-only when false

    # --- Sandbox ---
    sandbox_image: str = "devguard-test-runtime:0.1.0"
    sandbox_enabled: bool = True
    sandbox_network: str = "none"
    sandbox_cpu_limit: float = 1.0
    sandbox_memory_limit: str = "512m"
    sandbox_pids_limit: int = 128

    @field_validator("data_dir", mode="before")
    @classmethod
    def _expand_path(cls, value: str | Path) -> Path:
        return Path(os.path.expandvars(str(value))).expanduser()

    @property
    def is_mock_mode(self) -> bool:
        """True only for the scripted provider or a remote provider w/o a key.

        local_llm points at a user-run service (base_url) and is a real mode
        even without an API key.
        """
        if self.llm_provider == "scripted":
            return True
        if self.llm_provider == "local_llm":
            return not self.llm_base_url
        return not self.llm_api_key

    @property
    def provider_mode(self) -> str:
        if self.llm_provider == "scripted":
            return "mock"
        return "local_llm" if self.llm_provider == "local_llm" else "remote_llm"

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()
