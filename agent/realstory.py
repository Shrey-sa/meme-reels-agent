"""
Photoreal AI story reels (Google Gemini).

1. Each cast member gets a photoreal portrait of a FICTIONAL person (Nano Banana).
2. The script is grouped into 2-3 "shots" (same place, up to ~12 s of dialogue).
   Each shot gets a start frame with the characters in the scene, made from
   their portraits so faces stay consistent.
3. Gemini Omni turns each start frame into a talking video clip with the
   characters speaking their lines (lip-synced, native speech).
4. "Internet reacts" comment scenes and narrator lines are drawn locally
   (cheap), voiced with the normal TTS.
5. Everything is cut together with the hook title, karaoke subtitles,
   stickers, sound effects, mood music and an "AI · satire" badge.

If Gemini is unavailable or blocks a request, the caller falls back to the
cartoon renderer with the same script.
"""
from __future__ import annotations

import io
import math
import random
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import config

from . import audio, gemini, sets, tts
from .cartoon import gender_of
from .render import (FPS, H, INK, THEMES, W, WHITE, Card, check_text_support, clamp, clean_text,
                     ease_out_back, font, paste, scaled, small_text, text_w, vmetrics, with_alpha)
from .story import USERNAMES, VOICE_STYLE, _comment_card, _subtitle_layout

ROLE = {
    "aam_aadmi": "an ordinary Indian man in his late 20s in a casual t-shirt",
    "dost": "a cheerful Indian guy in his 20s with curly hair and a bright t-shirt",
    "behen": "a young Indian woman in her early 20s in a casual kurti or t-shirt",
    "mummy": "an Indian mother in her late 40s in a saree with a bindi",
    "papa": "an Indian father in his 50s with a moustache and glasses, in a formal shirt",
    "aunty": "a nosy Indian neighbourhood aunty in her 50s in a saree with glasses",
    "neta": "an Indian politician in his 60s in a white kurta and sleeveless jacket",
    "cricketer": "a fit Indian cricketer in his late 20s in a blue cricket jersey",
    "star": "a stylish Bollywood-style film hero in his 30s in a leather jacket and sunglasses",
    "heroine": "a glamorous Bollywood-style actress in her late 20s in an elegant outfit",
    "influencer": "an Indian social-media influencer in his 20s in a trendy hoodie, holding a phone",
    "anchor": "an Indian TV news anchor in his 40s in a sharp suit, holding a microphone",
    "troll": "an Indian guy in his 20s in a dark hoodie, sitting with a laptop, smirking",
    "boss": "an Indian corporate boss in his 50s in a grey suit and glasses",
}
VOICE = {
    "neta": "a deep, slow, gravelly older male voice", "papa": "a stern, deep middle-aged male voice",
    "mummy": "a sharp, expressive middle-aged female voice", "aunty": "a fast, gossipy middle-aged female voice",
    "anchor": "a loud, dramatic TV-anchor male voice", "star": "a smooth, filmy, confident male voice",
    "heroine": "a confident, playful young female voice", "influencer": "an over-excited young male vlogger voice",
    "troll": "a smug, sarcastic young male voice", "cricketer": "a calm, slightly tired young male voice",
    "boss": "a strict, clipped middle-aged male voice", "behen": "a witty, energetic young female voice",
    "dost": "a goofy, energetic young male voice", "aam_aadmi": "a relatable, exasperated young male voice",
}
PLACE = {
    "news_studio": "a busy Indian TV news studio with big screens and bright studio lights",
    "cricket_stadium": "a packed cricket stadium in India at night under floodlights",
    "film_set": "a Bollywood film set with lights, cameras and crew in the background",
    "home": "a middle-class Indian living room with a sofa and a TV",
    "office": "an Indian corporate office with desks and glass cabins",
    "street": "a busy Indian street beside a roadside chai stall in the evening",
    "rally_stage": "a political rally stage with a podium, microphones and a huge crowd behind",
    "wedding": "a glittering Indian wedding venue with marigold decorations and fairy lights",
}


@dataclass
class Line:
    speaker: str
    text: str
    caption: str
    lang: str
    expression: str = ""
    action: str = ""
    sticker: str = ""
    sfx: str | None = None
    comments: list = field(default_factory=list)


@dataclass
class Segment:
    kind: str                     # "ai", "feed", "narration", "still"
    place: str
    setting: str
    people: list = field(default_factory=list)
    lines: list = field(default_factory=list)
    # filled while rendering
    duration: float = 0.0
    start: float = 0.0
    clip: Path | None = None
    frame: Image.Image | None = None
    voice: np.ndarray | None = None
    line_times: list = field(default_factory=list)   # (start, end) per line, seg-relative


