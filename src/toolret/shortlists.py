"""Step 1: pick 100 tools for each query, out of about 44,000."""

from collections import defaultdict

import numpy as np
from fastembed import TextEmbedding

from runner.search_tools.bm25 import BM25

SIZE = 100
EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
TEXT_LIMIT = 1000  # Characters of each tool that the models read. BM25 reads everything.


class TextBM25(BM25):
    """The same BM25 as our tool search, but each tool is already plain text."""

    def _text(self, tool: dict) -> str:
        return tool["text"]


class Shortlists:
    def __init__(self, tools: dict[str, str]):
        self.names = list(tools)
        self.bm25 = TextBM25([{"name": name, "text": text} for name, text in tools.items()])
        self.model = TextEmbedding(EMBEDDING_MODEL)
        print(f"Embedding {len(tools)} tools. This takes several minutes.", flush=True)
        texts = [text[:TEXT_LIMIT] for text in tools.values()]
        self.vectors = np.array(list(self.model.embed(texts, batch_size=64, parallel=3)))

    def search(self, query: str) -> dict[str, list[str]]:
        """Return three shortlists, each with the best tool first."""
        bm25 = self.bm25.search(query, SIZE)
        embeddings = self._search_embeddings(query)
        return {
            "BM25": bm25,
            "Embeddings": embeddings,
            "Hybrid": self._combine(bm25, embeddings),
        }

    def _search_embeddings(self, query: str) -> list[str]:
        scores = self.vectors @ next(iter(self.model.query_embed(query)))
        return [self.names[i] for i in np.argsort(-scores)[:SIZE]]

    def _combine(self, *rankings: list[str]) -> list[str]:
        """Reciprocal rank fusion: tools near the top of either ranking score well."""
        scores = defaultdict(float)
        for ranking in rankings:
            for position, name in enumerate(ranking, start=1):
                scores[name] += 1 / (60 + position)  # 60 is the standard constant.
        return sorted(scores, key=scores.get, reverse=True)[:SIZE]
