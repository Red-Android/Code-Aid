"""Input validation helpers."""


def is_positive_amount(value: float) -> bool:
    if value > 0:
        return True
    else:
        return False


def normalize_currency(code: str) -> str:
    return code.strip().upper()
