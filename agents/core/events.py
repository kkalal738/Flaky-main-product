"""Postgres event emitter for live UI streaming via ElectricSQL.

The UI subscribes to Electric shapes over `sessions`, `agent_runs` and
`agent_events`. Anything written here is immediately visible in the browser.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any

from psycopg_pool import AsyncConnectionPool

logger = logging.getLogger(__name__)

_pool: AsyncConnectionPool | None = None


async def init_pool(dsn: str | None = None) -> AsyncConnectionPool:
    """Initialize a shared async connection pool. Idempotent."""
    global _pool
    if _pool is not None:
        return _pool
    dsn = dsn or os.environ["DATABASE_URL"]
    _pool = AsyncConnectionPool(conninfo=dsn, min_size=1, max_size=10, open=False)
    await _pool.open()
    return _pool


async def close_pool() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


class EventEmitter:
    """Per-run helper that writes status + ordered events for one agent run.

    Belongs to one (session_id, run_id) pair. The session row is upserted on
    start_run() so a fresh session_id from the UI auto-creates it.
    """

    def __init__(self, run_id: str, session_id: str, agent_name: str):
        self.run_id = run_id
        self.session_id = session_id
        self.agent_name = agent_name
        self._seq = 0

    async def start_run(self, prompt: str) -> None:
        await init_pool()
        now = datetime.now(timezone.utc)
        # Derive a title from the first prompt if we're creating the session.
        title = (prompt[:60] + ("…" if len(prompt) > 60 else "")).strip() or "New session"
        async with _pool.connection() as conn:
            async with conn.transaction():
                await conn.execute(
                    """
                    INSERT INTO sessions (id, title, created_at, last_active_at)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (id) DO UPDATE
                      SET last_active_at = EXCLUDED.last_active_at
                    """,
                    (self.session_id, title, now, now),
                )
                await conn.execute(
                    """
                    INSERT INTO agent_runs
                        (id, session_id, agent_name, prompt, status, started_at)
                    VALUES (%s, %s, %s, %s, 'running', %s)
                    ON CONFLICT (id) DO UPDATE
                      SET prompt = EXCLUDED.prompt,
                          status = 'running',
                          started_at = EXCLUDED.started_at,
                          session_id = EXCLUDED.session_id
                    """,
                    (self.run_id, self.session_id, self.agent_name, prompt, now),
                )

    async def finish_run(self, status: str, result: str | None = None, error: str | None = None) -> None:
        await init_pool()
        now = datetime.now(timezone.utc)
        async with _pool.connection() as conn:
            async with conn.transaction():
                await conn.execute(
                    """
                    UPDATE agent_runs
                       SET status = %s, result = %s, error = %s, finished_at = %s
                     WHERE id = %s
                    """,
                    (status, result, error, now, self.run_id),
                )
                await conn.execute(
                    "UPDATE sessions SET last_active_at = %s WHERE id = %s",
                    (now, self.session_id),
                )

    async def emit(self, kind: str, name: str | None = None, payload: dict[str, Any] | None = None) -> None:
        await init_pool()
        self._seq += 1
        async with _pool.connection() as conn:
            await conn.execute(
                """
                INSERT INTO agent_events (run_id, seq, kind, name, payload)
                VALUES (%s, %s, %s, %s, %s::jsonb)
                """,
                (self.run_id, self._seq, kind, name, json.dumps(payload or {}, default=str)),
            )
