"""Architecture agent service - Phase 5."""
from typing import Dict, List, Any


class AgentService:
    """Architecture agent for proposing changes."""

    async def process_message(
        self, project_id: str, message: str, history: List[Dict[str, str]]
    ) -> Dict[str, Any]:
        """Process user message (stub for Phase 5)."""
        # TODO: Implement in Phase 5
        return {
            "message": "[Stub] Agent response will be implemented in Phase 5",
            "proposal": None,
            "usage": None,
        }


agent_service = AgentService()
