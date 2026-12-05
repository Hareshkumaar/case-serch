import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BASE_DIR.parent

# Load .env from project root or backend folder
load_dotenv(ROOT_DIR / ".env")
load_dotenv(BASE_DIR / ".env")

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
XAI_API_KEY = os.getenv("XAI_API_KEY", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "").strip()

GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip()
XAI_MODEL = os.getenv("XAI_MODEL", "grok-3-mini").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite-preview").strip()
GEMINI_THINKING_BUDGET = int(os.getenv("GEMINI_THINKING_BUDGET", "0").strip() or "0")

DB_PATH = os.getenv(
    "DB_PATH",
    "/tmp/casescreen.db" if os.getenv("VERCEL") else str(BASE_DIR / "casescreen.db"),
)

# EDIT HERE: Trusted Pakistani legal sources for judgment lookup
TRUSTED_JUDGMENT_DOMAINS = [
    "supremecourt.gov.pk",
    "lhc.gov.pk",
    "ihc.gov.pk",
    "shc.gov.pk",
    "peshawarhighcourt.gov.pk",
    "bhc.gov.pk",
]

TRUSTED_DOMAINS = [
    *TRUSTED_JUDGMENT_DOMAINS,
    "pakistancode.gov.pk",
]
