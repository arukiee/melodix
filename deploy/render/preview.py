"""Single-process Render preview. Serves the built frontend and FastAPI publicly."""
from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.exceptions import HTTPException
from starlette.responses import PlainTextResponse
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles


class Frontend(StaticFiles):
    async def get_response(self, path, scope):
        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            return await super().get_response("index.html", scope)


def create_preview():
    from main import app as api

    app = Starlette(routes=[Mount("/backend", app=api), Mount("/", app=Frontend(directory="dist", html=True))])

    async def limit_uploads(request, call_next):
        if request.url.path.endswith("/submit-audio") or request.url.path.startswith("/backend/api/v1/import/audio"):
            response = PlainTextResponse("Recording uploads are unavailable on this temporary preview.", status_code=503)
        else:
            response = await call_next(request)
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
        return response

    app.add_middleware(BaseHTTPMiddleware, dispatch=limit_uploads)
    return app
