"""Vercel serverless entry point for the FastAPI backend.

Vercel routes /api/* here (see vercel.json); the app and its routes live in
backend/main.py and are shared with local development.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.main import app  # noqa: E402

__all__ = ["app"]
