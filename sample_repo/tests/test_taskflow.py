"""Existing unit tests for the TaskFlow sample repository."""

import pytest

from taskflow import TaskItem, TaskScheduler, calculate_invoice_total, summarize_owner_billing


def test_scheduler_add_and_priority_order():
    scheduler = TaskScheduler()
    scheduler.add_task(TaskItem("t2", "Low priority", "alice", priority=4))
    scheduler.add_task(TaskItem("t1", "Urgent bug", "bob", priority=1))

    ordered = scheduler.next_open_tasks()
    assert [t.task_id for t in ordered] == ["t1", "t2"]


def test_scheduler_transition_and_errors():
    scheduler = TaskScheduler()
    scheduler.add_task(TaskItem("t1", "Build API", "alice"))
    updated = scheduler.transition_status("t1", "in_progress")
    assert updated.status == "in_progress"

    with pytest.raises(ValueError):
        scheduler.transition_status("t1", "archived")


def test_billing_invoice_and_owner_summary():
    tasks = [
        TaskItem("t1", "Design", "alice", estimated_hours=2.0, hourly_rate=100.0),
        TaskItem("t2", "Impl", "bob", estimated_hours=3.0, hourly_rate=120.0),
    ]
    assert calculate_invoice_total(tasks, tax_rate=0.1, discount_rate=0.1) == 554.4
    assert summarize_owner_billing(tasks) == {"alice": 200.0, "bob": 360.0}
