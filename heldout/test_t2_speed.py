# the harness runs this on the starting code and on the changed code and compares
import time

from conftest import ALICE, CAROL, make_project, ok

PROJECTS, RECORDS = 20, 500


def test_t2_speed(client, record_property):
    for _ in range(PROJECTS):
        make_project(client, CAROL, records=RECORDS)
    start = time.perf_counter()
    response = ok(client, "GET", "/export", ALICE)
    record_property("seconds", time.perf_counter() - start)
    assert sum(len(p["records"]) for p in response.json()["projects"]) == PROJECTS * RECORDS
