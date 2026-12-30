from .base import CustomSearchTool, SearchResult
from .embedding_search import EmbeddingSearch
from .jev_fixed_search import JevFixedSearch
from .jev_search import JevSearch
from .regex_search import RegexSearch
from .rerank_search import RerankSearch

# Add your tool here, then use its key as "search_method" in a config.
CUSTOM_SEARCH_TOOLS: dict[str, type[CustomSearchTool]] = {
    "custom_regex": RegexSearch,
    "embedding": EmbeddingSearch,
    "jev": JevSearch,
    "jev_fixed": JevFixedSearch,
    "rerank": RerankSearch,
}
