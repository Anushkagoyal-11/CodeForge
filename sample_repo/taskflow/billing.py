"""Billing and invoice calculation utilities for TaskFlow."""

from __future__ import annotations

from typing import Dict, Iterable

from taskflow.models import TaskItem


def calculate_invoice_total(
    tasks: Iterable[TaskItem],
    tax_rate: float = 0.0,
    discount_rate: float = 0.0,
) -> float:
    """Compute total invoice amount across tasks with optional discount and tax."""
    if tax_rate < 0 or tax_rate > 1:
        raise ValueError("tax_rate must be between 0.0 and 1.0.")
    if discount_rate < 0 or discount_rate > 1:
        raise ValueError("discount_rate must be between 0.0 and 1.0.")

    subtotal = 0.0
    for task in tasks:
        if task.estimated_hours < 0 or task.hourly_rate < 0:
            raise ValueError(f"Negative billing inputs on task {task.task_id}")
        subtotal += task.estimated_hours * task.hourly_rate

    discounted = subtotal * (1.0 - discount_rate)
    return round(discounted * (1.0 + tax_rate), 2)


def summarize_owner_billing(tasks: Iterable[TaskItem]) -> Dict[str, float]:
    """Group billable totals by task owner."""
    totals: Dict[str, float] = {}
    for task in tasks:
        amount = task.estimated_hours * task.hourly_rate
        totals[task.owner] = round(totals.get(task.owner, 0.0) + amount, 2)
    return totals
