"""Input schemas for agent tools (structured validation)."""

from __future__ import annotations


from pydantic import BaseModel, Field, field_validator


class ListTreeInput(BaseModel):
    repo_path: str
    max_depth: int = Field(default=4, ge=1, le=20)


class ReadFileInput(BaseModel):
    repo_path: str
    relative_path: str


class SearchCodeInput(BaseModel):
    repo_path: str
    query: str = Field(min_length=1)
    top_k: int = Field(default=8, ge=1, le=50)


class InspectSymbolsInput(BaseModel):
    repo_path: str
    relative_path: str


class RunTestsInput(BaseModel):
    repo_path: str
    pytest_args: list[str] = Field(default_factory=list)
    phase: str = Field(default="baseline", pattern="^(baseline|targeted|regression)$")

    @field_validator("pytest_args")
    @classmethod
    def _safe_args(cls, v: list[str]) -> list[str]:
        # Never allow arbitrary shell; only pytest-style selectors/flags.
        banned = (";", "|", "&", "`", "$(", ">", "<", "&&", "||")
        for arg in v:
            if any(b in arg for b in banned):
                raise ValueError(f"Unsafe pytest argument: {arg!r}")
        return v[:20]


class AnalyzeFailureInput(BaseModel):
    failure_signatures: list[str] = Field(default_factory=list)
    max_results: int = Field(default=5, ge=1, le=20)


class RetrieveContextInput(BaseModel):
    repo_path: str
    query: str = Field(min_length=1)
    top_k: int = Field(default=8, ge=1, le=50)
    commit: str = Field(default="HEAD")


class SummarizeInput(BaseModel):
    task_id: str
    include_patches: bool = True
