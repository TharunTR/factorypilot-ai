"""EmbeddingGemma 2 adapter (POST /v2/embeddings) + pure-stdlib cosine similarity."""

import math

from app.integrations.sarvam.client import SarvamHTTPClient
from app.integrations.sarvam.errors import SarvamResponseError


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = math.fsum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(math.fsum(x * x for x in a))
    norm_b = math.sqrt(math.fsum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class EmbeddingGemmaService:
    """Adapter for Sarvam-hosted EmbeddingGemma 2 (768-dim unit-length vectors)."""

    def __init__(self, client: SarvamHTTPClient) -> None:
        self._client = client

    async def embed_texts(
        self,
        texts: list[str],
        *,
        is_query: bool = False,
        title: str = "none",
    ) -> tuple[list[list[float]], float]:
        if not texts:
            return [], 0.0
        formatted = [
            f"task: search result | query: {t}" if is_query else f"title: {title} | text: {t}"
            for t in texts
        ]
        payload, latency_ms = await self._client.request_json(
            "POST",
            "/v2/embeddings",
            json_body={
                "model": self._client.settings.sarvam_embedding_model,
                "input": formatted,
            },
            use_bearer_auth=True,
        )
        data = payload.get("data")
        if not isinstance(data, list) or len(data) != len(texts):
            raise SarvamResponseError(
                "EmbeddingGemma 2 response missing expected embedding vectors.",
                status_code=502,
                error_code="invalid_embeddings_response",
            )
        ordered = sorted(
            data, key=lambda item: item.get("index", 0) if isinstance(item, dict) else 0
        )
        vectors: list[list[float]] = []
        for item in ordered:
            vec = item.get("embedding") if isinstance(item, dict) else None
            if not isinstance(vec, list):
                raise SarvamResponseError(
                    "Embedding vector is missing or invalid.",
                    status_code=502,
                    error_code="invalid_embedding_vector",
                )
            vectors.append([float(x) for x in vec])
        return vectors, latency_ms
