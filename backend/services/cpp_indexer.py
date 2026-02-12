"""C++ language indexer using tree-sitter."""
import os
from typing import List, Optional, Set

import tree_sitter_cpp as tscpp
from tree_sitter import Language, Parser, Node

from models.domain import Component, Relationship
from services.language_indexer import IndexResult

CPP_LANGUAGE = Language(tscpp.language())


class CppIndexer:
    """Indexes C++ source files using tree-sitter."""

    @property
    def language(self) -> str:
        return "cpp"

    @property
    def extensions(self) -> Set[str]:
        return {".cpp", ".hpp", ".cc", ".hh", ".cxx", ".hxx", ".h"}

    def index_file(
        self,
        project_id: str,
        root_path: str,
        file_path: str,
    ) -> IndexResult:
        """Parse a C++ file and extract components and relationships."""
        result = IndexResult()

        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
        source_bytes = content.encode("utf-8")

        parser = Parser(CPP_LANGUAGE)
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
                language="cpp",
                metadata={"full_path": file_path},
            )
        )

        # Extract includes
        includes = self._extract_includes(tree.root_node, source_bytes)

        # Walk top-level statements
        self._process_children(
            tree.root_node.children, project_id, module_id,
            rel_path, content, source_bytes, result,
        )

        result._imports = includes
        result._module_id = module_id

        return result

    # ------------------------------------------------------------------
    # Top-level dispatch
    # ------------------------------------------------------------------

    def _process_children(
        self,
        children: list,
        project_id: str,
        parent_id: str,
        file_path: str,
        content: str,
        source_bytes: bytes,
        result: IndexResult,
    ) -> None:
        """Process a list of AST children, extracting components."""
        for child in children:
            self._process_node(
                child, project_id, parent_id, file_path,
                content, source_bytes, result,
            )

    def _process_node(
        self,
        node: Node,
        project_id: str,
        parent_id: str,
        file_path: str,
        content: str,
        source_bytes: bytes,
        result: IndexResult,
    ) -> None:
        """Process a single AST node."""
        if node.type == "namespace_definition":
            self._index_namespace(
                project_id, parent_id, node, file_path,
                content, source_bytes, result,
            )
        elif node.type == "function_definition":
            self._index_function(
                project_id, parent_id, node, file_path,
                content, source_bytes, result, is_method=False,
            )
        elif node.type == "template_declaration":
            self._index_template(
                project_id, parent_id, node, file_path,
                content, source_bytes, result,
            )
        # class/struct/enum can appear as direct children of translation_unit
        # (not always wrapped in a declaration node)
        elif node.type == "class_specifier":
            self._index_class_or_struct(
                project_id, parent_id, node, file_path,
                content, source_bytes, result, comp_type="class",
            )
        elif node.type == "struct_specifier":
            self._index_class_or_struct(
                project_id, parent_id, node, file_path,
                content, source_bytes, result, comp_type="struct",
            )
        elif node.type == "enum_specifier":
            self._index_enum(
                project_id, parent_id, node, file_path,
                content, source_bytes, result,
            )
        elif node.type in ("declaration", "type_definition"):
            self._process_declaration(
                project_id, parent_id, node, file_path,
                content, source_bytes, result,
            )

    def _process_declaration(
        self,
        project_id: str,
        parent_id: str,
        node: Node,
        file_path: str,
        content: str,
        source_bytes: bytes,
        result: IndexResult,
    ) -> None:
        """Process a declaration node, looking for class/struct/enum specifiers."""
        for child in node.children:
            if child.type == "class_specifier":
                self._index_class_or_struct(
                    project_id, parent_id, child, file_path,
                    content, source_bytes, result, comp_type="class",
                )
            elif child.type == "struct_specifier":
                self._index_class_or_struct(
                    project_id, parent_id, child, file_path,
                    content, source_bytes, result, comp_type="struct",
                )
            elif child.type == "enum_specifier":
                self._index_enum(
                    project_id, parent_id, child, file_path,
                    content, source_bytes, result,
                )

    # ------------------------------------------------------------------
    # Namespace
    # ------------------------------------------------------------------

    def _index_namespace(
        self,
        project_id: str,
        parent_id: str,
        node: Node,
        file_path: str,
        content: str,
        source_bytes: bytes,
        result: IndexResult,
    ) -> None:
        """Index a namespace and its contents."""
        name = None
        for child in node.children:
            if child.type == "namespace_identifier":
                name = self._node_text(child, source_bytes)
                break

        if not name:
            # Anonymous namespace — process children under parent
            body = self._find_child(node, "declaration_list")
            if body:
                self._process_children(
                    body.children, project_id, parent_id,
                    file_path, content, source_bytes, result,
                )
            return

        ns_id = self._generate_id(parent_id, name)
        line_number = node.start_point[0] + 1
        code_snippet = self._extract_code_snippet(
            content, line_number, node.end_point[0] + 1,
        )

        result.components.append(
            Component(
                id=ns_id,
                project_id=project_id,
                name=name,
                type="namespace",
                file_path=file_path,
                line_number=line_number,
                language="cpp",
                code_snippet=code_snippet,
                metadata={},
            )
        )
        result.relationships.append(
            Relationship(
                id=self._relationship_id(parent_id, "contains", ns_id),
                project_id=project_id,
                source_id=parent_id,
                target_id=ns_id,
                type="contains",
                metadata={},
            )
        )

        # Process namespace body
        body = self._find_child(node, "declaration_list")
        if body:
            self._process_children(
                body.children, project_id, ns_id,
                file_path, content, source_bytes, result,
            )

    # ------------------------------------------------------------------
    # Class / Struct
    # ------------------------------------------------------------------

    def _index_class_or_struct(
        self,
        project_id: str,
        parent_id: str,
        node: Node,
        file_path: str,
        content: str,
        source_bytes: bytes,
        result: IndexResult,
        comp_type: str = "class",
    ) -> Optional[str]:
        """Index a class or struct specifier."""
        name = None
        for child in node.children:
            if child.type == "type_identifier":
                name = self._node_text(child, source_bytes)
                break

        if not name:
            return None  # Anonymous or forward declaration

        # Skip forward declarations (no body)
        body = self._find_child(node, "field_declaration_list")
        if not body:
            return None

        class_id = self._generate_id(parent_id, name)
        line_number = node.start_point[0] + 1
        code_snippet = self._extract_code_snippet(
            content, line_number, node.end_point[0] + 1,
        )

        bases = self._extract_bases(node, source_bytes)
        method_names = self._collect_method_names(body, source_bytes)

        metadata = {
            "bases": bases,
            "methods": method_names,
        }

        result.components.append(
            Component(
                id=class_id,
                project_id=project_id,
                name=name,
                type=comp_type,
                file_path=file_path,
                line_number=line_number,
                language="cpp",
                code_snippet=code_snippet,
                metadata=metadata,
            )
        )
        result.relationships.append(
            Relationship(
                id=self._relationship_id(parent_id, "contains", class_id),
                project_id=project_id,
                source_id=parent_id,
                target_id=class_id,
                type="contains",
                metadata={},
            )
        )

        # Index inline method definitions
        for child in body.children:
            if child.type == "function_definition":
                self._index_function(
                    project_id, class_id, child, file_path,
                    content, source_bytes, result, is_method=True,
                )

        return name

    # ------------------------------------------------------------------
    # Function / Method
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
    ) -> None:
        """Index a function or method definition."""
        func_name = self._get_function_name(node, source_bytes)
        if not func_name:
            return

        func_id = self._generate_id(parent_id, func_name)
        line_number = node.start_point[0] + 1
        code_snippet = self._extract_code_snippet(
            content, line_number, node.end_point[0] + 1,
        )

        params = self._extract_params(node, source_bytes)
        return_type = self._extract_return_type(node, source_bytes)

        # Detect qualifiers from the raw text prefix
        prefix = (self._node_text(node, source_bytes) or "")[:80]
        is_virtual = "virtual " in prefix
        is_static = "static " in prefix

        metadata = {
            "params": params,
            "return_type": return_type,
            "is_virtual": is_virtual,
            "is_static": is_static,
        }

        result.components.append(
            Component(
                id=func_id,
                project_id=project_id,
                name=func_name,
                type="method" if is_method else "function",
                file_path=file_path,
                line_number=line_number,
                language="cpp",
                code_snippet=code_snippet,
                metadata=metadata,
            )
        )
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
    # Enum
    # ------------------------------------------------------------------

    def _index_enum(
        self,
        project_id: str,
        parent_id: str,
        node: Node,
        file_path: str,
        content: str,
        source_bytes: bytes,
        result: IndexResult,
    ) -> Optional[str]:
        """Index an enum specifier."""
        name = None
        for child in node.children:
            if child.type == "type_identifier":
                name = self._node_text(child, source_bytes)
                break

        if not name:
            return None  # Anonymous enum

        enum_id = self._generate_id(parent_id, name)
        line_number = node.start_point[0] + 1
        code_snippet = self._extract_code_snippet(
            content, line_number, node.end_point[0] + 1,
        )

        # Detect scoped enum (enum class / enum struct)
        node_text = self._node_text(node, source_bytes) or ""
        is_scoped = "enum class " in node_text[:30] or "enum struct " in node_text[:30]

        members = []
        enumerator_list = self._find_child(node, "enumerator_list")
        if enumerator_list:
            for child in enumerator_list.children:
                if child.type == "enumerator":
                    for sub in child.children:
                        if sub.type == "identifier":
                            members.append(self._node_text(sub, source_bytes) or "")
                            break

        result.components.append(
            Component(
                id=enum_id,
                project_id=project_id,
                name=name,
                type="enum",
                file_path=file_path,
                line_number=line_number,
                language="cpp",
                code_snippet=code_snippet,
                metadata={"members": members, "is_scoped": is_scoped},
            )
        )
        result.relationships.append(
            Relationship(
                id=self._relationship_id(parent_id, "contains", enum_id),
                project_id=project_id,
                source_id=parent_id,
                target_id=enum_id,
                type="contains",
                metadata={},
            )
        )
        return name

    # ------------------------------------------------------------------
    # Template
    # ------------------------------------------------------------------

    def _index_template(
        self,
        project_id: str,
        parent_id: str,
        node: Node,
        file_path: str,
        content: str,
        source_bytes: bytes,
        result: IndexResult,
    ) -> None:
        """Index a template declaration — delegates to inner type."""
        count_before = len(result.components)

        for child in node.children:
            if child.type == "function_definition":
                self._index_function(
                    project_id, parent_id, child, file_path,
                    content, source_bytes, result, is_method=False,
                )
            elif child.type == "declaration":
                self._process_declaration(
                    project_id, parent_id, child, file_path,
                    content, source_bytes, result,
                )
            elif child.type == "class_specifier":
                self._index_class_or_struct(
                    project_id, parent_id, child, file_path,
                    content, source_bytes, result, comp_type="class",
                )
            elif child.type == "struct_specifier":
                self._index_class_or_struct(
                    project_id, parent_id, child, file_path,
                    content, source_bytes, result, comp_type="struct",
                )

        # Mark newly added components as templates
        for comp in result.components[count_before:]:
            if comp.type in ("class", "struct", "function"):
                comp.metadata["is_template"] = True

    # ------------------------------------------------------------------
    # Extraction helpers
    # ------------------------------------------------------------------

    def _extract_includes(self, root: Node, source_bytes: bytes) -> List[dict]:
        """Extract #include directives."""
        includes = []
        for child in root.children:
            if child.type == "preproc_include":
                for sub in child.children:
                    if sub.type == "system_lib_string":
                        text = self._node_text(sub, source_bytes) or ""
                        module = text.strip("<>")
                        includes.append({
                            "module": module, "names": [module],
                            "is_system": True,
                        })
                    elif sub.type == "string_literal":
                        text = self._node_text(sub, source_bytes) or ""
                        module = text.strip('"')
                        includes.append({
                            "module": module, "names": [module],
                            "is_system": False,
                        })
        return includes

    def _extract_bases(self, class_node: Node, source_bytes: bytes) -> List[str]:
        """Extract base class names from a class/struct specifier."""
        bases = []
        for child in class_node.children:
            if child.type == "base_class_clause":
                for sub in child.children:
                    if sub.type == "type_identifier":
                        bases.append(self._node_text(sub, source_bytes) or "")
                    elif sub.type == "qualified_identifier":
                        bases.append(self._node_text(sub, source_bytes) or "")
        return bases

    def _collect_method_names(self, body: Node, source_bytes: bytes) -> List[str]:
        """Collect method names from a class/struct body."""
        method_names = []
        for child in body.children:
            if child.type == "function_definition":
                fname = self._get_function_name(child, source_bytes)
                if fname:
                    method_names.append(fname)
            elif child.type == "field_declaration":
                fname = self._get_method_declaration_name(child, source_bytes)
                if fname:
                    method_names.append(fname)
        return method_names

    def _get_function_name(self, func_node: Node, source_bytes: bytes) -> Optional[str]:
        """Get the name from a function_definition node."""
        declarator = func_node.child_by_field_name("declarator")
        if not declarator:
            return None
        return self._extract_name_from_declarator(declarator, source_bytes)

    def _extract_name_from_declarator(
        self, declarator: Node, source_bytes: bytes,
    ) -> Optional[str]:
        """Recursively extract the function name from a declarator."""
        if declarator.type == "function_declarator":
            for child in declarator.children:
                if child.type == "identifier":
                    return self._node_text(child, source_bytes)
                elif child.type == "field_identifier":
                    return self._node_text(child, source_bytes)
                elif child.type == "qualified_identifier":
                    text = self._node_text(child, source_bytes) or ""
                    return text.split("::")[-1] if "::" in text else text
                elif child.type == "destructor_name":
                    return self._node_text(child, source_bytes)
                elif child.type == "operator_name":
                    return self._node_text(child, source_bytes)
        elif declarator.type in ("reference_declarator", "pointer_declarator"):
            for child in declarator.children:
                if child.type == "function_declarator":
                    return self._extract_name_from_declarator(child, source_bytes)
        return None

    def _get_method_declaration_name(
        self, field_decl: Node, source_bytes: bytes,
    ) -> Optional[str]:
        """Get method name from a field_declaration (declaration without body)."""
        for child in field_decl.children:
            if child.type == "function_declarator":
                return self._extract_name_from_declarator(child, source_bytes)
            elif child.type in ("pointer_declarator", "reference_declarator"):
                for sub in child.children:
                    if sub.type == "function_declarator":
                        return self._extract_name_from_declarator(sub, source_bytes)
        return None

    def _extract_params(self, func_node: Node, source_bytes: bytes) -> List[str]:
        """Extract parameter names from a function definition."""
        params: List[str] = []
        declarator = func_node.child_by_field_name("declarator")
        if not declarator:
            return params

        func_declarator = self._find_function_declarator(declarator)
        if not func_declarator:
            return params

        param_list = self._find_child(func_declarator, "parameter_list")
        if not param_list:
            return params

        for child in param_list.children:
            if child.type == "parameter_declaration":
                name = self._get_param_name(child, source_bytes)
                if name:
                    params.append(name)
            elif child.type == "variadic_parameter_declaration":
                params.append("...")
        return params

    def _find_function_declarator(self, node: Node) -> Optional[Node]:
        """Find the function_declarator, possibly nested in pointer/reference."""
        if node.type == "function_declarator":
            return node
        for child in node.children:
            if child.type == "function_declarator":
                return child
            elif child.type in ("pointer_declarator", "reference_declarator"):
                result = self._find_function_declarator(child)
                if result:
                    return result
        return None

    def _get_param_name(self, param_decl: Node, source_bytes: bytes) -> Optional[str]:
        """Get the name from a parameter_declaration."""
        declarator = param_decl.child_by_field_name("declarator")
        if declarator:
            if declarator.type == "identifier":
                return self._node_text(declarator, source_bytes)
            elif declarator.type in ("pointer_declarator", "reference_declarator"):
                for child in declarator.children:
                    if child.type == "identifier":
                        return self._node_text(child, source_bytes)
        return None

    def _extract_return_type(self, func_node: Node, source_bytes: bytes) -> Optional[str]:
        """Extract the return type from a function definition."""
        type_node = func_node.child_by_field_name("type")
        if type_node:
            return self._node_text(type_node, source_bytes)
        return None

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    @staticmethod
    def _find_child(node: Node, child_type: str) -> Optional[Node]:
        """Find the first child of a given type."""
        for child in node.children:
            if child.type == child_type:
                return child
        return None

    @staticmethod
    def _node_text(node: Optional[Node], source_bytes: bytes) -> Optional[str]:
        if node is None:
            return None
        return source_bytes[node.start_byte:node.end_byte].decode("utf-8", errors="replace")

    @staticmethod
    def _path_to_module_name(rel_path: str) -> str:
        for ext in (".cpp", ".hpp", ".cc", ".hh", ".cxx", ".hxx", ".h"):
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
    def _extract_code_snippet(
        content: str, start_line: int, end_line: Optional[int] = None,
    ) -> str:
        lines = content.split("\n")
        start_idx = max(0, start_line - 1)
        end_idx = end_line if end_line else start_line
        snippet_lines = lines[start_idx:min(end_idx, start_idx + 10)]
        return "\n".join(snippet_lines)
