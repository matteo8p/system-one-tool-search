"""Gives each failed request a cause, using the definitions in SPEC/Research/BASELINE.md.

If Claude never searched at all, the cause is "no search". Otherwise Claude Sonnet reads the
searches and labels every missing tool. A request gets the first cause that applies to any of
its missing tools: no search, then bad query, then search miss.
"""

import json
import re
from concurrent.futures import ThreadPoolExecutor

from catalogs import HERE, full_catalog, load_tests
from run import gzip_client

JUDGE = "claude-sonnet-5-6"
OUTPUT = HERE / "failures.json"
ORDER = ["no_search", "bad_query", "search_miss"]
PROMPT = """An AI agent had to find tools in a hidden catalog by searching. For each numbered missing \
tool below, it did not find the tool. Decide why. Use the first cause that applies:

1. no_search: none of its searches was aimed at the need this tool serves.
2. bad_query: a search was aimed at that need, but the query did not describe the tool well enough \
that a good search engine of this type should return it. For example, it named the wrong app or \
action, or a regex pattern that does not match the tool.
3. search_miss: a search described the need reasonably, but the search engine did not return the \
tool. For regex, a pattern aimed at this need that matches the tool counts as a search_miss, \
because the tool was cut off by the result limit.

When several tool names are listed for one number, any of them would have been correct.

<search_engine>{engine}</search_engine>
<conversation>{conversation}</conversation>
<searches>
{searches}
</searches>
<missing_tools>
{missing}
</missing_tools>"""
ENGINES = {
    "regex": "Regex: the agent writes a pattern, matched against tool names, descriptions and parameters",
    "bm25": "BM25: ranks tools by the words they share with the query",
    "embedding": "Embeddings: ranks tools by similarity in meaning to each task",
    "rerank": "BM25 shortlist of 100 tools, sorted by a small re-ranking model",
    "jev": "BM25 shortlist of 100 tools, filtered by a yes/no decision model",
}


def matches(pattern: str, tool: dict) -> bool:
    fields = [tool["name"], tool["description"]]
    for name, schema in tool["input_schema"].get("properties", {}).items():
        fields += [name, schema.get("description") or ""]
    try:
        return any(re.search(pattern, field, re.IGNORECASE) for field in fields)
    except re.error:
        return False


def main() -> None:
    client = gzip_client()
    tools = {tool["name"]: tool for tool in full_catalog().tools}
    tests = {test.name: test for test in load_tests()}
    labels = json.loads(OUTPUT.read_text()) if OUTPUT.exists() else {}
    jobs = []
    for path in sorted((HERE / "runs").glob("*.json")):
        run = json.loads(path.read_text())
        for result in run["results"]:
            key = f"{path.stem} | {result['name']}"
            if result["needs_tools"] and result["found_at"] is None and key not in labels:
                jobs.append((key, run["config"]["search_method"], result))

    def label(job) -> tuple[str, dict]:
        key, system, result = job
        missing = result["missing_tools"]
        rounds = result["searches"][: result["iterations"]]
        if not rounds:
            return key, {"cause": "no_search", "tools": [
                {"tool": group, "cause": "no_search", "reason": "Claude never searched."} for group in missing
            ]}
        searches = []
        for number, search in enumerate(rounds, 1):
            for query in search["queries"]:
                line = f"Round {number}: {json.dumps(query, ensure_ascii=False)}"
                if system == "regex":
                    hits = [str(i) for i, group in enumerate(missing, 1)
                            if any(matches(query.get("pattern", ""), tools[name]) for name in group)]
                    line += f" (pattern matches missing tools: {', '.join(hits) or 'none'})"
                searches.append(line)
        listed = [
            f"{i}. " + " OR ".join(f"{name} ({tools[name]['description'][:250]})" for name in group)
            for i, group in enumerate(missing, 1)
        ]
        schema = {
            "type": "object",
            "properties": {"labels": {"type": "array", "items": {
                "type": "object",
                "properties": {
                    "number": {"type": "integer"},
                    "reason": {"type": "string", "description": "One short sentence."},
                    "cause": {"type": "string", "enum": ORDER},
                },
                "required": ["number", "reason", "cause"],
                "additionalProperties": False,
            }}},
            "required": ["labels"],
            "additionalProperties": False,
        }
        response = client.messages.create(
            model=JUDGE,
            max_tokens=8000,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
            messages=[{"role": "user", "content": PROMPT.format(
                engine=ENGINES[system],
                conversation=json.dumps(tests[result["name"]].messages, ensure_ascii=False),
                searches="\n".join(searches),
                missing="\n".join(listed),
            )}],
        )
        answers = json.loads(next(b.text for b in response.content if b.type == "text"))["labels"]
        by_number = {answer["number"]: answer for answer in answers}
        assert set(by_number) == set(range(1, len(missing) + 1)), (key, answers)
        labeled = [{"tool": group, "cause": by_number[i]["cause"], "reason": by_number[i]["reason"]}
                   for i, group in enumerate(missing, 1)]
        return key, {
            "cause": min((item["cause"] for item in labeled), key=ORDER.index),
            "tools": labeled,
            "usage": {"input": response.usage.input_tokens, "output": response.usage.output_tokens},
        }

    print(f"{len(jobs)} failed requests to label", flush=True)
    with ThreadPoolExecutor(32) as pool:
        for key, value in pool.map(label, jobs):
            labels[key] = value
    OUTPUT.write_text(json.dumps(labels, indent=1, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
