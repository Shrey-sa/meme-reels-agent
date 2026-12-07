"""
Command line entry point.

  python -m agent generate      make one reel and send it to Telegram for approval
  python -m agent approvals     handle Post/Skip button presses (and /new requests)
  python -m agent daemon        run forever on an always-on machine (instant approvals)
  python -m agent demo          render sample reels locally, no API keys needed
  python -m agent check         test all your credentials
  python -m agent telegram-id   show the chat id to use for TELEGRAM_CHAT_ID
"""
from __future__ import annotations

import argparse
import tempfile
import time
import traceback
from datetime import datetime, timezone

import config

from . import state as state_mod
from .settings import OUT_DIR, env


# ---------------------------------------------------------------------------
def generate(send: bool = True, category: str | None = None, style: str | None = None) -> bool:
    import random

    from . import telegram, trends
    from .news import fetch_category
    from .render import render_reel
    from .story import render_story
    from .writer import build_caption, summary_line, write_meme, write_story

    if not style:
        mix = dict(getattr(config, "STYLE_MIX", {"cartoon": 0.8, "text": 0.2}))
        style = random.choices(list(mix), weights=list(mix.values()))[0]
    if style == "story":
        style = "cartoon"
    if style == "ai_real":
        from . import gemini
        if not gemini.available():
            print("  (no Google Cloud project or GEMINI_API_KEY set, using cartoon style instead)")
            style = "cartoon"
    print(f"style: {style}")
    trending = trends.signals()

    st = state_mod.load()
    cats = list(config.CATEGORIES)
    if category:
        order = [(None, category)]
    else:  # positions in the rotation, starting where we left off
        order, seen = [], set()
        for i in range(len(cats)):
            pos = (st["category_index"] + i) % len(cats)
            if cats[pos] not in seen:
                seen.add(cats[pos])
                order.append((pos, cats[pos]))

    for pos, cat in order:
        print(f"[{cat}] fetching news…")
        stories = fetch_category(cat, set(st["used_links"]))
        print(f"  {len(stories)} usable stories")
        if not stories:
            continue
        if style == "text":
            result = write_meme(stories[:20], st["recent_memes"], trending)
        else:
            result = write_story(stories[:20], st["recent_memes"], trending, real=(style == "ai_real"))
        if not result:
            continue
        meme, story = result

        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        out = OUT_DIR / f"reel_{stamp}_{cat}.mp4"
        print("  rendering…")
        note = ""
        if style == "ai_real":
            from .realstory import render_real
            try:
                info = render_real(meme, out)
                note = f"\n🤖 AI actors · cost ~${info['cost']:.2f}"
            except Exception as exc:
                traceback.print_exc()
                print("  ! AI video failed, making the cartoon version instead")
                info = render_story(meme, out)
                note = f"\n⚠️ AI video failed ({str(exc)[:120]}), cartoon version instead"
        elif style == "cartoon":
            info = render_story(meme, out)
        else:
            info = render_reel(meme, out)
        caption = build_caption(meme)
        print(f"  rendered {out.name} ({info['duration']:.1f}s)")

        caption_note = note
        if style == "cartoon" and not info.get("voiced") and config.VOICEOVER:
            caption_note += "\n⚠️ voiceover failed this time (music only)"
        if send:
            telegram.send_for_approval(str(out), story.title + caption_note, story.link, caption,
                                       info["thumb_offset_ms"], ai=bool(info.get("ai")))
            print("  sent to Telegram for approval")
        else:
            print("\n--- caption ---\n" + caption)

        st["used_links"].append(story.link)
        st["recent_memes"].append(summary_line(meme))
        if pos is not None:
            st["category_index"] = (pos + 1) % len(cats)
        state_mod.save(st)
        return True

    print("No suitable story found this run.")
    return False


# ---------------------------------------------------------------------------
HELP = ("👋 Meme reels agent here.\n"
        "• I'll send each new reel with ✅ Post / ❌ Skip buttons.\n"
        "• Send /new to get an extra reel right now (/new real, /new cartoon or /new text to choose the style).")


