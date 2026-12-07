"""
Story reels: a 20-25 second animated skit with cartoon characters, Hindi +
English voiceover with lip-sync, karaoke subtitles, emoji stickers, sound
effects and mood music.

The script (written by Claude, see writer.write_story) looks like:
{
  "hook": "जब Bigg Boss में...",          # stays on top of the screen
  "theme": "bollywood", "mood": "comedy", "source": "Bollywood Hungama",
  "cast": [{"id": "A", "archetype": "mummy", "label": "मम्मी"}, ...],
  "scenes": [{"setting": "home", "on_screen": ["A", "B"], "speaker": "A",
              "voice_lang": "hi", "line": "...", "caption": "...",
              "expressions": [{"id": "A", "expression": "angry"}],
              "sticker": "😂", "sfx": "boom", "comments": ["..."]}, ...]
}
"""
from __future__ import annotations

import math
import random
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import config

from . import audio, sets, tts
from .cartoon import ARCHETYPES, CH, CW, gender_of, sprite
from .render import (FPS, H, THEMES, W, INK, WHITE, Card, check_text_support, clean_text,
                     ease_out_back, ease_out_cubic, fit, font, paste, small_text, text_w,
                     vmetrics, with_alpha, scaled, clamp)

# voice character per archetype: (pitch Hz, rate %)
VOICE_STYLE = {
    "mummy": (-4, 6), "aunty": (-8, 12), "behen": (14, 10), "heroine": (12, 4), "papa": (-16, -4),
    "neta": (-12, -6), "star": (-8, 0), "cricketer": (0, 6), "influencer": (14, 16),
    "anchor": (0, 14), "troll": (6, 12), "boss": (-10, 0), "dost": (8, 10), "aam_aadmi": (0, 8),
}
TARGET_MIN, TARGET_MAX = 20.0, 25.5
INTRO = 0.35
HOLD_END = 1.5

USERNAMES = ["chai_sutta_club", "bakchodi_king", "sharma_ji_ka_ladka", "meme_wala_bhaiya", "late_latif_99",
             "ghanta_expert", "desi_troll_420", "binge_queen", "papa_ki_pari_07", "notmy_problem",
             "filmy_keeda", "boundary_bawa", "overthinker_ji", "free_ka_gyaan", "aunty_network"]


def _retempo(sig: np.ndarray, tempo: float) -> np.ndarray:
    if sig is None or abs(tempo - 1) < 0.02:
        return sig
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "a.wav"
        audio.write_wav(p, sig)
        return audio.read_audio(p, tempo)


class Scene:
    pass


