"""Real regression — payment total calculation is broken."""
from src.payment import calculate_total


def test_calculate_total_with_tax():
    """Real regression: calculate_total uses addition instead of multiplication.

    Classifier should detect 'real_regression' because:
    - run_history will show 100% failure rate (deterministic)
    - stack trace shows clear value mismatch
    - recent commit touched src/payment.py
    """
    # $100 with 10% tax should be $110
    result = calculate_total(100.0, 0.10)
    assert result == 110.0, f"Expected 110.0, got {result}"


def test_calculate_total_zero_tax():
    """Another deterministic failure from the same regression."""
    result = calculate_total(50.0, 0.0)
    assert result == 50.0, f"Expected 50.0, got {result}"
