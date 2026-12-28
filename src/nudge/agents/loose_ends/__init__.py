"""Loose ends: finds work left open in notes and project documents.

Specified in docs/features/loose-ends.md.
"""

from nudge.agents.loose_ends.runner import AGENT_NAME, collect_evidence, run_loose_ends

__all__ = ["AGENT_NAME", "collect_evidence", "run_loose_ends"]
