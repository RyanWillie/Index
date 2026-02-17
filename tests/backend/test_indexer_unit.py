import ast

import pytest

from services.indexer import IndexerService
from models.domain import Component


class FakeGraphStore:
    def __init__(self):
        self.components = []
        self.relationships = []

    async def create_component(self, component: Component) -> None:
        self.components.append(component)

    async def create_relationship(self, relationship) -> None:
        # Mimic INSERT OR REPLACE: remove existing relationship with same id
        self.relationships = [r for r in self.relationships if r.id != relationship.id]
        self.relationships.append(relationship)

    async def find_component_by_name(self, project_id: str, name: str):
        for component in self.components:
            if component.project_id == project_id and component.name == name:
                return component
        return None

    async def find_component_by_name_suffix(self, project_id: str, suffix: str, component_type=None):
        # Exact match first
        for c in self.components:
            if c.project_id == project_id and c.name == suffix:
                if component_type is None or c.type == component_type:
                    return c
        # Suffix match
        matches = []
        for c in self.components:
            if c.project_id != project_id:
                continue
            if component_type and c.type != component_type:
                continue
            if c.name.endswith("." + suffix):
                matches.append(c)
        if not matches:
            return None
        # Prefer shortest name
        matches.sort(key=lambda c: len(c.name))
        return matches[0]

    async def get_all_components(self, project_id: str, component_type=None, **kwargs):
        result = [c for c in self.components if c.project_id == project_id]
        if component_type:
            result = [c for c in result if c.type == component_type]
        return result

    async def log_error(self, *args, **kwargs) -> None:
        return None


def test_generate_id_and_relationship_id():
    indexer = IndexerService()
    module_id = indexer._generate_id("proj", "pkg.mod")
    class_id = indexer._generate_id(module_id, "MyClass")
    rel_id = indexer._relationship_id(module_id, "contains", class_id)

    assert module_id == "proj::pkg.mod"
    assert class_id == "proj::pkg.mod::MyClass"
    assert rel_id == "proj::pkg.mod->contains->proj::pkg.mod::MyClass"


def test_extract_imports_and_get_name():
    indexer = IndexerService()
    tree = ast.parse("import os\nimport pkg.mod as pm\nfrom a.b import c, d\n")
    imports = indexer._extract_imports(tree)

    assert {"module": "os", "names": ["os"]} in imports
    assert {"module": "pkg.mod", "names": ["pm"]} in imports
    assert {"module": "a.b", "names": ["c", "d"]} in imports

    call_tree = ast.parse("a.b.c()")
    call_node = next(n for n in ast.walk(call_tree) if isinstance(n, ast.Call))
    assert indexer._get_name(call_node.func) == "a.b.c"


def test_extract_code_snippet_caps_at_ten_lines():
    indexer = IndexerService()
    content = "\n".join([f"line {i}" for i in range(1, 21)])
    snippet = indexer._extract_code_snippet(content, 1, 20)

    assert snippet.count("\n") == 9
    assert snippet.split("\n")[0] == "line 1"
    assert snippet.split("\n")[-1] == "line 10"


def test_classify_source_path_labels_test_and_generated_sources():
    indexer = IndexerService()

    assert (
        indexer._classify_source_path("/repo", "/repo/tests/test_api.py")
        == "test"
    )
    assert (
        indexer._classify_source_path(
            "/repo", "/repo/src/components/Button.generated.tsx"
        )
        == "generated"
    )
    assert (
        indexer._classify_source_path("/repo", "/repo/src/app/main.py")
        == "production"
    )


