"""Environment-driven configuration for the analytics backend."""
from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

# Repository root: this file lives in <root>/backend/config.py
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"


def _read_dotenv(path: Path) -> dict[str, str]:
    """Parse simple KEY=VALUE lines. Comments, blanks and quotes are handled."""
    values: dict[str, str] = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return values
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export ") :].lstrip()
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        if key:
            values[key] = value
    return values


def _load_dotenv_files(*paths: Path) -> None:
    """Load .env files in order; later files override earlier ones.

    Real environment variables always win, so deployments can configure the
    app without editing files. Values are never logged.
    """
    existing = set(os.environ)
    values: dict[str, str] = {}
    for path in paths:
        values.update(_read_dotenv(path))
    for key, value in values.items():
        if key not in existing:
            os.environ[key] = value


# .env holds shared settings; .env.local holds machine-specific overrides
# (e.g. point local development back at llama.cpp while Vercel uses Groq).
_load_dotenv_files(PROJECT_ROOT / ".env", PROJECT_ROOT / ".env.local")
# Vercel functions run with a read-only project directory; only /tmp is writable.
_ON_VERCEL = bool(os.getenv("VERCEL"))


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


def _path(name: str, default: Path) -> Path:
    """Resolve *name* from the environment, relative to the project root."""
    value = os.getenv(name)
    path = Path(value) if value else default
    return path if path.is_absolute() else PROJECT_ROOT / path


def _bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


# llama.cpp accepts sampling extensions (top_k, repeat_penalty) that hosted
# OpenAI-compatible APIs reject, so only send them to a local endpoint by
# default. Override with LLM_SEND_SAMPLING_EXTRAS=1/0.
_LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://127.0.0.1:9931/v1")
_LOCAL_LLM = any(
    host in _LLM_BASE_URL for host in ("127.0.0.1", "localhost", "0.0.0.0", "::1")
)


def _runtime_dir(name: str) -> Path:
    """Writable directory for runtime data (ephemeral /tmp on Vercel)."""
    base = Path(tempfile.gettempdir()) / "ai-analytics" if _ON_VERCEL else DATA_DIR
    return base / name


@dataclass(frozen=True)
class Settings:
    llm_base_url: str = _LLM_BASE_URL
    llm_model: str = os.getenv(
        "LLM_MODEL", "LiquidAI/LFM3-1.7B-GGUF:Q4_K_M"
    )
    llm_api_key: str = os.getenv("LLM_API_KEY", "not-needed")
    llm_temperature: float = _float("LLM_TEMPERATURE", 0.1)
    llm_top_k: int = _int("LLM_TOP_K", 50)
    llm_repeat_penalty: float = _float("LLM_REPEAT_PENALTY", 1.1)
    llm_max_tokens: int = _int("LLM_MAX_TOKENS", 2048)
    llm_send_sampling_extras: bool = _bool("LLM_SEND_SAMPLING_EXTRAS", _LOCAL_LLM)
    max_tool_steps: int = _int("MAX_TOOL_STEPS", 20)

    db_path: Path = _path("DB_PATH", DATA_DIR / "database.db")
    sql_timeout_ms: int = _int("SQL_TIMEOUT_MS", 1000)
    # Rows returned to the model verbatim. Aggregated results are small, and a
    # truncated preview makes a small model re-run the same query to "see the
    # rest". Raw dumps stay capped.
    sql_preview_rows: int = _int("SQL_PREVIEW_ROWS", 50)
    result_store_size: int = _int("RESULT_STORE_SIZE", 20)
    result_store_dir: Path = _path("RESULT_STORE_DIR", _runtime_dir("results"))
    conversation_store_dir: Path = _path(
        "CONVERSATION_STORE_DIR", _runtime_dir("conversations")
    )
    chart_store_dir: Path = _path("CHART_STORE_DIR", _runtime_dir("charts"))


settings = Settings()
