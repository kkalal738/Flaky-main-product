# FlakeHunter — Implementation Plan

## Context

**Problem from hackathon brief:**
> "QA wastes hours re-running CI, figuring out if a failure is real or flaky, then manually filing tickets."

**The solution:** An AI multi-agent system that takes a failed CI run, decides whether the failure is `flaky / real regression / env issue`, then takes the right action automatically: comment a `@retry` patch on the PR for flaky tests, file a Jira bug with the suspect commit for real regressions, escalate env issues to Slack.

**Why this is the right pick:** It's universally relatable (every QA team has this pain), the AI judgment call (classify) is the visible "aha" moment, and the dynamic branching after classification naturally demonstrates re-planning.

---

## What the Demo Does (5 minutes)

```bash
# Mode 1: Local sample project (always works, used in primary demo)
$ python flakehunter.py analyze --local

# Mode 2: Real GitHub repo (bonus — show on a real failing PR)
$ python flakehunter.py analyze --github https://github.com/owner/repo/actions/runs/12345678
```

**What audience sees, step by step:**

1. Orchestrator prints the plan
2. **Log Parser** parses JUnit XML → 4 failing tests extracted
3. For each failing test, in sequence:
   - **Flake Scorer** queries GitHub Actions history → "passed 12/20 last runs = 0.4 flake score"
   - **Git Blamer** runs git blame → "Last commit by alice@co.com 2 days ago"
   - **Classifier (Claude)** reasons over stack trace + flake score + commit → outputs `flaky | real_regression | env_issue` + confidence
   - **Branch:**
     - `flaky` → **PR Commenter** posts comment with flake stats + **Patch Suggester** generates `@pytest.mark.flaky(reruns=3)` patch
     - `real_regression` → **Jira Reporter** files bug with stack trace, suspect commit, assignee = commit author, PR link
     - `env_issue` → Escalate to Slack (simulated)
4. **Slack Notifier** prints summary: "Triaged 4 failures: 2 flaky (PRs commented), 1 regression (JIRA-789), 1 env issue"

---

## System Overview

**Framework:** LangGraph (stateful graph with conditional edges for the classify-based branching)
**LLM:** Claude Haiku (`claude-haiku-4-5-20251001`) — fast + cheap for classification + patch generation
**Real integrations:** GitHub API (PyGithub) + Jira REST API (atlassian-python-api)
**Simulated:** Slack (formatted console output that mimics a Slack message block)

---

## The 8 Agents

| Agent | Role | Tools |
|---|---|---|
| **Orchestrator** | Plans the run, routes after classification | LangGraph StateGraph |
| **Log Parser** | Extract failing tests + stack traces from JUnit XML | `xml.etree.ElementTree` |
| **Flake Scorer** | Query GitHub Actions history, compute flake score (pass/fail pattern over last 20 runs) | GitHub API (PyGithub) |
| **Git Blamer** | Find last commit touching the failing test file + author email | GitHub API or local `git blame` subprocess |
| **Classifier** | Reason over stack trace + flake score + git blame → classify failure | Claude Haiku |
| **PR Commenter** | If flaky: post comment on PR with flake stats + suggested patch | GitHub API |
| **Patch Suggester** | Generate `@pytest.mark.flaky(reruns=3)` decorator patch as a unified diff | Claude Haiku |
| **Jira Reporter** | If real regression: create bug ticket with full context, assign to commit author | Jira REST API + JSON fallback |
| **Slack Notifier** | Final summary message (simulated console output styled as Slack block) | Print formatter |

---

## Pipeline Flow

```
START
  │
  ▼
[Orchestrator] — prints plan
  │
  ▼
[Log Parser] — extracts N failing tests from JUnit XML
  │  FAIL → log + skip, continue with 0 tests
  ▼
For each failing test (loop in graph):
  │
  ├─▶ [Flake Scorer] — query last 20 runs from GitHub Actions
  │     FAIL (rate limit) → use cached history from fixtures/
  │
  ├─▶ [Git Blamer] — get last commit + author for failing test file
  │     FAIL → continue with "unknown author"
  │
  ├─▶ [Classifier (Claude)] — classify {flaky | real_regression | env_issue}
  │     LOW CONFIDENCE → heuristic fallback: flake_score > 0.3 = flaky
  │
  ▼
[Router] — branches on classification
  │
  ├── flaky ──▶ [Patch Suggester] → [PR Commenter]
  │              FAIL (PR API) → save patch to local file
  │
  ├── real_regression ──▶ [Jira Reporter]
  │              FAIL (Jira) → save to findings_backup.json
  │
  └── env_issue ──▶ [Slack Escalation]
                     (always succeeds — just console print)
  │
  ▼
(Loop back to next test until all processed)
  │
  ▼
[Slack Notifier] — prints final summary block
  │
  ▼
END
```

