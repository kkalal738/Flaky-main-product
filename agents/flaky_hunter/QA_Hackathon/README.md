# 🪝 FlakeHunter — AI-powered CI failure triage

> Replaces the tedious daily ritual every QA team has: re-running CI, figuring out if a failure is real or flaky, then manually filing tickets.

## What it does

FlakeHunter takes a failed CI run, then uses a multi-agent AI pipeline to:

1. **Parse** the JUnit XML to extract failing tests
2. **Score flakiness** by replaying the test suite 20× locally (or via GitHub Actions history)
3. **Git-blame** the failing test file to find the suspect commit + author
4. **Classify** each failure as `flaky | real_regression | env_issue` (an LLM reasons over stack trace + flake score + commit)
5. **Branch dynamically** based on classification:
   - `flaky` → the LLM generates a `@pytest.mark.flaky(reruns=3)` patch and **comments on the PR**
   - `real_regression` → Files a **Jira bug** with stack trace + suspect commit, assigned to the commit author
   - `env_issue` → **Escalates to #qa-alerts** (Slack)
6. **Summarises** to Slack at the end

All with visible step-by-step execution, real GitHub + Jira integration, and graceful fallbacks when services are down.

---

## Architecture

```
┌──────────────┐
│ Orchestrator │  (LangGraph StateGraph — conditional edges)
└──────┬───────┘
       ▼
┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│  Log Parser  │ ─▶ │ Flake Scorer │ ─▶ │  Git Blamer  │ ─▶ │  Classifier  │
│ (JUnit XML)  │    │ (pytest 20×  │    │ (git log /   │    │   (OpenAI    │
│              │    │  OR GH API)  │    │  GH API)     │    │  gpt-4o-mini)│
└──────────────┘    └──────────────┘    └──────────────┘    └──────┬───────┘
                                                                    │
                            ┌───────────────────────────────────────┴─┐
                            ▼                                          ▼
                  ┌─────────────────┐                       ┌─────────────────┐
                  │   if flaky      │                       │ if real_regress │
                  ├─────────────────┤                       ├─────────────────┤
                  │ Patch Suggester │                       │  Jira Reporter  │
                  │     (OpenAI)    │                       │ (real API +     │
                  │       ↓         │                       │  JSON fallback) │
                  │  PR Commenter   │                       └────────┬────────┘
                  │ (GitHub API +   │                                │
                  │  local fallback)│                                │
                  └────────┬────────┘                                │
                           └────────────┬───────────────────────────┘
                                        ▼
                              ┌───────────────────┐
                              │  Slack Notifier   │
                              │ (env_issue alerts │
                              │  + final summary) │
                              └───────────────────┘
```

---

## Quick start (5 minutes)

### 1. Setup

```bash
# Install
pip install -r requirements.txt

# Configure
cp .env.example .env
# Then edit .env and add:
#   OPENAI_API_KEY=sk-...
#   GITHUB_TOKEN=ghp_...
#   JIRA_URL=https://your-org.atlassian.net
#   JIRA_EMAIL=you@example.com
#   JIRA_API_TOKEN=...
#   JIRA_PROJECT_KEY=QA
```

### 2. Run the local demo

```bash
python flakehunter.py analyze --local
```

This will:
- Run the bundled `sample_project/` (5 tests: 2 flaky, 1 regression, 1 env issue, 2 stable)
- Replay pytest 20× to build authentic flake history
- Trigger all 8 agents in sequence
- Take ~30-60 seconds end-to-end

### 3. Run against a real GitHub Actions failure

```bash
python flakehunter.py analyze --github https://github.com/<owner>/<repo>/actions/runs/<run-id>
```

Requirements:
- `GITHUB_TOKEN` with `repo` + `workflow` scope
- The workflow must upload a JUnit XML test-results artifact

---

## The 8 agents

