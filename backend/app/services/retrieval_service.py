"""Retrieval service: caches hybrid indexes per repository/commit."""

from __future__ import annotations


from app.core.config import Settings
from app.core.logging import get_logger
from app.retrieval.chunker import chunk_project
from app.retrieval.hybrid import HybridRetriever, RetrievalHit

logger = get_logger("retrieval_service")


class RetrievalService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._cache: dict[str, HybridRetriever] = {}

    def _get(self, repo_path: str, commit: str) -> HybridRetriever:
        key = f"{repo_path}@{commit}"
        if key not in self._cache:
            retriever = HybridRetriever(self.settings)
            chunks = chunk_project(repo_path, key, commit, self.settings)
            retriever.build(chunks)
            self._cache[key] = retriever
        return self._cache[key]

    def search(self, repo_path: str, commit: str, query: str, top_k: int = 8) -> list[RetrievalHit]:
        retriever = self._get(repo_path, commit)
        return retriever.search(query, top_k)

    def mode(self, repo_path: str, commit: str) -> str:
        return self._get(repo_path, commit).mode

    def update_index(self, repo_path: str, commit: str) -> None:
        """Rebuild index after a patch is applied so Agent never reads stale code."""
        key = f"{repo_path}@{commit}"
        self._cache.pop(key, None)
        self._get(repo_path, commit)
        logger.info("retrieval_index_refreshed", repo=repo_path, commit=commit)
