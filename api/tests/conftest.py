import os
import sys
from pathlib import Path

# Make `src` importable as a package without installing
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Set required env BEFORE any test imports config
os.environ.setdefault("JELLYFIN_URL", "http://jellyfin.test")
os.environ.setdefault("JELLYFIN_API_KEY", "test-key")
os.environ.setdefault("JELLYFIN_USER_ID", "user-1")
os.environ.setdefault("LLM_BASE_URL", "http://llm.test/v1")
os.environ.setdefault("LLM_MODEL", "test-model")
os.environ.setdefault("DB_PATH", "/tmp/ai-picks-test.db")
