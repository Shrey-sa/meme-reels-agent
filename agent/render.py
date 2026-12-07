"""
Renders a meme as a 1080x1920 Instagram Reel (MP4, H.264 + AAC).

Everything is drawn from scratch with Pillow (animated gradient background,
text cards, pop-in punchline, chat bubbles) and encoded with ffmpeg, so no
copyrighted meme templates or photos of real people are used.
"""
from __future__ import annotations

import math
import random
import subprocess
import tempfile
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import config

from .settings import FONTS_DIR, IG_HANDLE, MUSIC_DIR

W, H, FPS = 1080, 1920, 30
MARGIN = 100                 # keep text clear of Instagram's side UI
CONTENT_W = W - 2 * MARGIN
TOP = 280                    # below Instagram's top bar
BOTTOM = 1430                # above Instagram's caption / buttons area

THEMES = {
    "tech":  dict(bg=[(10, 8, 38), (46, 40, 110), (14, 30, 72)],   accent=(0, 229, 255),  blobs=[(0, 229, 255), (124, 77, 255)]),
    "money": dict(bg=[(4, 36, 26), (18, 92, 64), (8, 28, 22)],     accent=(255, 213, 79), blobs=[(255, 213, 79), (0, 210, 130)]),
    "pop":   dict(bg=[(84, 8, 64), (214, 36, 118), (255, 96, 52)], accent=(255, 241, 118), blobs=[(255, 241, 118), (255, 140, 210)]),
    "world": dict(bg=[(16, 22, 44), (58, 74, 120), (26, 32, 60)],  accent=(255, 138, 101), blobs=[(255, 138, 101), (100, 181, 246)]),
    "bollywood": dict(bg=[(60, 6, 70), (176, 24, 120), (40, 8, 60)], accent=(255, 214, 102), blobs=[(255, 214, 102), (255, 92, 170)]),
    "viral":   dict(bg=[(120, 20, 10), (238, 80, 30), (90, 10, 40)], accent=(255, 245, 120), blobs=[(255, 230, 90), (255, 60, 120)]),
    "cricket": dict(bg=[(4, 34, 80), (10, 110, 150), (6, 60, 50)],  accent=(130, 255, 170), blobs=[(90, 220, 255), (130, 255, 170)]),
    "desh":    dict(bg=[(14, 20, 56), (40, 60, 130), (10, 40, 60)], accent=(255, 176, 60),  blobs=[(255, 176, 60), (80, 220, 200)]),
}
RED = (235, 45, 58)
GREEN = (32, 190, 95)
INK = (18, 18, 24)
WHITE = (255, 255, 255)

# ---------------------------------------------------------------------------
# Fonts
# ---------------------------------------------------------------------------
_FALLBACKS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]
_LATIN_FONTS = {
    "impact": "Anton-Regular.ttf",          # big punchlines
    "heavy": "ArchivoBlack-Regular.ttf",    # cards and labels
    "body": "Montserrat-Variable.ttf",      # chat bubbles, credits
}
_INDIC_FONTS = {                            # Devanagari + Latin
    "impact": "Khand-Bold.ttf",
    "heavy": "Baloo2-ExtraBold.ttf",
    "body": "Mukta-Bold.ttf",
}
_FILES = _LATIN_FONTS if config.LANGUAGE == "english" else _INDIC_FONTS

