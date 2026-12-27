"""Environment-based runtime configuration. Never hardcodes or logs secrets."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env", override=False)


def llm_provider() -> str:
    return (os.getenv("LLM_PROVIDER") or "gemini").strip().lower()


def llm_fallback_provider() -> str:
    return (os.getenv("LLM_FALLBACK_PROVIDER") or "").strip().lower()


def gemini_api_key() -> str:
    return (os.getenv("GEMINI_API_KEY") or "").strip()


def gemini_model() -> str:
    return (os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip()


def groq_api_key() -> str:
    return (os.getenv("GROQ_API_KEY") or "").strip()


def groq_model() -> str:
    return (os.getenv("GROQ_MODEL") or "llama-3.3-70b-versatile").strip()


def session_ttl_seconds() -> int:
    try:
        return max(300, int(os.getenv("SESSION_TTL_SECONDS", str(7 * 86400))))
    except ValueError:
        return 7 * 86400


def eval_token_ttl_seconds() -> int:
    try:
        return max(300, int(os.getenv("EVAL_TOKEN_TTL_SECONDS", "86400")))
    except ValueError:
        return 86400


def cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", "")
    return [o.strip() for o in raw.split(",") if o.strip()]


def config_status() -> dict:
    return {
        "primary_provider": llm_provider(),
        "fallback_provider": llm_fallback_provider() or None,
        "gemini_configured": bool(gemini_api_key()),
        "gemini_model": gemini_model(),
        "groq_configured": bool(groq_api_key()),
        "groq_model": groq_model(),
    }
