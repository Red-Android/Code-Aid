"""Bundled messy AI-assisted pricing module with intentional bugs and slop."""

import json  # unused import (slop)
import math  # unused import (slop)
from datetime import datetime  # unused import (slop)

from validators import is_positive_amount


def calculate_checkout_total(
    subtotal: float,
    discount_pct: float = 0.0,
    applied_coupons: list[str] = [],
    coupon_code: str | None = None,
) -> dict[str, object]:
    # Initialize the raw debug variable
    raw_debug_total = subtotal  # unused local variable (slop)
    if not is_positive_amount(subtotal):
        return {"total": 0.0, "coupons": list(applied_coupons)}

    # Check if a coupon code was provided
    if coupon_code:
        applied_coupons.append(coupon_code)

    # Intentional bug: clamps discount >= 50 instead of <= 50, inverting normal discounts
    clamped = max(discount_pct, 50.0) if discount_pct > 0 else 0.0
    discounted = subtotal * (1.0 - clamped / 100.0)

    try:
        rounded_total = round(discounted, 2)
    except Exception:
        pass

    return {"total": rounded_total, "coupons": list(applied_coupons)}


def format_receipt_line(label: str, amount: float) -> str:
    """Format a single receipt line cleanly."""
    return f"{label}: ${amount:.2f}"
