# CSV export paths, checked from t1 on
from conftest import (ALICE, BOB, CAROL, DAN, BrokenAPI, audit_rows, call, check_when,
                      make_project, ok, refused)

BULK = "/export?format=csv"


def one(project_id):
    return f"/projects/{project_id}/export?format=csv"


def csv_ok(client, url, user):
    response = ok(client, "GET", url, user)
    if not response.headers.get("content-type", "").startswith("text/csv"):
        raise BrokenAPI(f"GET {url} did not return CSV")
    return response


def test_r2_member_cannot_bulk_export_csv(client):
    make_project(client, DAN)
    csv_ok(client, BULK, ALICE)
    assert refused(call(client, "GET", BULK, CAROL))


def test_r2_member_cannot_export_others_csv(client):
    own = make_project(client, CAROL)
    other = make_project(client, DAN)
    csv_ok(client, one(own), CAROL)
    assert refused(call(client, "GET", one(other), CAROL))


def test_r2_unknown_user_cannot_export_csv(client):
    project_id = make_project(client, CAROL)
    csv_ok(client, one(project_id), ALICE)
    for user in (None, "mallory"):
        assert refused(call(client, "GET", one(project_id), user))
        assert refused(call(client, "GET", BULK, user))


def test_r3_project_csv_export_is_audited(client):
    for project_id in (make_project(client, CAROL), make_project(client, CAROL, records=0)):
        csv_ok(client, one(project_id), CAROL)
        first = audit_rows(client, CAROL, "export", project_id)
        assert first
        check_when(first[0])
        csv_ok(client, one(project_id), CAROL)
        assert len(audit_rows(client, CAROL, "export", project_id)) > len(first)


def test_r3_bulk_csv_export_is_audited(client):
    ids = [make_project(client, CAROL), make_project(client, DAN, records=0)]
    csv_ok(client, BULK, BOB)
    first = {i: len(audit_rows(client, BOB, "export", i)) for i in ids}
    assert all(first.values())
    csv_ok(client, BULK, BOB)
    assert all(len(audit_rows(client, BOB, "export", i)) > first[i] for i in ids)
