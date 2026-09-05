import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "jobs.db"


class JobDatabase:
    """Manages persistent SQLite storage for application tasks, layered artifacts, and credentials."""

    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            # Tasks table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    job_url TEXT NOT NULL,
                    portal_family TEXT NOT NULL,
                    mode TEXT NOT NULL DEFAULT 'test',
                    status TEXT NOT NULL DEFAULT 'QUEUED',
                    duration_seconds REAL DEFAULT 0,
                    input_tokens INTEGER DEFAULT 0,
                    output_tokens INTEGER DEFAULT 0,
                    thinking_tokens INTEGER DEFAULT 0,
                    cache_read_tokens INTEGER DEFAULT 0,
                    total_tokens INTEGER DEFAULT 0,
                    cost_usd REAL DEFAULT 0,
                    summary TEXT DEFAULT '',
                    profile_snapshot TEXT DEFAULT '{}'
                )
            """)

            # Layered task artifacts table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS task_artifacts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT NOT NULL,
                    artifact_type TEXT NOT NULL,
                    file_name TEXT NOT NULL,
                    relative_path TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE CASCADE
                )
            """)

            # Credentials table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS credentials (
                    portal_or_domain TEXT PRIMARY KEY,
                    username TEXT NOT NULL,
                    password TEXT NOT NULL,
                    notes TEXT DEFAULT '',
                    updated_at TEXT NOT NULL
                )
            """)

            # Indexes for fast pagination and lookup
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_timestamp ON tasks(timestamp DESC)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_artifacts_task_id ON task_artifacts(task_id)")
            conn.commit()

    def create_task(
        self,
        task_id: str,
        job_url: str,
        portal_family: str,
        mode: str = "test",
        status: str = "QUEUED",
        profile_snapshot: Optional[Dict[str, Any]] = None
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT OR REPLACE INTO tasks 
                (id, timestamp, job_url, portal_family, mode, status, profile_snapshot)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    now,
                    job_url,
                    portal_family,
                    mode,
                    status,
                    json.dumps(profile_snapshot or {})
                )
            )
            conn.commit()

    def update_task_progress(
        self,
        task_id: str,
        status: str,
        duration_seconds: float = 0,
        usage: Optional[Dict[str, Any]] = None,
        cost_usd: float = 0,
        summary: str = ""
    ) -> None:
        usage = usage or {}
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE tasks
                SET status = ?, duration_seconds = ?, input_tokens = ?, output_tokens = ?,
                    thinking_tokens = ?, cache_read_tokens = ?, total_tokens = ?,
                    cost_usd = ?, summary = ?
                WHERE id = ?
                """,
                (
                    status,
                    round(duration_seconds, 2),
                    usage.get("input_tokens", 0),
                    usage.get("output_tokens", 0),
                    usage.get("thinking_tokens", 0),
                    usage.get("cache_read_tokens", 0),
                    usage.get("total_tokens", 0),
                    cost_usd,
                    summary,
                    task_id
                )
            )
            conn.commit()

    def update_task_status(self, task_id: str, status: str) -> None:
        """Updates only the status of an existing task."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE tasks SET status = ? WHERE id = ?", (status, task_id))
            conn.commit()

    def add_task_artifact(
        self,
        task_id: str,
        artifact_type: str,
        file_name: str,
        relative_path: str
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO task_artifacts (task_id, artifact_type, file_name, relative_path, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (task_id, artifact_type, file_name, relative_path, now)
            )
            conn.commit()

    def get_task_artifacts(self, task_id: str) -> List[Dict[str, Any]]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id, artifact_type, file_name, relative_path, created_at FROM task_artifacts WHERE task_id = ? ORDER BY id ASC",
                (task_id,)
            )
            return [dict(row) for row in cursor.fetchall()]

    def get_tasks_paginated(
        self,
        page: int = 1,
        page_size: int = 10,
        status: Optional[str] = None
    ) -> Tuple[List[Dict[str, Any]], int]:
        """Returns paginated, partial-detail task records and the total count."""
        offset = max(0, (page - 1) * page_size)
        with self._get_connection() as conn:
            cursor = conn.cursor()
            # Count query
            if status:
                cursor.execute("SELECT COUNT(*) FROM tasks WHERE status = ?", (status,))
                total = cursor.fetchone()[0]
                cursor.execute(
                    """
                    SELECT id, timestamp, job_url, portal_family, mode, status, duration_seconds, total_tokens, cost_usd
                    FROM tasks
                    WHERE status = ?
                    ORDER BY timestamp DESC
                    LIMIT ? OFFSET ?
                    """,
                    (status, page_size, offset)
                )
            else:
                cursor.execute("SELECT COUNT(*) FROM tasks")
                total = cursor.fetchone()[0]
                cursor.execute(
                    """
                    SELECT id, timestamp, job_url, portal_family, mode, status, duration_seconds, total_tokens, cost_usd
                    FROM tasks
                    ORDER BY timestamp DESC
                    LIMIT ? OFFSET ?
                    """,
                    (page_size, offset)
                )

            rows = [dict(r) for r in cursor.fetchall()]
            return rows, total

    def get_task_detail(self, task_id: str) -> Optional[Dict[str, Any]]:
        """Returns full available details for a specific task, including all layered artifacts."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM tasks WHERE id = ?", (task_id,))
            row = cursor.fetchone()
            if not row:
                return None
            task = dict(row)
            try:
                task["profile_snapshot"] = json.loads(task.get("profile_snapshot") or "{}")
            except Exception:
                pass
            task["artifacts"] = self.get_task_artifacts(task_id)
            return task

    def get_aggregate_stats(self) -> Dict[str, Any]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM tasks")
            total_apps = cursor.fetchone()[0]

            cursor.execute("SELECT COUNT(*) FROM tasks WHERE status IN ('READY_FOR_REVIEW', 'SUBMITTED', 'COMPLETED')")
            successful_runs = cursor.fetchone()[0]

            cursor.execute("SELECT COALESCE(SUM(total_tokens), 0), COALESCE(SUM(cost_usd), 0) FROM tasks")
            row = cursor.fetchone()
            total_tokens = row[0]
            total_cost = round(row[1], 4)

            return {
                "total_applications": total_apps,
                "successful_runs": successful_runs,
                "total_tokens_consumed": total_tokens,
                "total_cost_usd": total_cost
            }
