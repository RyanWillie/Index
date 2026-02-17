"""MCP prompts for architecture design workflows."""
from __future__ import annotations

from typing import Callable


PromptRegistrar = Callable[[Callable[..., str], str, str], None]


def architecture_review_change(change_summary: str = "") -> str:
    summary = (change_summary or "").strip()
    return (
        "Review this proposed change using available architecture tools.\n"
        "Steps:\n"
        "1. Call project_context and architecture_bootstrap.\n"
        "2. Use component_lookup/relationship_neighbors/impact_analysis for affected areas.\n"
        "3. Return risks, boundary violations, and recommended implementation order.\n"
        f"Change summary: {summary if summary else '(not provided)'}"
    )


def architecture_design_proposal(feature_goal: str = "") -> str:
    goal = (feature_goal or "").strip()
    return (
        "Design a proposal using repository-grounded architecture context.\n"
        "Steps:\n"
        "1. Use architecture_bootstrap + architecture_search to find likely affected subsystems.\n"
        "2. Use component_lookup and impact_analysis for concrete module/component targets.\n"
        "3. Return a proposal payload matching proposal_create schema intent.\n"
        f"Feature goal: {goal if goal else '(not provided)'}"
    )


def architecture_impact_assessment(targets_csv: str = "") -> str:
    targets = (targets_csv or "").strip()
    return (
        "Perform impact assessment for architectural changes.\n"
        "Steps:\n"
        "1. Resolve targets via component_lookup.\n"
        "2. Run impact_analysis with depth 2 (or justify alternative).\n"
        "3. Summarize affected boundaries, contracts, and rollback concerns.\n"
        f"Targets: {targets if targets else '(not provided)'}"
    )


def register_prompts(register_prompt: PromptRegistrar) -> None:
    """Register MCP prompts with the provided registrar callback."""
    register_prompt(
        architecture_review_change,
        "architecture.review_change",
        "Prompt template for architecture review of a proposed change.",
    )
    register_prompt(
        architecture_design_proposal,
        "architecture.design_proposal",
        "Prompt template for generating architecture-aligned proposals.",
    )
    register_prompt(
        architecture_impact_assessment,
        "architecture.impact_assessment",
        "Prompt template for impact assessment on selected components.",
    )
