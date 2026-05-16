"""Flaky test — fails ~70% of the time due to random behavior."""
import random
from src.payment import process_payment


def test_payment_succeeds_intermittently():
    """This test is flaky — it occasionally fails for no real reason.

    Classifier should detect this as 'flaky' because:
    - run_history will show inconsistent pass/fail pattern
    - stack trace points to a randomness-based assertion
    """
    receipt = process_payment(100.0)
    # Flaky: arbitrary random check unrelated to actual logic
    assert random.random() > 0.7, "Random check failed (flaky)"
    assert receipt["status"] == "success"