def process_updates(timeout: int = 0) -> int:
    """Handle button presses. Returns number of updates processed."""
    from . import instagram, telegram

    st = state_mod.load()
    updates = telegram.get_updates(st["tg_offset"], timeout)
    if not updates:
        return 0
    # Confirm the whole batch with Telegram first, so a crash can never
    # replay a "Post" press and double-post a reel.
    st["tg_offset"] = updates[-1]["update_id"] + 1
    telegram.get_updates(st["tg_offset"], 0)
    state_mod.save(st)

    for u in updates:
        cq = u.get("callback_query")
        msg = u.get("message")
        if cq:
            if not telegram.is_owner(cq):
                telegram.answer(cq["id"], "Not allowed")
                continue
            m = cq.get("message") or {}
            data = cq.get("data", "")
            if data == "skip":
                telegram.answer(cq["id"], "Skipped")
                telegram.mark(m, "❌ Skipped")
            elif data.startswith("post"):
                telegram.answer(cq["id"], "Posting to Instagram…")
                telegram.mark(m, "⏳ Posting to Instagram…")
                try:
                    parts = data.split(":")
                    thumb = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
                    ai_label = "ai" in parts[2:]
                    media = m.get("video") or m.get("document") or {}
                    with tempfile.TemporaryDirectory() as tmp:
                        path = telegram.download_file(media["file_id"], f"{tmp}/reel.mp4")
                        res = instagram.publish_reel(path, telegram.extract_caption(m), thumb, ai_label)
                    telegram.mark(m, f"✅ Posted! {res.get('permalink', '')}".strip())
                    print("  posted:", res)
                except Exception as exc:
                    traceback.print_exc()
                    telegram.mark(m, f"⚠️ Posting failed: {str(exc)[:300]}\nSend /new for a fresh reel.")
        elif msg and telegram.is_owner(msg):
            text = (msg.get("text") or "").strip().lower()
            if text.startswith("/new"):
                style = ("text" if "text" in text else "ai_real" if "real" in text or "ai" in text.split()
                         else "cartoon" if "cartoon" in text or "story" in text else None)
                telegram.send_text("🎬 Making a fresh reel, give me a minute…")
                if not generate(send=True, style=style):
                    telegram.send_text("Couldn't find a good story right now. Try again later.")
            elif text.startswith("/start") or text.startswith("/help"):
                telegram.send_text(HELP)
    return len(updates)


# ---------------------------------------------------------------------------
def daemon():
    from . import telegram

    per_day = int(env("REELS_PER_DAY", "6"))
    interval = 24 * 3600 / per_day
    next_gen = time.time()
    print(f"Daemon running: {per_day} reels/day, approvals handled instantly. Ctrl+C to stop.")
    while True:
        try:
            if time.time() >= next_gen:
                next_gen = time.time() + interval
                generate(send=True)
            process_updates(timeout=50)
        except KeyboardInterrupt:
            raise
        except Exception as exc:
            traceback.print_exc()
            try:
                telegram.send_text(f"⚠️ Agent error: {exc}")
            except Exception:
                pass
            time.sleep(30)


# ---------------------------------------------------------------------------
DEMOS = [
    {"format": "setup_punchline", "theme": "viral", "label": "ब्रेकिंग:",
     "setup": "शादी के सीज़न में सोने के दाम फिर से रिकॉर्ड ऊँचाई पर",
     "punchline": "मेरा शगुन का लिफ़ाफ़ा: ₹101 ही रहेगा", "source": "Demo News"},
    {"format": "versus", "theme": "cricket", "setup": "मैच आखिरी ओवर तक पहुँचा, मैं:",
     "versus_no": "आराम से सोफ़े पर बैठकर मैच देखना",
     "versus_yes": "खड़े होकर हर गेंद पर भगवान को याद करना", "source": "Demo News"},
    {"format": "expectation_reality", "theme": "bollywood",
     "expectation": "₹500 करोड़ के बजट वाली फ़िल्म का ट्रेलर",
     "reality": "VFX देखकर मेरा फ़ोन भी शरमा गया", "source": "Demo News"},
    {"format": "chat", "theme": "desh",
     "setup": "जब UPI सर्वर डाउन हो और मम्मी से बात हो",
     "chat": [{"from": "me", "text": "मम्मी, पेमेंट ही नहीं हो रहा"},
              {"from": "them", "text": "तो कैश ले जा, इतना भी क्या"},
              {"from": "me", "text": "कैश? वो क्या होता है?"}],
     "source": "Demo News"},
]


