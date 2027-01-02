from .base import CustomSearchTool, SearchResult
from .embedding_search import EmbeddingSearch
from .jev_search import JevSearch
from .rerank_search import RerankSearch

# Add your tool here, then use its key as "search_method" in a config.
CUSTOM_SEARCH_TOOLS: dict[str, type[CustomSearchTool]] = {
    "embedding": EmbeddingSearch,
    "jev": JevSearch,
    "rerank": RerankSearch,
}
