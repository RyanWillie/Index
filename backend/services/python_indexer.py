"""Python language indexer using tree-sitter."""
import os
import re
from typing import List, Optional, Set

import tree_sitter_python as tspython
from tree_sitter import Language, Parser, Node

from models.domain import Component, Relationship
from services.language_indexer import IndexResult

PY_LANGUAGE = Language(tspython.language())


class PythonIndexer:
    """Indexes Python source files using tree-sitter."""

    @property
    def language(self) -> str:
        return "python"

    @property
    def extensions(self) -> Set[str]:
        return {".py"}

    def index_file(
        self,
        project_id: str,
        root_path: str,
        file_path: str,
    ) -> IndexResult:
        """Parse a Python file and extract components and relationships."""
        result = IndexResult()

        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
        source_bytes = content.encode("utf-8")

        parser = Parser(PY_LANGUAGE)
        tree = parser.parse(source_bytes)

        rel_path = os.path.relpath(file_path, root_path)
        module_name = self._path_to_module_name(rel_path)
        module_id = self._generate_id(project_id, module_name)

        # Module component
        result.components.append(
            Component(
                id=module_id,
                project_id=project_id,
                name=module_name,
                type="module",
                file_path=rel_path,
                line_number=1,
                language="python",
                metadata={"full_path": file_path},
            )
        )

        # Extract imports
        imports = self._extract_imports(tree.root_node, source_bytes)

        # Walk top-level statements
        for child in tree.root_node.children:
            if child.type == "class_definition":
                self._index_class(
                    project_id, module_id, child, rel_path, content, source_bytes, result
                )
            elif child.type in ("function_definition", "decorated_definition"):
                func_node = child
                decorators = []
                if child.type == "decorated_definition":
                    decorators = self._extract_decorators(child, source_bytes)
                    # The actual function is the last child of decorated_definition
                    for sub in child.children:
                        if sub.type in ("function_definition", "class_definition"):
                            func_node = sub
                            break
                    if func_node.type == "class_definition":
                        self._index_class(
                            project_id, module_id, func_node, rel_path, content,
                            source_bytes, result, decorators=decorators
                        )
                        continue
                self._index_function(
                    project_id, module_id, func_node, rel_path, content,
                    source_bytes, result, is_method=False, decorators=decorators
                )

        # Store import info for later relationship resolution
        result._imports = imports  # type: ignore[attr-defined]
        result._module_id = module_id  # type: ignore[attr-defined]

        return result

    # ------------------------------------------------------------------
    # Class indexing
    # ------------------------------------------------------------------

    def _index_class(
        self,
        project_id: str,
        module_id: str,
        node: Node,
        file_path: str,
        content: str,
        source_bytes: bytes,
        result: IndexResult,
        decorators: Optional[List[str]] = None,
    ) -> None:
        class_name = self._node_text(node.child_by_field_name("name"), source_bytes)
        if not class_name:
            return
        class_id = self._generate_id(module_id, class_name)

        line_number = node.start_point[0] + 1
        code_snippet = self._extract_code_snippet(content, line_number, node.end_point[0] + 1)

        # Base classes
        base_classes = self._extract_bases(node, source_bytes)

        # Method names (quick scan)
        method_names = []
        body = node.child_by_field_name("body")
        if body:
            for child in body.children:
                func = child
                if child.type == "decorated_definition":
                    for sub in child.children:
                        if sub.type == "function_definition":
                            func = sub
                            break
                if func.type == "function_definition":
                    fname = self._node_text(func.child_by_field_name("name"), source_bytes)
                    if fname:
                        method_names.append(fname)

        # Docstring
        docstring = self._extract_docstring(node, source_bytes)

        metadata = {
            "bases": base_classes,
            "methods": method_names,
            "docstring": docstring,
        }
        if decorators:
            metadata["decorators"] = decorators

        # Detect route paths from decorators
        route_path, http_method = self._extract_route_info(decorators or [])
        if route_path:
            metadata["route_path"] = route_path
            metadata["http_method"] = http_method

        result.components.append(
            Component(
                id=class_id,
                project_id=project_id,
                name=class_name,
                type="class",
                file_path=file_path,
                line_number=line_number,
                language="python",
                code_snippet=code_snippet,
                metadata=metadata,
            )
        )

        # Contains relationship
        result.relationships.append(
            Relationship(
                id=self._relationship_id(module_id, "contains", class_id),
                project_id=project_id,
                source_id=module_id,
                target_id=class_id,
                type="contains",
                metadata={},
            )
        )

        # Index methods
        if body:
            for child in body.children:
                func_node = child
                method_decorators = []
                if child.type == "decorated_definition":
                    method_decorators = self._extract_decorators(child, source_bytes)
                    for sub in child.children:
                        if sub.type == "function_definition":
                            func_node = sub
                            break
                if func_node.type == "function_definition":
                    self._index_function(
                        project_id, class_id, func_node, file_path, content,
                        source_bytes, result, is_method=True, decorators=method_decorators
                    )

    # ------------------------------------------------------------------
    # Function / method indexing
    # ------------------------------------------------------------------

    def _index_function(
        self,
        project_id: str,
        parent_id: str,
        node: Node,
        file_path: str,
        content: str,
        source_bytes: bytes,
        result: IndexResult,
        is_method: bool = False,
        decorators: Optional[List[str]] = None,
    ) -> None:
        func_name = self._node_text(node.child_by_field_name("name"), source_bytes)
        if not func_name:
            return
        func_id = self._generate_id(parent_id, func_name)

        line_number = node.start_point[0] + 1
        code_snippet = self._extract_code_snippet(content, line_number, node.end_point[0] + 1)

        # Parameters
        params = self._extract_params(node, source_bytes)

        # Function calls
        calls = self._extract_function_calls(node, source_bytes)

        # Is async?
        is_async = any(
            c.type == "async" or (c.type == "keyword" and self._node_text(c, source_bytes) == "async")
            for c in (node.prev_named_sibling.children if node.prev_named_sibling and node.prev_named_sibling.type == "decorated_definition" else [])
        ) if False else False

        # Check for async keyword directly in the text before the function
        func_text_start = source_bytes[node.start_byte:min(node.start_byte + 20, len(source_bytes))].decode("utf-8", errors="replace")
        is_async = func_text_start.strip().startswith("async ")

        # Docstring
        docstring = self._extract_docstring(node, source_bytes)

        metadata = {
            "params": params,
            "calls": calls,
            "docstring": docstring,
            "is_async": is_async,
        }
        if decorators:
            metadata["decorators"] = decorators

        # Detect route paths from decorators
        route_path, http_method = self._extract_route_info(decorators or [])
        if route_path:
            metadata["route_path"] = route_path
            metadata["http_method"] = http_method

        # Detect WebSocket events emitted
        ws_events = self._extract_ws_events_emitted(node, source_bytes)
        if ws_events:
            metadata["ws_events_emitted"] = ws_events

        result.components.append(
            Component(
                id=func_id,
                project_id=project_id,
                name=func_name,
                type="method" if is_method else "function",
                file_path=file_path,
                line_number=line_number,
                language="python",
                code_snippet=code_snippet,
                metadata=metadata,
            )
        )

        # Contains relationship
        result.relationships.append(
            Relationship(
                id=self._relationship_id(parent_id, "contains", func_id),
                project_id=project_id,
                source_id=parent_id,
                target_id=func_id,
                type="contains",
                metadata={},
            )
        )

    # ------------------------------------------------------------------
    # Extraction helpers
    # ------------------------------------------------------------------

    def _extract_imports(self, root: Node, source_bytes: bytes) -> List[dict]:
        """Extract import statements from the tree."""
        imports = []
        for child in root.children:
            if child.type == "import_statement":
                # import x, import x.y, import x as y
                for name_node in child.children:
                    if name_node.type == "dotted_name":
                        module = self._node_text(name_node, source_bytes)
                        if module:
                            imports.append({"module": module, "names": [module.split(".")[-1]]})
                    elif name_node.type == "aliased_import":
                        dotted = name_node.child_by_field_name("name")
                        alias = name_node.child_by_field_name("alias")
                        module = self._node_text(dotted, source_bytes) if dotted else None
                        alias_text = self._node_text(alias, source_bytes) if alias else None
                        if module:
                            imports.append({"module": module, "names": [alias_text or module]})
            elif child.type == "import_from_statement":
                module_node = child.child_by_field_name("module_name")
                module = self._node_text(module_node, source_bytes) if module_node else ""
                names = []
                for sub in child.children:
                    if sub.type == "dotted_name" and sub != module_node:
                        names.append(self._node_text(sub, source_bytes) or "")
                    elif sub.type == "aliased_import":
                        name_part = sub.child_by_field_name("name")
                        if name_part:
                            names.append(self._node_text(name_part, source_bytes) or "")
                    elif sub.type == "import_prefix":
                        continue
                # If names is still empty, look in import_list or identifier children
                if not names:
                    for sub in child.children:
                        if sub.type == "identifier":
                            names.append(self._node_text(sub, source_bytes) or "")
                if module or names:
                    imports.append({"module": module or "", "names": names})
        return imports

    def _extract_bases(self, class_node: Node, source_bytes: bytes) -> List[str]:
        """Extract base class names from a class definition."""
        bases = []
        superclasses = class_node.child_by_field_name("superclasses")
        if superclasses:
            for child in superclasses.children:
                if child.type in ("identifier", "dotted_name", "attribute"):
                    text = self._node_text(child, source_bytes)
                    if text:
                        bases.append(text)
        return bases

    def _extract_params(self, func_node: Node, source_bytes: bytes) -> List[str]:
        """Extract parameter names from a function definition."""
        params = []
        parameters = func_node.child_by_field_name("parameters")
        if parameters:
            for child in parameters.children:
                if child.type == "identifier":
                    params.append(self._node_text(child, source_bytes) or "")
                elif child.type in ("default_parameter", "typed_parameter", "typed_default_parameter"):
                    name = child.child_by_field_name("name")
                    if name:
                        params.append(self._node_text(name, source_bytes) or "")
                elif child.type == "list_splat_pattern":
                    for sub in child.children:
                        if sub.type == "identifier":
                            params.append("*" + (self._node_text(sub, source_bytes) or ""))
                elif child.type == "dictionary_splat_pattern":
                    for sub in child.children:
                        if sub.type == "identifier":
                            params.append("**" + (self._node_text(sub, source_bytes) or ""))
        return params

    def _extract_function_calls(self, node: Node, source_bytes: bytes) -> List[str]:
        """Recursively extract function call names from a node."""
        calls: Set[str] = set()
        self._walk_calls(node, source_bytes, calls)
        return list(calls)

    def _walk_calls(self, node: Node, source_bytes: bytes, calls: Set[str]) -> None:
        if node.type == "call":
            func = node.child_by_field_name("function")
            if func:
                name = self._node_text(func, source_bytes)
                if name:
                    calls.add(name)
        for child in node.children:
            self._walk_calls(child, source_bytes, calls)

    def _extract_decorators(self, decorated_node: Node, source_bytes: bytes) -> List[str]:
        """Extract decorator strings from a decorated_definition node."""
        decorators = []
        for child in decorated_node.children:
            if child.type == "decorator":
                text = self._node_text(child, source_bytes)
                if text:
                    # Remove leading @
                    decorators.append(text.lstrip("@").strip())
        return decorators

    def _extract_route_info(self, decorators: List[str]) -> tuple:
        """Extract FastAPI route path and HTTP method from decorators.

        Returns:
            (route_path, http_method) or (None, None)
        """
        route_pattern = re.compile(
            r'(?:router|app)\.(get|post|put|delete|patch|options|head|websocket)\s*\(\s*["\']([^"\']+)["\']'
        )
        for dec in decorators:
            match = route_pattern.search(dec)
            if match:
                return match.group(2), match.group(1).upper()
        return None, None

    def _extract_ws_events_emitted(self, func_node: Node, source_bytes: bytes) -> List[str]:
        """Extract WebSocket event types emitted via websocket_manager.send_message."""
        events = []
        text = self._node_text(func_node, source_bytes) or ""
        # Match: websocket_manager.send_message(..., "event_type", ...) or send_message(pid, "event_type", ...)
        pattern = re.compile(r'send_message\s*\([^,]+,\s*["\']([^"\']+)["\']')
        for match in pattern.finditer(text):
            events.append(match.group(1))
        return list(set(events))

    def _extract_docstring(self, node: Node, source_bytes: bytes) -> Optional[str]:
        """Extract docstring from a class or function definition."""
        body = node.child_by_field_name("body")
        if body and body.children:
            first_stmt = body.children[0]
            if first_stmt.type == "expression_statement":
                expr = first_stmt.children[0] if first_stmt.children else None
                if expr and expr.type == "string":
                    text = self._node_text(expr, source_bytes) or ""
                    # Strip triple quotes
                    for quote in ('"""', "'''"):
                        if text.startswith(quote) and text.endswith(quote):
                            return text[3:-3].strip()
                    # Single-quoted string docstring
                    if len(text) >= 2:
                        return text[1:-1].strip()
        return None

    def _extract_code_snippet(
        self, content: str, start_line: int, end_line: Optional[int] = None
    ) -> str:
        """Extract code snippet, capped at 10 lines."""
        lines = content.split("\n")
        start_idx = max(0, start_line - 1)
        end_idx = end_line if end_line else start_line
        snippet_lines = lines[start_idx:min(end_idx, start_idx + 10)]
        return "\n".join(snippet_lines)

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    @staticmethod
    def _node_text(node: Optional[Node], source_bytes: bytes) -> Optional[str]:
        if node is None:
            return None
        return source_bytes[node.start_byte:node.end_byte].decode("utf-8", errors="replace")

    @staticmethod
    def _path_to_module_name(rel_path: str) -> str:
        module = rel_path.replace(".py", "").replace("/", ".").replace("\\", ".")
        return module

    @staticmethod
    def _generate_id(*parts: str) -> str:
        return "::".join([p for p in parts if p])

    @staticmethod
    def _relationship_id(source_id: str, rel_type: str, target_id: str) -> str:
        return f"{source_id}->{rel_type}->{target_id}"
