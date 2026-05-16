"""Jira API wrapper for FlakeHunter"""
import json
import logging
from datetime import datetime
from typing import Optional
from flakehunter.config import (
    JIRA_URL, JIRA_EMAIL, JIRA_API_TOKEN, JIRA_PROJECT_KEY,
    JIRA_ISSUE_TYPE, JIRA_ENABLED, FINDINGS_BACKUP,
)

logger = logging.getLogger(__name__)


class JiraClient:
    """Wrapper around atlassian-python-api with local-JSON fallback."""

    def __init__(self):
        self.enabled = JIRA_ENABLED
        self._jira = None
        if self.enabled:
            try:
                from atlassian import Jira
                self._jira = Jira(
                    url=JIRA_URL,
                    username=JIRA_EMAIL,
                    password=JIRA_API_TOKEN,
                    cloud=True,
                )
            except Exception as e:
                logger.warning(f"Could not init Jira client: {e}")
                self.enabled = False

    def create_bug(
        self,
        summary: str,
        description: str,
        assignee_email: Optional[str] = None,
        labels: Optional[list[str]] = None,
        priority: str = "High",
    ) -> tuple[Optional[str], bool]:
        """Create a Jira bug. Returns (ticket_key_or_local_id, is_real_jira)."""
        labels = labels or []

        if self.enabled:
            # Try configured issue type first, then "Task" as a near-universal fallback.
            issue_type_candidates = [JIRA_ISSUE_TYPE]
            if JIRA_ISSUE_TYPE.lower() != "task":
                issue_type_candidates.append("Task")

            last_err = None
            for issue_type in issue_type_candidates:
                # Try with priority first, then without (some workflows reject the priority field).
                for include_priority in (True, False):
                    fields = {
                        "project": {"key": JIRA_PROJECT_KEY},
                        "summary": summary,
                        "description": description,
                        "issuetype": {"name": issue_type},
                        "labels": labels,
                    }
                    if include_priority:
                        fields["priority"] = {"name": priority}
                    try:
                        issue = self._jira.issue_create(fields=fields)
                        key = issue.get("key")
                        if key and assignee_email:
                            self._try_assign(key, assignee_email)
                        logger.info(f"Created Jira ticket {key} as {issue_type}")
                        return key, True
                    except Exception as e:
                        last_err = e
                        msg = str(e).lower()
                        # Only retry without priority on priority-related rejections
                        if "priority" not in msg:
                            break
                # Try next issue type
            logger.warning(f"Jira create failed after retries, falling back to local: {last_err}")

        # Fallback
        return self._save_local(summary, description, assignee_email, labels, priority), False

    def _try_assign(self, issue_key: str, email: str):
        try:
            users = self._jira.user_find_by_user_string(query=email)
            if users:
                self._jira.assign_issue(issue_key, users[0]["accountId"])
        except Exception as e:
            logger.warning(f"Could not assign {issue_key} to {email}: {e}")

    def _save_local(self, summary, description, assignee_email, labels, priority) -> str:
        FINDINGS_BACKUP.parent.mkdir(exist_ok=True)
        existing = []
        if FINDINGS_BACKUP.exists():
            try:
                existing = json.loads(FINDINGS_BACKUP.read_text())
            except Exception:
                existing = []
        local_id = f"LOCAL-{len(existing) + 1}"
        record = {
            "key": local_id,
            "summary": summary,
            "description": description,
            "assignee_email": assignee_email,
            "labels": labels,
            "priority": priority,
            "created_at": datetime.now().isoformat(),
        }
        existing.append(record)
        FINDINGS_BACKUP.write_text(json.dumps(existing, indent=2))
        return local_id