@pytest.mark.asyncio
async def test_index_file_creates_hierarchical_ids_and_async_components(tmp_path, monkeypatch):
    indexer = IndexerService()
    fake_store = FakeGraphStore()

    # Pre-seed a module so import relationships can resolve
    project_id = "proj"
    seeded_module = Component(
        id="proj::other_module",
        project_id=project_id,
        name="other_module",
        type="module",
        file_path="other_module.py",
    )
    fake_store.components.append(seeded_module)

    import services.indexer as indexer_module

    monkeypatch.setattr(indexer_module, "graph_store", fake_store)

    root = tmp_path / "project"
    file_path = root / "pkg" / "mod.py"
    file_path.parent.mkdir(parents=True)
    file_path.write_text(
        "\n".join(
            [
                "import os",
                "import other_module",
                "",
                "class MyClass(Base):",
                "    def method(self):",
                "        helper()",
                "    async def amethod(self):",
                "        await helper_async()",
                "",
                "async def afunc():",
                "    await helper_async()",
                "",
                "def func():",
                "    helper()",
            ]
        )
    )

    index_result = await indexer._index_file(project_id, str(root), str(file_path))

    # Post-process imports (now a separate step in the orchestrator)
    if index_result:
        imports = getattr(index_result, "_imports", [])
        module_id_from_result = getattr(index_result, "_module_id", "")
        if imports and module_id_from_result:
            await indexer._resolve_imports(project_id, [{"module_id": module_id_from_result, "imports": imports}])

    module_id = "proj::pkg.mod"
    class_id = "proj::pkg.mod::MyClass"
    method_id = "proj::pkg.mod::MyClass::method"
    amethod_id = "proj::pkg.mod::MyClass::amethod"
    func_id = "proj::pkg.mod::func"
    afunc_id = "proj::pkg.mod::afunc"

    component_ids = {c.id for c in fake_store.components}
    assert module_id in component_ids
    assert class_id in component_ids
    assert method_id in component_ids
    assert amethod_id in component_ids
    assert func_id in component_ids
    assert afunc_id in component_ids

    async_component = next(c for c in fake_store.components if c.id == afunc_id)
    assert async_component.metadata.get("is_async") is True
    assert "helper_async" in async_component.metadata.get("calls", [])

    async_method = next(c for c in fake_store.components if c.id == amethod_id)
    assert async_method.metadata.get("is_async") is True
    assert "helper_async" in async_method.metadata.get("calls", [])

    sync_function = next(c for c in fake_store.components if c.id == func_id)
    assert "helper" in sync_function.metadata.get("calls", [])

    contains_ids = {r.id for r in fake_store.relationships if r.type == "contains"}
    assert f"{module_id}->contains->{class_id}" in contains_ids
    assert f"{class_id}->contains->{method_id}" in contains_ids
    assert f"{class_id}->contains->{amethod_id}" in contains_ids
    assert f"{module_id}->contains->{func_id}" in contains_ids
    assert f"{module_id}->contains->{afunc_id}" in contains_ids

    import_ids = {r.id for r in fake_store.relationships if r.type == "imports"}
    assert f"{module_id}->imports->proj::other_module" in import_ids


@pytest.mark.asyncio
async def test_resolve_imports_suffix_matching(tmp_path, monkeypatch):
    """Import 'database.graph_store' should resolve to 'backend.database.graph_store'."""
    indexer = IndexerService()
    fake_store = FakeGraphStore()

    project_id = "proj"
    # Seed a module with a longer root-relative name
    seeded_module = Component(
        id="proj::backend.database.graph_store",
        project_id=project_id,
        name="backend.database.graph_store",
        type="module",
        file_path="backend/database/graph_store.py",
    )
    fake_store.components.append(seeded_module)

    import services.indexer as indexer_module
    monkeypatch.setattr(indexer_module, "graph_store", fake_store)

    source_module_id = "proj::backend.services.indexer"

    # Simulate an import of "database.graph_store" (relative, no "backend." prefix)
    await indexer._resolve_imports(project_id, [{
        "module_id": source_module_id,
        "imports": [{"module": "database.graph_store", "names": ["graph_store"]}],
    }])

    import_rels = [r for r in fake_store.relationships if r.type == "imports"]
    assert len(import_rels) == 1
    assert import_rels[0].target_id == "proj::backend.database.graph_store"


@pytest.mark.asyncio
async def test_resolve_imports_ts_relative_path(tmp_path, monkeypatch):
    """TS import './utils' should resolve to the utils module."""
    indexer = IndexerService()
    fake_store = FakeGraphStore()

    project_id = "proj"
    fake_store.components.append(Component(
        id="proj::src.utils",
        project_id=project_id,
        name="src.utils",
        type="module",
        file_path="src/utils.ts",
    ))

    import services.indexer as indexer_module
    monkeypatch.setattr(indexer_module, "graph_store", fake_store)

    await indexer._resolve_imports(project_id, [{
        "module_id": "proj::src.app",
        "imports": [{"module": "./utils", "names": ["formatDate"]}],
    }])

    import_rels = [r for r in fake_store.relationships if r.type == "imports"]
    assert len(import_rels) == 1
    assert import_rels[0].target_id == "proj::src.utils"


# ------------------------------------------------------------------
# Call graph resolution tests
# ------------------------------------------------------------------

def _make_fake_store_with_components(project_id: str, components: list) -> FakeGraphStore:
    """Helper to create a FakeGraphStore pre-seeded with components."""
    store = FakeGraphStore()
    for c in components:
        store.components.append(c)
    return store


