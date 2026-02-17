"""Code indexing service - orchestrates language-specific indexers."""
import ast
import os
import re
from collections import defaultdict
from pathlib import Path
from typing import List, Dict, Optional, Set, Union

from database.graph_store import graph_store
from api.websocket import websocket_manager
from models.domain import Component, Relationship
from services.language_indexer import LanguageRegistry, IndexResult
from services.python_indexer import PythonIndexer
from services.typescript_indexer import TypeScriptIndexer
from services.cpp_indexer import CppIndexer


class IndexerService:
    """Orchestrates code indexing across multiple languages."""

    def __init__(self):
        """Initialize indexer service with language registry."""
        self.skip_dirs = {
            "venv",
            ".venv",
            "env",
            ".env",
            "node_modules",
            "__pycache__",
            ".git",
            ".pytest_cache",
            "dist",
            "build",
            "*.egg-info",
            ".next",
            "coverage",
            "out",
            "CMakeFiles",
        }
        self.skip_files = {
            "__init__.py",  # Often empty, adds noise
        }

        # Build language registry
        self.registry = LanguageRegistry()
        self.registry.register(PythonIndexer())
        self.registry.register(TypeScriptIndexer())
        self.registry.register(CppIndexer())

    async def index_project(self, project_id: str, path: str) -> None:
        """Index a project across all supported languages.

        Args:
            project_id: Project ID
            path: Project directory path
        """
        try:
            print(f"Starting indexing for project {project_id} at {path}")

            # Update project status first
            await graph_store.update_project(project_id, status="indexing")

            # Delay to ensure WebSocket connects before we start sending events
            import asyncio
            await asyncio.sleep(1.5)

            # Phase 1: Structural indexing (0-40% of progress)
            print(f"Sending initial progress event for project {project_id}")
            await websocket_manager.send_message(
                project_id,
                "indexing_progress",
                {"progress": 0.0, "phase": "structural", "message": "Starting indexing..."},
            )

            # Find all source files across registered languages
            source_files = self._find_source_files(path)
            total_files = len(source_files)
            print(f"Found {total_files} source files ({', '.join(ext + ': ' + str(count) for ext, count in self._count_by_extension(source_files).items())})")

            if not source_files:
                await graph_store.update_project(project_id, status="error")
                await websocket_manager.send_message(
                    project_id,
                    "indexing_error",
                    {"error": "No supported source files found in project"},
                )
                return

            # Index files with progress updates
            all_import_info: List[dict] = []  # Collect import info for post-processing

            for i, file_path in enumerate(source_files):
                index_result = await self._index_file(project_id, path, file_path)
                if index_result:
                    # Collect import info for later relationship resolution
                    imports = getattr(index_result, "_imports", None)
                    module_id = getattr(index_result, "_module_id", None)
                    if imports and module_id:
                        all_import_info.append({
                            "module_id": module_id,
                            "imports": imports,
                        })

                # Send progress update every 10 files or at completion
                if (i + 1) % 10 == 0 or i == total_files - 1:
                    progress = (i + 1) / total_files * 0.4  # 0-40%
                    await websocket_manager.send_message(
                        project_id,
                        "indexing_progress",
                        {
                            "progress": progress,
                            "phase": "structural",
                            "message": f"Indexed {i + 1}/{total_files} files",
                        },
                    )

            # Resolve import relationships (post-processing pass)
            await self._resolve_imports(project_id, all_import_info)

            # Resolve call graph and inheritance from metadata
            await self._resolve_calls(project_id)
            await self._resolve_inheritance(project_id)

            print(f"Structural indexing complete for project {project_id}")

            # Phase 2: Cross-language relationship resolution (40-50%)
            await websocket_manager.send_message(
                project_id,
                "indexing_progress",
                {"progress": 0.4, "phase": "cross_language", "message": "Resolving cross-language relationships..."},
            )

            from services.cross_language_resolver import cross_language_resolver
            await cross_language_resolver.resolve(project_id)

            await websocket_manager.send_message(
                project_id,
                "indexing_progress",
                {"progress": 0.5, "phase": "cross_language", "message": "Cross-language resolution complete"},
            )

            # Phase 3: Architecture analysis via terminal runtime (50-100% of progress)
            await websocket_manager.send_message(
                project_id,
                "indexing_progress",
                {"progress": 0.5, "phase": "architecture", "message": "Starting architecture analysis..."},
            )

            # Import here to avoid circular dependency
            from services.runtime_analyzer import runtime_architecture_analyzer

            await runtime_architecture_analyzer.analyze(project_id)

            # Mark as complete
            await graph_store.update_project(project_id, status="indexed")
            await websocket_manager.send_message(
                project_id,
                "indexing_complete",
                {"message": "Indexing complete", "total_files": total_files},
            )

            print(f"Indexing complete for project {project_id}")

        except Exception as e:
            print(f"Error indexing project {project_id}: {e}")
            await graph_store.update_project(project_id, status="error")
            await graph_store.log_error("indexer", str(e), project_id=project_id)
            await websocket_manager.send_message(
                project_id, "indexing_error", {"error": str(e)}
            )

    def _find_source_files(self, root_path: str) -> List[str]:
        """Find all source files supported by registered language indexers.

        Args:
            root_path: Root directory path

        Returns:
            Sorted list of source file paths
        """
        source_files = []
        root = Path(root_path)
        supported_extensions = self.registry.supported_extensions

        for dirpath, dirnames, filenames in os.walk(root):
            # Prune skipped directories in-place
            dirnames[:] = [
                d for d in dirnames
                if d not in self.skip_dirs and not any(d.endswith(s.lstrip("*")) for s in self.skip_dirs if "*" in s)
            ]

            for filename in filenames:
                # Skip specific files
                if filename in self.skip_files:
                    continue

                # Check extension
                _, ext = os.path.splitext(filename)
                if ext in supported_extensions:
                    source_files.append(os.path.join(dirpath, filename))

        return sorted(source_files)

    def _count_by_extension(self, files: List[str]) -> Dict[str, int]:
        """Count files by extension for logging."""
        counts: Dict[str, int] = {}
        for f in files:
            _, ext = os.path.splitext(f)
            counts[ext] = counts.get(ext, 0) + 1
        return counts

    @staticmethod
    def _classify_source_path(root_path: str, file_path: str) -> str:
        """Classify source file role for downstream relevance ranking."""
        rel_path = os.path.relpath(file_path, root_path).replace("\\", "/")
        rel_lower = rel_path.lower()
        parts = [part for part in rel_lower.split("/") if part]
        filename = parts[-1] if parts else rel_lower

        if (
            "tests" in parts
            or "test" in parts
            or "__tests__" in parts
            or filename.startswith("test_")
            or filename.endswith("_test.py")
            or filename.endswith(".test.ts")
            or filename.endswith(".test.tsx")
            or filename.endswith(".spec.ts")
            or filename.endswith(".spec.tsx")
            or filename.endswith(".spec.js")
            or filename.endswith(".spec.jsx")
            or filename.endswith(".test.js")
            or filename.endswith(".test.jsx")
        ):
            return "test"

        if (
            "vendor" in parts
            or "third_party" in parts
            or "third-party" in parts
            or "deps" in parts
        ):
            return "vendor"

        if (
            "generated" in parts
            or "__generated__" in parts
            or filename.endswith(".generated.ts")
            or filename.endswith(".generated.tsx")
            or filename.endswith(".generated.js")
            or filename.endswith(".generated.jsx")
        ):
            return "generated"

        return "production"

    async def _index_file(self, project_id: str, root_path: str, file_path: str) -> Optional[IndexResult]:
        """Index a single source file using the appropriate language indexer.

        Args:
            project_id: Project ID
            root_path: Project root path
            file_path: File path to index

        Returns:
            IndexResult or None on error
        """
        try:
            _, ext = os.path.splitext(file_path)
            indexer = self.registry.get_indexer(ext)

            if not indexer:
                return None

            result = indexer.index_file(project_id, root_path, file_path)
            source_class = self._classify_source_path(root_path, file_path)

            # Store components and relationships
            for component in result.components:
                metadata = dict(component.metadata or {})
                metadata.setdefault("source_class", source_class)
                component.metadata = metadata
                await graph_store.create_component(component)

            for relationship in result.relationships:
                await graph_store.create_relationship(relationship)

            return result

        except SyntaxError as e:
            print(f"Syntax error in {file_path}: {e}")
            await graph_store.log_error(
                "indexer_syntax", f"Syntax error in {file_path}: {e}", project_id=project_id
            )
        except Exception as e:
            print(f"Error indexing file {file_path}: {e}")
            await graph_store.log_error(
                "indexer_file", f"Error in {file_path}: {e}", project_id=project_id
            )
        return None

    @staticmethod
    def _normalize_import_path(module_name: str) -> str:
        """Normalize an import path for suffix matching.

        Handles TS relative paths (./foo, ../bar) and converts / to .
        """
        # Strip leading ./ or ../
        normalized = re.sub(r'^\.\.?/', '', module_name)
        # Convert / to . for dot-separated module names
        normalized = normalized.replace('/', '.')
        return normalized

    async def _resolve_imports(self, project_id: str, import_info_list: List[dict]) -> None:
        """Resolve import relationships after all files are indexed.

        Args:
            project_id: Project ID
            import_info_list: List of {module_id, imports} dicts
        """
        for info in import_info_list:
            module_id = info["module_id"]
            imports = info["imports"]

            for imp in imports:
                module_name = imp.get("module", "")
                names = imp.get("names", [])

                if not module_name:
                    continue

                # Normalize import path for matching
                normalized = self._normalize_import_path(module_name)

                # Use suffix matching to handle relative imports
                target_component = await graph_store.find_component_by_name_suffix(
                    project_id, normalized, component_type="module"
                )

                if target_component:
                    rel_id = f"{module_id}->imports->{target_component.id}"
                    rel = Relationship(
                        id=rel_id,
                        project_id=project_id,
                        source_id=module_id,
                        target_id=target_component.id,
                        type="imports",
                        metadata={"names": names},
                    )
                    await graph_store.create_relationship(rel)

    # Builtins and common stdlib names to skip during call resolution
    _SKIP_CALLS: Set[str] = {
        "print", "len", "str", "int", "float", "bool", "list", "dict", "set",
        "tuple", "range", "enumerate", "zip", "map", "filter", "sorted",
        "reversed", "isinstance", "issubclass", "hasattr", "getattr", "setattr",
        "super", "type", "id", "repr", "abs", "min", "max", "sum", "any", "all",
        "open", "next", "iter", "hash", "vars", "dir", "hex", "oct", "bin",
        "chr", "ord", "format", "input", "round", "property", "staticmethod",
        "classmethod", "ValueError", "TypeError", "KeyError", "IndexError",
        "RuntimeError", "AttributeError", "NotImplementedError", "Exception",
        "StopIteration", "FileNotFoundError", "OSError", "IOError",
        "HTTPException", "JSONResponse", "Response", "Request",
        "json.dumps", "json.loads", "json.load", "json.dump",
        "os.path.join", "os.path.exists", "os.path.dirname",
        "os.walk", "os.listdir", "os.makedirs",
        "Path", "uuid.uuid4",
        "console.log", "console.error", "console.warn",
        "Promise.all", "Promise.resolve", "Promise.reject",
        "Object.keys", "Object.values", "Object.entries",
        "Array.isArray", "JSON.parse", "JSON.stringify",
        "Math.floor", "Math.ceil", "Math.round", "Math.max", "Math.min",
        "setTimeout", "setInterval", "clearTimeout", "clearInterval",
        "require", "module.exports",
    }

    async def _resolve_calls(self, project_id: str) -> None:
        """Resolve metadata.calls into calls relationship edges.

        Uses heuristic matching: direct name match, dotted call disambiguation,
        and self/this stripping. Skips ambiguous matches to avoid false positives.
        """
        all_components = await graph_store.get_all_components(project_id)

        # Build lookup: short name -> list of components
        name_index: Dict[str, List[Component]] = defaultdict(list)
        for comp in all_components:
            # Index by the last part of the component name (after last ::)
            short_name = comp.name
            name_index[short_name].append(comp)

        # Also build a map of component id -> component for parent lookups
        id_lookup = {c.id: c for c in all_components}

        for comp in all_components:
            calls_list = comp.metadata.get("calls", [])
            if not calls_list:
                continue

            for call_str in calls_list:
                if not call_str or not isinstance(call_str, str):
                    continue

                # Strip self. / this. prefix
                cleaned = re.sub(r'^(self|this)\.', '', call_str)

                # Skip builtins/stdlib
                if cleaned in self._SKIP_CALLS:
                    continue

                # Skip anything that looks like a chained property access with 3+ dots
                # (e.g., "os.path.join" — likely stdlib)
                if cleaned.count('.') >= 2:
                    continue

                target = self._resolve_single_call(
                    cleaned, comp, name_index, id_lookup
                )
                if target and target.id != comp.id:
                    rel_id = f"{comp.id}->calls->{target.id}"
                    rel = Relationship(
                        id=rel_id,
                        project_id=project_id,
                        source_id=comp.id,
                        target_id=target.id,
                        type="calls",
                        metadata={"call_expr": call_str},
                    )
                    await graph_store.create_relationship(rel)

    def _resolve_single_call(
        self,
        call_str: str,
        caller: Component,
        name_index: Dict[str, List[Component]],
        id_lookup: Dict[str, Component],
    ) -> Optional[Component]:
        """Resolve a single call string to a target component.

        Returns None if ambiguous or no match found.
        """
        if '.' in call_str:
            # Dotted call: "store.create_project" -> method "create_project"
            parts = call_str.split('.')
            qualifier = parts[0]  # e.g., "store", "graph_store"
            method_name = parts[-1]

            candidates = name_index.get(method_name, [])
            if not candidates:
                return None

            # Filter to methods/functions
            candidates = [c for c in candidates if c.type in ("method", "function")]
            if not candidates:
                return None

            # Disambiguate using qualifier against parent class/module name
            qualified = []
            for cand in candidates:
                parent_id = "::".join(cand.id.split("::")[:-1])
                parent = id_lookup.get(parent_id)
                if parent:
                    parent_lower = parent.name.lower().replace('_', '')
                    qualifier_lower = qualifier.lower().replace('_', '')
                    if qualifier_lower in parent_lower or parent_lower in qualifier_lower:
                        qualified.append(cand)

            if len(qualified) == 1:
                return qualified[0]

            # If still ambiguous, prefer same-module component
            caller_module = "::".join(caller.id.split("::")[:2])
            same_module = [c for c in candidates if c.id.startswith(caller_module + "::")]
            if len(same_module) == 1:
                return same_module[0]

            return None
        else:
            # Direct call: "HelperClass" or "helper_func"
            candidates = name_index.get(call_str, [])
            if not candidates:
                return None

            # Filter out modules (we want classes, functions, methods)
            candidates = [c for c in candidates if c.type != "module"]
            if len(candidates) == 1:
                return candidates[0]

            # Disambiguate: prefer same-module components
            caller_module = "::".join(caller.id.split("::")[:2])
            same_module = [c for c in candidates if c.id.startswith(caller_module + "::")]
            if len(same_module) == 1:
                return same_module[0]

            # Still ambiguous — skip to avoid false positives
            return None

    async def _resolve_inheritance(self, project_id: str) -> None:
        """Resolve metadata.bases/extends into inherits relationship edges."""
        all_components = await graph_store.get_all_components(project_id)

        # Build lookup: name -> list of class/struct/interface components
        class_index: Dict[str, List[Component]] = defaultdict(list)
        for comp in all_components:
            if comp.type in ("class", "struct", "interface"):
                class_index[comp.name].append(comp)

        for comp in all_components:
            if comp.type not in ("class", "struct", "interface"):
                continue

            # Collect base names from both 'bases' and 'extends'
            base_names = []
            base_names.extend(comp.metadata.get("bases", []))
            base_names.extend(comp.metadata.get("extends", []))

            for base_name in base_names:
                if not base_name or not isinstance(base_name, str):
                    continue

                # Strip dotted prefix: "abc.ABC" -> "ABC"
                short_name = base_name.rsplit('.', 1)[-1]

                candidates = class_index.get(short_name, [])
                if not candidates:
                    continue

                # Don't self-inherit
                candidates = [c for c in candidates if c.id != comp.id]
                if not candidates:
                    continue

                # Prefer same-language match
                same_lang = [c for c in candidates if c.language == comp.language]
                if len(same_lang) == 1:
                    target = same_lang[0]
                elif len(candidates) == 1:
                    target = candidates[0]
                else:
                    # Ambiguous — skip
                    continue

                rel_id = f"{comp.id}->inherits->{target.id}"
                rel = Relationship(
                    id=rel_id,
                    project_id=project_id,
                    source_id=comp.id,
                    target_id=target.id,
                    type="inherits",
                    metadata={"base_name": base_name},
                )
                await graph_store.create_relationship(rel)

    # Legacy helper methods kept for backward compatibility with tests
    def _generate_id(self, *parts: str) -> str:
        return "::".join([p for p in parts if p])

    def _relationship_id(self, source_id: str, rel_type: str, target_id: str) -> str:
        return f"{source_id}->{rel_type}->{target_id}"

    def _path_to_module_name(self, rel_path: str) -> str:
        module = rel_path.replace(".py", "").replace("/", ".").replace("\\", ".")
        return module

    def _extract_imports(self, tree: ast.AST) -> List[Dict[str, str]]:
        imports = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(
                        {"module": alias.name, "names": [alias.asname or alias.name]}
                    )
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                names = [alias.name for alias in node.names]
                imports.append({"module": module, "names": names})
        return imports

    def _extract_code_snippet(
        self, content: str, start_line: int, end_line: Optional[int] = None
    ) -> str:
        lines = content.split("\n")
        start_idx = max(0, start_line - 1)
        end_idx = end_line if end_line else start_line
        snippet_lines = lines[start_idx:min(end_idx, start_idx + 10)]
        return "\n".join(snippet_lines)

    def _get_name(self, node: ast.AST) -> Optional[str]:
        if isinstance(node, ast.Name):
            return node.id
        elif isinstance(node, ast.Attribute):
            parts = []
            current = node
            while isinstance(current, ast.Attribute):
                parts.insert(0, current.attr)
                current = current.value
            if isinstance(current, ast.Name):
                parts.insert(0, current.id)
            return ".".join(parts) if parts else None
        return None


indexer_service = IndexerService()
