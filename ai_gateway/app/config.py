import os
from pathlib import Path


def _int(name: str, default: int, minimum: int = 0, maximum: int = 10**9) -> int:
    try:
        value = int(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        value = default
    return max(minimum, min(maximum, value))


def _float(name: str, default: float, minimum: float = 0.0, maximum: float = 1.0) -> float:
    try:
        value = float(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        value = default
    return max(minimum, min(maximum, value))


def _bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _csv(name: str) -> set[str]:
    return {
        part.strip().lower()
        for part in os.environ.get(name, "").split(",")
        if part.strip()
    }


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("AI_DATA_DIR", "/data"))
SOUL_PATH = Path(os.environ.get("AI_SOUL_PATH", str(BASE_DIR / "SOUL.md")))

LISTEN_HOST = os.environ.get("AI_LISTEN_HOST", "127.0.0.1")
LISTEN_PORT = _int("AI_LISTEN_PORT", 18190, 1, 65535)

SHARED_SECRET = os.environ.get("AI_SHARED_SECRET", "")
AUTH_WINDOW_SECONDS = _int("AI_AUTH_WINDOW_SECONDS", 300, 30, 3600)

UPSTREAM_BASE = os.environ.get("AI_UPSTREAM_BASE", "http://127.0.0.1:18180/v1").rstrip("/")
UPSTREAM_KEY = os.environ.get("AI_UPSTREAM_KEY", "hexzo-panel-local")
UPSTREAM_MODEL = os.environ.get("AI_UPSTREAM_MODEL", "deepseek-v4.1-flash-free")
UPSTREAM_TIMEOUT = _int("AI_UPSTREAM_TIMEOUT", 240, 30, 900)

MAX_STEPS = _int("AI_MAX_STEPS", 150, 1, 150)
SESSION_MAX_BYTES = _int("AI_SESSION_MAX_BYTES", 500 * 1024 * 1024, 1024 * 1024)
USER_MAX_BYTES = _int("AI_USER_MAX_BYTES", 2 * 1024 * 1024 * 1024, 1024 * 1024)
KEEP_MESSAGES_AFTER_COMPACT = _int("AI_KEEP_MESSAGES_AFTER_COMPACT", 24, 4, 400)
COMPACT_TRIGGER_MESSAGES = _int("AI_COMPACT_TRIGGER_MESSAGES", 240, 20, 5000)
CONTEXT_WINDOW = _int("AI_CONTEXT_WINDOW", 128000, 8000, 2000000)
COMPACT_AT = _float("AI_COMPACT_AT", 0.8, 0.5, 0.98)
COMPACT_TRIGGER_TOKENS = max(2000, int(CONTEXT_WINDOW * COMPACT_AT))
CLIENT_TOOL_TIMEOUT = _int("AI_CLIENT_TOOL_TIMEOUT", 300, 10, 900)
QUESTION_REVIEW_SECONDS = _int("AI_QUESTION_REVIEW_SECONDS", 12 * 3600, 60, 7 * 86400)
QUESTION_AUTO_ANSWER_SECONDS = _int("AI_QUESTION_AUTO_ANSWER_SECONDS", 18 * 3600, 120, 7 * 86400)
QUESTION_TIMEOUT = _int("AI_QUESTION_TIMEOUT", QUESTION_AUTO_ANSWER_SECONDS + 120, 60, 7 * 86400)
SHELL_TIMEOUT = _int("AI_SHELL_TIMEOUT", 90, 5, 600)
MAX_OUTPUT_CHARS = _int("AI_MAX_OUTPUT_CHARS", 24000, 1000, 200000)
SKILLS_PROMPT_LIMIT = _int("AI_SKILLS_PROMPT_LIMIT", 24000, 2000, 120000)

SANDBOX_URL = os.environ.get("AI_SANDBOX_URL", "http://sandbox-runner:18195").rstrip("/")
SANDBOX_SECRET = os.environ.get("AI_SANDBOX_SECRET", "") or SHARED_SECRET
SANDBOX_TIMEOUT = _int("AI_SANDBOX_TIMEOUT", 90, 5, 300)
ENABLE_SANDBOX = _bool("AI_ENABLE_SANDBOX", True)

CHROME_URL = os.environ.get("AI_CHROME_URL", "http://127.0.0.1:19222").rstrip("/")
CHROME_TIMEOUT = _int("AI_CHROME_TIMEOUT", 30, 5, 120)
BROWSER_READ_LIMIT = _int("AI_BROWSER_READ_LIMIT", 20000, 1000, 200000)
CHROME_USER_AGENT = os.environ.get(
    "AI_CHROME_USER_AGENT",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
).strip()
CHROME_ACCEPT_LANGUAGE = os.environ.get("AI_CHROME_ACCEPT_LANGUAGE", "en-US,en;q=0.9").strip()
CHROME_VIEWPORT_WIDTH = _int("AI_CHROME_VIEWPORT_WIDTH", 1440, 800, 3840)
CHROME_VIEWPORT_HEIGHT = _int("AI_CHROME_VIEWPORT_HEIGHT", 900, 600, 2160)
CHROME_SEARCH_URL = os.environ.get("AI_CHROME_SEARCH_URL", "https://html.duckduckgo.com/html/?q={query}")
CHROME_SEARCH_FALLBACK_URL = os.environ.get("AI_CHROME_SEARCH_FALLBACK_URL", "https://www.bing.com/search?q={query}&setlang=en&cc=US")

ENABLE_SHELL = _bool("AI_ENABLE_SHELL", True)
ENABLE_BROWSER = _bool("AI_ENABLE_BROWSER", True)
ENABLE_SERVER_SECURITY = _bool("AI_ENABLE_SERVER_SECURITY", True)

PTERO_VOLUMES_DIR = Path(os.environ.get("AI_PTERO_VOLUMES_DIR", "/ptero-volumes"))
DOCKER_SOCKET = os.environ.get("AI_DOCKER_SOCKET", "/var/run/docker.sock")

PANEL_URL = os.environ.get("AI_PANEL_URL", "https://127.0.0.1").rstrip("/")
PANEL_HOST = os.environ.get("AI_PANEL_HOST", "saria.my.id").strip()

BROWSER_ALLOW_PRIVATE = _bool("AI_BROWSER_ALLOW_PRIVATE", False)
BROWSER_ALLOWED_HOSTS = _csv("AI_BROWSER_ALLOWED_HOSTS")
if PANEL_HOST:
    BROWSER_ALLOWED_HOSTS.add(PANEL_HOST.lower())

SYSTEM_EXTRA = os.environ.get("AI_SYSTEM_EXTRA", "").strip()
REASONING_EFFORT = os.environ.get("AI_REASONING_EFFORT", "high").strip()


def soul_text() -> str:
    try:
        return SOUL_PATH.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "You are HexAI, a direct, competent agent embedded in a Pterodactyl panel."
