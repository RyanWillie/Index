"""Proposal validation service - Phase 6."""
from models.domain import Proposal, ValidationResult


class ProposalValidator:
    """Validates architectural proposals."""

    async def validate_proposal(self, proposal: Proposal) -> ValidationResult:
        """Validate proposal (stub for Phase 6)."""
        # TODO: Implement in Phase 6
        return ValidationResult(valid=True, issues=[], warnings=[])


proposal_validator = ProposalValidator()
