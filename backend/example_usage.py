"""Example usage of the Architecture Tool API."""
import asyncio
import requests
import json
import time
from pathlib import Path


def index_project_example():
    """Example: Index a project via REST API."""
    # Start server first: python main.py

    base_url = "http://127.0.0.1:8000"

    # 1. Health check
    response = requests.get(f"{base_url}/health")
    print("Health check:", response.json())

    # 2. Index a project
    # Use the backend directory as example
    project_path = str(Path(__file__).parent)

    response = requests.post(
        f"{base_url}/api/projects",
        json={"path": project_path, "name": "Example Project"},
    )

    result = response.json()
    project_id = result["project"]["id"]
    print(f"\n✓ Started indexing project: {project_id}")

    # 3. Wait for indexing to complete (poll status)
    print("\nWaiting for indexing to complete...")
    for i in range(30):  # Max 30 seconds
        time.sleep(1)
        response = requests.get(f"{base_url}/api/projects/{project_id}")
        project = response.json()["project"]

        if project["status"] == "indexed":
            print("✓ Indexing complete!")
            break
        elif project["status"] == "error":
            print("✗ Indexing failed")
            return

        print(f"  Status: {project['status']}")

    # 4. Get graph data
    print("\nFetching graph data...")
    response = requests.get(f"{base_url}/api/projects/{project_id}/graph")
    graph = response.json()

    print(f"  Components: {len(graph['components'])}")
    print(f"  Relationships: {len(graph['relationships'])}")

    # 5. Get system metadata (semantic analysis results)
    print("\nFetching semantic analysis...")
    response = requests.get(f"{base_url}/api/projects/{project_id}/system-metadata")

    if response.status_code == 200:
        metadata = response.json()["metadata"]
        print(f"  Subsystems: {len(metadata['subsystems'])}")
        print(f"  Layers: {len(metadata['layers'])}")
        print(f"  Patterns: {len(metadata['patterns'])}")

        print("\nIdentified Subsystems:")
        for subsystem in metadata["subsystems"]:
            print(f"  - {subsystem['name']}: {subsystem['responsibility']}")

        print("\nIdentified Layers:")
        for layer in metadata["layers"]:
            print(f"  - {layer['name']} (level {layer['level']})")
    else:
        print("  No semantic analysis available (API key not configured?)")

    # 6. Get a specific component
    if graph["components"]:
        component_id = graph["components"][0]["id"]
        response = requests.get(f"{base_url}/api/components/{component_id}")
        component = response.json()["component"]

        print(f"\nExample Component:")
        print(f"  Name: {component['name']}")
        print(f"  Type: {component['type']}")
        print(f"  File: {component['file_path']}:{component['line_number']}")
        print(f"  Subsystem: {component.get('subsystem', 'N/A')}")
        print(f"  Layer: {component.get('layer', 'N/A')}")


if __name__ == "__main__":
    print("Architecture Tool API Example")
    print("=" * 50)
    print("\nMake sure the server is running:")
    print("  cd backend && python main.py")
    print("\nPress Enter to continue...")
    input()

    index_project_example()
