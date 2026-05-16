"""Configuration loader for FlakeHunter"""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# OpenAI
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

# GitHub
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")
GITHUB_ENABLED = bool(GITHUB_TOKEN)

# Jira
JIRA_URL = os.getenv("JIRA_URL", "")
JIRA_EMAIL = os.getenv("JIRA_EMAIL", "")
JIRA_API_TOKEN = os.getenv("JIRA_API_TOKEN", "")
JIRA_PROJECT_KEY = os.getenv("JIRA_PROJECT_KEY", "QA")
# Issue type name varies by Jira project template. Common values: "Bug", "Task", "Story".
# We try this first, then fall back to "Task" if rejected.
JIRA_ISSUE_TYPE = os.getenv("JIRA_ISSUE_TYPE", "Task")
JIRA_ENABLED = bool(JIRA_URL and JIRA_EMAIL and JIRA_API_TOKEN)

# Demo repo (for --local mode PR comment target)
# Accepts: "owner/repo", "https://github.com/owner/repo[.git]", "git@github.com:owner/repo[.git]"
def _normalize_repo(raw: str) -> str:
    raw = (raw or "").strip()
    if not raw:
        return ""
    # SSH form
    if raw.startswith("git@github.com:"):
        raw = raw.split(":", 1)[1]
    # https form
    elif "github.com/" in raw:
        raw = raw.split("github.com/", 1)[1]
    # Strip trailing .git and slashes
    if raw.endswith(".git"):
        raw = raw[:-4]
    return raw.strip("/")

DEMO_REPO = _normalize_repo(os.getenv("FLAKEHUNTER_DEMO_REPO", ""))
DEMO_PR = os.getenv("FLAKEHUNTER_DEMO_PR", "")

# Paths
PROJECT_ROOT = Path(__file__).parent.parent
SAMPLE_PROJECT_PATH = PROJECT_ROOT / "sample_project"
CACHE_DIR = PROJECT_ROOT / ".flakehunter_cache"
FINDINGS_BACKUP = PROJECT_ROOT / "findings_backup.json"
PR_COMMENT_BACKUP = PROJECT_ROOT / "pr_comment_backup.md"

# Behavior thresholds
FLAKE_HISTORY_RUNS = 20            # how many pytest runs to simulate for flake score
CLASSIFICATION_CONFIDENCE_THRESHOLD = 0.6
FLAKE_SCORE_HEURISTIC_THRESHOLD = 0.3  # below this pass rate = consider flaky

CACHE_DIR.mkdir(exist_ok=True)
