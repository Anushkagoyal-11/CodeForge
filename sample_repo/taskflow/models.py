"""Domain models for the TaskFlow project management and billing engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List


@dataclass
class TaskItem:
    """Represents a billable or internal engineering task."""

    task_id: str
    title: str
    owner: str
    priority: int = 3
    estimated_hours: float = 1.0
    hourly_rate: float = 100.0
    status: str = "open"
    tags: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "task_id": self.task_id,
            "title": self.title,
            "owner": self.owner,
            "priority": self.priority,
            "estimated_hours": self.estimated_hours,
            "hourly_rate": self.hourly_rate,
            "status": self.status,
            "tags": list(self.tags),
        }
