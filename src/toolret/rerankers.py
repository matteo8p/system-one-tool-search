"""Step 2: score how well each shortlisted tool fits the query."""

import torch
from fastembed.rerank.cross_encoder import TextCrossEncoder
from transformers import AutoModelForSequenceClassification, AutoTokenizer
from typesafe_sdk import Noul, RetryPolicy, TypeSafeClient

from runner.search_tools.jev_search import MODEL as JEV_MODEL
from runner.search_tools.jev_search import QUESTION
from runner.search_tools.rerank_search import MODEL as MINILM_MODEL

BGE_MODEL = "BAAI/bge-reranker-v2-m3"


class MiniLM:
    """A small re-ranker. Runs on this computer's processor."""

    parallel_queries = 1

    def __init__(self):
        self.model = TextCrossEncoder(MINILM_MODEL)

    def score(self, query: str, tools: dict[str, str]) -> dict[str, float]:
        scores = self.model.rerank(query, list(tools.values()), batch_size=32)
        return dict(zip(tools, map(float, scores)))


class BGE:
    """A much larger re-ranker. Uses the graphics chip if there is one."""

    parallel_queries = 1

    def __init__(self):
        self.device = (
            "mps" if torch.backends.mps.is_available()
            else "cuda" if torch.cuda.is_available()
            else "cpu"
        )
        precision = torch.float32 if self.device == "cpu" else torch.float16
        self.tokenizer = AutoTokenizer.from_pretrained(BGE_MODEL)
        self.model = AutoModelForSequenceClassification.from_pretrained(BGE_MODEL, dtype=precision)
        self.model.to(self.device).eval()

    @torch.no_grad()
    def score(self, query: str, tools: dict[str, str]) -> dict[str, float]:
        scores = {}
        # Tools of similar length go together, which is faster.
        names = sorted(tools, key=lambda name: len(tools[name]))
        for start in range(0, len(names), 64):
            batch = names[start : start + 64]
            inputs = self.tokenizer(
                [query] * len(batch), [tools[name] for name in batch],
                padding=True, truncation=True, max_length=512, return_tensors="pt",
            ).to(self.device)
            scores.update(zip(batch, self.model(**inputs).logits.view(-1).float().tolist()))
        return scores


class Jev:
    """The System One model. Asks the same question as our tool search."""

    parallel_queries = 16

    def __init__(self):
        self.client = TypeSafeClient(model=JEV_MODEL, retry=RetryPolicy(max_retries=5))

    def score(self, query: str, tools: dict[str, str]) -> dict[str, float]:
        scores = {}
        names = list(tools)
        for start in range(0, len(names), 100):
            batch = names[start : start + 100]
            questions = {
                f"t{i}": Noul(
                    instructions={"question": QUESTION, "tool": name, "description": tools[name]}
                )
                for i, name in enumerate(batch)
            }
            answers = self.client.system_one(state={"task": query}, questions=questions).nouls
            scores.update({name: answers[f"t{i}"].noul for i, name in enumerate(batch)})
        return scores


RERANKERS = {"MiniLM": MiniLM, "BGE": BGE, "Jev": Jev}
