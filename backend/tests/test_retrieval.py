"""Code RAG unit tests."""

from app.core.config import Settings
from app.retrieval.chunker import chunk_python_file
from app.retrieval.embeddings import LocalHashEmbedding
from app.retrieval.hybrid import HybridRetriever

SOURCE = '''
def add(a, b):
    return a + b

class Cache:
    def get(self, key):
        return self._data.get(key)

    def set(self, key, value):
        self._data[key] = value
'''


def test_ast_chunking_preserves_symbols():
    chunks = chunk_python_file(SOURCE, "m.py", "p1", "commit1")
    symbols = {c.symbol for c in chunks}
    assert "add" in symbols
    assert "Cache" in symbols
    assert "Cache.get" in symbols
    assert "Cache.set" in symbols
    # Real line numbers, not fabricated.
    add = next(c for c in chunks if c.symbol == "add")
    assert add.start_line == 2 and add.end_line == 3


def test_chunks_have_real_metadata():
    chunks = chunk_python_file(SOURCE, "m.py", "p1", "commit1")
    for c in chunks:
        assert c.commit_sha == "commit1"
        assert c.file_path == "m.py"
        assert len(c.content_hash) == 64


def test_degraded_mode_labeled():
    s = Settings(retrieval_top_k=3, embedding_enabled=False)
    r = HybridRetriever(s)
    r.build(chunk_python_file(SOURCE, "m.py", "p1", "c1"))
    assert r.mode == "bm25"
    assert "faiss" not in r.mode


def test_hybrid_rrf_fusion():
    s = Settings(retrieval_top_k=3, embedding_enabled=True)
    r = HybridRetriever(s, LocalHashEmbedding(dim=128))
    r.build(chunk_python_file(SOURCE, "m.py", "p1", "c1"))
    assert "faiss" in r.mode
    hits = r.search("Cache get set data", top_k=2)
    assert len(hits) == 2
    assert all(h.sources for h in hits)


def test_incremental_skips_unchanged():
    s = Settings(retrieval_top_k=3, embedding_enabled=False)
    r = HybridRetriever(s)
    chunks = chunk_python_file(SOURCE, "m.py", "p1", "c1")
    r.build(chunks)
    idx_before = id(r.chunks)
    r.build(chunks)  # same content
    assert id(r.chunks) == idx_before  # unchanged -> returned early, same list object
