"""Reads settings from environment variables (.env file).

Secrets such as GEMINI_API_KEY are read ONLY here. Never print or return them.
"""
import os

from dotenv import load_dotenv

# Loads backend/.env if it exists (run commands from the backend folder).
load_dotenv()

DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./foodbridge.db")
GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
APP_ENV: str = os.getenv("APP_ENV", "development")

# Comma separated list -> Python list (used for CORS in main.py)
_cors_raw: str = os.getenv(
    "CORS_ORIGINS", "http://localhost:8501,http://127.0.0.1:8501"
)
CORS_ORIGINS: list[str] = [o.strip() for o in _cors_raw.split(",") if o.strip()]