---

## Sample Test Project (`sample_project/`)

5 tests, each demonstrating one classification path:

| Test File | Behavior | Expected Classification |
|---|---|---|
| `test_payment_flaky.py` | 30% pass rate (uses `random.random()` to fail) | `flaky` |
| `test_timing_flaky.py` | Sleeps + tight timeout, race condition | `flaky` |
| `test_regression.py` | Recent (intentional) commit broke logic — always fails now | `real_regression` |
| `test_env_issue.py` | Reads non-existent file `/tmp/missing.txt` | `env_issue` |
| `test_stable.py` | Always passes (control) | not analyzed (not in failure set) |

A small `src/payment.py` provides the production code these tests run against.

We run `pytest --junitxml=results.xml`, capture the failures, then feed the XML to FlakeHunter.

---

## Fallback Scenarios (Demo-able)

1. **GitHub API rate limited / unavailable** → Flake Scorer reads `fixtures/github_run_history.json` (pre-generated)
2. **Claude classification low confidence (< 0.6)** → Heuristic: `flake_score > 0.3` ⇒ flaky, else real regression
3. **Jira unavailable** → Save ticket payload to `findings_backup.json`, print Jira-style ticket preview
4. **PR comment fails** → Save patch + comment text to `pr_comment_backup.md`

Each fallback is logged with a clear message so the audience sees the system re-routing.

---

## Project Structure

```
QA_Hackathon/
├── flakehunter/
│   ├── __init__.py
│   ├── orchestrator.py           # LangGraph StateGraph + conditional routing
│   ├── state.py                  # TestFailure + FlakeHunterState schemas
│   ├── config.py                 # API keys, repo settings, thresholds
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── log_parser.py
│   │   ├── flake_scorer.py
│   │   ├── git_blamer.py
│   │   ├── classifier.py
│   │   ├── pr_commenter.py
│   │   ├── patch_suggester.py
│   │   ├── jira_reporter.py
│   │   └── slack_notifier.py
│   └── tools/
│       ├── __init__.py
│       ├── github_client.py      # PyGithub wrapper + rate-limit handling
│       ├── jira_client.py        # atlassian-python-api wrapper
│       └── junit_parser.py       # JUnit XML → TestFailure objects
│
├── sample_project/
│   ├── src/
│   │   ├── __init__.py
│   │   └── payment.py
│   ├── tests/
│   │   ├── test_payment_flaky.py
│   │   ├── test_timing_flaky.py
│   │   ├── test_regression.py
│   │   ├── test_env_issue.py
│   │   └── test_stable.py
│   ├── pytest.ini
│   └── requirements.txt
│
├── fixtures/
│   ├── junit_results.xml         # Pre-saved failing test results (offline demo)
│   ├── github_run_history.json   # Mock GitHub Actions history for sample tests
│   └── git_blame_sample.json     # Mock git blame data for sample tests
│
├── flakehunter.py                # CLI entry point (--local | --github URL)
├── requirements.txt
├── .env.example                  # GITHUB_TOKEN, JIRA_*, ANTHROPIC_API_KEY
├── .gitignore
└── README.md
```

---

## State Schema (LangGraph)

```python
class TestFailure(TypedDict):
    name: str                  # test_payment_flaky.py::test_charge
    file_path: str
    stack_trace: str
    error_type: str
    flake_score: float | None  # 0.0 = always fails, 1.0 = always passes
    run_history: list[bool]    # [True, False, True, ...] last 20 runs
    suspect_commit_sha: str | None
    suspect_commit_author: str | None
    suspect_commit_message: str | None
    classification: str | None       # "flaky" | "real_regression" | "env_issue"
    classification_confidence: float | None
    classification_reasoning: str | None
    action_taken: str | None         # "pr_comment" | "jira_ticket" | "slack_alert"
    action_artifact: str | None      # PR comment URL, JIRA-123, etc.

class FlakeHunterState(TypedDict):
    mode: str                        # "local" | "github"
    junit_xml_path: str | None
    github_run_url: str | None
    repo_owner: str | None
    repo_name: str | None
    failures: list[TestFailure]
    current_index: int               # which failure being processed
    errors: list[str]
    used_fallbacks: list[str]        # for demo visibility
    summary: dict                    # final counts {flaky: 2, regression: 1, env: 1}
```

