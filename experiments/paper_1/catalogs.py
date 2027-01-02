"""Builds the five catalogs. Each one contains the smaller ones.

Every catalog has all the golden set's expected and acceptable tools, plus random others.
Tools stay in their original order, because Regex returns matches in catalog order.
"""

import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).parent
SRC = HERE.parents[1] / "src"
sys.path.insert(0, str(SRC))

from runner.test_case import TestCase  # noqa: E402
from runner.tool_catalog import ToolCatalog  # noqa: E402

SIZES = [500, 1000, 2000, 4000, 7598]
SEED = 2026


def load_tests() -> list[TestCase]:
    return TestCase.load_all(SRC / "test_cases" / "golden.json")


def full_catalog() -> ToolCatalog:
    apps = json.loads((SRC / "configs" / "jev_large.json").read_text())["apps"]
    return ToolCatalog(SRC / "tools", apps)


def labeled_tools(tests: list[TestCase]) -> set[str]:
    names = set()
    for test in tests:
        names |= set(test.acceptable_tools).union(*test.expected_groups())
    return names


def build(size: int) -> ToolCatalog:
    catalog = full_catalog()
    assert len(catalog.names) == len(catalog.tools) == SIZES[-1]
    labeled = labeled_tools(load_tests())
    others = sorted(catalog.names - labeled)
    random.Random(SEED).shuffle(others)
    keep = labeled | set(others[: size - len(labeled)])
    catalog.tools = [tool for tool in catalog.tools if tool["name"] in keep]
    catalog.names = keep
    assert len(catalog.tools) == size
    return catalog


if __name__ == "__main__":
    names = {size: [t["name"] for t in build(size).tools] for size in SIZES}
    for small, big in zip(SIZES, SIZES[1:]):
        assert set(names[small]) < set(names[big])
    (HERE / "catalogs.json").write_text(json.dumps(names, indent=1))
    print("labeled tools:", len(labeled_tools(load_tests())), {s: len(n) for s, n in names.items()})
