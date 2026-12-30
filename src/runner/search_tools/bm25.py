import math
import re
from collections import Counter, defaultdict

# Standard BM25 settings: how much repeated words and long descriptions matter.
K1 = 1.2
B = 0.75


class BM25:
    """Ranks tools by how well their words match a query."""

    def __init__(self, tools: list[dict]):
        words = {tool["name"]: self._words(self._text(tool)) for tool in tools}
        self.lengths = {name: len(w) for name, w in words.items()}
        self.average_length = sum(self.lengths.values()) / len(tools)
        # For each word, the tools that use it and how often.
        self.index = defaultdict(dict)
        for name, tool_words in words.items():
            for word, count in Counter(tool_words).items():
                self.index[word][name] = count

    def search(self, query: str, limit: int) -> list[str]:
        scores = defaultdict(float)
        for word in set(self._words(query)):
            matches = self.index.get(word, {})
            rarity = math.log(1 + (len(self.lengths) - len(matches) + 0.5) / (len(matches) + 0.5))
            for name, count in matches.items():
                length = 1 - B + B * self.lengths[name] / self.average_length
                scores[name] += rarity * count * (K1 + 1) / (count + K1 * length)
        return sorted(scores, key=scores.get, reverse=True)[:limit]

    def _text(self, tool: dict) -> str:
        parts = [tool["name"], tool["description"]]
        for name, schema in tool["input_schema"].get("properties", {}).items():
            parts += [name, schema.get("description") or ""]
        return " ".join(parts)

    def _words(self, text: str) -> list[str]:
        # Split names like Slack_SendMessage into slack, send, message.
        text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
        return re.findall(r"[a-z0-9]+", text.lower())
