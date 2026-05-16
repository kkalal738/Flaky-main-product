"""LangGraph state schema for FlakeHunter"""
from typing import TypedDict, Optional, Literal


class TestFailure(TypedDict, total=False):
    name: str                                    # "tests/test_foo.py::test_bar"
    file_path: str                               # "tests/test_foo.py"
    classname: str                               # "tests.test_foo"
    stack_trace: str
    error_type: str                              # "AssertionError", "TimeoutError", etc.
    error_message: str

    # Filled by Flake Scorer
    flake_score: Optional[float]                 # 0.0 = always fails, 1.0 = always passes
    run_history: Optional[list[bool]]            # [True, False, True, ...] = pass/fail across runs
    history_source: Optional[str]                # "pytest-local-20x" | "github-actions" | "fixture"

    # Filled by Git Blamer
    suspect_commit_sha: Optional[str]
    suspect_commit_author: Optional[str]
    suspect_commit_author_email: Optional[str]
    suspect_commit_message: Optional[str]
    suspect_commit_date: Optional[str]

    # Filled by Classifier
    classification: Optional[Literal["flaky", "real_regression", "env_issue"]]
    classification_confidence: Optional[float]
    classification_reasoning: Optional[str]
    classification_source: Optional[str]         # "claude" | "heuristic-fallback"

    # Filled by action agents
    action_taken: Optional[str]                  # "pr_comment" | "jira_ticket" | "slack_alert"
    action_artifact: Optional[str]               # ticket key, comment URL, etc.
    suggested_patch: Optional[str]               # unified diff for flaky tests


class FlakeHunterState(TypedDict, total=False):
    mode: Literal["local", "github"]

    # Input — local mode
    sample_project_path: Optional[str]
    junit_xml_path: Optional[str]

    # Input — github mode
    github_run_url: Optional[str]
    repo_owner: Optional[str]
    repo_name: Optional[str]
    run_id: Optional[int]
    pr_number: Optional[int]

    # Pipeline data
    failures: list[TestFailure]
    current_index: int                           # which failure we're processing in the loop
    errors: list[str]
    used_fallbacks: list[str]                    # for demo visibility ("github_api -> fixture")

    # Final report
    summary: dict                                # {"flaky": 2, "real_regression": 1, "env_issue": 1}
    start_time: str
    end_time: Optional[str]
