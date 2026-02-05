"""Test script for the indexer service."""
import asyncio
import sys
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent))

from database.connection import db
from services.indexer import indexer_service
from database.graph_store import graph_store


async def test_indexer():
    """Test the indexer with the backend directory itself."""
    # Initialize database
    db.initialize_schema()
    print("✓ Database initialized")

    # Use the backend directory as test project
    backend_path = str(Path(__file__).parent)
    print(f"\nIndexing backend directory: {backend_path}")

    # Create project
    project = await graph_store.create_project(
        name="Architecture Tool Backend",
        path=backend_path,
    )
    print(f"✓ Created project: {project.id}")

    # Index project (this will call semantic_analyzer which is still a stub)
    print("\nStarting indexing...")
    await indexer_service.index_project(project.id, backend_path)

    # Get results
    components = await graph_store.get_all_components(project.id)
    relationships = await graph_store.get_all_relationships(project.id)

    print(f"\n✓ Indexing complete!")
    print(f"  Total components: {len(components)}")
    print(f"  Total relationships: {len(relationships)}")

    # Show component type breakdown
    type_counts = {}
    for comp in components:
        type_counts[comp.type] = type_counts.get(comp.type, 0) + 1

    print("\nComponent types:")
    for comp_type, count in sorted(type_counts.items()):
        print(f"  {comp_type}: {count}")

    # Show some sample components
    print("\nSample components:")
    for comp in components[:10]:
        print(f"  - {comp.type:10} {comp.name:40} ({comp.file_path}:{comp.line_number})")

    # Show relationship type breakdown
    rel_counts = {}
    for rel in relationships:
        rel_counts[rel.type] = rel_counts.get(rel.type, 0) + 1

    print("\nRelationship types:")
    for rel_type, count in sorted(rel_counts.items()):
        print(f"  {rel_type}: {count}")

    # Clean up
    db.close()
    print("\n✓ Test complete!")


if __name__ == "__main__":
    asyncio.run(test_indexer())
