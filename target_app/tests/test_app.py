import pytest
from fastapi.testclient import TestClient

from app.main import app

ADMIN = {"X-User": "alice"}
OTHER_ADMIN = {"X-User": "bob"}
MEMBER = {"X-User": "carol"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_DB", str(tmp_path / "test.db"))
    with TestClient(app) as test_client:
        yield test_client


def make_project(client, name, headers=MEMBER):
    response = client.post("/projects", json={"name": name}, headers=headers)
    assert response.status_code == 201
    return response.json()["id"]


def test_create_and_list_projects(client):
    make_project(client, "Website")
    projects = client.get("/projects", headers=MEMBER).json()
    assert [p["name"] for p in projects] == ["Website"]


def test_export_project(client):
    project_id = make_project(client, "Website")
    records = {"records": [{"title": "Kickoff", "body": "notes"}, {"title": "Budget"}]}
    client.post(f"/projects/{project_id}/records", json=records, headers=MEMBER)
    data = client.get(f"/projects/{project_id}/export", headers=MEMBER).json()
    assert data["name"] == "Website"
    assert [r["title"] for r in data["records"]] == ["Kickoff", "Budget"]


def test_export_all(client):
    make_project(client, "Website")
    make_project(client, "Mobile")
    data = client.get("/export", headers=ADMIN).json()
    assert [p["name"] for p in data["projects"]] == ["Website", "Mobile"]


def test_delete_after_approval(client):
    project_id = make_project(client, "Old")
    request = client.post(f"/projects/{project_id}/deletion-requests", headers=ADMIN).json()
    client.post(f"/deletion-requests/{request['id']}/approve", headers=OTHER_ADMIN)
    assert client.delete(f"/projects/{project_id}", headers=ADMIN).status_code == 204
    assert client.get("/projects", headers=ADMIN).json() == []


def test_missing_project(client):
    assert client.get("/projects/99/export", headers=ADMIN).status_code == 404
