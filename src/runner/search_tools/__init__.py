from .base import CustomSearchTool
from .regex_search import RegexSearch

# Add your tool here, then use its key as "search_method" in a config.
CUSTOM_SEARCH_TOOLS: dict[str, type[CustomSearchTool]] = {
    "custom_regex": RegexSearch,
}
