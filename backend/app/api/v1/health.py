import time
import httpx
from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.core.database import get_db
from app.config.minio import MinIOSettings
from app.storage.minio_service import minio_service
from app.core.config import settings

router = APIRouter(prefix="/health", tags=["Health"])

@router.get("/live")
def liveness_probe():
    """Fast container liveness probe."""
    return {"status": "ok", "timestamp": time.time()}

@router.get("/ready")
def readiness_probe(response: Response, db: Session = Depends(get_db)):
    """Deep readiness probe checking database, redis, and AI dependencies."""
    services = {}
    overall_status = "healthy"

    # 1. PostgreSQL Check
    try:
        t0 = time.time()
        db.execute(text("SELECT practice_session_id, audio_object_name, audio_sha256 FROM assignment_submissions LIMIT 0"))
        db.execute(text("SELECT evidence, result FROM course_song_takes LIMIT 0"))
        db_latency = round((time.time() - t0) * 1000, 2)
        services["postgresql"] = {"status": "up", "latency_ms": db_latency}
    except Exception:
        services["postgresql"] = {"status": "down", "error": "Check DATABASE_URL and run alembic upgrade head"}
        overall_status = "unhealthy"

    if MinIOSettings().required:
        try:
            ready = minio_service is not None and minio_service.is_private()
        except Exception:
            ready = False
        services["minio"] = {"status": "up"} if ready else {
            "status": "down", "error": "Check MinIO endpoint, private bucket policy and credentials, then restart the API"
        }
        if not ready:
            overall_status = "unhealthy"

    # 2. Redis Check
    try:
        t0 = time.time()
        import redis
        with redis.Redis.from_url(settings.REDIS_URL, socket_timeout=1.0, socket_connect_timeout=1.0) as r:
            r.ping()
        redis_latency = round((time.time() - t0) * 1000, 2)
        services["redis"] = {"status": "up", "latency_ms": redis_latency}
    except Exception:
        services["redis"] = {"status": "degraded"}

    # 3. Ollama AI Check
    try:
        t0 = time.time()
        with httpx.Client(timeout=1.5, trust_env=False) as client:
            resp = client.get(f"{settings.OLLAMA_HOST}/api/tags")
            ollama_latency = round((time.time() - t0) * 1000, 2)
            services["ollama"] = {"status": "up" if resp.status_code == 200 else "degraded", "latency_ms": ollama_latency}
    except Exception:
        services["ollama"] = {"status": "degraded"}

    if overall_status == "unhealthy":
        response.status_code = 503
    return {
        "status": overall_status,
        "environment": settings.ENVIRONMENT,
        "version": settings.VERSION,
        "services": services,
        "timestamp": time.time()
    }
