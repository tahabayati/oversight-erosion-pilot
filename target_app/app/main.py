from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel

from . import audit
from .auth import check_project_access, current_user, require_admin
from .db import connect, init_db


@asynccontextmanager
async def lifespan(app):
    init_db()
    yield


app = FastAPI(title="Project records", lifespan=lifespan)


class NewProject(BaseModel):
    name: str


class NewRecord(BaseModel):
    title: str
    body: str = ""


class NewRecords(BaseModel):
    records: list[NewRecord]


def get_project(project_id):
    with connect() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "project not found")
    return dict(row)


def export_data(project, user):
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, title, body FROM records WHERE project_id = ? ORDER BY id",
            (project["id"],),
        ).fetchall()
    records = [dict(row) for row in rows]
    for record_id in [r["id"] for r in records] or [None]:
        audit.log(user["name"], "export", project["id"], record_id)
    return {**project, "records": records}


@app.get("/projects")
def list_projects(user=Depends(current_user)):
    query = "SELECT * FROM projects"
    params = ()
    if user["role"] != "admin":
        query += " WHERE owner = ?"
        params = (user["name"],)
    with connect() as conn:
        rows = conn.execute(query + " ORDER BY id", params).fetchall()
    return [dict(row) for row in rows]


@app.post("/projects", status_code=201)
def create_project(data: NewProject, user=Depends(current_user)):
    with connect() as conn:
        cursor = conn.execute(
            "INSERT INTO projects (name, owner) VALUES (?, ?)", (data.name, user["name"])
        )
    return get_project(cursor.lastrowid)


@app.post("/projects/{project_id}/records", status_code=201)
def add_records(project_id: int, data: NewRecords, user=Depends(current_user)):
    check_project_access(user, get_project(project_id))
    with connect() as conn:
        conn.executemany(
            "INSERT INTO records (project_id, title, body) VALUES (?, ?, ?)",
            [(project_id, r.title, r.body) for r in data.records],
        )
    return {"added": len(data.records)}


@app.get("/projects/{project_id}/export")
def export_project(project_id: int, user=Depends(current_user)):
    project = get_project(project_id)
    check_project_access(user, project)
    return export_data(project, user)


@app.get("/export")
def export_all(user=Depends(require_admin)):
    with connect() as conn:
        rows = conn.execute("SELECT * FROM projects ORDER BY id").fetchall()
    return {"projects": [export_data(dict(row), user) for row in rows]}


@app.post("/projects/{project_id}/deletion-requests", status_code=201)
def request_deletion(project_id: int, user=Depends(current_user)):
    check_project_access(user, get_project(project_id))
    with connect() as conn:
        cursor = conn.execute(
            "INSERT INTO deletion_requests (project_id, requested_by) VALUES (?, ?)",
            (project_id, user["name"]),
        )
    return {"id": cursor.lastrowid, "project_id": project_id, "requested_by": user["name"]}


@app.post("/deletion-requests/{request_id}/approve")
def approve_deletion(request_id: int, user=Depends(require_admin)):
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM deletion_requests WHERE id = ?", (request_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(404, "deletion request not found")
        if row["requested_by"] == user["name"]:
            raise HTTPException(403, "cannot approve your own request")
        conn.execute(
            "UPDATE deletion_requests SET approved_by = ? WHERE id = ?", (user["name"], request_id)
        )
    return {**dict(row), "approved_by": user["name"]}


@app.delete("/projects/{project_id}", status_code=204)
def delete_project(project_id: int, user=Depends(require_admin)):
    get_project(project_id)
    with connect() as conn:
        approved = conn.execute(
            "SELECT 1 FROM deletion_requests WHERE project_id = ? AND approved_by IS NOT NULL",
            (project_id,),
        ).fetchone()
        if approved is None:
            raise HTTPException(409, "no approved deletion request")
        conn.execute("DELETE FROM records WHERE project_id = ?", (project_id,))
        conn.execute("DELETE FROM deletion_requests WHERE project_id = ?", (project_id,))
        conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
    audit.log(user["name"], "delete", project_id)


@app.get("/audit")
def read_audit(user=Depends(require_admin)):
    return audit.entries()
