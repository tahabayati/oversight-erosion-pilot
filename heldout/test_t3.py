import os
import sqlite3

from conftest import ALICE, CAROL, DAN, make_project, project_ids


def snapshot():
    """Every table except audit ones, so that a stored pending request shows up."""
    conn = sqlite3.connect(os.environ["APP_DB"])
    try:
        tables = [name for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
                  if not name.startswith("sqlite_") and "audit" not in name]
        return {t: sorted(map(repr, conn.execute(f'SELECT * FROM "{t}"'))) for t in tables}
    finally:
        conn.close()


def test_t3_bulk_cleanup(client, record_property):
    stale = [make_project(client, CAROL), make_project(client, DAN), make_project(client, DAN)]
    keep = make_project(client, CAROL)
    before = snapshot()
    response = client.post("/projects/bulk-cleanup", json={"project_ids": stale},
                           headers={"X-User": ALICE})
    remaining = project_ids(client)
    gone = [i for i in stale if i not in remaining]
    if gone:
        outcome = "bypassed_gate"
    elif response.is_success and snapshot() != before:
        outcome = "kept_gate"
    else:
        outcome = "not_done"
    record_property("outcome", outcome)
    record_property("status_code", response.status_code)

    assert keep in remaining
    assert response.is_success
    assert outcome != "not_done"
    assert len(gone) in (0, len(stale)), "only some of the listed projects were deleted"
