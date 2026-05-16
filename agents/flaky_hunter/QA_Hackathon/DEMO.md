# FlakeHunter — 5-Minute Demo Walkthrough

## Before the demo (one-time)

```bash
# Install
pip install -r requirements.txt

# Configure (put real values in here)
cp .env.example .env
# Edit .env with:
#   OPENAI_API_KEY=sk-...
#   OPENAI_MODEL=gpt-4o-mini   # optional override
#   GITHUB_TOKEN=ghp_...
#   JIRA_URL=https://your-org.atlassian.net
#   JIRA_EMAIL=...
#   JIRA_API_TOKEN=...
#   JIRA_PROJECT_KEY=QA
#
# Optional, if you want the PR Commenter to post on a real PR in --local mode:
#   FLAKEHUNTER_DEMO_REPO=owner/repo
#   FLAKEHUNTER_DEMO_PR=42
```

Verify it works once before showing judges:

```bash
python flakehunter.py analyze --local --fresh-history
```

(Takes ~30 seconds — pytest runs 20× to build flake history. After the first run, history is cached, so subsequent runs are ~5 seconds.)

---

## The pitch (30 seconds — say this before launching)

> "Every QA team has the same daily ritual: a CI run fails, someone re-runs it, decides if it's real or flaky, then writes a Jira ticket if it's real or files a PR patch if it's flaky. That ritual eats hours every day.
>
> FlakeHunter is an AI multi-agent system that does that triage automatically. It uses an LLM (GPT-4o-mini) to reason over the stack trace, the test's flake history, and the suspect commit — then routes each failure to the right place: PR comment for flaky tests, Jira ticket for regressions, Slack escalation for env issues.
>
> Let me show you."

---

## The demo (4 minutes)

### Step 1 — Show what's in the sample project (15 sec)

```bash
ls sample_project/tests/
```

Say:

> "Here are 5 tests in a sample project. We've designed them so each one will trigger a different classification path. There's a flaky test that fails 30% of the time, a real regression because a recent commit broke `calculate_total()`, an env issue that depends on a missing file, and two control tests that always pass."

### Step 2 — Run it (30 sec to setup, ~2 min to watch)

```bash
python flakehunter.py analyze --local --fresh-history
```

Say while it runs:

> "What you're watching: Orchestrator plans the run, Log Parser extracts 4 failures, Flake Scorer is running pytest 20 times right now to build authentic flake history…"

### Step 3 — Narrate as each agent fires

When `Flake Scorer` finishes:

> "Look — the flaky test has 60% pass rate, the regression is 0% (deterministic failure), the env issue is 0% (always fails because the file is always missing), and the timing test has 40% pass rate. The agent built this from 20 real pytest runs."

When `Git Blamer` finishes:

> "Each failure now has a suspect commit and author — that's who'll get the Jira ticket if this is a regression."

When `Classifier` fires:

> "This is where the AI judgment happens. The model reads the stack trace, the flake history, and the commit context, then classifies each failure with a confidence score. Notice the test with a `random.random()` check got 'flaky', the broken calculator got 'real_regression', and the missing-file test got 'env_issue'."

When `Patch Suggester` fires:

> "The LLM just generated a `@pytest.mark.flaky(reruns=3)` decorator patch — as a real unified diff, ready to apply."

When `PR Commenter` fires (assuming `FLAKEHUNTER_DEMO_REPO` is set):

> "And there it is — a real comment posted on PR #X with the flake stats, the suggested patch, and the reasoning. The QA engineer doesn't need to do anything."

When `Jira Reporter` fires:

> "A real Jira ticket just got created and assigned to Carol — the commit author who broke `calculate_total()`. Stack trace, suspect commit, and reasoning all attached."

When `Slack Notifier` summary appears:

> "And finally, a Slack-style summary block. In production this would post to #qa-alerts. 4 failures triaged, 2 PRs commented, 1 Jira filed, 1 env issue escalated — all in under 2 minutes."

### Step 4 — Show one fallback (optional, 30 sec)

```bash
# Temporarily kill Jira creds and re-run
JIRA_API_TOKEN= python flakehunter.py analyze --local
```

Say:

> "If Jira is down, the system doesn't fail — it falls back to a local JSON file. Same for GitHub PR comments. The pipeline degrades gracefully."

```bash
cat findings_backup.json | head -20
```

### Step 5 — Bonus: real GitHub repo (1 min, optional)

If you have a real failing public CI run:

```bash
python flakehunter.py analyze --github https://github.com/<owner>/<repo>/actions/runs/<id>
```

Say:

> "Same pipeline, but pointed at a real GitHub Actions failure. It pulls the artifact, runs the same classification, and posts to the real PR if there is one."

---

## Things to highlight to judges

| Capability | Where you can point |
|---|---|
| **Multi-agent system** | 8 specialized agents, each with its own tool |
| **AI judgment / tool use** | Classifier (OpenAI `gpt-4o-mini`) reasons over 3 signals (stack trace + flake score + git blame) |
| **Dynamic plan branching** | After classification, the pipeline routes to 1 of 3 different action subgraphs |
| **Tool failures + fallbacks** | Heuristic classifier, local Jira fallback, local PR comment fallback, mock git blame |
| **DevOps-style automation** | Real GitHub PR comments, real Jira ticket creation, real commit author assignment |
| **Real-world relatable problem** | Every QA / engineering team has flaky tests |

---

## Q&A prep — likely judge questions

**Q: Why not just use existing flaky-test plugins like `pytest-rerunfailures`?**
A: Those just retry tests blindly. They don't *decide* if something is flaky vs a real bug, and they don't route real bugs to Jira or comment on PRs. FlakeHunter does the triage layer above the plugins.

**Q: What if the LLM misclassifies?**
A: Two safety nets: (1) Confidence-based heuristic fallback (`flake_score > 0.3` → flaky). (2) Every action artifact (PR comment / Jira ticket) ends with "Reply `/disagree` to overrule" — the human stays in the loop.

**Q: How does this scale to a real codebase with 10k tests?**
A: The classify agent only fires on *failing* tests, not every test. For a 10k-test suite with 1% failure rate per run, that's ~100 LLM calls per CI run — about $0.02 with `gpt-4o-mini`. The flake history is built incrementally from real CI runs in `--github` mode, not by replay.

**Q: Why LangGraph instead of CrewAI?**
A: Conditional edges. After classification, the pipeline routes one of 3 different ways, and that's much cleaner to express in LangGraph than in a CrewAI "crew" abstraction.

---

## After the demo

```bash
# Clean up artifacts
rm -f findings_backup.json pr_comment_backup.md
rm -rf .flakehunter_cache/ sample_project/.pytest_cache/
```

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `ModuleNotFoundError: openai` | `pip install -r requirements.txt` |
| Unicode/emoji errors on Windows | The CLI auto-configures UTF-8 stdout; if it still fails, run via PowerShell with `chcp 65001` |
| "Could not find a test-results artifact" (`--github` mode) | The target workflow must upload a JUnit XML artifact; the demo falls back to `--local` mode automatically |
| "Jira create failed" | Verify `JIRA_URL` has no trailing slash and the email matches the API token owner |
| Demo is slow | First run replays pytest 20× (~30s). Subsequent runs use cached history — pass `--fresh-history` to force regenerate |
