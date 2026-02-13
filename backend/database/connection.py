"""Database connection and initialization."""
import sqlite3
from pathlib import Path
from typing import Optional
from config import settings


class DatabaseConnection:
    """Manages SQLite database connection and schema."""

    def __init__(self, db_path: Optional[Path] = None):
        """Initialize database connection.

        Args:
            db_path: Path to database file. If None, uses settings.
        """
        self.db_path = db_path or settings.db_path_resolved
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn: Optional[sqlite3.Connection] = None

    def connect(self) -> sqlite3.Connection:
        """Connect to database and return connection."""
        if self.conn is None:
            self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
            self.conn.row_factory = sqlite3.Row  # Enable dict-like access
        return self.conn

    def initialize_schema(self) -> None:
        """Create all database tables if they don't exist."""
        conn = self.connect()
        cursor = conn.cursor()

        # Projects table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                path TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                metadata TEXT
            )
        """)

        # App settings table (global key/value config)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Components table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS components (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                name TEXT NOT NULL,
                type TEXT NOT NULL,
                file_path TEXT NOT NULL,
                line_number INTEGER,
                language TEXT,
                subsystem TEXT,
                layer TEXT,
                code_snippet TEXT,
                metadata TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
            )
        """)

        # Idempotent migration: add language column if missing (existing databases)
        cursor.execute("PRAGMA table_info(components)")
        columns = {row[1] for row in cursor.fetchall()}
        if "language" not in columns:
            cursor.execute("ALTER TABLE components ADD COLUMN language TEXT")

        # Relationships table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS relationships (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                source_id TEXT NOT NULL,
                target_id TEXT NOT NULL,
                type TEXT NOT NULL,
                metadata TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                FOREIGN KEY (source_id) REFERENCES components(id) ON DELETE CASCADE,
                FOREIGN KEY (target_id) REFERENCES components(id) ON DELETE CASCADE
            )
        """)

        # System metadata table (for semantic analysis results)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS system_metadata (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                subsystems TEXT,
                layers TEXT,
                data_flows TEXT,
                patterns TEXT,
                concerns TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
            )
        """)

        # Snapshots table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS snapshots (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                name TEXT NOT NULL,
                description TEXT,
                graph_state TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
            )
        """)

        # Proposals table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS proposals (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                feature_name TEXT NOT NULL,
                description TEXT,
                reasoning TEXT,
                affected_subsystems TEXT,
                new_components TEXT,
                modified_components TEXT,
                new_relationships TEXT,
                data_flow_changes TEXT,
                implementation_order TEXT,
                validation_result TEXT,
                status TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                applied_at TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
            )
        """)

        # Specs table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS specs (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                proposal_id TEXT,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                FOREIGN KEY (proposal_id) REFERENCES proposals(id) ON DELETE SET NULL
            )
        """)

        # Chat history table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS chat_history (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                metadata TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
            )
        """)

        # Idempotent migration: add metadata column if missing (existing databases)
        cursor.execute("PRAGMA table_info(chat_history)")
        chat_columns = {row[1] for row in cursor.fetchall()}
        if "metadata" not in chat_columns:
            cursor.execute("ALTER TABLE chat_history ADD COLUMN metadata TEXT")

        # Architectural nodes table (high-level architecture groupings)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS architectural_nodes (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                name TEXT NOT NULL,
                description TEXT NOT NULL,
                node_type TEXT NOT NULL,
                component_ids TEXT NOT NULL,
                metadata TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
            )
        """)

        # Architectural edges table (relationships between arch nodes)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS architectural_edges (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                source_node_id TEXT NOT NULL,
                target_node_id TEXT NOT NULL,
                label TEXT NOT NULL,
                description TEXT NOT NULL,
                metadata TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                FOREIGN KEY (source_node_id) REFERENCES architectural_nodes(id) ON DELETE CASCADE,
                FOREIGN KEY (target_node_id) REFERENCES architectural_nodes(id) ON DELETE CASCADE
            )
        """)

        # Error log table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS error_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id TEXT,
                error_type TEXT NOT NULL,
                message TEXT NOT NULL,
                stack_trace TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
            )
        """)

        # Create indexes for performance
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_components_project
            ON components(project_id)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_components_language
            ON components(language)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_components_subsystem
            ON components(subsystem)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_components_layer
            ON components(layer)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_relationships_project
            ON relationships(project_id)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_relationships_source
            ON relationships(source_id)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_relationships_target
            ON relationships(target_id)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_arch_nodes_project
            ON architectural_nodes(project_id)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_arch_edges_project
            ON architectural_edges(project_id)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_chat_history_project_created
            ON chat_history(project_id, created_at)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_app_settings_updated_at
            ON app_settings(updated_at)
        """)

        conn.commit()

    def close(self) -> None:
        """Close database connection."""
        if self.conn:
            self.conn.close()
            self.conn = None


# Global database instance
db = DatabaseConnection()