@pytest.mark.asyncio
async def test_resolve_calls_direct_match(monkeypatch):
    """Direct call 'HelperClass' resolves to unique component."""
    indexer = IndexerService()
    project_id = "proj"

    fake_store = _make_fake_store_with_components(project_id, [
        Component(
            id="proj::mod_a::my_func", project_id=project_id, name="my_func",
            type="function", file_path="mod_a.py",
            metadata={"calls": ["HelperClass"]},
        ),
        Component(
            id="proj::mod_b::HelperClass", project_id=project_id, name="HelperClass",
            type="class", file_path="mod_b.py", metadata={},
        ),
    ])

    import services.indexer as indexer_module
    monkeypatch.setattr(indexer_module, "graph_store", fake_store)

    await indexer._resolve_calls(project_id)

    call_rels = [r for r in fake_store.relationships if r.type == "calls"]
    assert len(call_rels) == 1
    assert call_rels[0].source_id == "proj::mod_a::my_func"
    assert call_rels[0].target_id == "proj::mod_b::HelperClass"


@pytest.mark.asyncio
async def test_resolve_calls_dotted(monkeypatch):
    """Dotted call 'store.create' resolves to Store::create method."""
    indexer = IndexerService()
    project_id = "proj"

    fake_store = _make_fake_store_with_components(project_id, [
        Component(
            id="proj::mod_a::handler", project_id=project_id, name="handler",
            type="function", file_path="mod_a.py",
            metadata={"calls": ["store.create"]},
        ),
        Component(
            id="proj::mod_b::Store", project_id=project_id, name="Store",
            type="class", file_path="mod_b.py", metadata={},
        ),
        Component(
            id="proj::mod_b::Store::create", project_id=project_id, name="create",
            type="method", file_path="mod_b.py", metadata={},
        ),
    ])

    import services.indexer as indexer_module
    monkeypatch.setattr(indexer_module, "graph_store", fake_store)

    await indexer._resolve_calls(project_id)

    call_rels = [r for r in fake_store.relationships if r.type == "calls"]
    assert len(call_rels) == 1
    assert call_rels[0].target_id == "proj::mod_b::Store::create"


@pytest.mark.asyncio
async def test_resolve_calls_self_stripping(monkeypatch):
    """self.helper() should strip self. and resolve to helper method."""
    indexer = IndexerService()
    project_id = "proj"

    fake_store = _make_fake_store_with_components(project_id, [
        Component(
            id="proj::mod::MyClass::run", project_id=project_id, name="run",
            type="method", file_path="mod.py",
            metadata={"calls": ["self.helper"]},
        ),
        Component(
            id="proj::mod::MyClass", project_id=project_id, name="MyClass",
            type="class", file_path="mod.py", metadata={},
        ),
        Component(
            id="proj::mod::MyClass::helper", project_id=project_id, name="helper",
            type="method", file_path="mod.py", metadata={},
        ),
    ])

    import services.indexer as indexer_module
    monkeypatch.setattr(indexer_module, "graph_store", fake_store)

    await indexer._resolve_calls(project_id)

    call_rels = [r for r in fake_store.relationships if r.type == "calls"]
    assert len(call_rels) == 1
    assert call_rels[0].target_id == "proj::mod::MyClass::helper"


@pytest.mark.asyncio
async def test_resolve_calls_builtin_skipped(monkeypatch):
    """Builtins like 'print' and 'len' should not produce call edges."""
    indexer = IndexerService()
    project_id = "proj"

    fake_store = _make_fake_store_with_components(project_id, [
        Component(
            id="proj::mod::func", project_id=project_id, name="func",
            type="function", file_path="mod.py",
            metadata={"calls": ["print", "len", "json.dumps"]},
        ),
    ])

    import services.indexer as indexer_module
    monkeypatch.setattr(indexer_module, "graph_store", fake_store)

    await indexer._resolve_calls(project_id)

    call_rels = [r for r in fake_store.relationships if r.type == "calls"]
    assert len(call_rels) == 0


@pytest.mark.asyncio
async def test_resolve_calls_ambiguous_skipped(monkeypatch):
    """Multiple components named 'connect' should not produce a call edge."""
    indexer = IndexerService()
    project_id = "proj"

    fake_store = _make_fake_store_with_components(project_id, [
        Component(
            id="proj::mod_a::caller", project_id=project_id, name="caller",
            type="function", file_path="mod_a.py",
            metadata={"calls": ["connect"]},
        ),
        Component(
            id="proj::mod_b::connect", project_id=project_id, name="connect",
            type="function", file_path="mod_b.py", metadata={},
        ),
        Component(
            id="proj::mod_c::connect", project_id=project_id, name="connect",
            type="function", file_path="mod_c.py", metadata={},
        ),
    ])

    import services.indexer as indexer_module
    monkeypatch.setattr(indexer_module, "graph_store", fake_store)

    await indexer._resolve_calls(project_id)

    call_rels = [r for r in fake_store.relationships if r.type == "calls"]
    assert len(call_rels) == 0