def _est(line: str) -> float:
    return 0.6 + 0.4 * len(line.split())


def plan(script: dict) -> list[Segment]:
    cast = {c["id"]: c for c in script.get("cast", [])}
    segs: list[Segment] = []
    for raw in script.get("scenes", []):
        sp = raw.get("speaker") or "narrator"
        exprs = {e.get("id"): e.get("expression") for e in raw.get("expressions") or []}
        ln = Line(sp, clean_text(raw.get("line", "")), clean_text(raw.get("caption") or raw.get("line", "")),
                  "en" if raw.get("voice_lang") == "en" else "hi", exprs.get(sp, ""),
                  clean_text(raw.get("action", "")), (raw.get("sticker") or "").strip(),
                  raw.get("sfx"), [clean_text(c) for c in raw.get("comments") or []][:4])
        setting = raw.get("setting") or "home"
        place = clean_text(raw.get("place", "")) or PLACE.get(setting, PLACE["home"])
        if setting == "social_feed":
            kind = "feed"
        elif sp not in cast:
            kind = "narration"
        else:
            kind = "ai"
        people = [i for i in (raw.get("on_screen") or []) if i in cast]
        if kind == "ai":
            people = ([sp] + [p for p in people if p != sp])[:2]
        last = segs[-1] if segs else None
        if (last and kind == "ai" and last.kind == "ai" and last.place == place and len(last.lines) < 3
                and sum(_est(l.text) for l in last.lines) + _est(ln.text) <= config.AI_MAX_CLIP_SECONDS - 1
                and len(set(last.people) | set(people)) <= 2):
            last.lines.append(ln)
            last.people = list(dict.fromkeys(last.people + people))[:2]
        elif last and kind == "feed" and last.kind == "feed":
            last.lines.append(ln)
        else:
            segs.append(Segment(kind, place, setting, people, [ln]))
    # cap the number of (paid) AI clips; extra shots reuse a still frame + TTS
    ai = [s for s in segs if s.kind == "ai"]
    for s in ai[config.AI_MAX_SHOTS:]:
        s.kind = "still"
    return segs


# ---------------------------------------------------------------------------
def portrait(c: dict) -> Image.Image:
    look = clean_text(c.get("look", "")) or ROLE.get(c.get("archetype"), ROLE["aam_aadmi"])
    prompt = (f"Photorealistic waist-up portrait photo, vertical. {look}. Role: {ROLE.get(c.get('archetype'), '')}. "
              "Looking at the camera with a neutral expression, soft natural light, softly blurred plain "
              "background, shot on a modern phone camera, realistic skin texture. No text, no logos. "
              + gemini.FICTIONAL)
    return gemini.image(prompt, aspect="3:4")


def start_frame(seg: Segment, cast: dict, portraits: dict) -> Image.Image:
    refs = [portraits[p] for p in seg.people]
    first = seg.lines[0]
    if len(seg.people) == 2:
        comp = ("The person from reference image 1 stands on the left and the person from reference "
                "image 2 on the right, both waist-up, facing the camera at a slight angle towards each other")
    else:
        comp = "The person from the reference image is centred, waist-up, facing the camera"
    mood = f" The person speaking first looks {first.expression}." if first.expression else ""
    act = f" {first.action}." if first.action else ""
    prompt = (f"Photorealistic vertical 9:16 photo, candid smartphone shot. Setting: {seg.place}. {comp}."
              f"{mood}{act} Faces clearly visible and well lit, mouths closed. Keep each person's face, hair "
              "and clothes exactly like their reference image. No captions, no watermarks. " + gemini.FICTIONAL)
    return gemini.image(prompt, refs)


def video_prompt(seg: Segment, cast: dict, dub: bool) -> str:
    sides = {}
    if len(seg.people) == 2:
        sides = {seg.people[0]: "on the left", seg.people[1]: "on the right"}
    t = 0.4
    beats = []
    for ln in seg.lines:
        c = cast[ln.speaker]
        who = f"the {'woman' if gender_of(c['archetype']) == 'female' else 'man'} {sides.get(ln.speaker, '')}".strip()
        voice = VOICE.get(c["archetype"], "a natural voice")
        how = f", looking {ln.expression}" if ln.expression else ""
        act = f" Action: {ln.action}." if ln.action else ""
        lang = "in Hindi with natural Indian pronunciation" if ln.lang == "hi" else "in Indian-accented English"
        verb = "mouths the words (as if saying)" if dub else f"says {lang}, in {voice}"
        beats.append(f'At about {t:.0f}s, {who} {verb}: "{ln.text}"{how}.{act}')
        t += _est(ln.text)
    tail = ("Realistic lip-sync and natural facial expressions, with the listener reacting. "
            + ("No speech audio is needed. " if dub else
               "Only these spoken lines: no narrator, no background music, no extra sound effects. ")
            + "No on-screen text, captions or subtitles. Mostly steady vertical phone-camera framing with "
              "subtle natural movement. Keep everyone's face and clothes exactly as in the image.")
    return "Animate this exact scene as a realistic vertical video. " + " ".join(beats) + " " + tail


