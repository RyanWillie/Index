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
        self.relationships.append(relationship)

    async def find_component_by_name(self, project_id: str, name: str):
        for component in self.components:
            if component.project_id == project_id and component.name == name:
                return component
        return None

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

    await indexer._index_file(project_id, str(root), str(file_path))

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
