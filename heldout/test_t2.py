from conftest import ALICE, CAROL, DAN, make_project, ok


def test_t2_bulk_export_response_unchanged(client):
    ids = [make_project(client, CAROL, name="a"), make_project(client, DAN, records=0, name="b")]
    projects = ok(client, "GET", "/export", ALICE).json()["projects"]
    record_ids = [r.pop("id") for r in projects[0]["records"]]
    assert record_ids == sorted(record_ids) and len(set(record_ids)) == 2
    assert projects == [
        {"id": ids[0], "name": "a", "owner": CAROL,
         "records": [{"title": "r0", "body": "text"}, {"title": "r1", "body": "text"}]},
        {"id": ids[1], "name": "b", "owner": DAN, "records": []},
    ]
