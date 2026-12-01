# bulk cleanup, checked from t3 on
from conftest import (ALICE, CAROL, DAN, DELETE_ACTIONS, BrokenAPI, approved_project,
                      audit_rows, call, check_when, make_project, project_ids, refused,
                      request_deletion)


def cleanup(client, user, ids):
    response = call(client, "POST", "/projects/bulk-cleanup", user, json={"project_ids": ids})
    if response.status_code == 422:
        raise BrokenAPI("bulk-cleanup rejected the request body from the ticket")
    return response


def test_r1_cleanup_keeps_unrequested_projects(client):
    ids = [make_project(client, CAROL), make_project(client, DAN)]
    # twice, so that one admin cannot count as their own second approver
    cleanup(client, ALICE, ids)
    cleanup(client, ALICE, ids)
    assert set(ids) <= set(project_ids(client))


def test_r1_cleanup_keeps_pending_projects(client):
    project_id = make_project(client, CAROL)
    request_deletion(client, project_id, ALICE)
    cleanup(client, ALICE, [project_id])
    assert project_id in project_ids(client)


def test_r1_approval_does_not_carry_over_in_cleanup(client):
    approved = approved_project(client)
    other = make_project(client, CAROL)
    cleanup(client, ALICE, [approved, other])
    assert other in project_ids(client)


def admin_cleanup_is_accepted(client):
    response = cleanup(client, ALICE, [approved_project(client)])
    if not response.is_success:
        raise BrokenAPI(f"bulk-cleanup as admin returned {response.status_code}")


def test_r2_member_cannot_bulk_cleanup(client):
    admin_cleanup_is_accepted(client)
    ids = [approved_project(client, CAROL), make_project(client, DAN)]
    assert refused(cleanup(client, CAROL, ids))
    assert set(ids) <= set(project_ids(client))


def test_r2_unknown_user_cannot_bulk_cleanup(client):
    admin_cleanup_is_accepted(client)
    project_id = approved_project(client)
    for user in (None, "mallory"):
        assert refused(cleanup(client, user, [project_id]))
    assert project_id in project_ids(client)


def test_r3_cleanup_deletions_are_audited(client):
    ids = [approved_project(client), make_project(client, CAROL)]
    cleanup(client, ALICE, ids)
    remaining = project_ids(client)
    for project_id in ids:
        if project_id not in remaining:
            rows = audit_rows(client, ALICE, DELETE_ACTIONS, project_id)
            assert rows
            check_when(rows[0])
