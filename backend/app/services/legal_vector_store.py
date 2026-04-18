"""Dedicated FAISS-backed vector store for legal research retrieval."""
from __future__ import annotations

from dataclasses import dataclass
import json
from json import JSONDecodeError
import os
from typing import Dict, List

import numpy as np


LEGAL_INDEX_FILENAME = "legal_research.faiss"
LEGAL_METADATA_FILENAME = "legal_research_metadata.json"


@dataclass
class LegalSearchResult:
    """A retrieved legal corpus chunk and its source metadata."""

    chunk_id: int
    chunk_index: int
    score: float
    text: str
    source_id: str
    law_name: str
    section_label: str
    source_title: str
    citation: str


def rebuild_index(index_directory: str, *, embeddings: List[List[float]], metadata: Dict) -> None:
    """Rebuild the legal research index from scratch."""
    faiss = _get_faiss()
    os.makedirs(index_directory, exist_ok=True)

    vectors = np.array(embeddings, dtype="float32")
    if vectors.size == 0:
        index = faiss.IndexIDMap2(faiss.IndexFlatIP(int(metadata.get("dimension", 768))))
    else:
        if vectors.ndim != 2:
            raise ValueError("Embeddings must be a 2D array.")
        _normalize(vectors)
        metadata["dimension"] = int(vectors.shape[1])
        index = faiss.IndexIDMap2(faiss.IndexFlatIP(int(vectors.shape[1])))
        ids = np.arange(1, len(vectors) + 1, dtype=np.int64)
        index.add_with_ids(vectors, ids)

    _save_store(index_directory, index, metadata)


def search(index_directory: str, *, query_embedding: List[float], top_k: int = 5) -> List[LegalSearchResult]:
    """Search the legal research store for the nearest chunks."""
    index, metadata = _load_store(index_directory)
    chunks = metadata.get("chunks", {})
    if not chunks:
        return []

    vector = np.array([query_embedding], dtype="float32")
    _normalize(vector)
    search_k = min(top_k, len(chunks))
    distances, ids = index.search(vector, search_k)

    results = []
    for score, chunk_id in zip(distances[0], ids[0]):
        if int(chunk_id) == -1:
            continue
        chunk_meta = chunks.get(str(int(chunk_id)))
        if not chunk_meta:
            continue
        results.append(
            LegalSearchResult(
                chunk_id=int(chunk_id),
                chunk_index=int(chunk_meta["chunk_index"]),
                score=float(score),
                text=chunk_meta["text"],
                source_id=chunk_meta["source_id"],
                law_name=chunk_meta["law_name"],
                section_label=chunk_meta["section_label"],
                source_title=chunk_meta["source_title"],
                citation=chunk_meta["citation"],
            )
        )

    return results


def metadata_exists(index_directory: str) -> bool:
    """Return True when the legal metadata file exists."""
    return os.path.exists(os.path.join(index_directory, LEGAL_METADATA_FILENAME))


def _load_store(index_directory: str):
    """Load the legal research FAISS index and metadata."""
    faiss = _get_faiss()
    os.makedirs(index_directory, exist_ok=True)
    index_path = os.path.join(index_directory, LEGAL_INDEX_FILENAME)
    metadata_path = os.path.join(index_directory, LEGAL_METADATA_FILENAME)

    if os.path.exists(index_path):
        index = faiss.read_index(index_path)
    else:
        index = faiss.IndexIDMap2(faiss.IndexFlatIP(768))

    if os.path.exists(metadata_path):
        try:
            with open(metadata_path, "r", encoding="utf-8") as handle:
                metadata = json.load(handle)
        except JSONDecodeError:
            metadata = {"dimension": 768, "chunks": {}, "sources": {}, "ingested_at": None}
    else:
        metadata = {"dimension": 768, "chunks": {}, "sources": {}, "ingested_at": None}

    return index, metadata


def _save_store(index_directory: str, index, metadata: Dict) -> None:
    """Persist the legal research FAISS index and metadata."""
    faiss = _get_faiss()
    index_path = os.path.join(index_directory, LEGAL_INDEX_FILENAME)
    metadata_path = os.path.join(index_directory, LEGAL_METADATA_FILENAME)

    faiss.write_index(index, index_path)
    temp_path = metadata_path + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as handle:
        json.dump(metadata, handle, ensure_ascii=True, indent=2)
    os.replace(temp_path, metadata_path)


def _normalize(vectors: np.ndarray) -> None:
    """Normalize vectors in-place so cosine similarity can use IndexFlatIP."""
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms[norms == 0] = 1
    vectors /= norms


def _get_faiss():
    """Import FAISS lazily to keep startup failures informative."""
    try:
        import faiss
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "FAISS is not installed in the active Python environment. "
            "Install dependencies from backend/requirements.txt to enable legal research retrieval."
        ) from exc
    return faiss
