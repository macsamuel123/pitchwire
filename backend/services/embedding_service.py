"""Embeddings for leads and capabilities. All calls go through ``services/llm.py``."""

from services import llm

DIMS = llm.EMBEDDING_DIMS


def embed(text: str, feature: str = "embedding") -> list[float]:
    return llm.embed(feature, text)


def embed_batch(texts: list[str], feature: str = "embedding") -> list[list[float]]:
    return llm.embed_batch(feature, texts)
