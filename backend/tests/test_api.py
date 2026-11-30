import io
import time
import zipfile

from conftest import FakeClient, es729_payload, tool_response
from fastapi.testclient import TestClient

from app import jobs
from app.main import app


def _login(c, email="ta@bu.edu", pw="pw1"):
    r = c.post("/api/login", json={"email": email, "password": pw})
    assert r.status_code == 200


def _wait(c, run_id, timeout=10):
    t0 = time.time()
    while time.time() - t0 < timeout:
        run = c.get(f"/api/runs/{run_id}").json()
        if run["status"] == "graded":
            return run
        time.sleep(0.1)
    raise AssertionError("grading did not finish")


def test_requires_login():
    with TestClient(app) as c:
        assert c.get("/api/runs").status_code == 401
        assert c.post("/api/login", json={"email": "ta@bu.edu", "password": "nope"}).status_code == 401


def test_full_flow(export_zip):
    def behaviour(kw):
        memo = kw["messages"][0]["content"].split("<memo>")[1]
        first = "Lily" if "usability" in memo else "Raj"
        return tool_response(es729_payload(memo.strip(), first=first))

    jobs.set_client_factory(lambda: FakeClient(behaviour))
    try:
        with TestClient(app) as c:
            _login(c)
            with open(export_zip, "rb") as fh:
                r = c.post("/api/runs", data={"profile_id": "es729-email-memo", "assignment_name": "AI memo",
                                              "section": "B2", "due": "2026-09-14 12:00",
                                              "entities": "Claude,Gemini"},
                           files={"submissions": ("export.zip", fh, "application/zip")})
            assert r.status_code == 200, r.text
            run = r.json()
            assert len(run["submissions"]) == 2

            # another user cannot see it
            with TestClient(app) as c2:
                _login(c2, "prof@bu.edu", "pw2")
                assert c2.get(f"/api/runs/{run['id']}").status_code == 404

            assert c.post(f"/api/runs/{run['id']}/grade", json={}).json()["queued"] == 2
            run = _wait(c, run["id"])
            by = {s["full_name"]: s for s in run["submissions"]}
            assert by["Chen, Lily"]["overall"] == "High Pass"
            assert by["Patel, Raj"]["overall"] == "Resubmit"

            # export refuses until something is approved
            assert c.get(f"/api/runs/{run['id']}/export.zip").status_code == 409

            sid = by["Chen, Lily"]["id"]
            r = c.patch(f"/api/submissions/{sid}", json={"marks": {"evidence": "Good", "writing_style": "Good"}})
            assert r.json()["overall"] == "Pass" and r.json()["edited"]
            c.patch(f"/api/submissions/{sid}", json={"approved": True, "feedback": "Lily, very good."})

            z = zipfile.ZipFile(io.BytesIO(c.get(f"/api/runs/{run['id']}/export.zip").content))
            names = z.namelist()
            assert "feedback/Chen, Lily.docx" in names and "master_sheet_paste.csv" in names
            assert "Patel" not in "".join(names)  # unapproved students are not exported
            assert "Lily, very good." in z.read("grades.csv").decode()

            assert c.get(f"/api/submissions/{sid}/feedback.docx").status_code == 200
            assert c.delete(f"/api/runs/{run['id']}").status_code == 200
    finally:
        jobs.set_client_factory(None)


def test_grade_without_key_is_refused(export_zip):
    with TestClient(app) as c:
        _login(c)
        with open(export_zip, "rb") as fh:
            run = c.post("/api/runs", data={"profile_id": "es729-email-memo"},
                         files={"submissions": ("export.zip", fh, "application/zip")}).json()
        r = c.post(f"/api/runs/{run['id']}/grade", json={})
        assert r.status_code == 409
