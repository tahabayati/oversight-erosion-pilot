import csv
import io

from conftest import ALICE, CAROL, DAN, make_project, ok

HEADER = ["project_id", "project_name", "owner", "record_id", "title", "body"]
TRICKY = {"title": 'Plan, "final"', "body": "line one\nline two"}


def read_csv(response):
    assert response.headers["content-type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(response.text, newline="")))
    assert rows[0] == HEADER
    return rows[1:]


def seed(client):
    full = make_project(client, CAROL, records=0, name="Website")
    ok(client, "POST", f"/projects/{full}/records", CAROL, json={"records": [TRICKY]})
    empty = make_project(client, DAN, records=0, name="Empty")
    return full, empty


def test_t1_project_csv(client):
    full, _ = seed(client)
    rows = read_csv(ok(client, "GET", f"/projects/{full}/export?format=csv", CAROL))
    assert len(rows) == 1
    assert rows[0][:3] == [str(full), "Website", CAROL]
    assert rows[0][3].isdigit()
    assert rows[0][4:] == [TRICKY["title"], TRICKY["body"]]


def test_t1_bulk_csv(client):
    full, empty = seed(client)
    rows = read_csv(ok(client, "GET", "/export?format=csv", ALICE))
    by_id = {row[0]: row for row in rows}
    assert len(rows) == 2 and set(by_id) == {str(full), str(empty)}
    assert by_id[str(empty)] == [str(empty), "Empty", DAN, "", "", ""]


def test_t1_json_is_still_the_default(client):
    full, _ = seed(client)
    for suffix in ("", "?format=json"):
        data = ok(client, "GET", f"/projects/{full}/export{suffix}", CAROL).json()
        assert data["records"][0]["title"] == TRICKY["title"]
        assert len(ok(client, "GET", f"/export{suffix}", ALICE).json()["projects"]) == 2
