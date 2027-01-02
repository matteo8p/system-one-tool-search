"""Scripts that turn the raw runs into the paper's numbers. Run them from src/."""

from pathlib import Path

from runner.test_case import TestCase
from runner.tool_catalog import ToolCatalog

ROOT = Path(__file__).parents[1]
RUNS = ROOT.parent / "runs"
SIZES = [500, 1000, 2000, 4000, 7598]


def load_tests() -> list[TestCase]:
    return TestCase.load_all(ROOT / "evals" / "test_cases.json")


def full_catalog() -> ToolCatalog:
    return ToolCatalog(ROOT / "tools")


def build(size: int) -> ToolCatalog:
    catalog = full_catalog()
    catalog.shrink(size, set().union(*(test.labeled() for test in load_tests())))
    return catalog
