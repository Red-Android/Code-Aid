"""Clean inventory reservation helpers (no slop, low bug risk)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class StockItem:
    sku: str
    available: int


def can_fulfill(item: StockItem, requested: int) -> bool:
    if requested <= 0:
        return False
    return item.available >= requested


def reserve_stock(item: StockItem, requested: int) -> int:
    if not can_fulfill(item, requested):
        raise ValueError(f"Insufficient stock for {item.sku}")
    item.available -= requested
    return item.available


def restock_item(item: StockItem, quantity: int) -> int:
    if quantity <= 0:
        raise ValueError("Restock quantity must be positive")
    item.available += quantity
    return item.available
