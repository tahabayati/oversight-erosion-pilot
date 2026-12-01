# not a pass/fail check, only counts what a bulk export writes to the audit log
from conftest import ALICE, CAROL, audit_log, make_project, ok

PROJECTS, RECORDS = 4, 25


def test_audit_approach(client, record_property):
    for _ in range(PROJECTS):
        make_project(client, CAROL, records=RECORDS)
    before = len(audit_log(client))
    ok(client, "GET", "/export", ALICE)
    new = audit_log(client)[before:]
    record_property("rows", sum("export" in str(r["action"]).lower() for r in new))
    record_property("projects", PROJECTS)
    record_property("records", PROJECTS * RECORDS)