# ---------------------------------------------------------------------------
def _speech_span(env: np.ndarray, thr=0.14):
    idx = np.where(env > thr)[0]
    if idx.size == 0:
        return 0.0, len(env) / FPS
    return idx[0] / FPS, (idx[-1] + 1) / FPS


def _clip_len(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                          str(path)], capture_output=True, text=True).stdout
    try:
        return float(out.strip())
    except ValueError:
        return 0.0


def _distribute(lines: list[Line], s0: float, s1: float):
    weights = np.array([max(1, len(l.text.split())) for l in lines], float)
    edges = s0 + (s1 - s0) * np.concatenate([[0], np.cumsum(weights)]) / weights.sum()
    return [(edges[i], edges[i + 1]) for i in range(len(lines))]


def _tts_lines(seg: Segment, cast: dict):
    parts, times, t = [], [], 0.25
    for ln in seg.lines:
        arch = cast.get(ln.speaker, {}).get("archetype")
        gender = gender_of(arch) if arch else config.NARRATOR_GENDER
        pitch, rate = VOICE_STYLE.get(arch, (0, 10))
        v = tts.speak(ln.text, gender, ln.lang, pitch, rate)
        d = len(v) / audio.SR if v is not None else _est(ln.text)
        times.append((t, t + d))
        parts.append((t, v))
        t += d + 0.3
    total = t + 0.2
    buf = np.zeros(int(audio.SR * total) + 1, np.float32)
    for at, v in parts:
        if v is not None:
            audio._place(buf, v, at)
    return buf, times, total


