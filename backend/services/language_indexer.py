"""Language indexer protocol and registry for multi-language support."""
from typing import Dict, List, Optional, Protocol, Set

from models.domain import Component, Relationship


class IndexResult:
    """Result of indexing a single file."""

    __slots__ = ("components", "relationships", "_imports", "_module_id")

    def __init__(self):
        self.components: List[Component] = []
        self.relationships: List[Relationship] = []
        self._imports: List[dict] = []  # Import info for post-processing
        self._module_id: str = ""  # Module component ID


class LanguageIndexer(Protocol):
    """Protocol that all language-specific indexers must satisfy."""

    @property
    def language(self) -> str:
        """Language name (e.g. 'python', 'typescript')."""
        ...

    @property
    def extensions(self) -> Set[str]:
        """File extensions this indexer handles (e.g. {'.py'})."""
        ...

    def index_file(
        self,
        project_id: str,
        root_path: str,
        file_path: str,
    ) -> IndexResult:
        """Parse a single file and return extracted components and relationships.

        Args:
            project_id: Project ID for component IDs.
            root_path: Project root directory (for relative path computation).
            file_path: Absolute path to the file.

        Returns:
            IndexResult with components and relationships.
        """
        ...


class LanguageRegistry:
    """Maps file extensions to LanguageIndexer instances."""

    def __init__(self):
        self._indexers: Dict[str, LanguageIndexer] = {}  # extension -> indexer

    def register(self, indexer: LanguageIndexer) -> None:
        """Register an indexer for its declared extensions."""
        for ext in indexer.extensions:
            self._indexers[ext] = indexer

    def get_indexer(self, extension: str) -> Optional[LanguageIndexer]:
        """Look up an indexer by file extension (e.g. '.py')."""
        return self._indexers.get(extension)

    @property
    def supported_extensions(self) -> Set[str]:
        """All registered file extensions."""
        return set(self._indexers.keys())

    @property
    def registered_indexers(self) -> List[LanguageIndexer]:
        """Unique list of registered indexers."""
        seen = set()
        result = []
        for indexer in self._indexers.values():
            if id(indexer) not in seen:
                seen.add(id(indexer))
                result.append(indexer)
        return result
