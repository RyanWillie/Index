"""Tests for the TypeScript/JavaScript indexer."""
import pytest

from services.typescript_indexer import TypeScriptIndexer


@pytest.fixture
def indexer():
    return TypeScriptIndexer()


def test_language_and_extensions(indexer):
    assert indexer.language == "typescript"
    assert {".ts", ".tsx", ".js", ".jsx"} == indexer.extensions


def test_index_typescript_class(indexer, tmp_path):
    root = tmp_path / "project"
    f = root / "services" / "api.ts"
    f.parent.mkdir(parents=True)
    f.write_text(
        "export class ApiClient {\n"
        "  baseUrl: string\n"
        "  constructor(baseUrl: string) {\n"
        "    this.baseUrl = baseUrl\n"
        "  }\n"
        "  async fetchData(path: string) {\n"
        "    return fetch(this.baseUrl + path)\n"
        "  }\n"
        "}\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    ids = {c.id for c in result.components}
    assert "p::services.api" in ids
    assert "p::services.api::ApiClient" in ids

    api_client = next(c for c in result.components if c.name == "ApiClient")
    assert api_client.type == "class"
    assert api_client.language == "typescript"
    assert "fetchData" in api_client.metadata.get("methods", [])

    # Check method component exists
    assert "p::services.api::ApiClient::fetchData" in ids


def test_index_function_declaration(indexer, tmp_path):
    root = tmp_path / "project"
    f = root / "utils.ts"
    f.parent.mkdir(parents=True)
    f.write_text(
        "export function formatDate(date: Date): string {\n"
        "  return date.toISOString()\n"
        "}\n"
        "\n"
        "export async function fetchUser(id: string) {\n"
        "  const res = await fetch(`/api/users/${id}`)\n"
        "  return res.json()\n"
        "}\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    format_date = next(c for c in result.components if c.name == "formatDate")
    assert format_date.type == "function"
    assert format_date.language == "typescript"

    fetch_user = next(c for c in result.components if c.name == "fetchUser")
    assert fetch_user.metadata["is_async"] is True
    api_calls = fetch_user.metadata.get("api_calls", [])
    assert any("/api/users/" in ac["url"] for ac in api_calls)


def test_index_arrow_function(indexer, tmp_path):
    root = tmp_path / "project"
    f = root / "helpers.ts"
    f.parent.mkdir(parents=True)
    f.write_text(
        "export const multiply = (a: number, b: number) => {\n"
        "  return a * b\n"
        "}\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    multiply = next(c for c in result.components if c.name == "multiply")
    assert multiply.type == "function"
    assert multiply.language == "typescript"


def test_index_react_component_tsx(indexer, tmp_path):
    """Test React component detection in TSX files."""
    root = tmp_path / "project"
    f = root / "components" / "Button.tsx"
    f.parent.mkdir(parents=True)
    f.write_text(
        "import React, { useState } from 'react'\n"
        "\n"
        "interface ButtonProps {\n"
        "  label: string\n"
        "  onClick: () => void\n"
        "}\n"
        "\n"
        "export const Button = ({ label, onClick }: ButtonProps) => {\n"
        "  const [pressed, setPressed] = useState(false)\n"
        "  return <button onClick={onClick}>{label}</button>\n"
        "}\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    # Interface should be indexed
    button_props = next((c for c in result.components if c.name == "ButtonProps"), None)
    assert button_props is not None
    assert button_props.type == "interface"
    assert "label" in button_props.metadata.get("fields", [])
    assert "onClick" in button_props.metadata.get("fields", [])

    # React component should be detected
    button = next((c for c in result.components if c.name == "Button"), None)
    assert button is not None
    assert button.type == "component"
    assert button.language == "typescript"
    assert "useState" in button.metadata.get("hooks_used", [])


def test_index_react_function_component(indexer, tmp_path):
    """Test function declaration React component."""
    root = tmp_path / "project"
    f = root / "App.tsx"
    f.parent.mkdir(parents=True)
    f.write_text(
        "import React from 'react'\n"
        "\n"
        "export function App() {\n"
        "  return <div>Hello</div>\n"
        "}\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    app = next(c for c in result.components if c.name == "App" and c.type != "module")
    assert app.type == "component"


def test_index_hook(indexer, tmp_path):
    """Test custom hook detection."""
    root = tmp_path / "project"
    f = root / "hooks" / "useAuth.ts"
    f.parent.mkdir(parents=True)
    f.write_text(
        "import { useState, useEffect } from 'react'\n"
        "\n"
        "export function useAuth() {\n"
        "  const [user, setUser] = useState(null)\n"
        "  useEffect(() => { /* check auth */ }, [])\n"
        "  return { user }\n"
        "}\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    use_auth = next(c for c in result.components if c.name == "useAuth")
    assert use_auth.type == "hook"
    hooks = use_auth.metadata.get("hooks_used", [])
    assert "useState" in hooks
    assert "useEffect" in hooks


def test_index_interface(indexer, tmp_path):
    root = tmp_path / "project"
    f = root / "types.ts"
    f.parent.mkdir(parents=True)
    f.write_text(
        "export interface Component {\n"
        "  id: string\n"
        "  name: string\n"
        "  type: string\n"
        "  file_path: string\n"
        "}\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    comp = next(c for c in result.components if c.name == "Component")
    assert comp.type == "interface"
    assert comp.language == "typescript"
    fields = comp.metadata.get("fields", [])
    assert "id" in fields
    assert "name" in fields
    assert "type" in fields
    assert "file_path" in fields


def test_index_type_alias(indexer, tmp_path):
    root = tmp_path / "project"
    f = root / "types.ts"
    f.parent.mkdir(parents=True)
    f.write_text(
        "export type Status = 'pending' | 'active' | 'done'\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    status = next(c for c in result.components if c.name == "Status")
    assert status.type == "type_alias"


def test_index_enum(indexer, tmp_path):
    root = tmp_path / "project"
    f = root / "enums.ts"
    f.parent.mkdir(parents=True)
    f.write_text(
        "export enum Direction {\n"
        "  Up = 'UP',\n"
        "  Down = 'DOWN',\n"
        "  Left = 'LEFT',\n"
        "  Right = 'RIGHT',\n"
        "}\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    direction = next(c for c in result.components if c.name == "Direction")
    assert direction.type == "enum"
    assert "Up" in direction.metadata.get("members", [])
    assert "Right" in direction.metadata.get("members", [])


def test_index_imports(indexer, tmp_path):
    root = tmp_path / "project"
    f = root / "app.ts"
    f.parent.mkdir(parents=True)
    f.write_text(
        "import React from 'react'\n"
        "import { useState, useEffect } from 'react'\n"
        "import * as utils from './utils'\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    imports = result._imports
    modules = [i["module"] for i in imports]
    assert "react" in modules
    assert "./utils" in modules


def test_index_javascript_file(indexer, tmp_path):
    """Test that .js files are indexed with language='javascript'."""
    root = tmp_path / "project"
    f = root / "config.js"
    f.parent.mkdir(parents=True)
    f.write_text(
        "function getConfig() {\n"
        "  return { port: 3000 }\n"
        "}\n"
        "module.exports = { getConfig }\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    module = next(c for c in result.components if c.type == "module")
    assert module.language == "javascript"

    get_config = next(c for c in result.components if c.name == "getConfig")
    assert get_config.language == "javascript"
    assert get_config.type == "function"


def test_index_api_calls_extraction(indexer, tmp_path):
    """Test extraction of fetch/axios API calls from TypeScript."""
    root = tmp_path / "project"
    f = root / "api.ts"
    f.parent.mkdir(parents=True)
    f.write_text(
        "export async function loadProject(id: string) {\n"
        "  const res = await fetch(`/api/projects/${id}`)\n"
        "  return res.json()\n"
        "}\n"
        "\n"
        "export async function deleteProject(id: string) {\n"
        "  await fetch(`/api/projects/${id}`, { method: 'DELETE' })\n"
        "}\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    load = next(c for c in result.components if c.name == "loadProject")
    api_calls = load.metadata.get("api_calls", [])
    assert len(api_calls) > 0
    assert any("/api/projects/" in ac["url"] for ac in api_calls)


def test_index_ws_events_handled(indexer, tmp_path):
    """Test WebSocket event handler detection."""
    root = tmp_path / "project"
    f = root / "ws.ts"
    f.parent.mkdir(parents=True)
    f.write_text(
        'export function handleMessage(data: any) {\n'
        '  if (data.type === "indexing_progress") {\n'
        '    updateProgress(data)\n'
        '  } else if (data.type === "indexing_complete") {\n'
        '    showDone()\n'
        '  }\n'
        '}\n'
    )

    result = indexer.index_file("p", str(root), str(f))

    handler = next(c for c in result.components if c.name == "handleMessage")
    ws_events = handler.metadata.get("ws_events_handled", [])
    assert "indexing_progress" in ws_events
    assert "indexing_complete" in ws_events


def test_class_method_extracts_api_calls_and_ws_events(indexer, tmp_path):
    """Test that class methods extract api_calls and ws_events_handled metadata."""
    root = tmp_path / "project"
    f = root / "services" / "client.ts"
    f.parent.mkdir(parents=True)
    f.write_text(
        "export class ApiClient {\n"
        "  async indexProject(id: string) {\n"
        "    const res = await fetch(`/api/projects/${id}/index`, { method: 'POST' })\n"
        "    return res.json()\n"
        "  }\n"
        "  handleMessage(data: any) {\n"
        '    if (data.type === "indexing_progress") {\n'
        "      console.log(data)\n"
        "    }\n"
        "  }\n"
        "}\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    index_method = next(c for c in result.components if c.name == "indexProject")
    assert index_method.type == "method"
    api_calls = index_method.metadata.get("api_calls", [])
    assert len(api_calls) > 0
    assert any("/api/projects/" in ac["url"] for ac in api_calls)

    handler = next(c for c in result.components if c.name == "handleMessage")
    ws_events = handler.metadata.get("ws_events_handled", [])
    assert "indexing_progress" in ws_events


def test_contains_relationships(indexer, tmp_path):
    """Test that contains relationships are created for all component types."""
    root = tmp_path / "project"
    f = root / "mixed.ts"
    f.parent.mkdir(parents=True)
    f.write_text(
        "interface Foo { x: number }\n"
        "type Bar = string\n"
        "enum Color { Red, Blue }\n"
        "function helper() { return 1 }\n"
    )

    result = indexer.index_file("p", str(root), str(f))

    module_id = "p::mixed"
    rel_ids = {r.id for r in result.relationships}
    assert f"{module_id}->contains->p::mixed::Foo" in rel_ids
    assert f"{module_id}->contains->p::mixed::Bar" in rel_ids
    assert f"{module_id}->contains->p::mixed::Color" in rel_ids
    assert f"{module_id}->contains->p::mixed::helper" in rel_ids
