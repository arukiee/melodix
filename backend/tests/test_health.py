from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def test_health_check():
    response = client.get("/health/live")
    assert response.status_code == 200
    data = response.json()
    assert "status" in data
    # Database will be 'disconnected' or 'degraded' if docker isn't running
    assert data["status"] in ["ok", "degraded"]


def test_production_origin(monkeypatch):
    import pytest
    from pydantic import HttpUrl
    from app.factory import create_app, settings

    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    for invalid in (None, HttpUrl("https://example.test/login")):
        monkeypatch.setattr(settings, "FRONTEND_ORIGIN", invalid)
        with pytest.raises(ValueError, match="FRONTEND_ORIGIN"):
            create_app()
    monkeypatch.setattr(settings, "FRONTEND_ORIGIN", HttpUrl("https://example.test"))
    production = TestClient(create_app())
    for origin, code in [("https://example.test", 200), ("https://other.test", 400)]:
        response = production.options("/health/live", headers={
            "Origin": origin, "Access-Control-Request-Method": "GET",
        })
        assert response.status_code == code
        assert response.headers.get("access-control-allow-origin") == (origin if code == 200 else None)


def test_ready_requires_migrated_db_and_required_storage(monkeypatch):
    from app.api.v1 import health
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import Session

    monkeypatch.setattr(health.settings, "REDIS_URL", "redis://127.0.0.1:1")
    monkeypatch.setattr(health.settings, "OLLAMA_HOST", "http://127.0.0.1:1")
    monkeypatch.setenv("MINIO_REQUIRED", "true")
    monkeypatch.setattr(health, "minio_service", None)
    assert client.get("/health/live").is_success
    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["services"]["minio"]["status"] == "down"
    monkeypatch.setenv("MINIO_REQUIRED", "false")
    assert client.get("/health/ready").is_success
    with Session(create_engine("sqlite://", connect_args={"check_same_thread": False})) as empty:
        monkeypatch.setitem(app.dependency_overrides, health.get_db, lambda: empty)
        response = client.get("/health/ready")
        assert response.status_code == 503
        assert "alembic upgrade head" in response.text
        empty.execute(text("CREATE TABLE assignment_submissions (practice_session_id TEXT, audio_object_name TEXT, audio_sha256 TEXT)"))
        assert client.get("/health/ready").status_code == 503
        empty.execute(text("CREATE TABLE course_song_takes (evidence JSON, result JSON)"))
        assert client.get("/health/ready").status_code == 200
