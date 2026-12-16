"""Serve the built storefront and the API on one origin inside Docker."""

from fastapi.staticfiles import StaticFiles

from .src.app import create_app
from .src.settings import PROJECT_ROOT

app = create_app()
app.mount("/", StaticFiles(directory=PROJECT_ROOT / "frontend" / "dist", html=True), name="storefront")