TEXTS = {
    "hindi": dict(expectation="उम्मीद", reality="हकीकत", source="स्रोत",
                  labels={"bollywood": "बॉलीवुड गॉसिप", "viral": "वायरल", "cricket": "क्रिकेट",
                          "desh": "देश की खबर", "tech": "टेक", "money": "पैसा", "pop": "मनोरंजन",
                          "world": "दुनिया"}),
    "hinglish": dict(expectation="EXPECTATION", reality="REALITY", source="news",
                     labels={"bollywood": "BOLLYWOOD GOSSIP", "viral": "VIRAL", "cricket": "CRICKET",
                             "desh": "DESH KI KHABAR"}),
    "english": dict(expectation="EXPECTATION", reality="REALITY", source="news",
                    labels={"tech": "TECH NEWS", "money": "MONEY NEWS", "pop": "POP CULTURE",
                            "world": "WORLD NEWS", "bollywood": "BOLLYWOOD", "viral": "VIRAL",
                            "cricket": "CRICKET", "desh": "INDIA NEWS"}),
}
T = TEXTS.get(config.LANGUAGE, TEXTS["hindi"])


def check_text_support():
    """Hindi needs Pillow's complex-script layout (libraqm) or letters come out jumbled."""
    from PIL import features
    if config.LANGUAGE == "hindi" and not features.check("raqm"):
        raise SystemExit(
            "Hindi text needs libraqm for correct rendering.\n"
            "  Ubuntu/Debian: sudo apt install libraqm0 libfribidi0\n"
            "  macOS:         brew install libraqm\n"
            "Then reinstall Pillow: pip install --force-reinstall Pillow")


@lru_cache(maxsize=256)
def font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    path = FONTS_DIR / _FILES[kind]
    candidates = [str(path)] + _FALLBACKS
    for c in candidates:
        if Path(c).exists():
            f = ImageFont.truetype(c, size)
            if kind == "body" and c == str(path):
                try:
                    f.set_variation_by_axes([700])
                except Exception:
                    pass
            return f
    return ImageFont.load_default(size)


def clean_text(text: str) -> str:
    """Drop emoji / symbols the fonts can't draw."""
    out = []
    for ch in text or "":
        if ord(ch) < 0x2000 or ch in "\u200c\u200d\u2018\u2019\u201c\u201d\u2013\u2014\u2026\u20ac\u00a3\u20b9":
            out.append(ch)
    return " ".join("".join(out).split())


# ---------------------------------------------------------------------------
# Text layout
# ---------------------------------------------------------------------------
_measure = ImageDraw.Draw(Image.new("L", (1, 1)))


def text_w(text: str, f) -> int:
    return int(_measure.textlength(text, font=f))


