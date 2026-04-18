"""Thin Gemini REST client for text generation and embeddings."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional

import requests
from flask import current_app


GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"


class GeminiClientError(RuntimeError):
    """Raised when Gemini API calls fail or the app is not configured."""


@dataclass
class GeminiGenerationResult:
    """Normalized response returned from Gemini text generation."""

    text: str


def _get_api_key() -> str:
    api_key = current_app.config.get("GEMINI_API_KEY")
    if not api_key:
        raise GeminiClientError("GEMINI_API_KEY is not configured.")
    return api_key


def embed_texts(
    texts: Iterable[str],
    *,
    task_type: str,
    titles: Optional[Iterable[str]] = None,
    model: str = "models/gemini-embedding-001",
    output_dimensionality: int = 768,
) -> List[List[float]]:
    """Generate embeddings for a batch of texts using Gemini embeddings."""
    payload_requests = []
    title_list = list(titles) if titles is not None else []

    for index, text in enumerate(texts):
        request_payload = {
            "model": model,
            "content": {
                "parts": [{"text": text}],
            },
            "taskType": task_type,
            "outputDimensionality": output_dimensionality,
        }
        if title_list and index < len(title_list) and title_list[index]:
            request_payload["title"] = title_list[index]
        payload_requests.append(request_payload)

    if not payload_requests:
        return []

    response = requests.post(
        f"{GEMINI_API_BASE}/{model}:batchEmbedContents",
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": _get_api_key(),
        },
        json={"requests": payload_requests},
        timeout=90,
    )
    if response.status_code >= 400:
        raise GeminiClientError(f"Embedding request failed: {response.text}")

    data = response.json()
    embeddings = data.get("embeddings", [])
    if len(embeddings) != len(payload_requests):
        raise GeminiClientError("Embedding response count did not match request count.")

    return [item.get("values", []) for item in embeddings]


def generate_text(
    prompt: str,
    *,
    model: str = "models/gemini-2.5-flash",
    temperature: float = 0.2,
) -> GeminiGenerationResult:
    """Generate text using the Gemini REST API."""
    response = requests.post(
        f"{GEMINI_API_BASE}/{model}:generateContent",
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": _get_api_key(),
        },
        json={
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": prompt}],
                }
            ],
            "generationConfig": {
                "temperature": temperature,
            },
        },
        timeout=90,
    )
    if response.status_code >= 400:
        raise GeminiClientError(f"Generation request failed: {response.text}")

    data = response.json()
    candidates = data.get("candidates", [])
    if not candidates:
        raise GeminiClientError("Gemini returned no candidates.")

    parts = candidates[0].get("content", {}).get("parts", [])
    text = "".join(part.get("text", "") for part in parts).strip()
    if not text:
        raise GeminiClientError("Gemini returned an empty response.")

    return GeminiGenerationResult(text=text)
