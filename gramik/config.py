"""Settings. The API key is read from the environment or a local .env file (never commit .env)."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv():
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())


_load_dotenv()

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
# Cost guard for the public app: max Gemini calls per day (unset = no limit). After it, rules only.
LLM_DAILY_LIMIT = int(os.environ["LLM_DAILY_LIMIT"]) if os.environ.get("LLM_DAILY_LIMIT") else None
# Retries on rate limits. The evaluation waits patiently; the live app shouldn't keep a user waiting.
LLM_RETRIES = int(os.environ.get("LLM_RETRIES", "4"))
# Saved Gemini answers. Committed on purpose: the accuracy numbers reproduce offline, with no API key.
LLM_CACHE_FILE = ROOT / "eval" / "llm_cache.json"