def wrap(text: str, f, max_w: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if text_w(trial, f) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


_REF = "Ågjy कि हूँ र्प्र"  # tallest/deepest Latin + Devanagari shapes


@lru_cache(maxsize=256)
def vmetrics(f) -> tuple[int, int]:
    """(top offset, visual height) of a text line, measured from real glyph shapes.
    Hindi fonts reserve a lot of empty space; this keeps text centred in boxes."""
    l, t, r, b = _measure.textbbox((0, 0), _REF, font=f)
    return t, b - t


def fit(text: str, kind: str, max_w: int, max_h: int, start: int, minimum: int, spacing=1.22):
    size = start
    while True:
        f = font(kind, size)
        lines = wrap(text, f, max_w)
        line_h = int(vmetrics(f)[1] * spacing)
        widest = max((text_w(l, f) for l in lines), default=0)
        if (len(lines) * line_h <= max_h and widest <= max_w) or size <= minimum:
            return f, lines, line_h
        size -= 4


# ---------------------------------------------------------------------------
# Layer builders (each returns an RGBA image, built once per reel)
# ---------------------------------------------------------------------------
def shadowed(img: Image.Image, radius=18, offset=(0, 14), opacity=110) -> Image.Image:
    pad = radius * 3
    out = Image.new("RGBA", (img.width + pad * 2, img.height + pad * 2), (0, 0, 0, 0))
    shadow = Image.new("RGBA", img.size, (0, 0, 0, opacity))
    shadow.putalpha(img.getchannel("A").point(lambda a: a * opacity // 255))
    out.paste(shadow, (pad + offset[0], pad + offset[1]), shadow)
    out = out.filter(ImageFilter.GaussianBlur(radius))
    out.alpha_composite(img, (pad, pad))
    out.info["pad"] = pad
    return out


def pill(text: str, bg, fg, size=54) -> Image.Image:
    if config.LANGUAGE != "english":
        size = int(size * 1.18)  # Devanagari reads smaller at the same size
    f = font("heavy", size)
    tw = text_w(text, f)
    top, vh = vmetrics(f)
    w, h = tw + 64, vh + 34
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=h // 2, fill=bg)
    d.text((32, 17 - top), text, font=f, fill=fg)
    return shadowed(img, radius=10, offset=(0, 8), opacity=90)


class Card:
    """White rounded card whose words can be revealed one at a time."""

    def __init__(self, text: str, max_w=CONTENT_W, max_h=560, start=76, minimum=40,
                 bg=WHITE, fg=INK, kind="heavy", pad=48):
        self.f, self.lines, self.line_h = fit(text, kind, max_w - 2 * pad, max_h - 2 * pad, start, minimum)
        self.pad, self.bg, self.fg = pad, bg, fg
        widest = max(text_w(l, self.f) for l in self.lines)
        self.w = min(max_w, widest + 2 * pad)
        top, vh = vmetrics(self.f)
        self.y_off = -top
        self.h = (len(self.lines) - 1) * self.line_h + vh + 2 * pad
        self.words = [(li, w) for li, line in enumerate(self.lines) for w in line.split()]
        self._cache: dict[int, Image.Image] = {}

    @property
    def n_words(self) -> int:
        return len(self.words)

    def image(self, visible: int | None = None) -> Image.Image:
        visible = self.n_words if visible is None else max(0, min(self.n_words, visible))
        if visible in self._cache:
            return self._cache[visible]
        img = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((0, 0, self.w - 1, self.h - 1), radius=36, fill=self.bg)
        shown = 0
        for li, line in enumerate(self.lines):
            words = line.split()
            x = (self.w - text_w(line, self.f)) // 2
            y = self.pad + li * self.line_h + self.y_off
            for w in words:
                if shown >= visible:
                    break
                d.text((x, y), w, font=self.f, fill=self.fg)
                x += text_w(w + " ", self.f)
                shown += 1
        out = shadowed(img)
        self._cache[visible] = out
        return out


def impact_text(text: str, max_w=CONTENT_W - 60, max_h=520, start=170, minimum=70) -> Image.Image:
    text = text.upper()
    f, lines, line_h = fit(text, "impact", max_w, max_h, start, minimum, spacing=1.08)
    stroke = max(6, f.size // 16)
    widest = max(text_w(l, f) for l in lines)
    top, vh = vmetrics(f)
    w, h = widest + stroke * 4, (len(lines) - 1) * line_h + vh + stroke * 4
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        x = (w - text_w(line, f)) // 2
        d.text((x, stroke * 2 + i * line_h - top), line, font=f, fill=WHITE,
               stroke_width=stroke, stroke_fill=(0, 0, 0))
    return shadowed(img, radius=14, offset=(0, 12), opacity=120)


def icon(kind: str, size=230) -> Image.Image:
    s = size * 3  # draw big then downsample for smooth edges
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((0, 0, s - 1, s - 1), fill=RED if kind == "no" else GREEN)
    lw = s // 9
    if kind == "no":
        a, b = int(s * 0.3), int(s * 0.7)
        d.line((a, a, b, b), fill=WHITE, width=lw)
        d.line((a, b, b, a), fill=WHITE, width=lw)
    else:
        d.line((int(s * .26), int(s * .52), int(s * .43), int(s * .69), int(s * .75), int(s * .33)),
               fill=WHITE, width=lw, joint="curve")
    img = img.resize((size, size), Image.LANCZOS)
    return shadowed(img, radius=10, offset=(0, 8), opacity=90)


def bubble(text: str, mine: bool, max_w=700) -> Image.Image:
    f, lines, line_h = fit(text, "body", max_w - 68, 400, 52, 34, spacing=1.3)
    widest = max(text_w(l, f) for l in lines)
    top, vh = vmetrics(f)
    w, h = widest + 68, (len(lines) - 1) * line_h + vh + 48
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    bg, fg = ((10, 132, 255), WHITE) if mine else ((236, 236, 241), INK)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=min(44, h // 2), fill=bg)
    for i, l in enumerate(lines):
        d.text((34, 24 + i * line_h - top), l, font=f, fill=fg)
    return shadowed(img, radius=10, offset=(0, 6), opacity=70)


def typing_dots(mine: bool, t: float) -> Image.Image:
    w, h = 150, 84
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    bg = (10, 132, 255) if mine else (236, 236, 241)
    dot = (255, 255, 255) if mine else (130, 130, 140)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=h // 2, fill=bg)
    for i in range(3):
        lift = 8 * max(0, math.sin(t * 9 - i * 0.9))
        cx, cy = 42 + i * 33, h // 2 - lift
        d.ellipse((cx - 10, cy - 10, cx + 10, cy + 10), fill=dot)
    return img


def small_text(text: str, size=38, alpha=215) -> Image.Image:
    f = font("body", size)
    w = text_w(text, f) + 8
    asc, desc = f.getmetrics()
    img = Image.new("RGBA", (w, asc + desc + 8), (0, 0, 0, 0))
    ImageDraw.Draw(img).text((4, 4), text, font=f, fill=(255, 255, 255, alpha),
                             stroke_width=2, stroke_fill=(0, 0, 0, 110))
    return img


# ---------------------------------------------------------------------------
# Animation helpers
# ---------------------------------------------------------------------------
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease_out_cubic(t):
    t = clamp(t)
    return 1 - (1 - t) ** 3


def ease_out_back(t, s=1.9):
    t = clamp(t) - 1
    return t * t * ((s + 1) * t + s) + 1


def with_alpha(img: Image.Image, a: float) -> Image.Image:
    if a >= 0.999:
        return img
    out = img.copy()
    out.putalpha(img.getchannel("A").point(lambda v: int(v * a)))
    return out


def scaled(img: Image.Image, s: float) -> Image.Image:
    if abs(s - 1) < 0.004:
        return img
    return img.resize((max(1, int(img.width * s)), max(1, int(img.height * s))), Image.BILINEAR)


def paste(base: Image.Image, img: Image.Image, cx: float, top: float):
    """Alpha-composite img centred horizontally on cx with its visible top at `top`."""
    pad = img.info.get("pad", 0)
    x, y = int(cx - img.width / 2), int(top - pad)
    sx, sy = max(0, -x), max(0, -y)
    if sx >= img.width or sy >= img.height:
        return
    crop = img.crop((sx, sy, min(img.width, W - x), min(img.height, H - y)))
    base.alpha_composite(crop, (x + sx, y + sy))


def pop(base, img, cx, top, t, dur=0.38, shake=0.0):
    """Pop-in (scale + fade) starting at local time t=0."""
    if t < 0:
        return
    k = t / dur
    s = 0.55 + 0.45 * ease_out_back(k)
    layer = with_alpha(scaled(img, s), clamp(k * 3))
    pad = img.info.get("pad", 0)
    layer.info["pad"] = int(pad * s)
    dx = dy = 0.0
    if shake and t < 0.5:
        amp = shake * (1 - t / 0.5)
        dx, dy = amp * math.sin(t * 90), amp * math.cos(t * 70)
    vis_h = img.height - 2 * pad
    paste(base, layer, cx + dx, top + dy + vis_h * (1 - s) / 2)


def slide(base, img, cx, top, t, dur=0.4, dy=90, dx=0):
    if t < 0:
        return
    k = ease_out_cubic(t / dur)
    paste(base, with_alpha(img, clamp(t / dur * 1.6)), cx + dx * (1 - k), top + dy * (1 - k))


def visible_h(img) -> int:
    return img.height - 2 * img.info.get("pad", 0)


# ---------------------------------------------------------------------------
# Background
# ---------------------------------------------------------------------------
class Background:
    def __init__(self, theme: dict, seed: int):
        rnd = random.Random(seed)
        c = np.array(theme["bg"], dtype=np.float32)
        tall = H + 600
        y = np.linspace(0, 1, tall)[:, None]
        grad = np.where(y < 0.5, c[0] + (c[1] - c[0]) * (y / 0.5),
                        c[1] + (c[2] - c[1]) * ((y - 0.5) / 0.5))          # (tall, 3)
        grad = np.ascontiguousarray(np.broadcast_to(grad[:, None, :], (tall, W, 3)))
        self.tall = Image.fromarray(grad.astype(np.uint8), "RGB").convert("RGBA")
        self.blobs = []
        for i in range(3):
            r = rnd.randint(230, 330)
            spr = Image.new("RGBA", (r * 3, r * 3), (0, 0, 0, 0))
            col = theme["blobs"][i % len(theme["blobs"])]
            ImageDraw.Draw(spr).ellipse((r, r, 2 * r, 2 * r), fill=(*col, 120))
            spr = spr.filter(ImageFilter.GaussianBlur(r // 2))
            self.blobs.append((spr, rnd.uniform(0, 6.28), rnd.uniform(0.25, 0.5),
                               rnd.uniform(0.15, 0.85), rnd.uniform(0.15, 0.85)))

    def frame(self, t: float) -> Image.Image:
        off = int(300 + 300 * math.sin(t * 0.35))
        img = self.tall.crop((0, off, W, off + H))
        for spr, ph, sp, fx, fy in self.blobs:
            cx = W * fx + 220 * math.sin(t * sp + ph)
            cy = H * fy + 260 * math.cos(t * sp * 0.8 + ph)
            paste(img, spr, cx, cy - spr.height / 2)
        return img


# ---------------------------------------------------------------------------
# Scenes: each returns (draw_fn(frame, t), duration, punch_time, sfx events)
# ---------------------------------------------------------------------------
def centre_shift(total_h: float) -> int:
    """How far to push content down so it sits slightly above the middle of the safe area."""
    return int(max(0, (BOTTOM - TOP - total_h) * 0.42))


def _label_for(meme: dict) -> str:
    lab = clean_text(meme.get("label") or "").strip()
    return lab.upper() if lab else T["labels"].get(meme.get("theme"), "NEWS")


def scene_setup_punchline(meme, theme):
    label = _label_for(meme)
    is_breaking = "BREAKING" in label or "ब्रेकिंग" in label
    lab = pill(label, RED if is_breaking else theme["accent"], WHITE if is_breaking else INK)
    card = Card(clean_text(meme.get("setup", "")), max_h=560)
    room = BOTTOM - (TOP + visible_h(lab) + 40 + card.h + 60)
    punch = impact_text(clean_text(meme.get("punchline", "")), max_h=max(260, room))
    total = visible_h(lab) + 40 + card.h + 60 + visible_h(punch)
    lab_top = TOP + centre_shift(total)
    card_top = lab_top + visible_h(lab) + 40
    punch_top = card_top + card.h + 60

    reveal_start, per_word = 0.45, 0.11
    reveal_end = reveal_start + min(2.6, card.n_words * per_word)
    t_p = max(2.2, reveal_end + 0.75)
    dur = min(13.0, t_p + 4.8)

    def draw(fr, t):
        pop(fr, lab, W / 2, lab_top, t)
        if t >= 0.25:
            words = card.n_words if t >= reveal_end else int((t - reveal_start) / per_word) + 1
            slide(fr, card.image(max(0, words)), W / 2, card_top, t - 0.25)
        pop(fr, punch, W / 2, punch_top, t - t_p, dur=0.32, shake=16)

    return draw, dur, t_p, [("blip", 0.05), ("boom", t_p)]


def scene_versus(meme, theme):
    header = clean_text(meme.get("setup") or "")
    hdr = Card(header, max_h=260, start=60, minimum=36, bg=theme["accent"]) if header else None
    y0 = TOP + (hdr.h + 50 if hdr else 0)
    icon_size = 220
    text_w_max = CONTENT_W - icon_size - 40
    room = (BOTTOM - y0 - 60) // 2
    no_card = Card(clean_text(meme.get("versus_no", "")), max_w=text_w_max, max_h=room, start=66)
    yes_card = Card(clean_text(meme.get("versus_yes", "")), max_w=text_w_max, max_h=room, start=66)
    no_i, yes_i = icon("no", icon_size), icon("yes", icon_size)
    row1_h = max(no_card.h, icon_size)
    r2h = max(yes_card.h, icon_size)
    shift = centre_shift((y0 - TOP) + row1_h + 60 + r2h)
    hdr_top, y0 = TOP + shift, y0 + shift
    row2_top = y0 + row1_h + 60
    icon_cx = MARGIN + icon_size / 2
    text_cx = MARGIN + icon_size + 40 + text_w_max / 2

    t1 = 0.35
    t_p = t1 + 0.6 + min(2.0, no_card.n_words * 0.16) + 0.6
    dur = min(12.0, t_p + 4.6)

    def draw(fr, t):
        if hdr:
            slide(fr, hdr.image(), W / 2, hdr_top, t)
        pop(fr, no_i, icon_cx, y0 + (row1_h - icon_size) / 2, t - t1)
        slide(fr, no_card.image(), text_cx, y0 + (row1_h - no_card.h) / 2, t - t1 - 0.1, dx=160, dy=0)
        pop(fr, yes_i, icon_cx, row2_top + (r2h - icon_size) / 2, t - t_p, shake=10)
        pop(fr, yes_card.image(), text_cx, row2_top + (r2h - yes_card.h) / 2, t - t_p - 0.05, shake=14)

    return draw, dur, t_p, [("blip", t1), ("boom", t_p)]


def scene_expectation_reality(meme, theme):
    p1 = pill(T["expectation"], theme["accent"], INK, size=48)
    p2 = pill(T["reality"], RED, WHITE, size=48)
    exp = Card(clean_text(meme.get("expectation", "")), max_h=420, start=70)
    fixed = visible_h(p1) + 30 + exp.h + 80 + visible_h(p2) + 30
    real = impact_text(clean_text(meme.get("reality", "")), max_h=max(240, BOTTOM - TOP - fixed))
    p1_top = TOP + centre_shift(fixed + visible_h(real))
    y_exp = p1_top + visible_h(p1) + 30
    y_p2 = y_exp + exp.h + 80
    y_real = y_p2 + visible_h(p2) + 30

    t_p = max(2.4, 0.6 + exp.n_words * 0.12 + 1.0)
    dur = min(12.0, t_p + 4.6)

    def draw(fr, t):
        pop(fr, p1, W / 2, p1_top, t)
        slide(fr, exp.image(), W / 2, y_exp, t - 0.25)
        pop(fr, p2, W / 2, y_p2, t - t_p + 0.15)
        pop(fr, real, W / 2, y_real, t - t_p, shake=16)

    return draw, dur, t_p, [("blip", 0.05), ("boom", t_p)]


def scene_chat(meme, theme):
    header = clean_text(meme.get("setup") or "")
    msgs = [m for m in (meme.get("chat") or []) if clean_text(m.get("text", ""))][:5]
    if not msgs:
        msgs = [{"from": "me", "text": clean_text(meme.get("punchline") or "...")}]
    for max_w in (720, 680, 640, 600):
        hdr = Card(header, max_h=300, start=58, minimum=34) if header else None
        bubbles = [bubble(clean_text(m["text"]), m.get("from") == "me", max_w) for m in msgs]
        y0 = TOP + (hdr.h + 50 if hdr else 0)
        total = sum(visible_h(b) + 26 for b in bubbles)
        if y0 + total <= BOTTOM:
            break
    times = [0.9 + i * 1.75 for i in range(len(bubbles))]
    t_p = times[-1]
    dur = min(14.0, t_p + 3.8)
    shift = centre_shift((y0 - TOP) + total)
    hdr_top, y = TOP + shift, y0 + shift
    tops = []
    for b in bubbles:
        tops.append(y)
        y += visible_h(b) + 26

    def draw(fr, t):
        if hdr:
            slide(fr, hdr.image(), W / 2, hdr_top, t)
        for i, (b, m, tb, top) in enumerate(zip(bubbles, msgs, times, tops)):
            mine = m.get("from") == "me"
            cx = (W - MARGIN - b.width / 2 + b.info["pad"]) if mine else (MARGIN + b.width / 2 - b.info["pad"])
            if tb - 0.75 <= t < tb:
                dots = typing_dots(mine, t)
                dcx = W - MARGIN - dots.width / 2 if mine else MARGIN + dots.width / 2
                paste(fr, dots, dcx, top)
            pop(fr, b, cx, top, t - tb, dur=0.28, shake=10 if i == len(bubbles) - 1 else 0)

    events = [("blip", tb) for tb in times[:-1]] + [("boom", t_p)]
    return draw, dur, t_p, events


SCENES = {
    "setup_punchline": scene_setup_punchline,
    "versus": scene_versus,
    "expectation_reality": scene_expectation_reality,
    "chat": scene_chat,
}


# ---------------------------------------------------------------------------
# Audio
# ---------------------------------------------------------------------------
SR = 48000


# ---------------------------------------------------------------------------
# Main entry
# ---------------------------------------------------------------------------
def render_reel(meme: dict, out_path: Path, seed: int | None = None) -> dict:
    check_text_support()
    theme = THEMES.get(meme.get("theme"), THEMES["world"])
    scene = SCENES.get(meme.get("format"), scene_setup_punchline)
    draw, dur, t_p, events = scene(meme, theme)
    seed = seed if seed is not None else random.randint(0, 10**6)
    bg = Background(theme, seed)

    handle = small_text(IG_HANDLE or "", size=40, alpha=235) if IG_HANDLE else None
    src = small_text(f"{T['source']}: {clean_text(meme.get('source', ''))}", size=30, alpha=190) if meme.get("source") else None

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        from . import audio
        wav = Path(tmp) / "mix.wav"
        audio.write_wav(wav, audio.mix(dur, meme.get("mood") or "comedy", events, None, seed))
        cmd = ["ffmpeg", "-y", "-loglevel", "error",
               "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
               "-i", str(wav), "-map", "0:v", "-map", "1:a",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
               "-profile:v", "high", "-g", str(FPS * 2),
               "-c:a", "aac", "-b:a", "128k", "-ar", str(SR), "-ac", "2",
               "-t", f"{dur:.2f}", "-movflags", "+faststart", str(out_path)]

        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        n_frames = int(dur * FPS)
        for i in range(n_frames):
            t = i / FPS
            fr = bg.frame(t)
            draw(fr, t)
            if handle:
                paste(fr, handle, W / 2, BOTTOM + 30)
            if src:
                paste(fr, src, W / 2, BOTTOM + 85)
            if 0 <= t - t_p < 0.16:  # white flash on the punchline
                a = 0.38 * (1 - (t - t_p) / 0.16)
                fr = Image.blend(fr, Image.new("RGBA", fr.size, (255, 255, 255, 255)), a)
            proc.stdin.write(fr.convert("RGB").tobytes())
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg failed while encoding the reel")

    return {"path": str(out_path), "duration": dur, "thumb_offset_ms": int((t_p + 0.8) * 1000)}