---

## CLI Design

```bash
# Local mode — uses sample_project/ + fixtures/
$ python flakehunter.py analyze --local

# GitHub mode — analyze a real failing workflow run
$ python flakehunter.py analyze --github <run-url>
# Example: https://github.com/owner/repo/actions/runs/12345678

# Run pytest first, generate fresh JUnit XML, then analyze
$ python flakehunter.py analyze --local --run-tests

# Verbose / debug mode
$ python flakehunter.py analyze --local --verbose
```

---

## Key Technical Choices

- **LangGraph over CrewAI**: Need conditional edges (classification routes to 1 of 3 paths). LangGraph makes this explicit and visible.
- **Real GitHub API via PyGithub**: Free, no setup beyond a personal access token. Use `g.get_repo(...).get_workflow_runs(...)` for history.
- **Real Jira API**: Free Atlassian Cloud account is enough. Falls back to local JSON if not configured.
- **Slack simulated**: Real Slack would need a workspace + bot token setup; simulating it via a pretty console block lets the demo run anywhere.
- **JUnit XML over pytest's JSON**: Standard format every CI system produces — looks more realistic than parsing pytest's native output.
- **`pytest.mark.flaky` over a custom `@retry`**: It's the actual community standard (via `pytest-rerunfailures`), so the patch suggestion looks production-grade.

---

## What Gets Deleted (Existing FinSecure Code)

To replace entirely, the following will be removed:

```
vulnerable_app/                     (entire directory)
agents/                             (entire directory — old SQLi agents)
state/                              (entire directory)
tools/                              (entire directory)
main.py                             (old SQLi entry point)
config.py                           (old SQLi config)
docker-compose.yml                  (no longer needed — no container required)
requirements.txt                    (will be rewritten with FlakeHunter deps)
.env.example                        (will be rewritten with new env vars)
README.md, DEMO.md, QUICK_START.md, PRE_DEMO_CHECKLIST.md,
SYSTEM_OVERVIEW.md, BUILD_SUMMARY.md (all SQLi-related docs)
```

Kept: `.gitignore` (will update entries).

---

## Dependencies

```
langchain-anthropic
langgraph
anthropic
PyGithub                   # GitHub API
atlassian-python-api       # Jira API
pytest
pytest-rerunfailures       # so the @retry patch is actually runnable
python-dotenv
rich                       # pretty console output for "Slack" simulation
```

---

## Verification Plan

1. `cd sample_project && pytest --junitxml=../fixtures/junit_results.xml` → confirm flaky + regression + env tests fail
2. `python flakehunter.py analyze --local` → full pipeline runs, prints all 4 classifications + actions
3. Hit Jira: confirm bug ticket exists with correct assignee + stack trace
4. Disable network → confirm GitHub API falls back to fixtures/, Jira falls back to local JSON, pipeline still completes
5. `python flakehunter.py analyze --github <real-failing-run-url>` → confirm real GitHub mode works on a public repo

---

## Resolved Decisions

1. **GitHub token**: User has one ready → real GitHub API calls in demo (`GITHUB_TOKEN` in `.env`).
2. **Jira account**: User has one ready → real Jira tickets created in demo (`JIRA_*` in `.env`).
3. **`--github <run-url>` mode**: First-class feature — must work reliably in demo with a real public failing repo. Will test against a real failing run before demo.
4. **Flake history for `--local` mode**: Generate on-the-fly each run — `--local` mode runs `pytest` 20× locally to build authentic flake history before classification. Tests are designed to be fast (< 1 sec each) so total overhead is ~15-30 seconds. Cached to `.flakehunter_cache/run_history.json` so re-runs of the same session are instant.

All clarifications resolved. Implementation will proceed in the order shown in the todo list.
