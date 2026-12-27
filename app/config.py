import os
from datetime import date, datetime
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv()

MAX_FILE_BYTES = 2 * 1024 * 1024
INVITE_DAYS = 7


def env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def today() -> date:
    """The submission date, in the organisation's timezone."""
    return datetime.now(ZoneInfo(env("APP_TIMEZONE", "Asia/Kolkata"))).date()


def ai_enabled() -> bool:
    return all(env(n) for n in ("AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY", "AZURE_OPENAI_DEPLOYMENT"))