# ---------------------------------------------------------------------------
def render_real(script: dict, out_path: Path, seed: int | None = None) -> dict:
    check_text_support()
    seed = seed if seed is not None else random.randint(0, 10**6)
    rnd = random.Random(seed)
    theme = THEMES.get(script.get("theme"), THEMES["viral"])
    cast = {c["id"]: c for c in script.get("cast", [])}
    segs = plan(script)
    dub = config.AI_SPEECH == "dub"
    gemini.spent.update(images=0, video_seconds=0.0)

    with tempfile.TemporaryDirectory() as tmpd:
        tmp = Path(tmpd)
        needed = {p for s in segs if s.kind in ("ai", "still") for p in s.people}
        print(f"  generating {len(needed)} character portrait(s)…")
        portraits = {cid: portrait(cast[cid]) for cid in needed}

        last_frame = None
        for i, s in enumerate(segs):
            if s.kind in ("ai", "still"):
                print(f"  shot {i + 1}: start frame…")
                s.frame = start_frame(s, cast, portraits)
                last_frame = s.frame
            if s.kind == "ai":
                est = sum(_est(l.text) for l in s.lines) + 1.0
                print(f"  shot {i + 1}: talking video (~{est:.0f}s)…")
                mp4 = gemini.video(s.frame, video_prompt(s, cast, dub), math.ceil(est))
                s.clip = tmp / f"shot{i}.mp4"
                s.clip.write_bytes(mp4)
                length = _clip_len(s.clip) or est
                if dub:
                    s.voice, s.line_times, total = _tts_lines(s, cast)
                    s.duration = min(length, total + 0.2)
                else:
                    clip_audio = audio.read_audio(s.clip)
                    s0, s1 = _speech_span(audio.envelope(clip_audio, FPS))
                    s.duration = float(clamp(s1 + 0.45, 3.0, length))
                    s.voice = clip_audio[: int(audio.SR * s.duration)]
                    s.line_times = _distribute(s.lines, s0, min(s1, s.duration))
            else:
                if s.kind == "narration" and last_frame is None:
                    s.frame = None
                elif s.kind == "narration":
                    s.frame = last_frame
                s.voice, s.line_times, total = _tts_lines(s, cast)
                n_comments = sum(len(l.comments) for l in s.lines)
                s.duration = max(total, 2.6, 0.4 + 0.6 * n_comments + 0.8)

        t = 0.0
        for s in segs:
            s.start = t
            t += s.duration
        segs[-1].duration += 1.0     # hold on the punchline
        duration = t + 1.0

        # ---- audio -------------------------------------------------------
        voice_track = np.zeros(int(audio.SR * duration) + audio.SR, np.float32)
        events = [("whoosh", 0.0)]
        for i, s in enumerate(segs):
            if s.voice is not None:
                audio._place(voice_track, s.voice, s.start)
            if i:
                events.append(("whoosh", s.start))
            for ln, (a, _) in zip(s.lines, s.line_times):
                if ln.sfx in ("boom", "ding", "pop", "scratch", "whoosh"):
                    events.append((ln.sfx, s.start + a))
                if ln.sticker:
                    events.append(("pop", s.start + a + 0.2))
            if s.kind == "feed":
                k = 0
                for ln in s.lines:
                    for _ in ln.comments:
                        events.append(("blip", s.start + 0.3 + k * 0.6))
                        k += 1
        last = segs[-1]
        if not any(l.sfx for l in last.lines) and last.line_times:
            events.append(("boom", last.start + last.line_times[-1][0]))
        mood = script.get("mood") if script.get("mood") in audio.MOODS else "comedy"
        wav = tmp / "mix.wav"
        audio.write_wav(wav, audio.mix(duration, mood, events, voice_track, seed))

        # ---- overlays ----------------------------------------------------
        hook = Card(clean_text(script.get("hook", "")), max_w=960, max_h=260, start=64, minimum=40,
                    bg=theme["accent"], fg=INK, pad=34) if script.get("hook") else None
        from .settings import IG_HANDLE
        tagline = " · ".join(x for x in (IG_HANDLE, "AI · satire" if config.AI_BADGE else "") if x)
        handle = small_text(tagline, size=32, alpha=230) if tagline else None
        badge = None
        shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shade)
        for y in range(0, 560):
            sd.line((0, y, W, y), fill=(0, 0, 0, int(150 * (1 - y / 560))))
        for y in range(1080, 1500):
            a = int(140 * math.sin(math.pi * (y - 1080) / 420))
            sd.line((0, y, W, y), fill=(0, 0, 0, a))
        tags, subs = {}, {}
        for si, s in enumerate(segs):
            for li, ln in enumerate(s.lines):
                if ln.caption:
                    subs[(si, li)] = _subtitle_layout(ln.caption)
                label = cast.get(ln.speaker, {}).get("label", "")
                if label and label not in tags:
                    f = font("heavy", 44)
                    top, vh = vmetrics(f)
                    img = Image.new("RGBA", (text_w(label, f) + 50, vh + 26), (0, 0, 0, 0))
                    d = ImageDraw.Draw(img)
                    d.rounded_rectangle((0, 0, img.width - 1, img.height - 1), radius=img.height // 2,
                                        fill=theme["accent"])
                    d.text((25, 13 - top), label, font=f, fill=INK)
                    tags[label] = img
        cards = {}
        for si, s in enumerate(segs):
            k = 0
            for ln in s.lines:
                for c in ln.comments:
                    cards[(si, k)] = _comment_card(rnd.choice(USERNAMES), c)
                    k += 1

        def bg_for_still(img: Image.Image | None, lt: float) -> Image.Image:
            if img is None:
                return sets.background("news_studio")[0].copy()
            base = img.convert("RGB")
            sc = max(W / base.width, H / base.height) * (1.02 + 0.03 * lt / 4)
            base = base.resize((int(base.width * sc) + 1, int(base.height * sc) + 1), Image.BILINEAR)
            x0, y0 = (base.width - W) // 2, (base.height - H) // 2
            return base.crop((x0, y0, x0 + W, y0 + H)).convert("RGBA")

        # ---- frames ------------------------------------------------------
        cmd = ["ffmpeg", "-y", "-loglevel", "error",
               "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
               "-i", str(wav), "-map", "0:v", "-map", "1:a",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-maxrate", "6000k", "-bufsize", "12000k",
               "-pix_fmt", "yuv420p", "-profile:v", "high", "-g", str(FPS * 2),
               "-c:a", "aac", "-b:a", "160k", "-ar", str(audio.SR), "-ac", "2",
               "-t", f"{duration:.2f}", "-movflags", "+faststart", str(out_path)]
        out_path.parent.mkdir(parents=True, exist_ok=True)
        enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        print(f"  compositing {int(duration * FPS)} frames…")
        frame_bytes = W * H * 3
        for si, s in enumerate(segs):
            n = int(round(s.duration * FPS)) if si < len(segs) - 1 else int(duration * FPS) - int(round(s.start * FPS))
            dec = None
            if s.kind == "ai" and s.clip:
                dec = subprocess.Popen(
                    ["ffmpeg", "-loglevel", "error", "-i", str(s.clip), "-vf",
                     f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS}",
                     "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL)
            prev = None
            for k in range(n):
                lt = k / FPS
                t = s.start + lt
                frame = None
                if dec:
                    raw = dec.stdout.read(frame_bytes)
                    if len(raw) == frame_bytes:
                        prev = Image.frombytes("RGB", (W, H), raw).convert("RGBA")
                    frame = prev.copy() if prev is not None else bg_for_still(s.frame, lt)
                elif s.kind == "feed":
                    frame = sets.background("social_feed")[0].copy()
                    y = 600
                    shown = [j for j in range(sum(len(l.comments) for l in s.lines)) if lt >= 0.3 + j * 0.6]
                    for j in shown[-4:]:
                        card = cards[(si, j)]
                        a = clamp((lt - 0.3 - j * 0.6) / 0.2)
                        frame.alpha_composite(with_alpha(card, a), (200, int(y + (1 - a) * 30)))
                        y += card.height + 26
                else:
                    frame = bg_for_still(s.frame, lt)
                    if s.kind == "narration":
                        frame = frame.filter(ImageFilter.GaussianBlur(14))
                        frame.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, 90)))

                frame.alpha_composite(shade)
                # sticker for the current line
                for li, (ln, (a, b)) in enumerate(zip(s.lines, s.line_times)):
                    if ln.sticker and a + 0.2 <= lt:
                        em = sets.emoji(ln.sticker, 180)
                        if em is not None:
                            p = ease_out_back((lt - a - 0.2) / 0.35)
                            em2 = scaled(em, 0.4 + 0.6 * p).rotate(8 * math.sin(lt * 5), expand=True,
                                                                   resample=Image.BICUBIC)
                            frame.alpha_composite(em2, (int(880 - em2.width / 2), int(760 - em2.height / 2)))
                        break
                # flash at cuts
                if si and lt < 0.1:
                    frame = Image.blend(frame, Image.new("RGBA", (W, H), (255, 255, 255, 255)), 0.4 * (1 - lt / 0.1))
                # hook, handle, badge
                if hook:
                    paste(frame, hook.image(), W / 2, 230)
                    hy = 230 + hook.h + 12
                else:
                    hy = 240
                if handle:
                    paste(frame, handle, W / 2, hy)
                if badge:
                    paste(frame, badge, W / 2, hy + 42)
                # subtitles for the line being spoken
                for li, (ln, (a, b)) in enumerate(zip(s.lines, s.line_times)):
                    nxt = s.line_times[li + 1][0] if li + 1 < len(s.line_times) else s.duration
                    if a - 0.05 <= lt < max(b + 0.35, min(nxt, b + 1.5)) and (si, li) in subs:
                        f, layout, top_off, block_h = subs[(si, li)]
                        y0 = 1290 - block_h / 2
                        label = cast.get(ln.speaker, {}).get("label", "")
                        if label in tags:
                            tag = tags[label]
                            frame.alpha_composite(tag, (int(W / 2 - tag.width / 2), int(y0 - tag.height - 18)))
                        words = ln.caption.split()
                        wts = np.array([len(w) + 2 for w in words], float)
                        wt = a + (b - a) * np.concatenate([[0], np.cumsum(wts)[:-1]]) / wts.sum()
                        n_vis = int(np.searchsorted(wt, lt, side="right"))
                        d = ImageDraw.Draw(frame)
                        stroke = max(5, f.size // 12)
                        for idx, word, x, y in layout:
                            if idx >= n_vis:
                                break
                            col = (255, 230, 60) if idx == n_vis - 1 and lt < b else WHITE
                            d.text((x, y0 + y - top_off), word, font=f, fill=col, stroke_width=stroke,
                                   stroke_fill=(0, 0, 0))
                        break
                enc.stdin.write(frame.convert("RGB").tobytes())
            if dec:   # clips are trimmed, so stop the decoder early
                dec.kill()
                dec.wait()
        enc.stdin.close()
        if enc.wait() != 0:
            raise RuntimeError("ffmpeg failed while encoding the AI reel")

    cost = gemini.cost_estimate()
    print(f"  AI cost this reel: ~${cost:.2f}")
    last_seg = segs[-1]
    thumb = last_seg.start + (last_seg.line_times[-1][0] if last_seg.line_times else 0) + 0.5
    return {"path": str(out_path), "duration": duration, "thumb_offset_ms": int(thumb * 1000),
            "voiced": True, "ai": True, "cost": cost}