def _plan(script: dict) -> tuple[list[Scene], float, np.ndarray]:
    cast = {c["id"]: c for c in script.get("cast", [])}
    scenes = []
    for raw in script.get("scenes", [])[:10]:
        sc = Scene()
        sc.setting = raw.get("setting") if raw.get("setting") in sets.SETTINGS else "home"
        sc.speaker = raw.get("speaker") or "narrator"
        sc.on_screen = [i for i in (raw.get("on_screen") or []) if i in cast][:3]
        if sc.speaker in cast and sc.speaker not in sc.on_screen:
            sc.on_screen = (sc.on_screen + [sc.speaker])[-3:]
        if sc.setting == "social_feed":
            sc.on_screen = []
        sc.lang = "en" if raw.get("voice_lang") == "en" else "hi"
        sc.line = clean_text(raw.get("line", ""))
        sc.caption = clean_text(raw.get("caption") or raw.get("line", ""))
        sc.expr = {e.get("id"): e.get("expression") for e in raw.get("expressions") or []}
        sc.sticker = (raw.get("sticker") or "").strip()
        sc.sfx = raw.get("sfx") if raw.get("sfx") in ("boom", "whoosh", "ding", "pop", "scratch") else None
        sc.comments = [clean_text(c) for c in (raw.get("comments") or [])][:5]
        arch = cast.get(sc.speaker, {}).get("archetype")
        gender = gender_of(arch) if arch else config.NARRATOR_GENDER
        pitch, rate = VOICE_STYLE.get(arch, (0, 10))
        sc.voice = tts.speak(sc.line, gender, sc.lang, pitch, rate)
        sc.label = cast.get(sc.speaker, {}).get("label", "") if sc.speaker in cast else ""
        scenes.append(sc)

    for sc in scenes:   # reading-time estimate, used when there's no voice
        sc.est = 0.55 + 0.068 * len(sc.line)

    def speech_len(sc):
        return len(sc.voice) / audio.SR if sc.voice is not None else sc.est

    gap = 0.3
    total = INTRO + sum(speech_len(s) + gap for s in scenes) + HOLD_END
    if total > TARGET_MAX:   # speed voices up (max 1.3x) to fit
        speech = sum(speech_len(s) for s in scenes)
        fixed = total - speech
        tempo = min(1.3, speech / max(1.0, TARGET_MAX - fixed))
        for s in scenes:
            s.voice = _retempo(s.voice, tempo)
            s.est /= tempo
    elif total < TARGET_MIN:
        gap += (TARGET_MIN - total) / max(1, len(scenes))

    t = INTRO
    for s in scenes:
        s.start = t
        s.speak_at = t + 0.12
        s.speech = speech_len(s)
        s.end = s.speak_at + s.speech + gap
        t = s.end
        if s.voice is not None:
            s.env = audio.envelope(s.voice, FPS)
        else:
            n = int(s.speech * FPS)
            s.env = np.clip(0.55 + 0.45 * np.sin(np.arange(n) * 1.9) * np.sin(np.arange(n) * 0.37), 0, 1)
        words = s.caption.split()
        weights = np.array([len(w) + 2 for w in words], float) if words else np.array([1.0])
        s.word_times = s.speak_at + s.speech * np.concatenate([[0], np.cumsum(weights)[:-1]]) / weights.sum()
    scenes[-1].end += HOLD_END - gap
    duration = scenes[-1].end

    voice_track = np.zeros(int(audio.SR * duration) + audio.SR, np.float32)
    for s in scenes:
        if s.voice is not None:
            audio._place(voice_track, s.voice, s.speak_at)
    return scenes, duration, voice_track


# ---------------------------------------------------------------------------
def _positions(n: int):
    if n == 1:
        return [(540, 1.15)]
    if n == 2:
        return [(300, 1.0), (780, 1.0)]
    return [(200, 0.84), (540, 0.84), (880, 0.84)]


def _subtitle_layout(text: str):
    f, lines, line_h = fit(text, "heavy", 940, 330, 84, 46, spacing=1.18)
    top, vh = vmetrics(f)
    layout, y = [], 0
    idx = 0
    for line in lines:
        x = (W - text_w(line, f)) / 2
        for w in line.split():
            layout.append((idx, w, x, y))
            x += text_w(w + " ", f)
            idx += 1
        y += line_h
    return f, layout, top, y


