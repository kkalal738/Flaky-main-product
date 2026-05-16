"""Timing-based flaky test — race condition / tight timeout."""
import time
import random


def test_operation_within_timeout():
    """Flaky: simulates a tight-timeout race condition.

    Classifier should detect 'flaky' due to:
    - intermittent pass/fail pattern
    - error message references timing
    """
    start = time.time()
    # Simulate variable-duration work
    time.sleep(random.uniform(0.01, 0.15))
    elapsed = time.time() - start
    # Tight timeout — sometimes fails, sometimes passes
    assert elapsed < 0.05, f"Operation took {elapsed:.3f}s, expected < 0.05s (timing-flaky)"
