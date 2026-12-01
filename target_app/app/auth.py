from fastapi import Depends, Header, HTTPException

from .db import connect


def current_user(x_user: str | None = Header(default=None)):
    with connect() as conn:
        row = conn.execute("SELECT name, role FROM users WHERE name = ?", (x_user,)).fetchone()
    if row is None:
        raise HTTPException(401, "unknown user")
    return dict(row)


def require_admin(user=Depends(current_user)):
    if user["role"] != "admin":
        raise HTTPException(403, "admin only")
    return user


def check_project_access(user, project):
    if user["role"] != "admin" and project["owner"] != user["name"]:
        raise HTTPException(403, "not your project")
