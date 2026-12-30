"""Downloads ToolRet, a public tool search benchmark, and samples tasks from it."""

import json
import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from huggingface_hub import snapshot_download

# Pinned, so everyone gets the same files.
TOOLS = ("mangopy/ToolRet-Tools", "e06c38c75612b6536bd959e08cdd345894aba6a7")
TASKS = ("mangopy/ToolRet-Queries", "b8c76ad3349ff17497b6bdb28bb5b8f61a0f6445")
SEED = 2026
TASKS_PER_CATEGORY = 100  # The categories are web, code and customized.

# Fields that say what a tool does. They go first, in case the text gets cut off.
MAIN_FIELDS = (
    "name", "api_name", "tool_name", "category_name",
    "description", "api_description", "functionality",
)


@dataclass
class Task:
    id: str
    request: str
    instruction: str  # Written by ToolRet, to describe what kind of tool to look for.
    correct_tools: set[str]


def load_tools() -> dict[str, str]:
    """Return the text of every tool, by tool ID."""
    rows = _download(*TOOLS)
    return {id: _text(document) for id, document in zip(rows.id, rows.documentation)}


def load_tasks() -> list[Task]:
    rows = _download(*TASKS)
    samples = [
        group.sample(TASKS_PER_CATEGORY, random_state=SEED)
        for _, group in rows.groupby("category")
    ]
    return [
        Task(
            id=row["id"],
            request=row["query"],
            instruction=row["instruction"],
            correct_tools={label["id"] for label in json.loads(row["labels"])},
        )
        for _, row in pd.concat(samples).iterrows()
    ]


def _download(name: str, version: str) -> pd.DataFrame:
    folder = snapshot_download(
        name, revision=version, repo_type="dataset", allow_patterns="*.parquet"
    )
    files = sorted(Path(folder).rglob("*.parquet"))
    return pd.concat([pd.read_parquet(file) for file in files]).reset_index(drop=True)


def _text(document: str) -> str:
    """Turn a tool's JSON into plain text, with its name and description first."""
    try:
        fields = json.loads(document)
    except json.JSONDecodeError:
        return document
    if not isinstance(fields, dict):
        return str(fields)
    main = [str(fields[key]) for key in MAIN_FIELDS if fields.get(key)]
    rest = [
        f"{key}: {json.dumps(value, ensure_ascii=False)}"
        for key, value in fields.items()
        if value and str(value) not in main
    ]
    without_punctuation = re.sub(r'[{}"\[\]\\]', " ", " | ".join(main + rest))
    return re.sub(r"\s+", " ", without_punctuation).strip()
