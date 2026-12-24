"""Single-process Render preview. The password gate covers both static files and FastAPI."""
import os
import secrets

from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.exceptions import HTTPException
from starlette.responses import HTMLResponse, RedirectResponse, PlainTextResponse
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles

COOKIE = "__Host-melodix-preview"
FORM = """<!doctype html><html lang="en"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Melodix private preview</title><main><h1>Melodix private preview</h1>
<form method="post" action="/unlock"><label>Preview password
<input type="password" name="password" required autocomplete="current-password"></label>
<button>Open preview</button></form></main></html>"""


class Frontend(StaticFiles):
    async def get_response(self, path, scope):
        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            return await super().get_response("index.html", scope)


def create_preview():
    password = os.environ["PREVIEW_PASSWORD"].encode()
    if len(password) < 32:
        raise RuntimeError("Set a generated preview password")
    from main import app as api

    # A restart invalidates all preview sessions. Keep a single worker.
    session = secrets.token_urlsafe(48).encode()
    app = Starlette(routes=[Mount("/backend", app=api), Mount("/", app=Frontend(directory="dist", html=True))])

    async def gate(request, call_next):
        if request.url.path == "/unlock" and request.method == "POST":
            form = await request.form()
            supplied = form.get("password")
            if isinstance(supplied, str) and secrets.compare_digest(supplied.encode(), password):
                response = RedirectResponse("/", status_code=303)
                response.set_cookie(COOKIE, session.decode(), max_age=28800, secure=True,
                                    httponly=True, samesite="strict", path="/")
            else:
                response = HTMLResponse(FORM + "<p>Incorrect password.</p>", status_code=401)
        elif not secrets.compare_digest(request.cookies.get(COOKIE, "").encode(), session):
            response = HTMLResponse(FORM, status_code=401)
        elif request.url.path.endswith("/submit-audio") or request.url.path.startswith("/backend/api/v1/import/audio"):
            response = PlainTextResponse("Recording uploads are unavailable on this temporary preview.", status_code=503)
        else:
            response = await call_next(request)
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
        return response

    app.add_middleware(BaseHTTPMiddleware, dispatch=gate)
    return app
