"""Counts the tokens each irrelevant tool adds to Claude's context, with Anthropic's free counter."""

import json
from concurrent.futures import ThreadPoolExecutor

from analysis import RUNS, full_catalog
from runner.experiment import gzip_client

MODEL = "claude-haiku-5-5"
OUTPUT = RUNS / "tool_tokens.json"
BASE = {"name": "base", "description": "Base.", "input_schema": {"type": "object", "properties": {}}}


def main() -> None:
    client = gzip_client()
    tools = {tool["name"]: tool for tool in full_catalog().tools}
    counts = json.loads(OUTPUT.read_text()) if OUTPUT.exists() else {}
    needed = set()
    for path in (RUNS / "transcripts").glob("*.json"):
        for result in json.loads(path.read_text())["results"]:
            needed.update(set(result["irrelevant_tools"]) & tools.keys())  # Regex can return itself.

    def count(extra: list[dict]) -> int:
        return client.messages.count_tokens(
            model=MODEL, messages=[{"role": "user", "content": "Hi"}], tools=[BASE, *extra]
        ).input_tokens

    base = count([])
    todo = sorted(needed - counts.keys())
    print(f"{len(needed)} different irrelevant tools, {len(todo)} to count", flush=True)
    with ThreadPoolExecutor(32) as pool:
        for name, total in zip(todo, pool.map(lambda n: count([tools[n]]), todo)):
            counts[name] = total - base
    OUTPUT.write_text(json.dumps(counts, indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
