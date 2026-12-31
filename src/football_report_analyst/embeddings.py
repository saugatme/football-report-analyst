"""Dense (embedding) retrieval over the chunk corpus.

Vectors are stored as a float32 numpy matrix next to a JSON file that records the chunk
order, the model, and a fingerprint of the corpus. At this corpus size (under 2,000 chunks)
an exact cosine-similarity scan takes milliseconds, so no vector database is needed.
"""
import hashlib
import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .ollama_client import OllamaConfig, embed
from .search import _connect, chunk_filter_sql, chunk_from_row

VECTORS_FILE = "embeddings.npy"
META_FILE = "embeddings_meta.json"


class StaleEmbeddingsError(RuntimeError):
    """The stored embeddings do not match the current corpus or model."""


def _prefixes(model: str) -> tuple[str, str]:
    """nomic-embed-text is trained with task prefixes; other models get none."""
    if "nomic-embed" in model:
        return "search_document: ", "search_query: "
    return "", ""


def corpus_fingerprint(corpus_path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(corpus_path).open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _normalize_rows(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    if np.any(norms == 0):
        raise ValueError("Received an all-zero embedding.")
    return (matrix / norms).astype(np.float32)


def build_embeddings(corpus_path: str | Path, output_dir: str | Path, *, config: OllamaConfig | None = None,
                     batch_size: int = 32, embed_fn=embed, progress=None) -> Path:
    """Embed every chunk's text and write the vectors and metadata atomically."""
    config = config or OllamaConfig()
    corpus_path, output_dir = Path(corpus_path), Path(output_dir)
    chunks = [json.loads(line) for line in corpus_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not chunks:
        raise ValueError("The chunk corpus is empty.")
    document_prefix, query_prefix = _prefixes(config.embed_model)
    vectors = []
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start:start + batch_size]
        vectors.extend(embed_fn([document_prefix + chunk["text"] for chunk in batch], config))
        if progress:
            progress(min(start + batch_size, len(chunks)), len(chunks))
    matrix = _normalize_rows(np.asarray(vectors, dtype=np.float32))
    meta = {"model": config.embed_model, "dimension": int(matrix.shape[1]), "count": len(chunks),
            "corpus_sha256": corpus_fingerprint(corpus_path), "document_prefix": document_prefix,
            "query_prefix": query_prefix, "chunk_ids": [chunk["chunk_id"] for chunk in chunks]}
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, write in ((VECTORS_FILE, lambda path: np.save(path, matrix)),
                        (META_FILE, lambda path: path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8"))):
        descriptor, temporary = tempfile.mkstemp(prefix=".tmp-", suffix=Path(name).suffix, dir=output_dir)
        os.close(descriptor)
        try:
            write(Path(temporary))
            os.replace(temporary, output_dir / name)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
    return output_dir / VECTORS_FILE


@dataclass(frozen=True)
class EmbeddingStore:
    vectors: np.ndarray
    row_of: dict
    model: str
    query_prefix: str


_cache: dict = {}


def load_embeddings(output_dir: str | Path, corpus_path: str | Path, *, config: OllamaConfig | None = None) -> EmbeddingStore:
    """Load stored vectors, refusing ones built from another corpus or with another model."""
    config = config or OllamaConfig()
    output_dir = Path(output_dir)
    vectors_path, meta_path = output_dir / VECTORS_FILE, output_dir / META_FILE
    rebuild = "Rebuild them with: python scripts/run_pipeline.py --build-embeddings"
    if not vectors_path.is_file() or not meta_path.is_file():
        raise StaleEmbeddingsError(f"No embeddings found in {output_dir}. {rebuild}")
    key = (str(vectors_path.resolve()), vectors_path.stat().st_mtime_ns, meta_path.stat().st_mtime_ns)
    if key not in _cache:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        vectors = np.load(vectors_path)
        if vectors.shape != (meta["count"], meta["dimension"]) or len(meta["chunk_ids"]) != meta["count"]:
            raise StaleEmbeddingsError(f"Embedding files are inconsistent. {rebuild}")
        _cache.clear()
        _cache[key] = (meta, vectors)
    meta, vectors = _cache[key]
    if meta["corpus_sha256"] != corpus_fingerprint(corpus_path):
        raise StaleEmbeddingsError(f"The chunk corpus changed after the embeddings were built. {rebuild}")
    if meta["model"] != config.embed_model:
        raise StaleEmbeddingsError(
            f"Embeddings were built with '{meta['model']}' but FRA_EMBED_MODEL is '{config.embed_model}'. {rebuild}")
    return EmbeddingStore(vectors, {chunk_id: row for row, chunk_id in enumerate(meta["chunk_ids"])},
                          meta["model"], meta["query_prefix"])


def dense_search(index_path, store: EmbeddingStore, query: str, top_k: int = 5, *, match_id=None, team=None,
                 group=None, player=None, record_type=None, record_types=None,
                 config: OllamaConfig | None = None, embed_fn=embed) -> list[dict]:
    """Cosine-similarity search with the same filters as BM25 `search`."""
    if not 1 <= top_k <= 50:
        raise ValueError("top_k must be between 1 and 50.")
    if not query.strip():
        return []
    where, arguments = chunk_filter_sql(match_id=match_id, team=team, group=group, player=player,
                                        record_type=record_type, record_types=record_types)
    sql = "SELECT c.* FROM chunks c" + (" WHERE " + " AND ".join(where) if where else "")
    with _connect(index_path) as connection:
        rows = connection.execute(sql, arguments).fetchall()
    if not rows:
        return []
    missing = [row["chunk_id"] for row in rows if row["chunk_id"] not in store.row_of]
    if missing:
        raise StaleEmbeddingsError("The search index has chunks without embeddings. "
                                   "Rebuild them with: python scripts/run_pipeline.py --build-embeddings")
    query_vector = _normalize_rows(np.asarray(embed_fn([store.query_prefix + query], config or OllamaConfig()), dtype=np.float32))[0]
    candidates = store.vectors[[store.row_of[row["chunk_id"]] for row in rows]]
    scores = candidates @ query_vector
    # Stable ordering: highest similarity first, chunk id breaks ties.
    order = sorted(range(len(rows)), key=lambda i: (-float(scores[i]), rows[i]["chunk_id"]))[:top_k]
    return [chunk_from_row(rows[i], float(scores[i])) for i in order]
