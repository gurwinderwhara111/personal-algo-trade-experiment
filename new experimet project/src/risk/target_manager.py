"""Dynamic take-profit management."""

from __future__ import annotations

from src.core.models import Position


class TargetManager:
    def update(self, pos: Position, row: dict) -> None:
        """No-op default target; hook for runner/weak-follow-through rules."""
        return None