@pytest.mark.asyncio
async def test_resolve_calls_same_module_disambiguation(monkeypatch):
    """When ambiguous, prefer same-module component."""
    indexer = IndexerService()
    project_id = "proj"

    fake_store = _make_fake_store_with_components(project_id, [
        Component(
            id="proj::mod_a::caller", project_id=project_id, name="caller",
            type="function", file_path="mod_a.py",
            metadata={"calls": ["helper"]},
        ),
        Component(
            id="proj::mod_a::helper", project_id=project_id, name="helper",
            type="function", file_path="mod_a.py", metadata={},
        ),
        Component(
            id="proj::mod_b::helper", project_id=project_id, name="helper",
            type="function", file_path="mod_b.py", metadata={},
        ),
    ])

    import services.indexer as indexer_module
    monkeypatch.setattr(indexer_module, "graph_store", fake_store)

    await indexer._resolve_calls(project_id)

    call_rels = [r for r in fake_store.relationships if r.type == "calls"]
    assert len(call_rels) == 1
    assert call_rels[0].target_id == "proj::mod_a::helper"


# ------------------------------------------------------------------
# Inheritance resolution tests
# ------------------------------------------------------------------

@pytest.mark.asyncio
async def test_resolve_inheritance_python_class(monkeypatch):
    """Python class inheriting project-internal class creates inherits edge."""
    indexer = IndexerService()
    project_id = "proj"

    fake_store = _make_fake_store_with_components(project_id, [
        Component(
            id="proj::mod_a::Child", project_id=project_id, name="Child",
            type="class", file_path="mod_a.py", language="python",
            metadata={"bases": ["Parent"]},
        ),
        Component(
            id="proj::mod_b::Parent", project_id=project_id, name="Parent",
            type="class", file_path="mod_b.py", language="python",
            metadata={},
        ),
    ])

    import services.indexer as indexer_module
    monkeypatch.setattr(indexer_module, "graph_store", fake_store)

    await indexer._resolve_inheritance(project_id)

    inherits_rels = [r for r in fake_store.relationships if r.type == "inherits"]
    assert len(inherits_rels) == 1
    assert inherits_rels[0].source_id == "proj::mod_a::Child"
    assert inherits_rels[0].target_id == "proj::mod_b::Parent"


@pytest.mark.asyncio
async def test_resolve_inheritance_ts_interface_extends(monkeypatch):
    """TS interface extending another interface creates inherits edge."""
    indexer = IndexerService()
    project_id = "proj"

    fake_store = _make_fake_store_with_components(project_id, [
        Component(
            id="proj::types::DetailedComponent", project_id=project_id, name="DetailedComponent",
            type="interface", file_path="types.ts", language="typescript",
            metadata={"extends": ["BaseComponent"]},
        ),
        Component(
            id="proj::types::BaseComponent", project_id=project_id, name="BaseComponent",
            type="interface", file_path="types.ts", language="typescript",
            metadata={},
        ),
    ])

    import services.indexer as indexer_module
    monkeypatch.setattr(indexer_module, "graph_store", fake_store)

    await indexer._resolve_inheritance(project_id)

    inherits_rels = [r for r in fake_store.relationships if r.type == "inherits"]
    assert len(inherits_rels) == 1
    assert inherits_rels[0].source_id == "proj::types::DetailedComponent"
    assert inherits_rels[0].target_id == "proj::types::BaseComponent"


@pytest.mark.asyncio
async def test_resolve_inheritance_external_base_skipped(monkeypatch):
    """External base class like BaseModel should be skipped (no match in project)."""
    indexer = IndexerService()
    project_id = "proj"

    fake_store = _make_fake_store_with_components(project_id, [
        Component(
            id="proj::models::User", project_id=project_id, name="User",
            type="class", file_path="models.py", language="python",
            metadata={"bases": ["BaseModel"]},
        ),
    ])

    import services.indexer as indexer_module
    monkeypatch.setattr(indexer_module, "graph_store", fake_store)

    await indexer._resolve_inheritance(project_id)

    inherits_rels = [r for r in fake_store.relationships if r.type == "inherits"]
    assert len(inherits_rels) == 0
