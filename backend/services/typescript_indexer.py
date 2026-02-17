"""TypeScript/JavaScript language indexer using tree-sitter."""
import os
import re
from typing import Dict, List, Optional, Set, Tuple

import tree_sitter_javascript as tsjavascript
import tree_sitter_typescript as tstypescript
from tree_sitter import Language, Parser, Node

from models.domain import Component, Relationship
from services.language_indexer import IndexResult

TS_LANGUAGE = Language(tstypescript.language_typescript())
TSX_LANGUAGE = Language(tstypescript.language_tsx())
JS_LANGUAGE = Language(tsjavascript.language())


def _parser_for_extension(ext: str) -> Parser:
    """Get a tree-sitter parser for the given file extension."""
    if ext == ".tsx":
        return Parser(TSX_LANGUAGE)
    elif ext == ".jsx":
        # JSX uses the JavaScript grammar (tree-sitter-javascript handles JSX)
        return Parser(JS_LANGUAGE)
    elif ext == ".ts":
        return Parser(TS_LANGUAGE)
    else:  # .js
        return Parser(JS_LANGUAGE)


def _language_for_extension(ext: str) -> str:
    """Get the language name for a file extension."""
    if ext in (".ts", ".tsx"):
        return "typescript"
    return "javascript"


class TypeScriptIndexer:
    """Indexes TypeScript/JavaScript source files using tree-sitter."""

    @property
    def language(self) -> str:
        return "typescript"

    @property
    def extensions(self) -> Set[str]:
        return {".ts", ".tsx", ".js", ".jsx"}

    def index_file(
        self,
        project_id: str,
        root_path: str,
        file_path: str,
    ) -> IndexResult:
        """Parse a TS/JS file and extract components and relationships."""
        result = IndexResult()

        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
        source_bytes = content.encode("utf-8")

        _, ext = os.path.splitext(file_path)
        parser = _parser_for_extension(ext)
        tree = parser.parse(source_bytes)
        lang = _language_for_extension(ext)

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
                language=lang,
                metadata={"full_path": file_path},
            )
        )

        # Track exported names for barrel file detection
        exported_names: List[str] = []

        # Extract imports
        imports = self._extract_imports(tree.root_node, source_bytes)

        # Walk top-level statements
        for child in tree.root_node.children:
            self._process_top_level_node(
                child, project_id, module_id, rel_path, content, source_bytes,
                lang, result, exported_names,
            )

        # Store import/export info for later resolution
        result._imports = imports  # type: ignore[attr-defined]
        result._module_id = module_id  # type: ignore[attr-defined]
        if exported_names:
            # Update module metadata with exports
            result.components[0].metadata["exports"] = exported_names

        return result

    def _process_top_level_node(
        self,
        node: Node,
        project_id: str,
        module_id: str,
        file_path: str,
        content: str,
        source_bytes: bytes,
        lang: str,
        result: IndexResult,
        exported_names: List[str],
    ) -> None:
        """Process a top-level AST node."""
        # Handle export wrappers
        actual_node = node
        is_exported = False

        if node.type in ("export_statement", "export_default_declaration"):
            is_exported = True
            # The exported declaration is a child
            for child in node.children:
                if child.type not in ("export", "default", "{", "}", ",", "from", "string", "identifier", ";"):
                    actual_node = child
                    break

            # Handle re-exports: export { x } from './module'
            if node.type == "export_statement":
                self._extract_reexports(node, source_bytes, exported_names)

        # Class declaration
        if actual_node.type == "class_declaration":
            name = self._index_class(
                project_id, module_id, actual_node, file_path, content,
                source_bytes, lang, result
            )
            if name and is_exported:
                exported_names.append(name)

        # Function declaration
        elif actual_node.type == "function_declaration":
            name = self._index_function_declaration(
                project_id, module_id, actual_node, file_path, content,
                source_bytes, lang, result
            )
            if name and is_exported:
                exported_names.append(name)

        # Variable declarations (arrow functions, React components, hooks)
        elif actual_node.type in ("lexical_declaration", "variable_declaration"):
            names = self._index_variable_declaration(
                project_id, module_id, actual_node, file_path, content,
                source_bytes, lang, result
            )
            if is_exported:
                exported_names.extend(names)

        # Interface declaration (TypeScript)
        elif actual_node.type == "interface_declaration":
            name = self._index_interface(
                project_id, module_id, actual_node, file_path, content,
                source_bytes, lang, result
            )
            if name and is_exported:
                exported_names.append(name)

        # Type alias declaration (TypeScript)
        elif actual_node.type == "type_alias_declaration":
            name = self._index_type_alias(
                project_id, module_id, actual_node, file_path, content,
                source_bytes, lang, result
            )
            if name and is_exported:
                exported_names.append(name)

        # Enum declaration (TypeScript)
        elif actual_node.type == "enum_declaration":
            name = self._index_enum(
                project_id, module_id, actual_node, file_path, content,
                source_bytes, lang, result
            )
            if name and is_exported:
                exported_names.append(name)

    # ------------------------------------------------------------------
    # Class
    # ------------------------------------------------------------------

    def _index_class(
        self, project_id: str, module_id: str, node: Node,
        file_path: str, content: str, source_bytes: bytes, lang: str,
        result: IndexResult,
    ) -> Optional[str]:
        class_name = self._node_text(node.child_by_field_name("name"), source_bytes)
        if not class_name:
            return None
        class_id = self._generate_id(module_id, class_name)

        line_number = node.start_point[0] + 1
        code_snippet = self._extract_code_snippet(content, line_number, node.end_point[0] + 1)

        # Base class / extends
        bases = []
        heritage = node.child_by_field_name("heritage") if hasattr(node, "child_by_field_name") else None
        if not heritage:
            for child in node.children:
                if child.type == "class_heritage":
                    heritage = child
                    break
        if heritage:
            for child in heritage.children:
                if child.type in ("identifier", "type_identifier", "nested_identifier"):
                    bases.append(self._node_text(child, source_bytes) or "")

        # Methods
        method_names = []
        body = node.child_by_field_name("body")
        if body:
            for child in body.children:
                if child.type in ("method_definition", "public_field_definition"):
                    name_node = child.child_by_field_name("name")
                    if name_node:
                        method_names.append(self._node_text(name_node, source_bytes) or "")

        metadata: Dict = {
            "bases": bases,
            "methods": method_names,
        }

        result.components.append(
            Component(
                id=class_id, project_id=project_id, name=class_name,
                type="class", file_path=file_path, line_number=line_number,
                language=lang, code_snippet=code_snippet, metadata=metadata,
            )
        )
        result.relationships.append(
            Relationship(
                id=self._relationship_id(module_id, "contains", class_id),
                project_id=project_id, source_id=module_id, target_id=class_id,
                type="contains", metadata={},
            )
        )

        # Index methods
        if body:
            for child in body.children:
                if child.type == "method_definition":
                    self._index_method(
                        project_id, class_id, child, file_path, content,
                        source_bytes, lang, result,
                    )

        return class_name

    def _index_method(
        self, project_id: str, class_id: str, node: Node,
        file_path: str, content: str, source_bytes: bytes, lang: str,
        result: IndexResult,
    ) -> None:
        method_name = self._node_text(node.child_by_field_name("name"), source_bytes)
        if not method_name:
            return
        method_id = self._generate_id(class_id, method_name)

        line_number = node.start_point[0] + 1
        code_snippet = self._extract_code_snippet(content, line_number, node.end_point[0] + 1)
        params = self._extract_params(node, source_bytes)
        calls = self._extract_function_calls(node, source_bytes)

        metadata: Dict = {"params": params, "calls": calls}

        api_calls = self._extract_api_calls(node, source_bytes)
        if api_calls:
            metadata["api_calls"] = api_calls

        ws_events = self._extract_ws_events_handled(node, source_bytes)
        if ws_events:
            metadata["ws_events_handled"] = ws_events

        result.components.append(
            Component(
                id=method_id, project_id=project_id, name=method_name,
                type="method", file_path=file_path, line_number=line_number,
                language=lang, code_snippet=code_snippet,
                metadata=metadata,
            )
        )
        result.relationships.append(
            Relationship(
                id=self._relationship_id(class_id, "contains", method_id),
                project_id=project_id, source_id=class_id, target_id=method_id,
                type="contains", metadata={},
            )
        )

    # ------------------------------------------------------------------
    # Function declarations
    # ------------------------------------------------------------------

    def _index_function_declaration(
        self, project_id: str, module_id: str, node: Node,
        file_path: str, content: str, source_bytes: bytes, lang: str,
        result: IndexResult,
    ) -> Optional[str]:
        func_name = self._node_text(node.child_by_field_name("name"), source_bytes)
        if not func_name:
            return None
        func_id = self._generate_id(module_id, func_name)

        line_number = node.start_point[0] + 1
        code_snippet = self._extract_code_snippet(content, line_number, node.end_point[0] + 1)
        params = self._extract_params(node, source_bytes)
        calls = self._extract_function_calls(node, source_bytes)
        is_async = self._is_async_function(node, source_bytes)

        # Detect React component: PascalCase + returns JSX
        comp_type = "function"
        hooks_used: List[str] = []
        if self._is_react_component(func_name, node, source_bytes):
            comp_type = "component"
            hooks_used = self._extract_hooks_used(node, source_bytes)

        # Detect hook: starts with "use"
        if func_name.startswith("use") and len(func_name) > 3 and func_name[3].isupper():
            comp_type = "hook"
            hooks_used = self._extract_hooks_used(node, source_bytes)

        metadata: Dict = {
            "params": params,
            "calls": calls,
            "is_async": is_async,
        }

        # API call detection
        api_calls = self._extract_api_calls(node, source_bytes)
        if api_calls:
            metadata["api_calls"] = api_calls

        # WebSocket event handling detection
        ws_events = self._extract_ws_events_handled(node, source_bytes)
        if ws_events:
            metadata["ws_events_handled"] = ws_events

        if hooks_used:
            metadata["hooks_used"] = hooks_used

        result.components.append(
            Component(
                id=func_id, project_id=project_id, name=func_name,
                type=comp_type, file_path=file_path, line_number=line_number,
                language=lang, code_snippet=code_snippet, metadata=metadata,
            )
        )
        result.relationships.append(
            Relationship(
                id=self._relationship_id(module_id, "contains", func_id),
                project_id=project_id, source_id=module_id, target_id=func_id,
                type="contains", metadata={},
            )
        )
        return func_name

    # ------------------------------------------------------------------
    # Variable declarations (arrow functions, const components)
    # ------------------------------------------------------------------

    def _index_variable_declaration(
        self, project_id: str, module_id: str, node: Node,
        file_path: str, content: str, source_bytes: bytes, lang: str,
        result: IndexResult,
    ) -> List[str]:
        """Index variable declarations, extracting arrow functions and components."""
        names = []
        for child in node.children:
            if child.type == "variable_declarator":
                name_node = child.child_by_field_name("name")
                value_node = child.child_by_field_name("value")

                if not name_node or not value_node:
                    continue

                var_name = self._node_text(name_node, source_bytes)
                if not var_name:
                    continue

                # Only index if the value is a function-like expression
                if value_node.type in ("arrow_function", "function", "function_expression"):
                    name = self._index_arrow_function(
                        project_id, module_id, var_name, child, value_node,
                        file_path, content, source_bytes, lang, result,
                    )
                    if name:
                        names.append(name)

                # Also detect: const Foo: React.FC = ... or const Foo = React.memo(...)
                elif value_node.type == "call_expression":
                    # Check if it wraps a function (React.memo, React.forwardRef, etc.)
                    func_node = value_node.child_by_field_name("function")
                    if func_node:
                        func_text = self._node_text(func_node, source_bytes) or ""
                        react_wrappers = {"React.memo", "memo", "React.forwardRef", "forwardRef", "React.lazy"}
                        if func_text in react_wrappers:
                            # Get the inner function argument
                            args = value_node.child_by_field_name("arguments")
                            if args:
                                for arg_child in args.children:
                                    if arg_child.type in ("arrow_function", "function", "function_expression"):
                                        name = self._index_arrow_function(
                                            project_id, module_id, var_name, child,
                                            arg_child, file_path, content, source_bytes,
                                            lang, result,
                                        )
                                        if name:
                                            names.append(name)
                                        break
        return names

    def _index_arrow_function(
        self, project_id: str, module_id: str, var_name: str,
        declarator_node: Node, func_node: Node,
        file_path: str, content: str, source_bytes: bytes, lang: str,
        result: IndexResult,
    ) -> Optional[str]:
        """Index an arrow function or function expression assigned to a variable."""
        func_id = self._generate_id(module_id, var_name)

        line_number = declarator_node.start_point[0] + 1
        code_snippet = self._extract_code_snippet(
            content, line_number, declarator_node.end_point[0] + 1
        )
        params = self._extract_params(func_node, source_bytes)
        calls = self._extract_function_calls(func_node, source_bytes)
        is_async = self._is_async_function(func_node, source_bytes)

        # Detect React component
        comp_type = "function"
        hooks_used: List[str] = []
        if self._is_react_component(var_name, func_node, source_bytes):
            comp_type = "component"
            hooks_used = self._extract_hooks_used(func_node, source_bytes)

        # Detect hook
        if var_name.startswith("use") and len(var_name) > 3 and var_name[3].isupper():
            comp_type = "hook"
            hooks_used = self._extract_hooks_used(func_node, source_bytes)

        metadata: Dict = {
            "params": params,
            "calls": calls,
            "is_async": is_async,
        }

        api_calls = self._extract_api_calls(func_node, source_bytes)
        if api_calls:
            metadata["api_calls"] = api_calls

        ws_events = self._extract_ws_events_handled(func_node, source_bytes)
        if ws_events:
            metadata["ws_events_handled"] = ws_events

        if hooks_used:
            metadata["hooks_used"] = hooks_used

        result.components.append(
            Component(
                id=func_id, project_id=project_id, name=var_name,
                type=comp_type, file_path=file_path, line_number=line_number,
                language=lang, code_snippet=code_snippet, metadata=metadata,
            )
        )
        result.relationships.append(
            Relationship(
                id=self._relationship_id(module_id, "contains", func_id),
                project_id=project_id, source_id=module_id, target_id=func_id,
                type="contains", metadata={},
            )
        )
        return var_name

    # ------------------------------------------------------------------
    # Interface, type alias, enum
    # ------------------------------------------------------------------

    def _index_interface(
        self, project_id: str, module_id: str, node: Node,
        file_path: str, content: str, source_bytes: bytes, lang: str,
        result: IndexResult,
    ) -> Optional[str]:
        name = self._node_text(node.child_by_field_name("name"), source_bytes)
        if not name:
            return None
        comp_id = self._generate_id(module_id, name)
        line_number = node.start_point[0] + 1
        code_snippet = self._extract_code_snippet(content, line_number, node.end_point[0] + 1)

        # Extract field names for type contract matching
        fields = self._extract_interface_fields(node, source_bytes)

        # Extract extends
        extends = []
        for child in node.children:
            if child.type == "extends_type_clause":
                for sub in child.children:
                    if sub.type in ("type_identifier", "identifier", "nested_type_identifier"):
                        extends.append(self._node_text(sub, source_bytes) or "")

        metadata: Dict = {"fields": fields}
        if extends:
            metadata["extends"] = extends

        result.components.append(
            Component(
                id=comp_id, project_id=project_id, name=name,
                type="interface", file_path=file_path, line_number=line_number,
                language=lang, code_snippet=code_snippet, metadata=metadata,
            )
        )
        result.relationships.append(
            Relationship(
                id=self._relationship_id(module_id, "contains", comp_id),
                project_id=project_id, source_id=module_id, target_id=comp_id,
                type="contains", metadata={},
            )
        )
        return name

    def _index_type_alias(
        self, project_id: str, module_id: str, node: Node,
        file_path: str, content: str, source_bytes: bytes, lang: str,
        result: IndexResult,
    ) -> Optional[str]:
        name = self._node_text(node.child_by_field_name("name"), source_bytes)
        if not name:
            return None
        comp_id = self._generate_id(module_id, name)
        line_number = node.start_point[0] + 1
        code_snippet = self._extract_code_snippet(content, line_number, node.end_point[0] + 1)

        result.components.append(
            Component(
                id=comp_id, project_id=project_id, name=name,
                type="type_alias", file_path=file_path, line_number=line_number,
                language=lang, code_snippet=code_snippet, metadata={},
            )
        )
        result.relationships.append(
            Relationship(
                id=self._relationship_id(module_id, "contains", comp_id),
                project_id=project_id, source_id=module_id, target_id=comp_id,
                type="contains", metadata={},
            )
        )
        return name

    def _index_enum(
        self, project_id: str, module_id: str, node: Node,
        file_path: str, content: str, source_bytes: bytes, lang: str,
        result: IndexResult,
    ) -> Optional[str]:
        name = self._node_text(node.child_by_field_name("name"), source_bytes)
        if not name:
            return None
        comp_id = self._generate_id(module_id, name)
        line_number = node.start_point[0] + 1
        code_snippet = self._extract_code_snippet(content, line_number, node.end_point[0] + 1)

        # Extract member names (enum_assignment or enum_member depending on grammar)
        members = []
        body = node.child_by_field_name("body")
        if body:
            for child in body.children:
                if child.type in ("enum_member", "enum_assignment"):
                    # Name might be a field or a property_identifier child
                    member_name = child.child_by_field_name("name")
                    if not member_name:
                        for sub in child.children:
                            if sub.type in ("property_identifier", "identifier"):
                                member_name = sub
                                break
                    if member_name:
                        members.append(self._node_text(member_name, source_bytes) or "")

        result.components.append(
            Component(
                id=comp_id, project_id=project_id, name=name,
                type="enum", file_path=file_path, line_number=line_number,
                language=lang, code_snippet=code_snippet,
                metadata={"members": members},
            )
        )
        result.relationships.append(
            Relationship(
                id=self._relationship_id(module_id, "contains", comp_id),
                project_id=project_id, source_id=module_id, target_id=comp_id,
                type="contains", metadata={},
            )
        )
        return name

    # ------------------------------------------------------------------
    # Extraction helpers
    # ------------------------------------------------------------------

    def _extract_imports(self, root: Node, source_bytes: bytes) -> List[dict]:
        """Extract import statements."""
        imports = []
        for child in root.children:
            if child.type == "import_statement":
                source_node = child.child_by_field_name("source")
                module = self._node_text(source_node, source_bytes) if source_node else ""
                # Strip quotes
                module = module.strip("'\"") if module else ""

                names = []
                for sub in child.children:
                    if sub.type == "import_clause":
                        for clause_child in sub.children:
                            if clause_child.type == "identifier":
                                names.append(self._node_text(clause_child, source_bytes) or "")
                            elif clause_child.type == "named_imports":
                                for spec in clause_child.children:
                                    if spec.type == "import_specifier":
                                        name_node = spec.child_by_field_name("name")
                                        if name_node:
                                            names.append(self._node_text(name_node, source_bytes) or "")
                            elif clause_child.type == "namespace_import":
                                for ns_child in clause_child.children:
                                    if ns_child.type == "identifier":
                                        names.append("* as " + (self._node_text(ns_child, source_bytes) or ""))

                if module:
                    imports.append({"module": module, "names": names or [module]})
        return imports

    def _extract_reexports(self, export_node: Node, source_bytes: bytes, exported_names: List[str]) -> None:
        """Extract re-exported names from export statements."""
        for child in export_node.children:
            if child.type == "export_clause":
                for spec in child.children:
                    if spec.type == "export_specifier":
                        name_node = spec.child_by_field_name("name")
                        if name_node:
                            exported_names.append(self._node_text(name_node, source_bytes) or "")

    def _extract_params(self, func_node: Node, source_bytes: bytes) -> List[str]:
        """Extract parameter names from a function."""
        params = []
        parameters = func_node.child_by_field_name("parameters") or func_node.child_by_field_name("parameter")
        if not parameters:
            # Arrow functions may use a single parameter without parens
            for child in func_node.children:
                if child.type == "formal_parameters":
                    parameters = child
                    break
                elif child.type == "identifier" and child == func_node.children[0]:
                    params.append(self._node_text(child, source_bytes) or "")
                    return params

        if parameters:
            for child in parameters.children:
                if child.type in ("identifier", "shorthand_property_identifier_pattern"):
                    params.append(self._node_text(child, source_bytes) or "")
                elif child.type in ("required_parameter", "optional_parameter"):
                    pattern = child.child_by_field_name("pattern")
                    if pattern:
                        params.append(self._node_text(pattern, source_bytes) or "")
                elif child.type == "rest_pattern":
                    for sub in child.children:
                        if sub.type == "identifier":
                            params.append("..." + (self._node_text(sub, source_bytes) or ""))
                elif child.type == "object_pattern":
                    params.append("{...}")
                elif child.type == "array_pattern":
                    params.append("[...]")
        return params

    def _extract_function_calls(self, node: Node, source_bytes: bytes) -> List[str]:
        """Recursively extract function call names."""
        calls: Set[str] = set()
        self._walk_calls(node, source_bytes, calls)
        return list(calls)

    def _walk_calls(self, node: Node, source_bytes: bytes, calls: Set[str]) -> None:
        if node.type == "call_expression":
            func = node.child_by_field_name("function")
            if func:
                name = self._node_text(func, source_bytes)
                if name:
                    calls.add(name)
        for child in node.children:
            self._walk_calls(child, source_bytes, calls)

    def _extract_interface_fields(self, node: Node, source_bytes: bytes) -> List[str]:
        """Extract field names from an interface body."""
        fields = []
        body = node.child_by_field_name("body")
        if body:
            for child in body.children:
                if child.type in ("property_signature", "method_signature"):
                    name_node = child.child_by_field_name("name")
                    if name_node:
                        fields.append(self._node_text(name_node, source_bytes) or "")
        return fields

    def _is_async_function(self, node: Node, source_bytes: bytes) -> bool:
        """Check if a function/arrow function is async."""
        text_start = source_bytes[node.start_byte:min(node.start_byte + 20, len(source_bytes))]
        return text_start.decode("utf-8", errors="replace").strip().startswith("async")

    def _is_react_component(self, name: str, func_node: Node, source_bytes: bytes) -> bool:
        """Detect if a function is a React component (PascalCase + returns JSX)."""
        if not name or not name[0].isupper():
            return False
        return self._contains_jsx(func_node)

    def _contains_jsx(self, node: Node) -> bool:
        """Check if a node's subtree contains JSX elements."""
        if node.type in ("jsx_element", "jsx_self_closing_element", "jsx_fragment"):
            return True
        for child in node.children:
            if self._contains_jsx(child):
                return True
        return False

    def _extract_hooks_used(self, func_node: Node, source_bytes: bytes) -> List[str]:
        """Extract React hook calls (useState, useEffect, etc.)."""
        hooks: Set[str] = set()
        self._walk_hook_calls(func_node, source_bytes, hooks)
        return list(hooks)

    def _walk_hook_calls(self, node: Node, source_bytes: bytes, hooks: Set[str]) -> None:
        if node.type == "call_expression":
            func = node.child_by_field_name("function")
            if func:
                name = self._node_text(func, source_bytes) or ""
                if name.startswith("use") and len(name) > 3 and name[3].isupper():
                    hooks.add(name)
        for child in node.children:
            self._walk_hook_calls(child, source_bytes, hooks)

    def _extract_api_calls(self, node: Node, source_bytes: bytes) -> List[dict]:
        """Extract fetch/axios API call patterns."""
        api_calls = []
        text = self._node_text(node, source_bytes) or ""

        # Match fetch("url") or fetch(`url`)
        fetch_pattern = re.compile(r'fetch\s*\(\s*[`"\']([^`"\']+)[`"\']')
        for match in fetch_pattern.finditer(text):
            url = match.group(1)
            api_calls.append({"url": url, "method": "GET"})  # Default; will refine below

        # Match fetch with method option
        fetch_method_pattern = re.compile(
            r'fetch\s*\(\s*[`"\']([^`"\']+)[`"\'][^)]*method:\s*["\'](\w+)["\']',
            re.DOTALL
        )
        for match in fetch_method_pattern.finditer(text):
            url = match.group(1)
            method = match.group(2).upper()
            # Update existing entry or add new
            found = False
            for ac in api_calls:
                if ac["url"] == url:
                    ac["method"] = method
                    found = True
                    break
            if not found:
                api_calls.append({"url": url, "method": method})

        # Match axios.get/post/put/delete("url")
        axios_pattern = re.compile(r'axios\.(get|post|put|delete|patch)\s*\(\s*[`"\']([^`"\']+)[`"\']')
        for match in axios_pattern.finditer(text):
            api_calls.append({"url": match.group(2), "method": match.group(1).upper()})

        # Match template literal URLs with /api/ prefix
        template_pattern = re.compile(r'[`"\'](/api/[^`"\']+)[`"\']')
        for match in template_pattern.finditer(text):
            url = match.group(1)
            if not any(ac["url"] == url for ac in api_calls):
                api_calls.append({"url": url, "method": "GET"})

        return api_calls

    def _extract_ws_events_handled(self, node: Node, source_bytes: bytes) -> List[str]:
        """Extract WebSocket event types handled (e.g., message handlers)."""
        events = []
        text = self._node_text(node, source_bytes) or ""

        # Match patterns like: case "event_type": or type === "event_type"
        # or data.type === "event_type" or message.type === "event_type"
        type_check_pattern = re.compile(r'(?:type|\.type)\s*===?\s*["\']([^"\']+)["\']')
        for match in type_check_pattern.finditer(text):
            events.append(match.group(1))

        # Match: addEventListener("message", ...) or on("message", ...)
        listener_pattern = re.compile(r'(?:addEventListener|\.on)\s*\(\s*["\'](\w+)["\']')
        for match in listener_pattern.finditer(text):
            event = match.group(1)
            if event != "message":  # "message" is generic, look for specific event types
                events.append(event)

        return list(set(events))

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
        """Convert file path to a module-style name (dots instead of slashes)."""
        # Remove extension and convert separators
        for ext in (".tsx", ".ts", ".jsx", ".js"):
            if rel_path.endswith(ext):
                rel_path = rel_path[:-len(ext)]
                break
        return rel_path.replace("/", ".").replace("\\", ".")

    @staticmethod
    def _generate_id(*parts: str) -> str:
        return "::".join([p for p in parts if p])

    @staticmethod
    def _relationship_id(source_id: str, rel_type: str, target_id: str) -> str:
        return f"{source_id}->{rel_type}->{target_id}"

    @staticmethod
    def _extract_code_snippet(content: str, start_line: int, end_line: Optional[int] = None) -> str:
        lines = content.split("\n")
        start_idx = max(0, start_line - 1)
        end_idx = end_line if end_line else start_line
        snippet_lines = lines[start_idx:min(end_idx, start_idx + 10)]
        return "\n".join(snippet_lines)
