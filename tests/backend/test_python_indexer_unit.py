"""Tests for the tree-sitter-based PythonIndexer."""
import pytest

from services.python_indexer import PythonIndexer


@pytest.fixture
def indexer():
    return PythonIndexer()


def test_language_and_extensions(indexer):
    assert indexer.language == "python"
    assert ".py" in indexer.extensions


def test_index_module_and_class(indexer, tmp_path):
    """Test that a Python file produces module, class, and method components."""
    root = tmp_path / "project"
    f = root / "mymod.py"
    f.parent.mkdir(parents=True)
    f.write_text(
        'class Greeter(Base):\n'
        '    """A simple greeter."""\n'
        '    def greet(self, name):\n'
        '        print(name)\n'
    )

    result = indexer.index_file("p", str(root), str(f))

    ids = {c.id for c in result.components}
    assert "p::mymod" in ids
    assert "p::mymod::Greeter" in ids
    assert "p::mymod::Greeter::greet" in ids

    greeter = next(c for c in result.components if c.name == "Greeter")
    assert greeter.type == "class"
    assert greeter.language == "python"
    assert "Base" in greeter.metadata["bases"]
    assert "greet" in greeter.metadata["methods"]
    assert greeter.metadata["docstring"] == "A simple greeter."

    greet = next(c for c in result.components if c.name == "greet")
    assert greet.type == "method"
    assert "self" in greet.metadata["params"]
    assert "name" in greet.metadata["params"]
    assert "print" in greet.metadata["calls"]

    # Contains relationships
    rel_ids = {r.id for r in result.relationships}
    assert "p::mymod->contains->p::mymod::Greeter" in rel_ids
    assert "p::mymod::Greeter->contains->p::mymod::Greeter::greet" in rel_ids


def test_index_async_functions(indexer, tmp_path):
    root = tmp_path / "project"
    f = root / "svc.py"
    f.parent.mkdir(parents=True)
    f.write_text(
        "async def fetch_data():\n"
        "    await get_remote()\n"
        "\n"
        "def sync_helper():\n"
        "    process()\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    fetch = next(c for c in result.components if c.name == "fetch_data")
    assert fetch.metadata["is_async"] is True
    assert "get_remote" in fetch.metadata["calls"]

    helper = next(c for c in result.components if c.name == "sync_helper")
    assert helper.metadata["is_async"] is False


def test_index_decorated_route(indexer, tmp_path):
    """Test extraction of FastAPI route decorators."""
    root = tmp_path / "project"
    f = root / "api.py"
    f.parent.mkdir(parents=True)
    f.write_text(
        'from fastapi import APIRouter\n'
        'router = APIRouter()\n'
        '\n'
        '@router.get("/api/projects/{project_id}")\n'
        'async def get_project(project_id: str):\n'
        '    return {"id": project_id}\n'
    )

    result = indexer.index_file("p", str(root), str(f))

    get_project = next(c for c in result.components if c.name == "get_project")
    assert get_project.metadata["route_path"] == "/api/projects/{project_id}"
    assert get_project.metadata["http_method"] == "GET"
    # Decorator includes the full call expression
    decorators = get_project.metadata.get("decorators", [])
    assert any("router.get" in d for d in decorators)


def test_index_ws_events_emitted(indexer, tmp_path):
    """Test extraction of WebSocket events."""
    root = tmp_path / "project"
    f = root / "ws.py"
    f.parent.mkdir(parents=True)
    f.write_text(
        'async def notify(pid):\n'
        '    await websocket_manager.send_message(pid, "indexing_progress", {"progress": 0.5})\n'
        '    await websocket_manager.send_message(pid, "indexing_complete", {})\n'
    )

    result = indexer.index_file("p", str(root), str(f))

    notify = next(c for c in result.components if c.name == "notify")
    events = set(notify.metadata.get("ws_events_emitted", []))
    assert "indexing_progress" in events
    assert "indexing_complete" in events


def test_imports_extraction(indexer, tmp_path):
    root = tmp_path / "project"
    f = root / "main.py"
    f.parent.mkdir(parents=True)
    f.write_text(
        "import os\n"
        "from pathlib import Path\n"
        "import mypackage.submod as sub\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    imports = result._imports
    modules = [i["module"] for i in imports]
    assert "os" in modules
    assert "pathlib" in modules
    assert "mypackage.submod" in modules


def test_code_snippet_caps_at_ten_lines(indexer, tmp_path):
    root = tmp_path / "project"
    f = root / "long.py"
    f.parent.mkdir(parents=True)
    lines = ["def big_func():"] + [f"    x = {i}" for i in range(30)]
    f.write_text("\n".join(lines))

    result = indexer.index_file("p", str(root), str(f))

    func = next(c for c in result.components if c.name == "big_func")
    snippet_lines = func.code_snippet.split("\n")
    assert len(snippet_lines) <= 10
