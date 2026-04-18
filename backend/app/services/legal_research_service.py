"""Services for legal corpus ingestion and retrieval-augmented research."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
import os
from typing import Dict, List

import fitz
from flask import current_app

from .gemini_client import GeminiClientError, embed_texts, generate_text
from .legal_vector_store import LegalSearchResult, metadata_exists, rebuild_index, search


SEED_CORPUS_FILENAME = "legal_seed_corpus.json"


@dataclass
class LegalCorpusChunk:
    """Represents one indexed chunk from a legal source."""

    source_id: str
    source_title: str
    law_name: str
    section_label: str
    citation: str
    text: str
    chunk_index: int


@dataclass
class LegalResearchResponse:
    """Returned to the route after retrieval and answer generation."""

    answer: str
    sources: List[LegalSearchResult]
    corpus_ready: bool
    corpus_documents: int


def run_legal_research(query: str) -> LegalResearchResponse:
    """Ensure the corpus is indexed, retrieve relevant sections, and generate an answer."""
    index_directory = _legal_index_directory()
    stats = ensure_legal_corpus_index()

    query_embedding = embed_texts(
        [query],
        task_type="RETRIEVAL_QUERY",
        output_dimensionality=768,
    )[0]
    sources = search(index_directory, query_embedding=query_embedding, top_k=5)
    if not sources:
        raise GeminiClientError("The legal corpus index is empty. Add legal PDFs or seed corpus entries first.")

    answer = _generate_research_answer(query, sources)
    return LegalResearchResponse(
        answer=answer,
        sources=sources,
        corpus_ready=True,
        corpus_documents=stats["document_count"],
    )


def ensure_legal_corpus_index(force_rebuild: bool = False) -> Dict[str, int]:
    """Build the legal corpus index when it does not already exist."""
    index_directory = _legal_index_directory()
    if metadata_exists(index_directory) and not force_rebuild:
        metadata = _load_metadata(index_directory)
        return {"document_count": len(metadata.get("sources", {})), "chunk_count": len(metadata.get("chunks", {}))}

    chunks = _load_corpus_chunks()
    if not chunks:
        raise GeminiClientError(
            "No legal corpus sources were found. Add PDFs under backend/data/law_documents or keep the bundled seed corpus."
        )

    embeddings = embed_texts(
        [chunk.text for chunk in chunks],
        task_type="RETRIEVAL_DOCUMENT",
        titles=[chunk.source_title for chunk in chunks],
        output_dimensionality=768,
    )

    metadata = {
        "dimension": 768,
        "ingested_at": datetime.utcnow().isoformat(),
        "sources": {},
        "chunks": {},
    }
    for chunk_id, chunk in enumerate(chunks, start=1):
        metadata["sources"].setdefault(
            chunk.source_id,
            {
                "source_id": chunk.source_id,
                "source_title": chunk.source_title,
                "law_name": chunk.law_name,
                "section_label": chunk.section_label,
                "citation": chunk.citation,
            },
        )
        metadata["chunks"][str(chunk_id)] = {
            "source_id": chunk.source_id,
            "source_title": chunk.source_title,
            "law_name": chunk.law_name,
            "section_label": chunk.section_label,
            "citation": chunk.citation,
            "text": chunk.text,
            "chunk_index": chunk.chunk_index,
        }

    rebuild_index(index_directory, embeddings=embeddings, metadata=metadata)
    return {"document_count": len(metadata["sources"]), "chunk_count": len(metadata["chunks"])}


def _generate_research_answer(query: str, sources: List[LegalSearchResult]) -> str:
    """Generate a research answer grounded in retrieved legal sections."""
    evidence_blocks = []
    for index, source in enumerate(sources, start=1):
        evidence_blocks.append(
            f"[{index}] {source.citation}\n"
            f"Title: {source.source_title}\n"
            f"Excerpt: {source.text}"
        )

    prompt = f"""You are LegalMind AI's Indian legal research engine.

Answer the lawyer's question strictly using the retrieved legal corpus below.
When you make a legal point, cite one or more source numbers like [1] or [2].
Do not invent sections or cases that are not supported by the retrieved corpus.
If the retrieved corpus is insufficient, say so clearly.

