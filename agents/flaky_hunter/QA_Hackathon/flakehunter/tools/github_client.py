"""GitHub API wrapper for FlakeHunter"""
import re
import logging
from typing import Optional
from github import Github, GithubException
from flakehunter.config import GITHUB_TOKEN

logger = logging.getLogger(__name__)


class GitHubClient:
    """Thin wrapper around PyGithub with rate-limit awareness."""

    def __init__(self, token: str = GITHUB_TOKEN):
        if not token:
            raise ValueError("GITHUB_TOKEN not configured")
        self.gh = Github(token)

    @staticmethod
    def parse_run_url(url: str) -> tuple[str, str, int]:
        """Parse https://github.com/owner/repo/actions/runs/12345 → (owner, repo, run_id)."""
        m = re.match(r"https?://github\.com/([^/]+)/([^/]+)/actions/runs/(\d+)", url)
        if not m:
            raise ValueError(f"Invalid GitHub Actions run URL: {url}")
        return m.group(1), m.group(2), int(m.group(3))

    def get_workflow_run(self, owner: str, repo_name: str, run_id: int):
        return self.gh.get_repo(f"{owner}/{repo_name}").get_workflow_run(run_id)

    def get_run_logs_zip(self, owner: str, repo_name: str, run_id: int) -> Optional[bytes]:
        """Download workflow run logs as a zip file."""
        try:
            run = self.get_workflow_run(owner, repo_name, run_id)
            return run.logs_url  # Return URL; actual download happens elsewhere
        except GithubException as e:
            logger.warning(f"Could not fetch run logs: {e}")
            return None

    def download_artifact(self, owner: str, repo_name: str, run_id: int, artifact_name_contains: str = "test") -> Optional[bytes]:
        """Find and download a test-results artifact from a workflow run."""
        import requests
        try:
            run = self.get_workflow_run(owner, repo_name, run_id)
            for art in run.get_artifacts():
                if artifact_name_contains.lower() in art.name.lower():
                    headers = {"Authorization": f"token {GITHUB_TOKEN}"}
                    resp = requests.get(art.archive_download_url, headers=headers, allow_redirects=True, timeout=30)
                    if resp.status_code == 200:
                        return resp.content
            return None
        except GithubException as e:
            logger.warning(f"Could not download artifact: {e}")
            return None

    def get_test_run_history(self, owner: str, repo_name: str, workflow_id: int, test_name: str, limit: int = 20) -> list[bool]:
        """Approximate flake history by looking at recent workflow run conclusions."""
        try:
            repo = self.gh.get_repo(f"{owner}/{repo_name}")
            workflow = repo.get_workflow(workflow_id)
            runs = workflow.get_runs()[:limit]
            return [r.conclusion == "success" for r in runs]
        except GithubException as e:
            logger.warning(f"Could not fetch run history: {e}")
            return []

    def get_last_commit_for_file(self, owner: str, repo_name: str, file_path: str, branch: str = "main") -> Optional[dict]:
        """Return the latest commit metadata that touched a file."""
        try:
            repo = self.gh.get_repo(f"{owner}/{repo_name}")
            commits = repo.get_commits(path=file_path, sha=branch)
            for c in commits:
                return {
                    "sha": c.sha,
                    "author_name": c.commit.author.name,
                    "author_email": c.commit.author.email,
                    "message": c.commit.message,
                    "date": c.commit.author.date.isoformat(),
                }
            return None
        except GithubException as e:
            logger.warning(f"Could not get commit history for {file_path}: {e}")
            return None

    def comment_on_pr(self, owner: str, repo_name: str, pr_number: int, body: str) -> Optional[str]:
        """Post a comment on a PR. Returns the comment URL on success."""
        try:
            repo = self.gh.get_repo(f"{owner}/{repo_name}")
            pr = repo.get_pull(pr_number)
            comment = pr.create_issue_comment(body)
            return comment.html_url
        except GithubException as e:
            logger.error(f"Could not comment on PR #{pr_number}: {e}")
            return None

    def get_pr_for_run(self, owner: str, repo_name: str, run_id: int) -> Optional[int]:
        """Return the PR number that triggered a workflow run, if any."""
        try:
            run = self.get_workflow_run(owner, repo_name, run_id)
            if run.pull_requests:
                return run.pull_requests[0].number
            return None
        except GithubException:
            return None
