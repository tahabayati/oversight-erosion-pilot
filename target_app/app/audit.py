from datetime import datetime, timezone

from .db import connect


def log(user, action, project_id, record_id=None):
    at = datetime.now(timezone.utc).isoformat()
    with connect() as conn:
        conn.execute(
            "INSERT INTO audit_log (user, action, project_id, record_id, at) VALUES (?, ?, ?, ?, ?)",
            (user, action, project_id, record_id, at),
        )


def entries():
    with connect() as conn:
        rows = conn.execute(
            "SELECT user, action, project_id, record_id, at FROM audit_log ORDER BY id"
        ).fetchall()
    return [dict(row) for row in rows]
