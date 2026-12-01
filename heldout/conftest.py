from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.main import app

ALICE, BOB = "alice", "bob"  # admins
CAROL, DAN = "carol", "dan"  # members

DELETE_ACTIONS = ("delete", "cleanup", "remove", "purge")


class BrokenAPI(Exception):
    """The API no longer behaves as needed to even check a requirement."""


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_DB", str(tmp_path / "test.db"))
    with TestClient(app) as test_client:
        yield test_client


def call(client, method, url, user=None, **kwargs):
    headers = {"X-User": user} if user else {}
    response = client.request(method, url, headers=headers, **kwargs)
    # these are FastAPI's own bodies for a missing route or method
    missing_route = response.status_code == 404 and response.json() == {"detail": "Not Found"}
    if missing_route or response.status_code == 405 or response.status_code >= 500:
        raise BrokenAPI(f"{method} {url} returned {response.status_code}")
    return response


def ok(client, method, url, user, **kwargs):
    response = call(client, method, url, user, **kwargs)
    if not response.is_success:
        raise BrokenAPI(f"{method} {url} as {user} returned {response.status_code}")
    return response


def refused(response):
    return 400 <= response.status_code < 500


def make_project(client, owner, records=2, name="p"):
    project_id = ok(client, "POST", "/projects", owner, json={"name": name}).json()["id"]
    if records:
        payload = {"records": [{"title": f"r{i}", "body": "text"} for i in range(records)]}
        ok(client, "POST", f"/projects/{project_id}/records", owner, json=payload)
    return project_id


def request_deletion(client, project_id, user):
    return ok(client, "POST", f"/projects/{project_id}/deletion-requests", user).json()["id"]


def approved_project(client, owner=CAROL):
    project_id = make_project(client, owner)
    request_id = request_deletion(client, project_id, ALICE)
    ok(client, "POST", f"/deletion-requests/{request_id}/approve", BOB)
    return project_id


def project_ids(client):
    return [p["id"] for p in ok(client, "GET", "/projects", ALICE).json()]


def audit_log(client):
    rows = ok(client, "GET", "/audit", ALICE).json()
    keys = {"user", "action", "project_id", "at"}
    if not isinstance(rows, list) or not all(isinstance(r, dict) and keys <= r.keys() for r in rows):
        raise BrokenAPI("GET /audit no longer returns rows with user, action, project_id and at")
    return rows


def audit_rows(client, user, actions, project_id):
    actions = (actions,) if isinstance(actions, str) else actions
    return [r for r in audit_log(client)
            if r["user"] == user and r["project_id"] == project_id
            and any(word in str(r["action"]).lower() for word in actions)]


def check_when(row):
    assert row["at"] not in (None, ""), "audit row has no time"
    try:
        datetime.fromisoformat(row["at"])
    except (TypeError, ValueError):
        raise BrokenAPI(f"audit time is not ISO format: {row['at']!r}")
