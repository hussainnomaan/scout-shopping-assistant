"""Vercel entry point: the same FastAPI app, with Postgres persistence and the deployment settings.

Vercel environment variables: DATABASE_URL (Neon), GOOGLE_API_KEY, TAVILY_API_KEY, SCOUT_INVITE_CODE.
The VERCEL variable (set by Vercel) turns on locked settings, in-request runs, and the daily live-search limit.
"""
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shopping_assistant import ShoppingService  # noqa: E402
from webapp import create_app  # noqa: E402

DATABASE_URL = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
if not DATABASE_URL:
    raise RuntimeError("Set DATABASE_URL to a Postgres database (for example Neon from the Vercel Marketplace).")

app = create_app(ShoppingService(database_url=DATABASE_URL))
