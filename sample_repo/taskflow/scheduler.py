"""Task scheduling and priority queue management for TaskFlow."""

from __future__ import annotations

from typing import Dict, List, Optional

from taskflow.models import TaskItem


class TaskScheduler:
    """Schedules, transitions, and prioritizes engineering tasks."""

    VALID_STATUSES = ("open", "in_progress", "done", "blocked")

    def __init__(self) -> None:
        self._tasks: Dict[str, TaskItem] = {}

    def add_task(self, task: TaskItem) -> TaskItem:
        if not task.task_id.strip():
            raise ValueError("task_id must not be empty.")
        if task.task_id in self._tasks:
            raise ValueError(f"Duplicate task_id: {task.task_id}")
        if task.priority < 1 or task.priority > 5:
            raise ValueError("priority must be between 1 and 5.")
        self._tasks[task.task_id] = task
        return task

    def get_task(self, task_id: str) -> Optional[TaskItem]:
        return self._tasks.get(task_id)

    def transition_status(self, task_id: str, new_status: str) -> TaskItem:
        if new_status not in self.VALID_STATUSES:
            raise ValueError(f"Unsupported status: {new_status}")
        task = self._tasks.get(task_id)
        if task is None:
            raise KeyError(f"Task not found: {task_id}")
        task.status = new_status
        return task

    def next_open_tasks(self, limit: int = 10) -> List[TaskItem]:
        # TODO: Support tag filtering and SLA deadline weighting
        open_items = [t for t in self._tasks.values() if t.status == "open"]
        open_items.sort(key=lambda t: (t.priority, t.task_id))
        return open_items[:limit]
