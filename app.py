"""Top-level app module so `uvicorn app:app` works from project root."""
# The project places `main.py` at the repository root, so import the `app` from it.
from main import app

__all__ = ["app"]
