"""Graph storage and operations."""
import json
import uuid
from typing import List, Optional, Dict, Any
from datetime import datetime
from pathlib import Path
from database.connection import db
from models.domain import (
    Project,
    Component,
    Relationship,
    SystemMetadata,
    Snapshot,
    Proposal,
    Spec,
    ChatHistoryMessage,
    ArchitecturalNode,
    ArchitecturalEdge,
)


class GraphStore:
    """Handles all database operations for the graph."""

    def __init__(self):
        """Initialize graph store."""
        # Keep initialization lightweight; always resolve live connection lazily.
        pass

    @property
    def conn(self):
        """Return active DB connection, reconnecting after lifecycle shutdowns."""
        return db.connect()

    # Project operations

    async def create_project(
        self, name: str, path: str, metadata: Optional[Dict[str, Any]] = None
    ) -> Project:
        """Create a new project.

        Args:
            name: Project name
            path: Project directory path
            metadata: Optional metadata

        Returns:
            Created project
        """
        project_id = str(uuid.uuid4())
        normalized_path = self._normalize_project_path(path)
        cursor = self.conn.cursor()

        cursor.execute(
            """
            INSERT INTO projects (id, name, path, status, metadata)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                project_id,
                name,
                normalized_path,
                "indexing",
                json.dumps(metadata or {}),
            ),
        )
        self.conn.commit()

        return await self.get_project(project_id)

    async def find_project_by_path(self, path: str) -> Optional[Project]:
        """Find the most relevant project by path.

        Prefers indexed projects, then most recently updated.
        """
        normalized_path = self._normalize_project_path(path)
        expanded_path = str(Path(path).expanduser())
        raw_path = str(path)
        candidate_paths = list(dict.fromkeys([normalized_path, expanded_path, raw_path]))
        placeholders = ",".join("?" * len(candidate_paths))

        cursor = self.conn.cursor()
        cursor.execute(
            f"""
            SELECT * FROM projects
            WHERE path IN ({placeholders})
            ORDER BY
                CASE status
                    WHEN 'indexed' THEN 0
                    WHEN 'indexing' THEN 1
                    WHEN 'analyzing' THEN 2
                    ELSE 3
                END,
                updated_at DESC
            LIMIT 1
            """,
            candidate_paths,
        )
        row = cursor.fetchone()
        if not row:
            return None

        return Project(
            id=row["id"],
            name=row["name"],
            path=row["path"],
            status=row["status"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            metadata=json.loads(row["metadata"]) if row["metadata"] else {},
        )

    async def get_project(self, project_id: str) -> Optional[Project]:
        """Get project by ID.

        Args:
            project_id: Project ID

        Returns:
            Project or None if not found
        """
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM projects WHERE id = ?", (project_id,))
        row = cursor.fetchone()

        if not row:
            return None

        return Project(
            id=row["id"],
            name=row["name"],
            path=row["path"],
            status=row["status"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            metadata=json.loads(row["metadata"]) if row["metadata"] else {},
        )

    async def update_project(
        self, project_id: str, status: Optional[str] = None, metadata: Optional[Dict[str, Any]] = None
    ) -> None:
        """Update project.

        Args:
            project_id: Project ID
            status: New status
            metadata: New metadata
        """
        cursor = self.conn.cursor()

        if status:
            cursor.execute(
                "UPDATE projects SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (status, project_id),
            )

        if metadata:
            cursor.execute(
                "UPDATE projects SET metadata = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (json.dumps(metadata), project_id),
            )

        self.conn.commit()

    # App settings operations

    async def get_app_setting(self, key: str) -> Optional[str]:
        """Get global app setting by key."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT value FROM app_settings WHERE key = ?", (key,))
        row = cursor.fetchone()
        if not row:
            return None
        return str(row["value"])

    async def set_app_setting(self, key: str, value: str) -> None:
        """Upsert a global app setting."""
        cursor = self.conn.cursor()
        cursor.execute(
            """
            INSERT INTO app_settings (key, value, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(key) DO UPDATE SET
                value = excluded.value,
                updated_at = CURRENT_TIMESTAMP
            """,
            (key, value),
        )
        self.conn.commit()

    async def get_default_runtime_provider(self) -> Optional[str]:
        """Get persisted default runtime provider ID."""
        value = await self.get_app_setting("runtime.default_provider")
        if not value:
            return None
        return value

    async def set_default_runtime_provider(self, provider_id: str) -> None:
        """Persist default runtime provider ID."""
        await self.set_app_setting("runtime.default_provider", provider_id)

    async def get_current_project_id(self) -> Optional[str]:
        """Get persisted UI current project ID."""
        value = await self.get_app_setting("ui.current_project_id")
        if not value:
            return None
        return value

    async def set_current_project_id(self, project_id: str) -> None:
        """Persist UI current project ID."""
        await self.set_app_setting("ui.current_project_id", project_id)

    # Component operations

    async def create_component(self, component: Component) -> None:
        """Create a new component.

        Args:
            component: Component to create
        """
        cursor = self.conn.cursor()
        cursor.execute(
            """
            INSERT INTO components
            (id, project_id, name, type, file_path, line_number, language, subsystem, layer, code_snippet, metadata)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                component.id,
                component.project_id,
                component.name,
                component.type,
                component.file_path,
                component.line_number,
                component.language,
                component.subsystem,
                component.layer,
                component.code_snippet,
                json.dumps(component.metadata),
            ),
        )
        self.conn.commit()

    async def get_component(self, component_id: str) -> Optional[Component]:
        """Get component by ID.

        Args:
            component_id: Component ID

        Returns:
            Component or None if not found
        """
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM components WHERE id = ?", (component_id,))
        row = cursor.fetchone()

        if not row:
            return None

        return self._row_to_component(row)

    async def get_all_components(
        self,
        project_id: str,
        component_type: Optional[str] = None,
        subsystem: Optional[str] = None,
        layer: Optional[str] = None,
    ) -> List[Component]:
        """Get all components for a project with optional filters.

        Args:
            project_id: Project ID
            component_type: Filter by component type
            subsystem: Filter by subsystem
            layer: Filter by layer

        Returns:
            List of components
        """
        cursor = self.conn.cursor()

        query = "SELECT * FROM components WHERE project_id = ?"
        params = [project_id]

        if component_type:
            query += " AND type = ?"
            params.append(component_type)

        if subsystem:
            query += " AND subsystem = ?"
            params.append(subsystem)

        if layer:
            query += " AND layer = ?"
            params.append(layer)

        cursor.execute(query, params)
        rows = cursor.fetchall()

        return [self._row_to_component(row) for row in rows]

    async def find_component_by_name(
        self, project_id: str, name: str
    ) -> Optional[Component]:
        """Find component by name.

        Args:
            project_id: Project ID
            name: Component name

        Returns:
            Component or None if not found
        """
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT * FROM components WHERE project_id = ? AND name = ?",
            (project_id, name),
        )
        row = cursor.fetchone()

        if not row:
            return None

        return self._row_to_component(row)

    async def find_component_by_name_suffix(
        self, project_id: str, suffix: str, component_type: Optional[str] = None
    ) -> Optional[Component]:
        """Find a component whose name ends with the given suffix.

        Tries exact match first, then falls back to suffix matching.
        If multiple matches, prefers the shortest name (most specific).

        Args:
            project_id: Project ID
            suffix: Name suffix to match (e.g. "database.graph_store")
            component_type: Optional type filter (e.g. "module")

        Returns:
            Best matching Component or None
        """
        cursor = self.conn.cursor()

        # Try exact match first
        query = "SELECT * FROM components WHERE project_id = ? AND name = ?"
        params: list = [project_id, suffix]
        if component_type:
            query += " AND type = ?"
            params.append(component_type)
        cursor.execute(query, params)
        row = cursor.fetchone()
        if row:
            return self._row_to_component(row)

        # Fall back to suffix match
        like_pattern = f"%.{suffix}"
        query = "SELECT * FROM components WHERE project_id = ? AND name LIKE ?"
        params = [project_id, like_pattern]
        if component_type:
            query += " AND type = ?"
            params.append(component_type)
        cursor.execute(query, params)
        rows = cursor.fetchall()

        if not rows:
            return None
        if len(rows) == 1:
            return self._row_to_component(rows[0])

        # Multiple matches: prefer shortest name (most specific)
        rows.sort(key=lambda r: len(r["name"]))
        return self._row_to_component(rows[0])

    async def update_component(
        self,
        component_id: str,
        subsystem: Optional[str] = None,
        layer: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Update component.

        Args:
            component_id: Component ID
            subsystem: New subsystem
            layer: New layer
            metadata: New metadata
        """
        cursor = self.conn.cursor()

        if subsystem is not None:
            cursor.execute(
                "UPDATE components SET subsystem = ? WHERE id = ?",
                (subsystem, component_id),
            )

        if layer is not None:
            cursor.execute(
                "UPDATE components SET layer = ? WHERE id = ?",
                (layer, component_id),
            )

        if metadata is not None:
            cursor.execute(
                "UPDATE components SET metadata = ? WHERE id = ?",
                (json.dumps(metadata), component_id),
            )

        self.conn.commit()

    # Relationship operations

    async def create_relationship(self, relationship: Relationship) -> None:
        """Create a new relationship.

        Args:
            relationship: Relationship to create
        """
        cursor = self.conn.cursor()
        cursor.execute(
            """
            INSERT OR REPLACE INTO relationships
            (id, project_id, source_id, target_id, type, metadata)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                relationship.id,
                relationship.project_id,
                relationship.source_id,
                relationship.target_id,
                relationship.type,
                json.dumps(relationship.metadata),
            ),
        )
        self.conn.commit()

    async def get_relationship(self, relationship_id: str) -> Optional[Relationship]:
        """Get relationship by ID.

        Args:
            relationship_id: Relationship ID

        Returns:
            Relationship or None if not found
        """
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM relationships WHERE id = ?", (relationship_id,))
        row = cursor.fetchone()

        if not row:
            return None

        return self._row_to_relationship(row)

    async def get_all_relationships(
        self, project_id: str, component_id: Optional[str] = None
    ) -> List[Relationship]:
        """Get all relationships for a project.

        Args:
            project_id: Project ID
            component_id: Filter by source or target component ID

        Returns:
            List of relationships
        """
        cursor = self.conn.cursor()

        if component_id:
            cursor.execute(
                """
                SELECT * FROM relationships
                WHERE project_id = ? AND (source_id = ? OR target_id = ?)
                """,
                (project_id, component_id, component_id),
            )
        else:
            cursor.execute(
                "SELECT * FROM relationships WHERE project_id = ?",
                (project_id,),
            )

        rows = cursor.fetchall()
        return [self._row_to_relationship(row) for row in rows]

    async def update_relationship(
        self, relationship_id: str, metadata: Dict[str, Any]
    ) -> None:
        """Update relationship metadata.

        Args:
            relationship_id: Relationship ID
            metadata: New metadata
        """
        cursor = self.conn.cursor()
        cursor.execute(
            "UPDATE relationships SET metadata = ? WHERE id = ?",
            (json.dumps(metadata), relationship_id),
        )
        self.conn.commit()

    # System metadata operations

    async def store_system_metadata(
        self, project_id: str, metadata: SystemMetadata
    ) -> None:
        """Store system metadata from semantic analysis.

        Args:
            project_id: Project ID
            metadata: System metadata
        """
        cursor = self.conn.cursor()

        # Delete existing metadata
        cursor.execute(
            "DELETE FROM system_metadata WHERE project_id = ?", (project_id,)
        )

        # Insert new metadata
        cursor.execute(
            """
            INSERT INTO system_metadata
            (id, project_id, subsystems, layers, data_flows, patterns, concerns)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                project_id,
                json.dumps([s.model_dump() for s in metadata.subsystems]),
                json.dumps([l.model_dump() for l in metadata.layers]),
                json.dumps([d.model_dump() for d in metadata.data_flows]),
                json.dumps([p.model_dump() for p in metadata.patterns]),
                json.dumps(metadata.concerns),
            ),
        )
        self.conn.commit()

    async def get_system_metadata(self, project_id: str) -> Optional[SystemMetadata]:
        """Get system metadata for a project.

        Args:
            project_id: Project ID

        Returns:
            System metadata or None if not found
        """
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT * FROM system_metadata WHERE project_id = ? ORDER BY created_at DESC LIMIT 1",
            (project_id,),
        )
        row = cursor.fetchone()

        if not row:
            return None

        from models.domain import Subsystem, Layer, DataFlow, Pattern

        return SystemMetadata(
            id=row["id"],
            project_id=row["project_id"],
            subsystems=[Subsystem(**s) for s in json.loads(row["subsystems"])],
            layers=[Layer(**l) for l in json.loads(row["layers"])],
            data_flows=[DataFlow(**d) for d in json.loads(row["data_flows"])],
            patterns=[Pattern(**p) for p in json.loads(row["patterns"])],
            concerns=json.loads(row["concerns"]),
            created_at=row["created_at"],
        )

    # Snapshot operations

    async def create_snapshot(
        self, project_id: str, name: str, description: Optional[str] = None
    ) -> Snapshot:
        """Create a snapshot of the current graph state.

        Args:
            project_id: Project ID
            name: Snapshot name
            description: Optional description

        Returns:
            Created snapshot
        """
        # Get current graph state
        components = await self.get_all_components(project_id)
        relationships = await self.get_all_relationships(project_id)

        graph_state = {
            "components": [c.model_dump(mode="json") for c in components],
            "relationships": [r.model_dump(mode="json") for r in relationships],
        }

        snapshot_id = str(uuid.uuid4())
        cursor = self.conn.cursor()
        cursor.execute(
            """
            INSERT INTO snapshots (id, project_id, name, description, graph_state)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                snapshot_id,
                project_id,
                name,
                description,
                json.dumps(graph_state),
            ),
        )
        self.conn.commit()

        return Snapshot(
            id=snapshot_id,
            project_id=project_id,
            name=name,
            description=description,
            graph_state=graph_state,
        )

    async def restore_snapshot(self, snapshot_id: str) -> None:
        """Restore graph state from a snapshot.

        Args:
            snapshot_id: Snapshot ID
        """
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM snapshots WHERE id = ?", (snapshot_id,))
        row = cursor.fetchone()

        if not row:
            raise ValueError(f"Snapshot {snapshot_id} not found")

        project_id = row["project_id"]
        graph_state = json.loads(row["graph_state"])

        # Delete current state
        cursor.execute("DELETE FROM components WHERE project_id = ?", (project_id,))
        cursor.execute("DELETE FROM relationships WHERE project_id = ?", (project_id,))

        # Restore components
        for comp_data in graph_state["components"]:
            component = Component(**comp_data)
            await self.create_component(component)

        # Restore relationships
        for rel_data in graph_state["relationships"]:
            relationship = Relationship(**rel_data)
            await self.create_relationship(relationship)

        self.conn.commit()

    async def list_snapshots(self, project_id: str) -> List[Snapshot]:
        """List all snapshots for a project.

        Args:
            project_id: Project ID

        Returns:
            List of snapshots
        """
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT * FROM snapshots WHERE project_id = ? ORDER BY created_at DESC",
            (project_id,),
        )
        rows = cursor.fetchall()

        snapshots = []
        for row in rows:
            snapshots.append(
                Snapshot(
                    id=row["id"],
                    project_id=row["project_id"],
                    name=row["name"],
                    description=row["description"],
                    graph_state=json.loads(row["graph_state"]),
                    created_at=row["created_at"],
                )
            )

        return snapshots

    # Chat history operations

    async def create_chat_message(
        self,
        project_id: str,
        role: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
        message_id: Optional[str] = None,
    ) -> ChatHistoryMessage:
        """Create a persisted chat message.

        Args:
            project_id: Project ID
            role: Message role ('user' or 'assistant')
            content: Message content
            metadata: Optional message metadata
            message_id: Optional pre-generated ID

        Returns:
            Created chat message
        """
        resolved_id = message_id or str(uuid.uuid4())
        cursor = self.conn.cursor()
        cursor.execute(
            """
            INSERT INTO chat_history (id, project_id, role, content, metadata)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                resolved_id,
                project_id,
                role,
                content,
                json.dumps(metadata or {}),
            ),
        )
        self.conn.commit()

        message = await self.get_chat_message(resolved_id)
        if not message:
            raise ValueError("Failed to create chat message")
        return message

    async def get_chat_message(self, message_id: str) -> Optional[ChatHistoryMessage]:
        """Get a chat message by ID.

        Args:
            message_id: Message ID

        Returns:
            Chat message or None
        """
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM chat_history WHERE id = ?", (message_id,))
        row = cursor.fetchone()
        if not row:
            return None
        return self._row_to_chat_message(row)

    async def list_chat_history(
        self, project_id: str, limit: Optional[int] = None
    ) -> List[ChatHistoryMessage]:
        """List persisted chat messages for a project.

        Args:
            project_id: Project ID
            limit: Optional max message count (most-recent window)

        Returns:
            List of chat messages ordered oldest -> newest
        """
        cursor = self.conn.cursor()

        if limit and limit > 0:
            cursor.execute(
                """
                SELECT * FROM (
                    SELECT * FROM chat_history
                    WHERE project_id = ?
                    ORDER BY created_at DESC, rowid DESC
                    LIMIT ?
                )
                ORDER BY created_at ASC, rowid ASC
                """,
                (project_id, limit),
            )
        else:
            cursor.execute(
                """
                SELECT * FROM chat_history
                WHERE project_id = ?
                ORDER BY created_at ASC, rowid ASC
                """,
                (project_id,),
            )

        rows = cursor.fetchall()
        return [self._row_to_chat_message(row) for row in rows]

    async def update_chat_message_content(self, message_id: str, content: str) -> None:
        """Update the content of an existing chat message.

        Args:
            message_id: Message ID
            content: New message content
        """
        cursor = self.conn.cursor()
        cursor.execute(
            "UPDATE chat_history SET content = ? WHERE id = ?",
            (content, message_id),
        )
        self.conn.commit()

    async def update_chat_message_metadata(
        self, message_id: str, updates: Dict[str, Any]
    ) -> ChatHistoryMessage:
        """Patch metadata fields on an existing chat message.

        Args:
            message_id: Message ID
            updates: Metadata fields to merge

        Returns:
            Updated chat message
        """
        message = await self.get_chat_message(message_id)
        if not message:
            raise ValueError(f"Chat message {message_id} not found")

        merged_metadata = dict(message.metadata)
        merged_metadata.update(updates)

        cursor = self.conn.cursor()
        cursor.execute(
            "UPDATE chat_history SET metadata = ? WHERE id = ?",
            (json.dumps(merged_metadata), message_id),
        )
        self.conn.commit()

        updated = await self.get_chat_message(message_id)
        if not updated:
            raise ValueError(f"Chat message {message_id} not found after update")
        return updated

    # Proposal operations

    async def create_proposal(self, proposal: Proposal) -> None:
        """Create a new proposal.

        Args:
            proposal: Proposal to create
        """
        cursor = self.conn.cursor()
        cursor.execute(
            """
            INSERT INTO proposals
            (id, project_id, feature_name, description, reasoning, affected_subsystems,
             new_components, modified_components, new_relationships, data_flow_changes,
             implementation_order, validation_result, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                proposal.id,
                proposal.project_id,
                proposal.feature_name,
                proposal.description,
                proposal.reasoning,
                json.dumps(proposal.affected_subsystems),
                json.dumps([c.model_dump() for c in proposal.new_components]),
                json.dumps([m.model_dump() for m in proposal.modified_components]),
                json.dumps([r.model_dump() for r in proposal.new_relationships]),
                json.dumps([d.model_dump() for d in proposal.data_flow_changes]),
                json.dumps(proposal.implementation_order),
                json.dumps(proposal.validation_result) if proposal.validation_result else None,
                proposal.status,
            ),
        )
        self.conn.commit()

    async def get_proposal(self, proposal_id: str) -> Optional[Proposal]:
        """Get proposal by ID.

        Args:
            proposal_id: Proposal ID

        Returns:
            Proposal or None if not found
        """
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM proposals WHERE id = ?", (proposal_id,))
        row = cursor.fetchone()

        if not row:
            return None

        from models.domain import NewComponent, ModifiedComponent, NewRelationship, DataFlow

        return Proposal(
            id=row["id"],
            project_id=row["project_id"],
            feature_name=row["feature_name"],
            description=row["description"],
            reasoning=row["reasoning"],
            affected_subsystems=json.loads(row["affected_subsystems"]),
            new_components=[NewComponent(**c) for c in json.loads(row["new_components"])],
            modified_components=[ModifiedComponent(**m) for m in json.loads(row["modified_components"])],
            new_relationships=[NewRelationship(**r) for r in json.loads(row["new_relationships"])],
            data_flow_changes=[DataFlow(**d) for d in json.loads(row["data_flow_changes"])],
            implementation_order=json.loads(row["implementation_order"]),
            validation_result=json.loads(row["validation_result"]) if row["validation_result"] else None,
            status=row["status"],
            created_at=row["created_at"],
            applied_at=row["applied_at"],
        )

    async def list_proposals(self, project_id: str, limit: int = 10) -> List[Proposal]:
        """List proposals for a project, most recent first."""
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT id FROM proposals WHERE project_id = ? ORDER BY created_at DESC LIMIT ?",
            (project_id, limit),
        )
        rows = cursor.fetchall()
        proposals: List[Proposal] = []
        for row in rows:
            proposal = await self.get_proposal(str(row["id"]))
            if proposal:
                proposals.append(proposal)
        return proposals

    async def update_proposal(
        self,
        proposal_id: str,
        status: Optional[str] = None,
        validation_result: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Update proposal.

        Args:
            proposal_id: Proposal ID
            status: New status
            validation_result: Validation result
        """
        cursor = self.conn.cursor()

        if status:
            if status == "applied":
                cursor.execute(
                    "UPDATE proposals SET status = ?, applied_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (status, proposal_id),
                )
            else:
                cursor.execute(
                    "UPDATE proposals SET status = ? WHERE id = ?",
                    (status, proposal_id),
                )

        if validation_result:
            cursor.execute(
                "UPDATE proposals SET validation_result = ? WHERE id = ?",
                (json.dumps(validation_result), proposal_id),
            )

        self.conn.commit()

    async def apply_proposal(self, proposal_id: str) -> None:
        """Apply a proposal to the graph.

        Args:
            proposal_id: Proposal ID
        """
        proposal = await self.get_proposal(proposal_id)
        if not proposal:
            raise ValueError(f"Proposal {proposal_id} not found")

        # Create new components
        for new_comp in proposal.new_components:
            component = Component(
                id=f"{proposal.project_id}::{new_comp.name}",
                project_id=proposal.project_id,
                name=new_comp.name,
                type=new_comp.type,
                file_path=new_comp.file_path,
                subsystem=new_comp.subsystem,
                layer=new_comp.layer,
                metadata={"description": new_comp.description},
            )
            await self.create_component(component)

        # Create new relationships
        for new_rel in proposal.new_relationships:
            source = await self.find_component_by_name(proposal.project_id, new_rel.source_name)
            target = await self.find_component_by_name(proposal.project_id, new_rel.target_name)

            if source and target:
                relationship = Relationship(
                    id=str(uuid.uuid4()),
                    project_id=proposal.project_id,
                    source_id=source.id,
                    target_id=target.id,
                    type=new_rel.type,
                    metadata={"description": new_rel.description},
                )
                await self.create_relationship(relationship)

        # Update proposal status
        await self.update_proposal(proposal_id, status="applied")

    # Spec operations

    async def create_spec(self, spec: Spec) -> None:
        """Create a new spec.

        Args:
            spec: Spec to create
        """
        cursor = self.conn.cursor()
        cursor.execute(
            """
            INSERT INTO specs (id, project_id, proposal_id, title, content)
            VALUES (?, ?, ?, ?, ?)
            """,
            (spec.id, spec.project_id, spec.proposal_id, spec.title, spec.content),
        )
        self.conn.commit()

    async def get_spec(self, spec_id: str) -> Optional[Spec]:
        """Get spec by ID.

        Args:
            spec_id: Spec ID

        Returns:
            Spec or None if not found
        """
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM specs WHERE id = ?", (spec_id,))
        row = cursor.fetchone()

        if not row:
            return None

        return Spec(
            id=row["id"],
            project_id=row["project_id"],
            proposal_id=row["proposal_id"],
            title=row["title"],
            content=row["content"],
            created_at=row["created_at"],
        )

    async def list_specs(self, project_id: str) -> List[Spec]:
        """List all specs for a project.

        Args:
            project_id: Project ID

        Returns:
            List of specs
        """
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT * FROM specs WHERE project_id = ? ORDER BY created_at DESC",
            (project_id,),
        )
        rows = cursor.fetchall()

        return [
            Spec(
                id=row["id"],
                project_id=row["project_id"],
                proposal_id=row["proposal_id"],
                title=row["title"],
                content=row["content"],
                created_at=row["created_at"],
            )
            for row in rows
        ]

    # Architectural node/edge operations

    async def store_architectural_nodes(
        self, project_id: str, nodes: List[ArchitecturalNode]
    ) -> None:
        """Store architectural nodes (delete-then-insert for idempotency).

        Args:
            project_id: Project ID
            nodes: List of architectural nodes
        """
        cursor = self.conn.cursor()

        # Delete existing nodes for this project
        cursor.execute(
            "DELETE FROM architectural_nodes WHERE project_id = ?", (project_id,)
        )

        # Insert new nodes
        for node in nodes:
            cursor.execute(
                """
                INSERT INTO architectural_nodes
                (id, project_id, name, description, node_type, component_ids, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    node.id,
                    node.project_id,
                    node.name,
                    node.description,
                    node.node_type,
                    json.dumps(node.component_ids),
                    json.dumps(node.metadata),
                ),
            )

        self.conn.commit()

    async def store_architectural_edges(
        self, project_id: str, edges: List[ArchitecturalEdge]
    ) -> None:
        """Store architectural edges (delete-then-insert for idempotency).

        Args:
            project_id: Project ID
            edges: List of architectural edges
        """
        cursor = self.conn.cursor()

        # Delete existing edges for this project
        cursor.execute(
            "DELETE FROM architectural_edges WHERE project_id = ?", (project_id,)
        )

        # Insert new edges
        for edge in edges:
            cursor.execute(
                """
                INSERT INTO architectural_edges
                (id, project_id, source_node_id, target_node_id, label, description, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    edge.id,
                    edge.project_id,
                    edge.source_node_id,
                    edge.target_node_id,
                    edge.label,
                    edge.description,
                    json.dumps(edge.metadata),
                ),
            )

        self.conn.commit()

    async def get_architectural_graph(
        self, project_id: str
    ) -> Dict[str, Any]:
        """Get architectural graph (nodes + edges) for a project.

        Args:
            project_id: Project ID

        Returns:
            Dict with 'nodes' and 'edges' lists
        """
        cursor = self.conn.cursor()

        # Get nodes
        cursor.execute(
            "SELECT * FROM architectural_nodes WHERE project_id = ?",
            (project_id,),
        )
        node_rows = cursor.fetchall()

        nodes = [
            ArchitecturalNode(
                id=row["id"],
                project_id=row["project_id"],
                name=row["name"],
                description=row["description"],
                node_type=row["node_type"],
                component_ids=json.loads(row["component_ids"]),
                metadata=json.loads(row["metadata"]) if row["metadata"] else {},
                created_at=row["created_at"],
            )
            for row in node_rows
        ]

        # Get edges
        cursor.execute(
            "SELECT * FROM architectural_edges WHERE project_id = ?",
            (project_id,),
        )
        edge_rows = cursor.fetchall()

        edges = [
            ArchitecturalEdge(
                id=row["id"],
                project_id=row["project_id"],
                source_node_id=row["source_node_id"],
                target_node_id=row["target_node_id"],
                label=row["label"],
                description=row["description"],
                metadata=json.loads(row["metadata"]) if row["metadata"] else {},
                created_at=row["created_at"],
            )
            for row in edge_rows
        ]

        return {"nodes": nodes, "edges": edges}

    async def get_arch_node_components(
        self, project_id: str, node_id: str
    ) -> Dict[str, Any]:
        """Get the fine-grained components inside an architectural node.

        Args:
            project_id: Project ID
            node_id: Architectural node ID

        Returns:
            Dict with 'components' and 'relationships' lists
        """
        cursor = self.conn.cursor()

        # Get the architectural node to find its component IDs
        cursor.execute(
            "SELECT component_ids FROM architectural_nodes WHERE id = ? AND project_id = ?",
            (node_id, project_id),
        )
        row = cursor.fetchone()

        if not row:
            return {"components": [], "relationships": []}

        component_ids = json.loads(row["component_ids"])

        if not component_ids:
            return {"components": [], "relationships": []}

        # Get components by IDs
        placeholders = ",".join("?" * len(component_ids))
        cursor.execute(
            f"SELECT * FROM components WHERE id IN ({placeholders})",
            component_ids,
        )
        comp_rows = cursor.fetchall()
        components = [self._row_to_component(row) for row in comp_rows]

        # Get relationships between these components
        component_id_set = set(component_ids)
        cursor.execute(
            "SELECT * FROM relationships WHERE project_id = ?",
            (project_id,),
        )
        all_rels = cursor.fetchall()
        relationships = [
            self._row_to_relationship(row)
            for row in all_rels
            if row["source_id"] in component_id_set
            and row["target_id"] in component_id_set
        ]

        return {"components": components, "relationships": relationships}

    # Error logging

    async def log_error(
        self,
        error_type: str,
        message: str,
        stack_trace: Optional[str] = None,
        project_id: Optional[str] = None,
    ) -> None:
        """Log an error.

        Args:
            error_type: Type of error
            message: Error message
            stack_trace: Optional stack trace
            project_id: Optional project ID
        """
        cursor = self.conn.cursor()
        cursor.execute(
            """
            INSERT INTO error_log (project_id, error_type, message, stack_trace)
            VALUES (?, ?, ?, ?)
            """,
            (project_id, error_type, message, stack_trace),
        )
        self.conn.commit()

    # Helper methods

    def _normalize_project_path(self, path: str) -> str:
        """Normalize project path for stable dedupe."""
        try:
            return str(Path(path).expanduser().resolve())
        except Exception:
            return str(Path(path).expanduser())

    def _row_to_component(self, row) -> Component:
        """Convert database row to Component model."""
        # Handle both old databases (no language column) and new ones
        language = None
        try:
            language = row["language"]
        except (IndexError, KeyError):
            pass

        return Component(
            id=row["id"],
            project_id=row["project_id"],
            name=row["name"],
            type=row["type"],
            file_path=row["file_path"],
            line_number=row["line_number"],
            language=language,
            subsystem=row["subsystem"],
            layer=row["layer"],
            code_snippet=row["code_snippet"],
            metadata=json.loads(row["metadata"]) if row["metadata"] else {},
            created_at=row["created_at"],
        )

    def _row_to_relationship(self, row) -> Relationship:
        """Convert database row to Relationship model."""
        return Relationship(
            id=row["id"],
            project_id=row["project_id"],
            source_id=row["source_id"],
            target_id=row["target_id"],
            type=row["type"],
            metadata=json.loads(row["metadata"]) if row["metadata"] else {},
            created_at=row["created_at"],
        )

    def _row_to_chat_message(self, row) -> ChatHistoryMessage:
        """Convert database row to ChatHistoryMessage model."""
        return ChatHistoryMessage(
            id=row["id"],
            project_id=row["project_id"],
            role=row["role"],
            content=row["content"],
            metadata=json.loads(row["metadata"]) if row["metadata"] else {},
            created_at=row["created_at"],
        )


# Global graph store instance
graph_store = GraphStore()
