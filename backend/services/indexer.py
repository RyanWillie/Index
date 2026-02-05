"""Code indexing service - extracts components and relationships from code."""
import ast
import os
from pathlib import Path
from typing import List, Dict, Optional, Union

from database.graph_store import graph_store
from api.websocket import websocket_manager
from models.domain import Component, Relationship


class IndexerService:
    """Handles code indexing and AST parsing."""

    def __init__(self):
        """Initialize indexer service."""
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
        }
        self.skip_files = {
            "__init__.py",  # Often empty, adds noise
        }

    async def index_project(self, project_id: str, path: str) -> None:
        """Index a Python project.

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

            # Phase 1: Structural indexing (50% of progress)
            print(f"Sending initial progress event for project {project_id}")
            await websocket_manager.send_message(
                project_id,
                "indexing_progress",
                {"progress": 0.0, "phase": "structural", "message": "Starting indexing..."},
            )

            # Find all Python files
            python_files = self._find_python_files(path)
            print(f"Found {len(python_files)} Python files")

            if not python_files:
                await graph_store.update_project(project_id, status="error")
                await websocket_manager.send_message(
                    project_id,
                    "indexing_error",
                    {"error": "No Python files found in project"},
                )
                return

            # Index files with progress updates
            total_files = len(python_files)
            for i, file_path in enumerate(python_files):
                await self._index_file(project_id, path, file_path)

                # Send progress update every 10 files or at completion
                if (i + 1) % 10 == 0 or i == total_files - 1:
                    progress = (i + 1) / total_files * 0.5  # 0-50%
                    await websocket_manager.send_message(
                        project_id,
                        "indexing_progress",
                        {
                            "progress": progress,
                            "phase": "structural",
                            "message": f"Indexed {i + 1}/{total_files} files",
                        },
                    )

            print(f"Structural indexing complete for project {project_id}")

            # Phase 2: Architecture analysis via Index Agent (50-100% of progress)
            await websocket_manager.send_message(
                project_id,
                "indexing_progress",
                {"progress": 0.5, "phase": "architecture", "message": "Starting architecture analysis..."},
            )

            # Import here to avoid circular dependency
            from services.index_agent import index_agent

            await index_agent.analyze(project_id)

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

    def _find_python_files(self, root_path: str) -> List[str]:
        """Find all Python files in a directory.

        Args:
            root_path: Root directory path

        Returns:
            List of Python file paths
        """
        python_files = []
        root = Path(root_path)

        for file_path in root.rglob("*.py"):
            # Skip directories we want to ignore
            if any(skip in file_path.parts for skip in self.skip_dirs):
                continue

            # Skip specific files
            if file_path.name in self.skip_files:
                continue

            python_files.append(str(file_path))

        return sorted(python_files)

    async def _index_file(self, project_id: str, root_path: str, file_path: str) -> None:
        """Index a single Python file.

        Args:
            project_id: Project ID
            root_path: Project root path
            file_path: File path to index
        """
        try:
            # Read file content
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()

            # Parse with AST
            tree = ast.parse(content, filename=file_path)

            # Get relative path for cleaner display
            rel_path = os.path.relpath(file_path, root_path)

            # Extract module-level info
            module_name = self._path_to_module_name(rel_path)

            # Index module as a component
            module_id = self._generate_id(project_id, module_name)
            module_component = Component(
                id=module_id,
                project_id=project_id,
                name=module_name,
                type="module",
                file_path=rel_path,
                line_number=1,
                metadata={"full_path": file_path},
            )
            await graph_store.create_component(module_component)

            # Extract imports
            imports = self._extract_imports(tree)
            await self._index_imports(project_id, module_id, imports)

            # Extract classes and functions
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    await self._index_class(project_id, module_id, node, rel_path, content)
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.col_offset == 0:
                    # Only top-level functions (col_offset == 0)
                    await self._index_function(
                        project_id, module_id, node, rel_path, content, is_method=False
                    )

        except SyntaxError as e:
            # Skip files with syntax errors (might be Python 2 code)
            print(f"Syntax error in {file_path}: {e}")
            await graph_store.log_error(
                "indexer_syntax", f"Syntax error in {file_path}: {e}", project_id=project_id
            )
        except Exception as e:
            print(f"Error indexing file {file_path}: {e}")
            await graph_store.log_error(
                "indexer_file", f"Error in {file_path}: {e}", project_id=project_id
            )

    async def _index_class(
        self,
        project_id: str,
        module_id: str,
        node: ast.ClassDef,
        file_path: str,
        content: str,
    ) -> None:
        """Index a class definition.

        Args:
            project_id: Project ID
            module_id: Parent module ID
            node: AST ClassDef node
            file_path: File path
            content: File content
        """
        class_name = node.name
        class_id = self._generate_id(module_id, class_name)

        # Extract code snippet
        code_snippet = self._extract_code_snippet(content, node.lineno, node.end_lineno)

        # Extract base classes
        base_classes = [self._get_name(base) for base in node.bases]

        # Create component
        component = Component(
            id=class_id,
            project_id=project_id,
            name=class_name,
            type="class",
            file_path=file_path,
            line_number=node.lineno,
            code_snippet=code_snippet,
            metadata={
                "bases": base_classes,
                "methods": [m.name for m in node.body if isinstance(m, ast.FunctionDef)],
                "docstring": ast.get_docstring(node),
            },
        )
        await graph_store.create_component(component)

        # Create relationship to module
        rel = Relationship(
            id=self._relationship_id(module_id, "contains", class_id),
            project_id=project_id,
            source_id=module_id,
            target_id=class_id,
            type="contains",
            metadata={},
        )
        await graph_store.create_relationship(rel)

        # Index inheritance relationships (will resolve later)
        for base_class in base_classes:
            if base_class and base_class != "object":
                # Store inheritance info in metadata for now
                # Will create relationships after all components are indexed
                pass

        # Index methods
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                await self._index_function(
                    project_id, class_id, item, file_path, content, is_method=True
                )

    async def _index_function(
        self,
        project_id: str,
        parent_id: str,
        node: Union[ast.FunctionDef, ast.AsyncFunctionDef],
        file_path: str,
        content: str,
        is_method: bool = False,
    ) -> None:
        """Index a function or method definition.

        Args:
            project_id: Project ID
            parent_id: Parent (module or class) ID
            node: AST FunctionDef node
            file_path: File path
            content: File content
            is_method: Whether this is a method
        """
        func_name = node.name
        func_id = self._generate_id(parent_id, func_name)

        # Extract code snippet
        code_snippet = self._extract_code_snippet(content, node.lineno, node.end_lineno)

        # Extract function calls
        calls = self._extract_function_calls(node)

        # Extract parameters
        params = [arg.arg for arg in node.args.args]

        # Create component
        component = Component(
            id=func_id,
            project_id=project_id,
            name=func_name,
            type="method" if is_method else "function",
            file_path=file_path,
            line_number=node.lineno,
            code_snippet=code_snippet,
            metadata={
                "params": params,
                "calls": calls,
                "docstring": ast.get_docstring(node),
                "is_async": isinstance(node, ast.AsyncFunctionDef),
            },
        )
        await graph_store.create_component(component)

        # Create relationship to parent
        rel = Relationship(
            id=self._relationship_id(parent_id, "contains", func_id),
            project_id=project_id,
            source_id=parent_id,
            target_id=func_id,
            type="contains",
            metadata={},
        )
        await graph_store.create_relationship(rel)

        # Store function calls for later relationship creation
        # (after all components are indexed)

    async def _index_imports(
        self, project_id: str, module_id: str, imports: List[Dict[str, str]]
    ) -> None:
        """Index import statements.

        Args:
            project_id: Project ID
            module_id: Module ID
            imports: List of import info dicts
        """
        for imp in imports:
            module_name = imp["module"]
            names = imp.get("names", [])

            # Try to find the imported module in our project
            target_component = await graph_store.find_component_by_name(
                project_id, module_name
            )

            if target_component:
                # Create import relationship
                rel = Relationship(
                    id=self._relationship_id(module_id, "imports", target_component.id),
                    project_id=project_id,
                    source_id=module_id,
                    target_id=target_component.id,
                    type="imports",
                    metadata={"names": names},
                )
                await graph_store.create_relationship(rel)

    def _extract_imports(self, tree: ast.AST) -> List[Dict[str, str]]:
        """Extract import statements from AST.

        Args:
            tree: AST tree

        Returns:
            List of import info dicts
        """
        imports = []

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(
                        {
                            "module": alias.name,
                            "names": [alias.asname or alias.name],
                        }
                    )
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                names = [alias.name for alias in node.names]
                imports.append({"module": module, "names": names})

        return imports

    def _extract_function_calls(
        self, node: Union[ast.FunctionDef, ast.AsyncFunctionDef]
    ) -> List[str]:
        """Extract function calls from a function.

        Args:
            node: FunctionDef or AsyncFunctionDef node

        Returns:
            List of called function names
        """
        calls = []

        for child in ast.walk(node):
            if isinstance(child, ast.Call):
                func_name = self._get_name(child.func)
                if func_name:
                    calls.append(func_name)

        return list(set(calls))  # Remove duplicates

    def _extract_code_snippet(
        self, content: str, start_line: int, end_line: Optional[int] = None
    ) -> str:
        """Extract code snippet from content.

        Args:
            content: File content
            start_line: Start line (1-indexed)
            end_line: End line (1-indexed), or None for single line

        Returns:
            Code snippet (max 10 lines)
        """
        lines = content.split("\n")
        start_idx = max(0, start_line - 1)
        end_idx = end_line if end_line else start_line

        # Limit to 10 lines max
        snippet_lines = lines[start_idx:min(end_idx, start_idx + 10)]
        return "\n".join(snippet_lines)

    def _get_name(self, node: ast.AST) -> Optional[str]:
        """Get name from an AST node.

        Args:
            node: AST node

        Returns:
            Name string or None
        """
        if isinstance(node, ast.Name):
            return node.id
        elif isinstance(node, ast.Attribute):
            # For chained attributes like a.b.c, return the full chain
            parts = []
            current = node
            while isinstance(current, ast.Attribute):
                parts.insert(0, current.attr)
                current = current.value
            if isinstance(current, ast.Name):
                parts.insert(0, current.id)
            return ".".join(parts) if parts else None
        return None

    def _path_to_module_name(self, rel_path: str) -> str:
        """Convert file path to module name.

        Args:
            rel_path: Relative file path

        Returns:
            Module name
        """
        # Remove .py extension and convert slashes to dots
        module = rel_path.replace(".py", "").replace("/", ".").replace("\\", ".")
        return module

    def _generate_id(self, *parts: str) -> str:
        """Generate a hierarchical component ID.

        Args:
            parts: ID parts to join

        Returns:
            Hierarchical ID
        """
        return "::".join([p for p in parts if p])

    def _relationship_id(self, source_id: str, rel_type: str, target_id: str) -> str:
        """Generate a stable relationship ID.

        Args:
            source_id: Source component ID
            rel_type: Relationship type
            target_id: Target component ID

        Returns:
            Relationship ID
        """
        return f"{source_id}->{rel_type}->{target_id}"


indexer_service = IndexerService()
