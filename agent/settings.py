"""Loads config.py plus secrets from the environment (and an optional .env)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config  # noqa: E402  (user-editable file at repo root)


def _load_dotenv() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()


def env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    return value if value not in (None, "") else default


def require(name: str) -> str:
    value = env(name)
    if not value:
        raise SystemExit(f"Missing required setting: {name}. See README.md.")
    return value


IG_HANDLE = env("IG_HANDLE", config.IG_HANDLE)
ANTHROPIC_MODEL = env("ANTHROPIC_MODEL", config.ANTHROPIC_MODEL)
GRAPH_API_VERSION = env("GRAPH_API_VERSION", config.GRAPH_API_VERSION)

STATE_FILE = ROOT / "state" / "state.json"
OUT_DIR = ROOT / "out"
FONTS_DIR = ROOT / "assets" / "fonts"
MUSIC_DIR = ROOT / "assets" / "music"
