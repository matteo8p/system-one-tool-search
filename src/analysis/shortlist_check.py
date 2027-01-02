"""For Jev's failures at 7,598 tools, checks where other shortlists rank the missing tool.

Compares our BM25, the same BM25 matching plurals, and embeddings. Makes no API calls.
Writes shortlist_check.json.
"""

import json

from analysis import RUNS, build
from runner.search_tools.bm25 import BM25
from runner.search_tools.embedding_search import EmbeddingSearch


class PluralBM25(BM25):
    def _words(self, text: str) -> list[str]:
        return [w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in super()._words(text)]


def main() -> None:
    tools = build(7598).tools
    plain, plural, embedding = BM25(tools), PluralBM25(tools), EmbeddingSearch(tools)
    output = []
    for miss in json.loads((RUNS / "jev_misses.json").read_text()):
        if miss["tools_in_catalog"] != 7598:
            continue
        task, group = miss["task"], miss["missing"]

        def best(ranked: list[str]) -> int | None:
            return min((ranked.index(name) + 1 for name in group if name in ranked), default=None)

        output.append({"task": task, "missing": group, "bm25_rank": best(plain.search(task, len(tools))),
                       "plural_bm25_rank": best(plural.search(task, len(tools))),
                       "embedding_rank": best(embedding._search_one(task, len(tools)))})
        print(output[-1])
    (RUNS / "shortlist_check.json").write_text(json.dumps(output, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
