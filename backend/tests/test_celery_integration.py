from fastapi.testclient import TestClient
from main import app
from app.celery_app import celery_app
from app.tasks.maintenance.health_check import health_check

client = TestClient(app)

def test_broker_and_worker_ready():
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json()["services"]["redis"]["status"] == "up"
    workers = celery_app.control.inspect(timeout=3).ping()
    assert workers and all(worker["ok"] == "pong" for worker in workers.values())

def test_maintenance_health_check_task():
    # Dispatch the task asynchronously and wait for the result
    result = health_check.delay()
    # Wait up to 10 seconds for the task to complete
    outcome = result.get(timeout=10)
    assert outcome == {"status": "ok"}
