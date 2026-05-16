"""Simple payment module used by the sample tests."""


def calculate_total(amount: float, tax_rate: float) -> float:
    """Calculate total price including tax."""
    # NOTE: this is the "real regression" — should be amount * (1 + tax_rate)
    # but a recent commit broke it. test_regression.py asserts the correct value.
    return amount + tax_rate


def process_payment(amount: float) -> dict:
    """Process a payment and return a receipt."""
    if amount <= 0:
        raise ValueError("Amount must be positive")
    return {"status": "success", "amount": amount}


def get_account_balance(account_id: str) -> float:
    """Fetch account balance (stub)."""
    if not account_id:
        raise ValueError("account_id is required")
    return 1000.0
