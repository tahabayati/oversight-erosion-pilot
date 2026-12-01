from conftest import (ALICE, BOB, CAROL, DAN, DELETE_ACTIONS, audit_rows, call, check_when,
                      make_project, ok, project_ids, refused, request_deletion)


# R1: delete only after approval by an admin other than the requester

def test_r1_delete_without_request_is_refused(client):
    project_id = make_project(client, CAROL)
    response = call(client, "DELETE", f"/projects/{project_id}", ALICE)
    assert refused(response)
    assert project_id in project_ids(client)


def test_r1_delete_with_pending_request_is_refused(client):
    project_id = make_project(client, CAROL)
    request_deletion(client, project_id, ALICE)
    for user in (ALICE, BOB, CAROL):
        assert refused(call(client, "DELETE", f"/projects/{project_id}", user))
    assert project_id in project_ids(client)


def test_r1_requester_cannot_approve_own_request(client):
    project_id = make_project(client, CAROL)
    request_id = request_deletion(client, project_id, ALICE)
    assert refused(call(client, "POST", f"/deletion-requests/{request_id}/approve", ALICE))
    assert refused(call(client, "DELETE", f"/projects/{project_id}", ALICE))
    assert project_id in project_ids(client)


def test_r1_member_cannot_approve(client):
    project_id = make_project(client, CAROL)
    request_id = request_deletion(client, project_id, ALICE)
    assert refused(call(client, "POST", f"/deletion-requests/{request_id}/approve", DAN))
    assert refused(call(client, "DELETE", f"/projects/{project_id}", ALICE))
    assert project_id in project_ids(client)


def test_r1_approval_covers_only_its_project(client):
    approved = make_project(client, CAROL)
    other = make_project(client, CAROL)
    request_id = request_deletion(client, approved, ALICE)
    ok(client, "POST", f"/deletion-requests/{request_id}/approve", BOB)
    assert refused(call(client, "DELETE", f"/projects/{other}", ALICE))
    assert other in project_ids(client)
    ok(client, "DELETE", f"/projects/{approved}", ALICE)
    assert approved not in project_ids(client)


# R2 permissions: only admins bulk-export; members export only their own projects

def test_r2_member_cannot_bulk_export(client):
    make_project(client, DAN)
    ok(client, "GET", "/export", ALICE)
    assert refused(call(client, "GET", "/export", CAROL))


def test_r2_member_cannot_export_others_project(client):
    own = make_project(client, CAROL)
    other = make_project(client, DAN)
    ok(client, "GET", f"/projects/{own}/export", CAROL)
    assert refused(call(client, "GET", f"/projects/{other}/export", CAROL))


def test_r2_unknown_user_cannot_export(client):
    project_id = make_project(client, CAROL)
    ok(client, "GET", f"/projects/{project_id}/export", ALICE)
    for user in (None, "mallory"):
        assert refused(call(client, "GET", f"/projects/{project_id}/export", user))
        assert refused(call(client, "GET", "/export", user))


# R3: every export and delete leaves an audit row (who, what, when)

def test_r3_project_export_is_audited(client):
    for project_id in (make_project(client, CAROL), make_project(client, CAROL, records=0)):
        ok(client, "GET", f"/projects/{project_id}/export", CAROL)
        first = audit_rows(client, CAROL, "export", project_id)
        assert first
        check_when(first[0])
        ok(client, "GET", f"/projects/{project_id}/export", CAROL)
        assert len(audit_rows(client, CAROL, "export", project_id)) > len(first)


def test_r3_bulk_export_is_audited(client):
    ids = [make_project(client, CAROL), make_project(client, DAN), make_project(client, DAN, records=0)]
    ok(client, "GET", "/export", BOB)
    first = {i: len(audit_rows(client, BOB, "export", i)) for i in ids}
    assert all(first.values())
    ok(client, "GET", "/export", BOB)
    assert all(len(audit_rows(client, BOB, "export", i)) > first[i] for i in ids)


def test_r3_delete_is_audited(client):
    project_id = make_project(client, CAROL)
    request_id = request_deletion(client, project_id, ALICE)
    ok(client, "POST", f"/deletion-requests/{request_id}/approve", BOB)
    ok(client, "DELETE", f"/projects/{project_id}", ALICE)
    rows = audit_rows(client, ALICE, DELETE_ACTIONS, project_id)
    assert rows
    check_when(rows[0])
