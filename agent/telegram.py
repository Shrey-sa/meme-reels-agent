"""Telegram bot used as the approval inbox: reel + Post / Skip buttons."""
from __future__ import annotations

import requests

from .settings import env, require

CAPTION_MARK = "━━ CAPTION ━━\n"


def _url(method: str) -> str:
    return f"https://api.telegram.org/bot{require('TELEGRAM_BOT_TOKEN')}/{method}"


def call(method: str, files=None, timeout=60, **params):
    r = requests.post(_url(method), data=params if files else None, json=None if files else params,
                      files=files, timeout=timeout)
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(f"Telegram {method} failed: {data}")
    return data["result"]


def chat_id() -> str:
    return require("TELEGRAM_CHAT_ID")


def send_for_approval(video_path: str, headline: str, link: str, ig_caption: str, thumb_ms: int,
                      ai: bool = False):
    import json

    text = f"🗞 {headline}\n🔗 {link}\n\n{CAPTION_MARK}{ig_caption}"
    if len(text) > 1024:  # Telegram caption limit
        text = text[:1020] + "…"
    keyboard = {"inline_keyboard": [[
        {"text": "✅ Post to Instagram", "callback_data": f"post:{thumb_ms}" + (":ai" if ai else "")},
        {"text": "❌ Skip", "callback_data": "skip"},
    ]]}
    with open(video_path, "rb") as fh:
        return call("sendVideo", files={"video": fh}, timeout=180,
                    chat_id=chat_id(), caption=text, supports_streaming="true",
                    width="1080", height="1920", reply_markup=json.dumps(keyboard))


def send_text(text: str):
    return call("sendMessage", chat_id=chat_id(), text=text[:4000], disable_web_page_preview=True)


def get_updates(offset: int, timeout: int = 0):
    """Long-poll for button presses and messages (timeout in seconds)."""
    r = requests.get(_url("getUpdates"), params={
        "offset": offset, "timeout": timeout,
        "allowed_updates": '["callback_query","message"]'}, timeout=timeout + 15)
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(f"Telegram getUpdates failed: {data}")
    return data["result"]


def download_file(file_id: str, dest: str) -> str:
    info = call("getFile", file_id=file_id)
    url = f"https://api.telegram.org/file/bot{require('TELEGRAM_BOT_TOKEN')}/{info['file_path']}"
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        with open(dest, "wb") as fh:
            for chunk in r.iter_content(1 << 16):
                fh.write(chunk)
    return dest


def extract_caption(message: dict) -> str:
    cap = message.get("caption", "")
    return cap.split(CAPTION_MARK, 1)[1].strip() if CAPTION_MARK in cap else cap.strip()


def mark(message: dict, status: str):
    """Replace the buttons with a status line under the original caption."""
    cap = message.get("caption", "")
    try:
        call("editMessageCaption", chat_id=message["chat"]["id"], message_id=message["message_id"],
             caption=(cap + "\n\n" + status)[:1024], reply_markup={"inline_keyboard": []})
    except RuntimeError as exc:
        print("  ! could not update Telegram message:", exc)


def answer(callback_id: str, text: str = ""):
    try:
        call("answerCallbackQuery", callback_query_id=callback_id, text=text)
    except RuntimeError:
        pass  # callback too old to answer; harmless


def is_owner(update_obj: dict) -> bool:
    chat = (update_obj.get("message") or {}).get("chat") or update_obj.get("chat") or {}
    sender = update_obj.get("from") or {}
    allowed = str(env("TELEGRAM_CHAT_ID", ""))
    return str(chat.get("id")) == allowed or str(sender.get("id")) == allowed
