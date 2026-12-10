"""Clean structured audit event formatting (no slop, low bug risk)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AuditEvent:
    actor: str
    action: str
    order_id: str
    amount: float


def format_audit_line(event: AuditEvent) -> str:
    return f"{event.actor}|{event.action}|{event.order_id}|{event.amount:.2f}"


def summarize_events(events: list[AuditEvent]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for event in events:
        counts[event.action] = counts.get(event.action, 0) + 1
    return counts
