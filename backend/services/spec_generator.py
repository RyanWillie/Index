"""Specification generator service - Phase 8."""
from models.domain import Spec
import uuid


class SpecGenerator:
    """Generates implementation specs from proposals."""

    async def generate(self, project_id: str, proposal_id: str) -> Spec:
        """Generate spec (stub for Phase 8)."""
        # TODO: Implement in Phase 8
        return Spec(
            id=str(uuid.uuid4()),
            project_id=project_id,
            proposal_id=proposal_id,
            title="Stub Spec",
            content="# Stub\nSpec generation will be implemented in Phase 8",
        )


spec_generator = SpecGenerator()