| Agent | Tool | Real / Simulated |
|---|---|---|
| **Orchestrator** | LangGraph state graph | — |
| **Log Parser** | `xml.etree.ElementTree` | always real |
| **Flake Scorer** | `pytest` subprocess (local) / GitHub Actions API (github) | real |
| **Git Blamer** | `git log` subprocess (local) / GitHub commits API (github) | real (mock fallback for sample_project) |
| **Classifier** | OpenAI (`gpt-4o-mini` by default) | real |
| **Patch Suggester** | OpenAI (`gpt-4o-mini`) | real |
| **PR Commenter** | GitHub API (PyGithub) | real (local file fallback) |
| **Jira Reporter** | Jira REST API v3 (atlassian-python-api) | real (`findings_backup.json` fallback) |
| **Slack Notifier** | Console output formatted as Slack block | simulated |

---

## Fallback scenarios (each is demo-able)

| Scenario | What happens |
|---|---|
| `OPENAI_API_KEY` missing | Heuristic classifier: `flake_score ∈ (0.05, 0.95)` → flaky, FileNotFoundError → env_issue, else real_regression |
| LLM returns `confidence < 0.6` | Same heuristic kicks in for that test |
| `GITHUB_TOKEN` missing or rate-limited | History defaults to single observed failure; PR comment saved to `pr_comment_backup.md` |
| Jira unreachable | Ticket saved to `findings_backup.json` with `LOCAL-N` ID |
| PR API call fails | Comment saved to `pr_comment_backup.md` |

The `Slack Notifier` summary always shows which fallbacks were engaged during the run.

---

## Sample test project

`sample_project/` deliberately ships with 4 failing tests covering every classification path:

| Test | Behavior | Expected classification |
|---|---|---|
| `test_payment_flaky.py` | 30% pass rate (uses `random.random()`) | **flaky** |
| `test_timing_flaky.py` | Race condition / tight timeout | **flaky** |
| `test_regression.py::test_calculate_total_with_tax` | `calculate_total()` is broken (uses `+` instead of `*`) | **real_regression** |
| `test_env_issue.py` | Reads `/tmp/flakehunter_missing_config.yaml` (doesn't exist) | **env_issue** |
| `test_stable.py` (2 tests) | Always passes | not analyzed (control) |

---

## Project structure

```
QA_Hackathon/
├── flakehunter.py              # CLI entry point
├── flakehunter/
│   ├── config.py               # env-var loader + thresholds
│   ├── state.py                # LangGraph state schema
│   ├── orchestrator.py         # StateGraph definition
│   ├── agents/
│   │   ├── log_parser.py
│   │   ├── flake_scorer.py
│   │   ├── git_blamer.py
│   │   ├── classifier.py
│   │   ├── patch_suggester.py
│   │   ├── pr_commenter.py
│   │   ├── jira_reporter.py
│   │   └── slack_notifier.py
│   └── tools/
│       ├── junit_parser.py
│       ├── github_client.py    # PyGithub wrapper
│       └── jira_client.py      # Jira REST wrapper + local fallback
├── sample_project/
│   ├── src/payment.py
│   ├── tests/
│   │   ├── test_payment_flaky.py
│   │   ├── test_timing_flaky.py
│   │   ├── test_regression.py
│   │   ├── test_env_issue.py
│   │   └── test_stable.py
│   ├── pytest.ini
│   └── conftest.py
├── requirements.txt
├── .env.example
├── .gitignore
├── DEMO.md                     # 5-minute demo walkthrough
├── IMPLEMENTATION_PLAN.md      # Original plan
└── README.md                   # You are here
```

---

## Why this design?

- **LangGraph over CrewAI**: conditional edges make the classify-based branching explicit and visible — the audience sees the system re-plan based on classification.
- **Real APIs (GitHub + Jira)** where possible, simulated Slack: free-tier-friendly, no workspace setup, but still impressive.
- **`pytest.mark.flaky`** (community standard) instead of a custom decorator — the patch is production-grade.
- **Run history built by replay** in `--local` mode = authentic data, no faked fixtures.
- **Per-test classification** (not per-failure-batch) = audience sees the AI judgment per test.

---

## See also

- [`DEMO.md`](DEMO.md) — full 5-minute demo walkthrough
- [`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md) — original design plan