Lawyer Query:
{query}

Retrieved Legal Corpus:
{os.linesep.join(evidence_blocks)}

Return your answer with this structure:
1. Short answer
2. Relevant sections
3. Practical implications
4. Limitations or follow-up research needed
"""

    return generate_text(prompt, temperature=0.1).text


def _load_corpus_chunks() -> List[LegalCorpusChunk]:
    """Load legal corpus chunks from PDFs plus the bundled seed corpus."""
    chunks = []
    chunks.extend(_load_seed_corpus_chunks())
    chunks.extend(_load_pdf_chunks())
    return chunks


def _load_seed_corpus_chunks() -> List[LegalCorpusChunk]:
    """Load bundled legal seed entries so the demo works out of the box."""
    seed_path = os.path.join(current_app.config["DATA_PATH"], SEED_CORPUS_FILENAME)
    if not os.path.exists(seed_path):
        return []

    with open(seed_path, "r", encoding="utf-8") as handle:
        entries = json.load(handle)

    chunks = []
    for entry in entries:
        text_chunks = _chunk_text(entry["summary"], chunk_size=900, overlap=120)
        for index, text in enumerate(text_chunks):
            chunks.append(
                LegalCorpusChunk(
                    source_id=entry["id"],
                    source_title=entry["title"],
                    law_name=entry["law_name"],
                    section_label=entry["section_label"],
                    citation=entry["citation"],
                    text=text,
                    chunk_index=index,
                )
            )
    return chunks


def _load_pdf_chunks() -> List[LegalCorpusChunk]:
    """Extract and chunk every legal PDF present in the configured corpus directory."""
    law_documents_path = current_app.config["LAW_DOCUMENTS_PATH"]
    if not os.path.exists(law_documents_path):
        return []

    chunks = []
    for filename in sorted(os.listdir(law_documents_path)):
        if not filename.lower().endswith(".pdf"):
            continue

        filepath = os.path.join(law_documents_path, filename)
        source_id = os.path.splitext(filename)[0]
        pages = _extract_pdf_pages(filepath)
        for page_index, page_text in enumerate(pages, start=1):
            for chunk_index, text in enumerate(_chunk_text(page_text, chunk_size=1200, overlap=180)):
                chunks.append(
                    LegalCorpusChunk(
                        source_id=f"{source_id}-page-{page_index}",
                        source_title=filename,
                        law_name=_pretty_law_name(filename),
                        section_label=f"Page {page_index}",
                        citation=f"{filename}, page {page_index}",
                        text=text,
                        chunk_index=chunk_index,
                    )
                )
    return chunks


def _extract_pdf_pages(filepath: str) -> List[str]:
    """Extract page-level text from a legal PDF."""
    pages = []
    with fitz.open(filepath) as pdf:
        for page_number in range(pdf.page_count):
            text = pdf[page_number].get_text().strip()
            if text:
                pages.append(text)
    return pages


def _chunk_text(text: str, *, chunk_size: int, overlap: int) -> List[str]:
    """Split corpus text into overlapping chunks without external dependencies."""
    normalized = " ".join((text or "").split())
    if not normalized:
        return []

    chunks = []
    start = 0
    while start < len(normalized):
        end = min(start + chunk_size, len(normalized))
        chunks.append(normalized[start:end])
        if end >= len(normalized):
            break
        start = max(end - overlap, start + 1)
    return chunks


def _pretty_law_name(filename: str) -> str:
    """Convert a PDF filename to a human-friendly law name."""
    stem = os.path.splitext(filename)[0]
    return stem.replace("_", " ").replace("-", " ").title()


def _legal_index_directory() -> str:
    """Return the dedicated directory for the legal research vector store."""
    path = current_app.config["LEGAL_FAISS_INDEX_PATH"]
    os.makedirs(path, exist_ok=True)
    return path


def _load_metadata(index_directory: str) -> Dict:
    """Read legal research metadata to report index readiness."""
    metadata_path = os.path.join(index_directory, "legal_research_metadata.json")
    if not os.path.exists(metadata_path):
        return {}
    with open(metadata_path, "r", encoding="utf-8") as handle:
        return json.load(handle)
