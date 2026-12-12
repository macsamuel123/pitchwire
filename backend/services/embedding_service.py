import os
from typing import List, Optional

from openai import OpenAI

_client: Optional[OpenAI] = None
MODEL = "text-embedding-3-small"
DIMS = 1536


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    return _client


def embed(text: str) -> List[float]:
    response = _get_client().embeddings.create(
        input=text.replace("\n", " "),
        model=MODEL,
        dimensions=DIMS,
    )
    return response.data[0].embedding


def embed_batch(texts: List[str]) -> List[List[float]]:
    clean = [t.replace("\n", " ") for t in texts]
    response = _get_client().embeddings.create(input=clean, model=MODEL, dimensions=DIMS)
    return [item.embedding for item in sorted(response.data, key=lambda x: x.index)]
