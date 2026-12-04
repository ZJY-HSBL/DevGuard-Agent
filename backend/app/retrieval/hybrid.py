"""Hybrid retrieval engine: BM25 + FAISS + RRF fusion with real source citations."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import faiss
import numpy as np
from rank_bm25 import BM25Okapi

from app.core.config import Settings
from app.core.logging import get_logger
from app.retrieval.chunker import CodeChunk
from app.retrieval.embeddings import EmbeddingProvider, LocalHashEmbedding

logger = get_logger("retrieval")


@dataclass
class RetrievalHit:
    chunk: CodeChunk
    score: float
    sources: list[str]  # which retrievers contributed: bm25 / faiss

    def to_dict(self) -> dict[str, Any]:
        return {
            "file_path": self.chunk.file_path,
            "symbol": self.chunk.symbol,
            "start_line": self.chunk.start_line,
            "end_line": self.chunk.end_line,
            "content_hash": self.chunk.content_hash,
            "commit_sha": self.chunk.commit_sha,
            "chunk_type": self.chunk.chunk_type,
            "text": self.chunk.raw_content[:600],
            "score": round(self.score, 5),
            "sources": self.sources,
        }


class HybridRetriever:
    def __init__(self, settings: Settings, embedding: EmbeddingProvider | None = None):
        self.settings = settings
        self.chunks: list[CodeChunk] = []
        self._bm25: BM25Okapi | None = None
        self._index: faiss.Index | None = None
        self._embedding = embedding or LocalHashEmbedding()
        self._hashes: dict[str, str] = {}

    @property
    def mode(self) -> str:
        """Explicitly report current retrieval mode (never hide degradation)."""
        parts = ["bm25"]
        if self._index is not None:
            parts.append("faiss+" + self._embedding.name)
        return "+".join(parts)

    def build(self, chunks: list[CodeChunk]) -> None:
        """Build indexes. Incremental: skip unchanged content hashes."""
        def key(c: CodeChunk) -> str:
            # Multiple chunks per file -> key includes line range.
            return f"{c.file_path}:{c.start_line}"

        new_hashes = {key(c): c.content_hash for c in chunks}
        if new_hashes == self._hashes and self.chunks:
            logger.info("retrieval_index_unchanged", chunks=len(self.chunks))
            return

        # For simplicity rebuild full indexes; hashes identify what changed so
        # callers can persist per-file state. Full rebuild is bounded by project size.
        self.chunks = chunks
        self._hashes = new_hashes

        tokenized = [self._tokenize(c.raw_content) for c in chunks]
        self._bm25 = BM25Okapi(tokenized) if tokenized else None

        if self.settings.embedding_enabled and chunks:
            vectors = self._embedding.embed([c.raw_content for c in chunks])
            self._index = faiss.IndexFlatL2(vectors.shape[1])
            self._index.add(vectors)
            logger.info("retrieval_index_built", chunks=len(chunks), mode=self.mode,
                        semantic=self._embedding.is_semantic)
        else:
            self._index = None
            logger.info("retrieval_index_built", chunks=len(chunks), mode=self.mode,
                        note="embedding disabled; degraded to keyword-only")

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        import re

        return re.findall(r"[a-zA-Z_]\w{1,}", text.lower())

    def _rrf_fuse(self, rankings: list[list[int]], k: int = 60) -> dict[int, float]:
        """Reciprocal Rank Fusion over multiple ranked lists of chunk indices."""
        scores: dict[int, float] = {}
        for ranking in rankings:
            for rank, idx in enumerate(ranking, 1):
                scores[idx] = scores.get(idx, 0.0) + 1.0 / (k + rank)
        return scores

    def search(self, query: str, top_k: int | None = None) -> list[RetrievalHit]:
        if not self.chunks:
            return []
        top_k = top_k or self.settings.retrieval_top_k
        rankings: list[list[int]] = []

        # BM25 ranking
        if self._bm25 is not None:
            scores = self._bm25.get_scores(self._tokenize(query))
            bm25_order = np.argsort(scores)[::-1][: top_k * 3]
            rankings.append([int(i) for i in bm25_order if scores[i] > 0])

        # FAISS ranking
        if self._index is not None:
            qv = self._embedding.embed([query])
            distances, indices = self._index.search(qv, min(top_k * 3, len(self.chunks)))
            rankings.append([int(i) for i in indices[0] if i >= 0])

        if not rankings:
            return []

        fused = self._rrf_fuse(rankings)
        ordered = sorted(fused.items(), key=lambda kv: kv[1], reverse=True)[:top_k]

        hits: list[RetrievalHit] = []
        for idx, score in ordered:
            chunk = self.chunks[idx]
            sources: list[str] = []
            # Attribute sources by membership in top of each list.
            if rankings and idx in rankings[0][: top_k * 3]:
                sources.append("bm25")
            if len(rankings) > 1 and idx in rankings[1][: top_k * 3]:
                sources.append("faiss")
            hits.append(RetrievalHit(chunk=chunk, score=score, sources=sources or ["bm25"]))
        return hits
