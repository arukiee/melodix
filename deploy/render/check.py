"""Run against a disposable, seeded database with a local production build in ./dist."""
import os
import secrets
from uuid import uuid4

from starlette.testclient import TestClient
from preview import create_preview

if os.environ.get("DATABASE_URL") != "sqlite:////tmp/mx-pair/render-check.db":
    raise SystemExit("Use the isolated preview test database")
os.environ["PREVIEW_PASSWORD"] = secrets.token_urlsafe(40)
app = create_preview()
with TestClient(app, base_url="https://preview.test") as c:
    for path in ["/", "/course", "/favicon.svg", "/backend/docs", "/backend/health/live"]:
        assert c.get(path).status_code == 401
    assert c.post("/backend/auth/register", json={}).status_code == 401
    assert c.post("/unlock", data={"password": "wrong"}).status_code == 401
    response = c.post("/unlock", data={"password": os.environ["PREVIEW_PASSWORD"]}, follow_redirects=False)
    assert response.status_code == 303
    assert all(part in response.headers["set-cookie"].lower() for part in ("httponly", "secure", "samesite=strict"))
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
    c.cookies.clear()
    assert c.get("/backend/users/me", headers={"Authorization": "Bearer " + token}).status_code == 401
print("Private preview gate, routing, registration, login, 25 units and upload exclusions passed")
