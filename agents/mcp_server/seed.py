"""Seed the Qdrant RAG index with FlakyHunter knowledge.

A curated corpus covering: flaky-test causes, detection, fix patterns,
framework-specific gotchas (Playwright/Cypress/Selenium/pytest/Jest),
CI infrastructure correlations, quarantine policies, and industry research
(Google, Microsoft, Spotify findings).

Run with:
    python -m mcp_server.seed
"""
from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv

from mcp_server.rag import Doc, upsert_docs  # noqa: E402

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


SAMPLE_DOCS: list[Doc] = [
    # ─── Definition & taxonomy ──────────────────────────────────────────────
    Doc(
        source="concepts/flaky-test-definition.md",
        text=(
            "A flaky test is one that produces different results (pass or fail) when "
            "run against the same code, in the same environment, with no relevant code "
            "changes. The defining property is non-determinism: the test outcome depends "
            "on something other than the system under test — usually timing, ordering, "
            "concurrency, or external state. Flaky tests differ from broken tests "
            "(which always fail) and from intermittent infra issues (which affect all tests)."
        ),
    ),
    Doc(
        source="research/google-flakiness-study.md",
        text=(
            "Google's 2014 study of their CI infrastructure found that ~1.5% of all test "
            "runs were flaky, but those flaky tests accounted for ~16% of all test failures. "
            "Top categories: async wait (45%), test order dependencies (12%), resource leaks "
            "(11%), network (7%), time zone / clock (6%), randomness (4%). Reference: "
            "Memon et al., 'Taming Google-Scale Continuous Testing', ICSE-SEIP 2017."
        ),
    ),
    Doc(
        source="research/microsoft-flakiness-study.md",
        text=(
            "Microsoft's analysis of 4.6M tests across Office, Windows, and Azure found that "
            "flaky tests cluster heavily by test type: UI/integration tests are ~14x more "
            "flaky than unit tests. The single biggest predictor of future flakiness in a "
            "test is its historical flakiness rate over the prior 90 days. Reference: "
            "Lam et al., 'Understanding, Detecting and Localizing Partial Flaky Tests', ICSE 2020."
        ),
    ),
    Doc(
        source="research/spotify-quarantine.md",
        text=(
            "Spotify's engineering blog reports they auto-quarantine any test that fails "
            "twice within 14 days when re-running on green main. Quarantined tests still "
            "run but no longer block CI; they're tracked in a 'flakiness debt' dashboard. "
            "Engineers must fix or delete a quarantined test within 30 days or it gets "
            "deleted automatically — accountability beats permanent disabling."
        ),
    ),

    # ─── Common root causes ─────────────────────────────────────────────────
    Doc(
        source="causes/async-wait-issues.md",
        text=(
            "The #1 cause of flaky e2e tests is implicit waits — code that assumes async "
            "operations have finished by the time the next assertion runs. Symptoms: test "
            "passes locally where the machine is fast, fails in CI where it's slow. Fix: "
            "use explicit waits keyed to the actual state you depend on (element visible, "
            "API response received, network idle), NEVER sleep(N). Sleep is a guess."
        ),
    ),
    Doc(
        source="causes/test-order-dependencies.md",
        text=(
            "Order-dependent tests pass when run in one order but fail in another, usually "
            "because one test leaks state (DB rows, env vars, files, mocks) that another "
            "test reads. Detection: shuffle test order in CI (pytest -p no:randomly OFF, or "
            "--random-order). If shuffling makes failures appear, you have order dependency. "
            "Fix: per-test fixtures with teardown that restores state, or fully isolated DB "
            "schemas per test."
        ),
    ),
    Doc(
        source="causes/concurrency-races.md",
        text=(
            "Tests that pass single-threaded but fail under parallel execution have race "
            "conditions on shared resources: a global counter, a singleton cache, a single "
            "temp file path, a single DB row. With pytest-xdist or jest --maxWorkers > 1, "
            "every worker is a separate OS process. Use per-test unique IDs (uuid4), tmp_path "
            "fixtures, or scope-prefixed DB rows. Never assume sequential ordering."
        ),
    ),
    Doc(
        source="causes/network-dependencies.md",
        text=(
            "Tests that hit external APIs (DNS, OAuth providers, image CDNs) WILL be flaky — "
            "those services have their own outages, rate limits, and DNS hiccups. Even with "
            "99.95% uptime upstream, a suite with 200 network-dependent tests averages "
            "1 spurious failure per 10 runs. Fix: VCR/cassette recording for deterministic "
            "playback, or mock at the HTTP boundary (responses, msw, wiremock)."
        ),
    ),
    Doc(
        source="causes/time-and-timezone.md",
        text=(
            "Tests that use real wall-clock time (datetime.now(), Date.now()) fail at "
            "month/year boundaries, around DST transitions, or when CI runners are in "
            "different timezones than dev machines. Specific landmines: tests written "
            "in PST/PDT that break in UTC, tests with 'today' that fail at midnight UTC. "
            "Fix: freeze time with freezegun/sinon, always use UTC internally, parameterize "
            "the clock as a dependency."
        ),
    ),
    Doc(
        source="causes/resource-leaks.md",
        text=(
            "Resource leaks cause flakiness on long-running CI workers: file handles, DB "
            "connections, sockets, browser contexts. Symptoms: tests pass at the start of a "
            "batch, fail in the middle ('too many open files', 'connection pool exhausted'), "
            "then mysteriously pass again after worker restart. Fix: with-statements / "
            "context managers for ALL resources; tear down browser contexts per test, not "
            "per suite; cap connection pools and verify they drain."
        ),
    ),
    Doc(
        source="causes/randomness-and-hashing.md",
        text=(
            "Tests that depend on Python's dict ordering (pre-3.7), Go's map iteration, or "
            "JS object key order can flake. Tests using random.random() without a fixed seed "
            "will produce different inputs each run. Set PYTHONHASHSEED=0 in CI for full "
            "determinism, and always seed random generators in test setup (random.seed(42), "
            "np.random.seed(42), torch.manual_seed(42))."
        ),
    ),
    Doc(
        source="causes/animation-and-transitions.md",
        text=(
            "CSS transitions and JS animations cause UI test flakiness because the element "
            "is technically 'visible' but still moving when the click happens. The click "
            "lands on empty space or the wrong element. Fix: disable animations during "
            "tests via CSS injection (* { transition: none !important }) or set "
            "page.emulateMedia({ reducedMotion: 'reduce' }) in Playwright."
        ),
    ),
    Doc(
        source="causes/ci-runner-variance.md",
        text=(
            "Tests that flake ONLY in CI but never locally are often caused by hardware "
            "variance: GitHub-hosted runners are slower and less consistent than dev "
            "machines. CPU steal, disk I/O contention, and cold caches add 2-5x latency "
            "spikes. If your timeouts assume dev-machine speed, expect failures. Fix: "
            "set CI-specific timeouts (3x local), profile p99 not p50, or move to "
            "self-hosted runners with reserved capacity for the critical suite."
        ),
    ),

    # ─── Detection techniques ───────────────────────────────────────────────
    Doc(
        source="detection/rerun-analysis.md",
        text=(
            "The simplest flakiness detector: on every CI failure, re-run the failed test "
            "(only) on the same SHA. If it passes the second time, mark it flaky and let CI "
            "go green. Track the (test_id, fail-then-pass) signal in a separate dashboard. "
            "This is what JUnit's @Flaky retry rule and pytest-rerunfailures do — but you "
            "MUST log the flakiness signal so it doesn't get lost in green CI noise."
        ),
    ),
    Doc(
        source="detection/statistical-methods.md",
        text=(
            "Statistical flakiness detection: maintain a rolling-window pass rate per test "
            "(e.g. last 100 runs on green main). Tests with pass rate < 99% are flaky; "
            "< 95% are critically flaky. Bayesian smoothing handles tests with few data "
            "points. Microsoft's FlakeFlagger (ICSE 2022) uses a learned model over commit "
            "metadata + test features to predict flakiness BEFORE seeing failures."
        ),
    ),
    Doc(
        source="detection/correlation-with-ci-events.md",
        text=(
            "Flaky failures often correlate with infra events: a Kubernetes node was "
            "evicted, a Docker pull timed out, an upstream package mirror was slow. The "
            "highest-signal detection compares failure timestamps to your CI provider's "
            "status page (GitHub Actions Incidents RSS feed, CircleCI status JSON). If "
            "failures cluster within an incident window, they're NOT real test flakiness — "
            "they're infrastructure. Don't quarantine."
        ),
    ),
    Doc(
        source="detection/screenshot-diffing.md",
        text=(
            "For visual regression tests, false positives come from anti-aliasing differences "
            "between OSes, font rendering, and dynamic content (timestamps, user avatars). "
            "Mask dynamic regions before comparison; allow 0.1% pixel diff threshold; "
            "render with the same OS+browser in CI as your golden snapshots (or use "
            "containerized rendering like Percy/Chromatic that pins the environment)."
        ),
    ),

    # ─── Fix patterns ───────────────────────────────────────────────────────
    Doc(
        source="fixes/explicit-waits.md",
        text=(
            "Replace sleep(N) with explicit waits keyed to the state you depend on. "
            "In Playwright: page.waitForSelector, page.waitForResponse, expect(locator).toBeVisible "
            "(which has a built-in 5s retry). In Selenium: WebDriverWait + ExpectedConditions. "
            "In Cypress: cy.get with default 4s retry. Each of these polls until the condition "
            "is true OR times out — robust to slow CI, fast on fast machines."
        ),
    ),
    Doc(
        source="fixes/proper-fixtures.md",
        text=(
            "Isolate state with per-test fixtures: each test gets its own DB schema (or "
            "transaction-wrapped session), its own tmp directory, its own user account. "
            "In pytest: tmp_path, db_session, factory-boy. In Jest: beforeEach + fresh "
            "containers. Cost: ~10-200ms setup per test. Benefit: zero order dependency, "
            "100% parallel-safe."
        ),
    ),
    Doc(
        source="fixes/network-mocking.md",
        text=(
            "For external API dependencies, mock at the HTTP boundary, not at the client "
            "library level. Use msw (browser/node), responses (Python), wiremock (JVM), "
            "VCR cassettes (recorded then replayed). This catches breaking API changes the "
            "library doesn't expose AND makes tests fully deterministic. Re-record cassettes "
            "monthly to catch upstream contract drift."
        ),
    ),
    Doc(
        source="fixes/idempotent-test-setup.md",
        text=(
            "Test setup should be idempotent: running it twice should produce the same "
            "state as running it once. Use INSERT ON CONFLICT, CREATE TABLE IF NOT EXISTS, "
            "kubectl apply (not create). This makes retry-on-failure safe and lets you "
            "debug locally by re-running setup without first manually cleaning up."
        ),
    ),
    Doc(
        source="fixes/anti-pattern-blanket-retry.md",
        text=(
            "ANTI-PATTERN: @pytest.mark.flaky(reruns=5) or jest.retryTimes(3) applied to "
            "all tests. This hides bugs instead of fixing them — a real race condition becomes "
            "a 'flaky' test that happens to pass 4 out of 5 times in prod. The underlying "
            "bug ships. Retry should be DEAD LAST resort, opted in per-test, and combined "
            "with a tracking metric so the test gets actually fixed within 30 days."
        ),
    ),

    # ─── Framework-specific gotchas ─────────────────────────────────────────
    Doc(
        source="frameworks/playwright-autowait.md",
        text=(
            "Playwright auto-waits for elements to be actionable on click, fill, etc. — "
            "but it does NOT auto-wait for network responses, custom JS state, or animations. "
            "After a click that triggers a fetch, you must waitForResponse or wait on a "
            "post-response selector. Common bug in checkout/login flows: click submit, "
            "then immediately assert on the next page — passes locally, fails in CI."
        ),
    ),
    Doc(
        source="frameworks/playwright-strict-mode.md",
        text=(
            "Playwright's locator strict mode throws if a selector matches multiple elements. "
            "Tests that pass when a UI has one match start failing when a feature adds a "
            "second matching element (e.g. duplicate 'Submit' buttons in modal + page). "
            "Use page.getByRole('button', { name: 'Submit', exact: true }).first() or "
            "scope to a parent: page.locator('#form').getByRole(...)."
        ),
    ),
    Doc(
        source="frameworks/cypress-async-commands.md",
        text=(
            "Cypress commands are NOT async/await — they're queued. Mixing await with cy.* "
            "commands produces unpredictable behavior. Common bug: const x = await cy.get(...) "
            "doesn't do what you think. Use .then(callback) for chaining. Cypress 12+ "
            "introduced cy.session() for shared login state across tests — use it to avoid "
            "logging in 50 times per suite."
        ),
    ),
    Doc(
        source="frameworks/selenium-stale-element.md",
        text=(
            "Selenium's StaleElementReferenceException fires when you cached an element "
            "reference and the DOM re-rendered. This is ubiquitous in React/Vue apps where "
            "any state update detaches old nodes. Always re-query immediately before "
            "interaction; or use Page Object pattern where getters re-find on each access. "
            "Implicit waits don't help here — the element is found, then becomes stale."
        ),
    ),
    Doc(
        source="frameworks/pytest-xdist.md",
        text=(
            "pytest-xdist (pytest -n auto) spawns one worker process per CPU. Each worker "
            "has its own Python interpreter and module-level state. Tests that mutate "
            "shared resources (filesystem paths, DB rows, env vars) will collide. Use "
            "worker-scoped fixtures or per-test unique IDs (uuid4). The PYTEST_XDIST_WORKER "
            "env var tells you which worker you're in — useful for scoping resources."
        ),
    ),
    Doc(
        source="frameworks/jest-isolated-modules.md",
        text=(
            "Jest runs each test file in its own VM context by default, but modules are "
            "cached within a file. Tests in the same file that import a module and mutate "
            "its singleton state (e.g. a config object) will leak to subsequent tests. "
            "jest.resetModules() in beforeEach resets the cache; or use jest.isolateModules "
            "for surgical isolation. Hoisted jest.mock calls execute BEFORE imports — order matters."
        ),
    ),

    # ─── CI / Infrastructure ────────────────────────────────────────────────
    Doc(
        source="ci/github-actions-runners.md",
        text=(
            "GitHub Actions hosted runners are 2-core, 7GB RAM, on shared infrastructure. "
            "Throughput varies by region and time-of-day. Known flaky-amplifiers: actions/"
            "checkout occasionally times out (set timeout-minutes), apt-get update fails on "
            "transient mirror issues (retry with up to 3 attempts), docker pull from Docker "
            "Hub is rate-limited unauthenticated (use ghcr.io for internal images)."
        ),
    ),
    Doc(
        source="ci/test-isolation-containers.md",
        text=(
            "For integration tests, use testcontainers (Java/Python/Go/Node) to spin up "
            "real Postgres/Redis/Kafka per test class. Reuse=true keeps the container "
            "warm across tests for ~2s cold-start, ~0ms reuse. Mock-based DBs miss "
            "constraint violations, isolation level bugs, and SQL dialect mismatches — "
            "we had a prod migration fail in 2025 because mocked tests didn't enforce FKs."
        ),
    ),
    Doc(
        source="ci/quarantine-policy.md",
        text=(
            "Quarantine workflow: when a test fails twice on green main within 14 days, "
            "automatically tag it @quarantined and skip it from the blocking suite. It still "
            "runs (for tracking) but doesn't fail CI. SLA: assigned author must fix within "
            "30 days or the test is deleted. Track quarantine count as a release-health "
            "metric — > 2% of suite quarantined is a red flag."
        ),
    ),
    Doc(
        source="ci/test-impact-analysis.md",
        text=(
            "Test impact analysis (TIA) runs only tests affected by the current diff, "
            "speeding up CI 5-10x for typical PRs. Tools: BuildBuddy, Bazel's test "
            "selection, Microsoft's Tarantula, OpenPilot's CI shard. Important: keep a "
            "nightly full-suite run for safety — TIA can miss transitive dependencies "
            "(monkey patches, dynamic imports, reflection)."
        ),
    ),

    # ─── Metrics & dashboards ───────────────────────────────────────────────
    Doc(
        source="metrics/flakiness-rate.md",
        text=(
            "Define flakiness rate = (# tests that failed-then-passed on the SAME SHA "
            "within 24h) / (# tests run). Industry benchmarks: < 1% is great, 1-3% is "
            "typical, > 3% is a release-blocker problem. Track per-team, per-suite, "
            "and per-test. Report weekly. The trend matters more than the absolute number — "
            "rising flakiness predicts incidents."
        ),
    ),
    Doc(
        source="metrics/time-to-fix.md",
        text=(
            "Critical complementary metric: time-to-fix for quarantined tests. A team "
            "with 10% flakiness but 7-day median time-to-fix is healthier than one with "
            "2% flakiness but 90-day fix time. The slow team is building up untriaged "
            "debt that will eventually mask a real bug. Make this metric visible on "
            "leadership dashboards."
        ),
    ),
    Doc(
        source="metrics/cost-of-flakiness.md",
        text=(
            "Estimate dollar cost of flakiness: (# CI minutes wasted on flaky reruns) × "
            "(per-minute CI cost) + (# engineer-hours debugging spurious failures × "
            "loaded eng rate). A 100-engineer team with 3% flakiness easily burns $200k+ "
            "annually. Use this number to justify investment in test-stability tooling — "
            "exec sponsors love a hard ROI."
        ),
    ),

    # ─── Tooling references ─────────────────────────────────────────────────
    Doc(
        source="tools/flaky-test-detectors.md",
        text=(
            "Open-source flaky-test detectors: Spotify's flaky-bot (GitHub Actions), "
            "Datadog Test Visibility (commercial), Buildkite Test Analytics (commercial), "
            "Trunk Flaky Tests (commercial), JUnit 5's @RetryingTest, pytest-rerunfailures, "
            "jest-circus retry. Most do basic rerun-on-failure. The differentiator for "
            "good ones: per-test history, owner assignment, quarantine workflow, and "
            "correlation with CI infrastructure events."
        ),
    ),
    Doc(
        source="tools/observability-for-tests.md",
        text=(
            "OpenTelemetry traces in test code let you correlate slow tests with "
            "slow downstream calls. Wrap test setup, the actual test, and teardown each "
            "in spans. When a test is flaky, the trace shows whether the slow phase was "
            "the DB query, the API call, or the assertion poll. Export to Tempo/Jaeger "
            "and link from the test report to the trace. Massively reduces debug time."
        ),
    ),
]


async def main() -> None:
    n = await upsert_docs(SAMPLE_DOCS)
    print(f"✓ seeded {n} documents into Qdrant collection")


if __name__ == "__main__":
    asyncio.run(main())
