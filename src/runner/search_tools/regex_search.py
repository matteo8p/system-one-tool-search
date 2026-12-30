import re

from .base import CustomSearchTool


class RegexSearch(CustomSearchTool):
    """Example: a simple copy of Anthropic's regex tool search."""

    name = "search_tools"
    description = (
        "Search for tools you can use. Most tools are hidden until you search for them. "
        "Takes a Python regex, matched against tool names, descriptions and parameters."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "pattern": {"type": "string", "description": "Case-insensitive Python regex."},
            "limit": {"type": "integer", "description": "Most tools to return. Default 5."},
        },
        "required": ["pattern"],
    }

    def search(self, pattern: str, limit: int = 5) -> list[str]:
        try:
            # Claude often adds (?i), which Python only allows at the start.
            regex = re.compile(pattern.replace("(?i)", ""), re.IGNORECASE)
        except re.error as error:
            raise ValueError(f"Invalid regex: {error}")
        matches = [t["name"] for t in self.tools if any(map(regex.search, self._fields(t)))]
        return matches[:limit]

    def _fields(self, tool: dict) -> list[str]:
        fields = [tool["name"], tool["description"]]
        for name, schema in tool["input_schema"].get("properties", {}).items():
            fields += [name, schema.get("description") or ""]
        return fields