DEMO_STORY = {
    "hook": "जब भाई ने कहा 'आज तो पक्का जीतेंगे'",
    "theme": "cricket", "mood": "celebration", "source": "Demo",
    "cast": [{"id": "A", "archetype": "dost", "label": "भाई"},
             {"id": "B", "archetype": "mummy", "label": "मम्मी"},
             {"id": "C", "archetype": "anchor", "label": "Anchor"}],
    "scenes": [
        {"setting": "news_studio", "on_screen": ["C"], "speaker": "C", "voice_lang": "en",
         "line": "Breaking news! India needs just six runs from the last over!",
         "expressions": [{"id": "C", "expression": "shocked"}], "sticker": "🔥", "sfx": "ding"},
        {"setting": "home", "on_screen": ["A", "B"], "speaker": "A", "voice_lang": "hi",
         "line": "मम्मी, आज तो इंडिया पक्का जीतेगा, लिख के ले लो!",
         "expressions": [{"id": "A", "expression": "cool"}]},
        {"setting": "home", "on_screen": ["A", "B"], "speaker": "B", "voice_lang": "hi",
         "line": "पिछली बार भी यही बोला था, और रिमोट तोड़ दिया था।",
         "expressions": [{"id": "B", "expression": "smug"}, {"id": "A", "expression": "sad"}], "sticker": "🤦"},
        {"setting": "social_feed", "speaker": "narrator", "voice_lang": "en",
         "line": "Meanwhile, the comment section:",
         "comments": ["भाई ने नज़र लगा दी", "remote ko insurance karwa lo", "mummy ka confidence > team ka"]},
        {"setting": "cricket_stadium", "on_screen": ["A"], "speaker": "A", "voice_lang": "hi",
         "line": "बस एक बॉल... प्लीज़ प्लीज़ प्लीज़!", "expressions": [{"id": "A", "expression": "shocked"}],
         "sfx": "scratch"},
        {"setting": "home", "on_screen": ["A", "B"], "speaker": "B", "voice_lang": "hi",
         "line": "जीत गए! चल, रिमोट भी बच गया और तेरी इज़्ज़त भी।",
         "expressions": [{"id": "B", "expression": "laugh"}, {"id": "A", "expression": "crying_laugh"}],
         "sticker": "😂", "sfx": "boom"},
    ],
}


def demo(which: str = "all"):
    from .render import render_reel
    from .story import render_story

    if which in ("all", "story"):
        out = OUT_DIR / "demo_story.mp4"
        info = render_story(DEMO_STORY, out, seed=3)
        print(f"rendered {out} ({info['duration']:.1f}s, voice: {'yes' if info['voiced'] else 'no'})")
    if which in ("all", "text"):
        for i, meme in enumerate(DEMOS, 1):
            out = OUT_DIR / f"demo_{i}_{meme['format']}.mp4"
            info = render_reel(meme, out, seed=i)
            print(f"rendered {out} ({info['duration']:.1f}s)")


def check():
    ok = True
    print("Anthropic…", end=" ")
    try:
        import anthropic

        from .settings import ANTHROPIC_MODEL, require
        anthropic.Anthropic(api_key=require("ANTHROPIC_API_KEY")).messages.create(
            model=ANTHROPIC_MODEL, max_tokens=5, messages=[{"role": "user", "content": "hi"}])
        print(f"OK ({ANTHROPIC_MODEL})")
    except BaseException as exc:
        ok = False
        print("FAILED:", exc)

    print("Telegram…", end=" ")
    try:
        from . import telegram
        me = telegram.call("getMe")
        telegram.send_text("✅ Meme reels agent is connected.")
        print(f"OK (@{me['username']}, test message sent)")
    except BaseException as exc:
        ok = False
        print("FAILED:", exc)

    print("Instagram…", end=" ")
    try:
        from . import instagram
        acct = instagram.account_info()
        lim = instagram.publishing_limit()
        print(f"OK (@{acct.get('username')}, publishing usage: {lim.get('data', lim)})")
    except BaseException as exc:
        ok = False
        print("FAILED:", exc)
    raise SystemExit(0 if ok else 1)


def telegram_id():
    from . import telegram
    seen = {}
    for u in telegram.get_updates(0, 0):
        m = u.get("message") or (u.get("callback_query") or {}).get("message") or {}
        c = m.get("chat") or {}
        if c:
            seen[c["id"]] = c.get("username") or c.get("title") or c.get("first_name")
    if not seen:
        print("No messages yet. Open your bot in Telegram, press Start / send 'hi', then run this again.")
    for cid, name in seen.items():
        print(f"TELEGRAM_CHAT_ID={cid}   ({name})")


# ---------------------------------------------------------------------------
def cli():
    p = argparse.ArgumentParser(prog="python -m agent")
    sub = p.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate")
    g.add_argument("--no-send", action="store_true", help="render only, don't send to Telegram")
    g.add_argument("--category", choices=sorted(config.FEEDS))
    g.add_argument("--style", choices=["ai_real", "cartoon", "text", "story"])
    sub.add_parser("approvals")
    sub.add_parser("daemon")
    dm = sub.add_parser("demo")
    dm.add_argument("which", nargs="?", default="all", choices=["all", "story", "text"])
    sub.add_parser("check")
    sub.add_parser("telegram-id")
    a = p.parse_args()

    if a.cmd == "generate":
        generate(send=not a.no_send, category=a.category, style=a.style)
    elif a.cmd == "approvals":
        n = process_updates(timeout=0)
        print(f"processed {n} update(s)")
    elif a.cmd == "daemon":
        daemon()
    elif a.cmd == "demo":
        demo(a.which)
    elif a.cmd == "check":
        check()
    elif a.cmd == "telegram-id":
        telegram_id()
