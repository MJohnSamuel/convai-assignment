"""Central configuration, read from environment variables / .env.

Owner: Member 4 (platform). Every setting has a safe default so the app
runs without any configuration in rules-only mode.
"""
from __future__ import annotations

import datetime as dt
import os
from pathlib import Path

try:  # optional dependency; the app still runs without it
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # pragma: no cover
    pass

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("HARVEST_DATA_DIR", ROOT_DIR / "data"))
DB_PATH = Path(os.getenv("HARVEST_DB_PATH", ROOT_DIR / "harvest_sessions.db"))
LOG_DIR = Path(os.getenv("HARVEST_LOG_DIR", ROOT_DIR / "logs"))

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
GROQ_FALLBACK_MODEL = os.getenv("GROQ_FALLBACK_MODEL", "openai/gpt-oss-120b")
GROQ_TIMEOUT_S = float(os.getenv("GROQ_TIMEOUT_S", "20"))

# rules | llm | hybrid. Default: hybrid when a key is present, otherwise rules.
NLU_MODE = os.getenv("NLU_MODE", "hybrid" if GROQ_API_KEY else "rules").lower()

MAX_INPUT_CHARS = int(os.getenv("HARVEST_MAX_INPUT_CHARS", "500"))
MAX_PLAN_DAYS = int(os.getenv("HARVEST_MAX_PLAN_DAYS", "60"))


def today() -> dt.date:
    """Reference 'today'. Set HARVEST_TODAY=YYYY-MM-DD for reproducible runs."""
    fixed = os.getenv("HARVEST_TODAY")
    if fixed:
        return dt.date.fromisoformat(fixed)
    return dt.date.today()
