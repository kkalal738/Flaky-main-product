"""Environment issue — missing config file."""
from pathlib import Path


def test_loads_config_from_disk():
    """Env issue: depends on a file that doesn't exist in the test environment.

    Classifier should detect 'env_issue' because:
    - error is FileNotFoundError (system/env-related)
    - run_history shows 100% failure (deterministic, but not a code regression)
    - stack trace has no code-logic signal
    """
    config_path = Path("/tmp/flakehunter_missing_config.yaml")
    contents = config_path.read_text()
    assert "version" in contents
