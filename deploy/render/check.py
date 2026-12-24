"""Run against a disposable, seeded database with a local production build in ./dist."""
import os
import secrets
from uuid import uuid4

from starlette.testclient import TestClient
from preview import create_preview

if os.environ.get("DATABASE_URL") != "sqlite:////tmp/mx-pair/render-check.db":
    raise SystemExit("Use the isolated preview test database")
app = create_preview()
with TestClient(app, base_url="https://preview.test") as c:
    assert 'id="root"' in c.get("/course").text
    assert c.get("/favicon.svg").status_code == 200
    assert c.get("/backend/health/live").json()["status"] == "ok"
    assert c.get("/backend/users/me").status_code == 401
    email, password = f"{uuid4()}@example.com", secrets.token_urlsafe(24)
    assert c.post("/backend/auth/register", json=dict(email=email, password=password, full_name="Preview Test")).status_code == 200
    token = c.post("/backend/auth/login", data=dict(username=email, password=password)).json()["access_token"]
    course = c.get("/backend/api/v1/course", headers={"Authorization": "Bearer " + token})
    assert len(course.json()["modules"][0]["units"]) == 25
    assert c.post("/backend/api/v1/import/audio").status_code == 503
    assert c.post("/backend/students/me/assignments/test/submit-audio").status_code == 503
print("Public preview routing, registration, login, 25 units and upload exclusions passed")
