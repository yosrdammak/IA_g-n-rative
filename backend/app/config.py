"""Shared configuration for the API, CLI and migrations."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./smartcampus.db")
JWT_SECRET = os.getenv("JWT_SECRET", "local-dev-only-change-this-secret")
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "").strip()
CORS_ORIGINS = [
    value.strip()
    for value in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174",
    ).split(",")
    if value.strip()
]

ORIENTATION_MAX_RECOMMENDATIONS = int(os.getenv("ORIENTATION_MAX_RECOMMENDATIONS", "3"))
if not 1 <= ORIENTATION_MAX_RECOMMENDATIONS <= 10:
    raise ValueError("ORIENTATION_MAX_RECOMMENDATIONS doit être compris entre 1 et 10.")