def _comment_card(user: str, text: str) -> Image.Image:
    fu, ft = font("body", 32), font("body", 40)
    lines = []
    cur = ""
    for w in text.split():
        trial = f"{cur} {w}".strip()
        if text_w(trial, ft) <= 560 or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    lines = lines[:3]
    _, vh = vmetrics(ft)
    h = 70 + len(lines) * int(vh * 1.3)
    img = Image.new("RGBA", (700, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    rnd = random.Random(user)
    d.ellipse((0, 6, 60, 66), fill=(rnd.randint(60, 240), rnd.randint(60, 200), rnd.randint(60, 240)))
    d.text((80, 4 - vmetrics(fu)[0]), "@" + user, font=fu, fill=(90, 90, 100))
    for i, l in enumerate(lines):
        d.text((80, 50 + i * int(vh * 1.3) - vmetrics(ft)[0]), l, font=ft, fill=(20, 20, 24))
    return img


def render_story(script: dict, out_path: Path, seed: int | None = None) -> dict:
    check_text_support()
    seed = seed if seed is not None else random.randint(0, 10**6)
    rnd = random.Random(seed)
    theme = THEMES.get(script.get("theme"), THEMES["viral"])
    cast = {c["id"]: c for c in script.get("cast", [])}
    for c in cast.values():
        if c.get("archetype") not in ARCHETYPES:
            c["archetype"] = "aam_aadmi"
    print("  voicing + timing scenes…")
    scenes, duration, voice_track = _plan(script)

    # --- static overlays -------------------------------------------------
    hook = Card(clean_text(script.get("hook", "")), max_w=960, max_h=260, start=64, minimum=40,
                bg=theme["accent"], fg=INK, pad=34) if script.get("hook") else None
    handle = small_text(config_handle(), size=34, alpha=230) if config_handle() else None
    src = small_text(clean_text(script.get("source", "")), size=26, alpha=200) if script.get("source") else None
    subs = [_subtitle_layout(s.caption) if s.caption else None for s in scenes]
    tags = {}
    for s in scenes:
        if s.label and s.label not in tags:
            f = font("heavy", 44)
            top, vh = vmetrics(f)
            img = Image.new("RGBA", (text_w(s.label, f) + 50, vh + 26), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            d.rounded_rectangle((0, 0, img.width - 1, img.height - 1), radius=img.height // 2, fill=theme["accent"])
            d.text((25, 13 - top), s.label, font=f, fill=INK)
            tags[s.label] = img
    comment_cards = {}
    for si, s in enumerate(scenes):
        for ci, c in enumerate(s.comments):
            comment_cards[(si, ci)] = _comment_card(rnd.choice(USERNAMES), c)
    blink_phase = {cid: rnd.uniform(0, 3) for cid in cast}

    # --- audio -----------------------------------------------------------
    events = [("whoosh", 0.0)]
    for i, s in enumerate(scenes):
        if s.sfx:
            events.append((s.sfx, s.start))
        elif i > 0 and s.setting != scenes[i - 1].setting:
            events.append(("whoosh", s.start))
        if s.sticker:
            events.append(("pop", s.start + 0.25))
        for k in range(len(s.comments)):
            events.append(("blip", s.start + 0.3 + k * 0.55))
    if not scenes[-1].sfx:
        events.append(("boom", scenes[-1].start))
    mood = script.get("mood") if script.get("mood") in audio.MOODS else "comedy"

    # --- frames ----------------------------------------------------------
    def scene_at(t):
        for i, s in enumerate(scenes):
            if t < s.end:
                return i, s
        return len(scenes) - 1, scenes[-1]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "mix.wav"
        audio.write_wav(wav, audio.mix(duration, mood, events, voice_track, seed))
        cmd = ["ffmpeg", "-y", "-loglevel", "error",
               "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
               "-i", str(wav), "-map", "0:v", "-map", "1:a",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-maxrate", "4500k", "-bufsize", "9000k",
               "-pix_fmt", "yuv420p", "-profile:v", "high", "-g", str(FPS * 2),
               "-c:a", "aac", "-b:a", "160k", "-ar", str(audio.SR), "-ac", "2",
               "-t", f"{duration:.2f}", "-movflags", "+faststart", str(out_path)]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

        print(f"  drawing {int(duration * FPS)} frames…")
        for fi in range(int(duration * FPS)):
            t = fi / FPS
            si, s = scene_at(t)
            lt = t - s.start
            prev = scenes[si - 1] if si > 0 else None
            bg, fg = sets.background(s.setting)
            frame = bg.copy()
            sets.animate(frame, s.setting, t)

            # comments popping in the phone
            if s.setting == "social_feed":
                y = 600
                shown = [k for k in range(len(s.comments)) if lt >= 0.3 + k * 0.55]
                for k in shown[-4:]:
                    card = comment_cards[(si, k)]
                    a = clamp((lt - 0.3 - k * 0.55) / 0.2)
                    frame.alpha_composite(with_alpha(card, a), (200, int(y + (1 - a) * 30)))
                    y += card.height + 26

            # characters
            pos = _positions(len(s.on_screen))
            for (cx, sc_scale), cid in zip(pos, s.on_screen):
                arch = cast[cid]["archetype"]
                expr = s.expr.get(cid) or ("happy" if cid == s.speaker else "neutral")
                level = 0
                if cid == s.speaker:
                    k = int((t - s.speak_at) * FPS)
                    if 0 <= k < len(s.env):
                        e = s.env[k]
                        level = 3 if e > 0.62 else 2 if e > 0.36 else 1 if e > 0.12 else 0
                blink = ((t + blink_phase.get(cid, 0)) % 3.4) < 0.11
                spr = sprite(arch, expr, level, blink)
                breathe = 1 + 0.008 * math.sin(t * 2.4 + blink_phase.get(cid, 0))
                sc = sc_scale * breathe * (1.03 if cid == s.speaker else 1.0)
                if level:
                    sc *= 1 + 0.006 * level
                spr = scaled(spr, sc)
                x = cx
                if prev is None or cid not in prev.on_screen or prev.setting != s.setting:
                    k = ease_out_cubic(lt / 0.3)
                    x = cx + (1 - k) * (700 if cx >= 540 else -700)
                bob = -6 * level if cid == s.speaker else 0
                frame.alpha_composite(spr, (int(x - spr.width / 2), int(sets.WAIST_Y + 40 - spr.height + bob)))
            frame.alpha_composite(fg)

            # sticker near the speaker (or top-centre)
            if s.sticker and lt >= 0.25:
                em = sets.emoji(s.sticker, 190)
                if em is not None:
                    k = (lt - 0.25) / 0.35
                    sz = 0.4 + 0.6 * ease_out_back(k)
                    em2 = scaled(em, sz).rotate(8 * math.sin(lt * 5), expand=True, resample=Image.BICUBIC)
                    if s.speaker in s.on_screen:
                        cx = _positions(len(s.on_screen))[s.on_screen.index(s.speaker)][0]
                        ex = min(W - 120, cx + 170)
                    else:
                        ex = 860
                    frame.alpha_composite(em2, (int(ex - em2.width / 2), int(700 - em2.height / 2)))

            # camera: slow push-in, punch + shake on big moments
            z = 1 + 0.035 * clamp(lt / max(0.5, s.end - s.start))
            shake = (0, 0)
            if s.sfx == "boom" or (si == len(scenes) - 1 and not s.sfx):
                z += 0.09 * math.exp(-lt * 5)
                if lt < 0.4:
                    amp = 14 * (1 - lt / 0.4)
                    shake = (amp * math.sin(lt * 80), amp * math.cos(lt * 65))
            if z > 1.001 or shake != (0, 0):
                cw, chh = W / z, H / z
                x0 = (W - cw) / 2 + shake[0]
                y0 = (H - chh) / 2 + shake[1]
                frame = frame.crop((int(x0), int(y0), int(x0 + cw), int(y0 + chh))).resize((W, H), Image.BILINEAR)

            # flash on scene/setting change
            if prev is not None and prev.setting != s.setting and lt < 0.12:
                frame = Image.blend(frame, Image.new("RGBA", frame.size, (255, 255, 255, 255)), 0.45 * (1 - lt / 0.12))

            # UI: hook title, handle, name tag, subtitles
            if hook:
                paste(frame, hook.image(), W / 2, 230)
                hy = 230 + hook.h + 12
            else:
                hy = 240
            if handle:
                paste(frame, handle, W / 2, hy)
            if src:
                paste(frame, src, W / 2, hy + 44)

            sub = subs[si]
            if sub:
                f, layout, top_off, block_h = sub
                y0 = 1270 - block_h / 2
                if s.label and s.label in tags and t >= s.speak_at - 0.1:
                    tag = tags[s.label]
                    frame.alpha_composite(tag, (int(W / 2 - tag.width / 2), int(y0 - tag.height - 18)))
                d = ImageDraw.Draw(frame)
                n_vis = int(np.searchsorted(s.word_times, t, side="right"))
                stroke = max(5, f.size // 12)
                for idx, word, x, y in layout:
                    if idx >= n_vis:
                        break
                    col = (255, 230, 60) if idx == n_vis - 1 and t < s.speak_at + s.speech else WHITE
                    d.text((x, y0 + y - top_off), word, font=f, fill=col, stroke_width=stroke, stroke_fill=(0, 0, 0))

            proc.stdin.write(frame.convert("RGB").tobytes())
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg failed while encoding the story reel")

    return {"path": str(out_path), "duration": duration,
            "thumb_offset_ms": int((scenes[-1].start + 0.7) * 1000),
            "voiced": any(s.voice is not None for s in scenes)}


def config_handle():
    from .settings import IG_HANDLE
    return IG_HANDLE
