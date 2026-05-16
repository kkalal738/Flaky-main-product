"""Stable test — always passes. Acts as control."""
from src.payment import process_payment, get_account_balance


def test_process_payment_returns_success():
    receipt = process_payment(50.0)
    assert receipt["status"] == "success"
    assert receipt["amount"] == 50.0


def test_get_balance_returns_value():
    assert get_account_balance("ACC001") == 1000.0
