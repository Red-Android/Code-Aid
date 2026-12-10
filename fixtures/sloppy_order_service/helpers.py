"""AI-generated duplicate and pass-through helpers alongside clean code."""

from validators import normalize_currency


def wrap_currency(code: str) -> str:
    """Wrapper that only forwards to normalize_currency."""
    return normalize_currency(code)


def compute_tier_fee_v1(amount: float, vip: bool) -> float:
    base = amount * 0.05
    if vip:
        base = base * 0.5
    if base < 1.0:
        return 1.0
    return round(base, 2)


def compute_tier_fee_v2(total: float, is_member: bool) -> float:
    fee = total * 0.05
    if is_member:
        fee = fee * 0.5
    if fee < 1.0:
        return 1.0
    return round(fee, 2)


def clamp_quantity(qty: int, max_qty: int = 99) -> int:
    return max(0, min(qty, max_qty))
