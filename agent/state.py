"""Tiny JSON state file so the agent doesn't repeat stories or jokes."""
from __future__ import annotations

import json

from .settings import STATE_FILE

DEFAULT = {
    "used_links": [],      # story URLs already turned into memes
    "recent_memes": [],    # last jokes, so the AI doesn't repeat itself
    "category_index": 0,   # round-robin pointer into config.CATEGORIES
    "tg_offset": 0,        # last processed Telegram update + 1
}


def load() -> dict:
    if STATE_FILE.exists():
        try:
            data = json.loads(STATE_FILE.read_text())
            return {**DEFAULT, **data}
        except json.JSONDecodeError:
            pass
    return json.loads(json.dumps(DEFAULT))


def save(state: dict) -> None:
    state["used_links"] = state["used_links"][-400:]
    state["recent_memes"] = state["recent_memes"][-25:]
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n")
