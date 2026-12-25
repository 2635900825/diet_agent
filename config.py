import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

OLLAMA_URL = os.getenv("DIET_OLLAMA_URL", "http://127.0.0.1:11434/api/chat")
MODEL = os.getenv("DIET_MODEL", "qwen2.5:7b")

CHROMA_PATH = str(BASE_DIR / "chroma_db")
COLLECTION_NAME = "diet_kb"
EMBED_MODEL = os.getenv("DIET_EMBED_MODEL", "bge-m3")

SUMMARY_THRESHOLD = 12
KEEP_RECENT = 6

# 0 = friend-facing clean output; 1 = timing / parsed-query debug output
DEBUG = os.getenv("DIET_AGENT_DEBUG", "0").strip().lower() in ("1", "true", "yes", "on")

# Local-only real-usage logging / feedback for evaluation
LOG_INTERACTIONS = os.getenv("DIET_AGENT_LOG", "1").strip().lower() not in ("0", "false", "no", "off")
LOG_DIR = os.getenv("DIET_AGENT_LOG_DIR", str(BASE_DIR / "logs"))

MEAL_STORE_PATH = os.getenv("DIET_MEAL_STORE_PATH", str(BASE_DIR / "data" / "meal_records.json"))

MEAL_MEMORY_ENABLED = os.getenv("DIET_MEAL_MEMORY", "1").strip().lower() not in ("0", "false", "no", "off")
