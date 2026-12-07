"""
Scene backgrounds ("sets") for story reels, drawn from scratch, plus emoji
stickers. Each set has a static background, a foreground that hides the
characters' waists (desk, sofa, podium...) and a light animation layer.
"""
from __future__ import annotations

import math
import random
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .settings import FONTS_DIR

W, H = 1080, 1920
WAIST_Y = 1540          # where characters are cut off by the foreground
SETTINGS = ["news_studio", "cricket_stadium", "film_set", "home", "office", "street",
            "rally_stage", "wedding", "social_feed"]


def _grad(c1, c2, h=H, w=W):
    y = np.linspace(0, 1, h)[:, None]
    g = np.array(c1, np.float32) + (np.array(c2, np.float32) - np.array(c1, np.float32)) * y
    return Image.fromarray(np.ascontiguousarray(np.broadcast_to(g[:, None, :], (h, w, 3))).astype(np.uint8)).convert("RGBA")


def _f(name, size):
    return ImageFont.truetype(str(FONTS_DIR / name), size)


def _glow(img, box, color, radius=40):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rectangle(box, fill=color)
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(radius)))


@lru_cache(maxsize=16)
def background(setting: str) -> tuple[Image.Image, Image.Image]:
    """(background, foreground) - foreground is transparent except the bottom props."""
    rnd = random.Random(setting)
    fg = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fg)

    if setting == "news_studio":
        bg = _grad((10, 18, 48), (24, 40, 96))
        d = ImageDraw.Draw(bg)
        for i, x in enumerate((60, 400, 740)):
            d.rounded_rectangle((x, 520, x + 280, 760), radius=18, fill=(20, 60, 140))
            _glow(bg, (x, 520, x + 280, 760), (60, 140, 255, 90), 30)
            d = ImageDraw.Draw(bg)
            for k in range(5):
                d.rectangle((x + 20, 550 + k * 38, x + 20 + rnd.randint(80, 240), 566 + k * 38), fill=(90, 160, 255))
        for k in range(12):
            d.line((0, 900 + k * 40, W, 860 + k * 40), fill=(30, 50, 110), width=2)
        fd.polygon([(0, 1500), (W, 1500), (W, H), (0, H)], fill=(36, 46, 80))
        fd.rectangle((0, 1490, W, 1512), fill=(200, 30, 40))
    elif setting == "cricket_stadium":
        bg = _grad((40, 110, 200), (150, 200, 245))
        d = ImageDraw.Draw(bg)
        d.polygon([(0, 700), (W, 640), (W, 1200), (0, 1200)], fill=(60, 64, 80))
        for k in range(900):
            x, y = rnd.randint(0, W), rnd.randint(660, 1190)
            if y > 700 - x * 60 / W:
                c = rnd.choice([(255, 150, 40), (30, 90, 200), (255, 255, 255), (40, 160, 70), (230, 60, 60)])
                d.ellipse((x - 5, y - 5, x + 5, y + 5), fill=c)
        for x in (120, 960):
            d.rectangle((x - 8, 300, x + 8, 700), fill=(150, 150, 160))
            d.rectangle((x - 70, 260, x + 70, 330), fill=(240, 240, 220))
            _glow(bg, (x - 90, 240, x + 90, 350), (255, 255, 220, 140), 40)
            d = ImageDraw.Draw(bg)
        d.rectangle((0, 1200, W, H), fill=(60, 150, 70))
        for k in range(0, H - 1200, 80):
            d.rectangle((0, 1200 + k, W, 1240 + k), fill=(70, 165, 80))
        fd.rectangle((0, 1480, W, H), fill=(20, 40, 120))
        fd.text((W // 2, 1560), "SIXER!  BOUNDARY!  CRICKET MANIA", font=_f("Anton-Regular.ttf", 60), fill=(255, 220, 60), anchor="mm")
    elif setting == "film_set":
        bg = _grad((20, 8, 24), (60, 20, 40))
        d = ImageDraw.Draw(bg)
        for x0, x1 in ((0, 170), (910, W)):
            d.rectangle((x0, 0, x1, H), fill=(140, 16, 30))
            for k in range(x0, x1, 34):
                d.line((k, 0, k, H), fill=(110, 10, 22), width=10)
        d.text((W // 2, 640), "LIGHTS · CAMERA · DRAMA", font=_f("Anton-Regular.ttf", 64), fill=(255, 210, 90), anchor="mm")
        fd.rectangle((0, 1480, W, H), fill=(50, 30, 26))
        fd.rectangle((0, 1480, W, 1500), fill=(240, 200, 90))
    elif setting == "home":
        bg = _grad((250, 226, 190), (236, 200, 160))
        d = ImageDraw.Draw(bg)
        d.rectangle((700, 560, 980, 900), fill=(150, 210, 250), outline=(120, 80, 50), width=16)
        d.line((840, 560, 840, 900), fill=(120, 80, 50), width=10)
        d.rectangle((110, 600, 330, 780), fill=(200, 120, 80), outline=(120, 80, 50), width=12)
        d.ellipse((160, 640, 280, 740), fill=(250, 200, 120))
        d.ellipse((480, 500, 600, 620), fill=(255, 255, 255), outline=(80, 60, 50), width=8)
        d.line((540, 560, 540, 520), fill=(40, 40, 40), width=6)
        d.line((540, 560, 570, 570), fill=(40, 40, 40), width=6)
        d.rectangle((0, 1250, W, H), fill=(170, 110, 70))
        fd.rounded_rectangle((-40, 1430, W + 40, H + 40), radius=60, fill=(200, 70, 60))
        fd.rounded_rectangle((-40, 1430, W + 40, 1500), radius=30, fill=(220, 90, 70))
    elif setting == "office":
        bg = _grad((210, 222, 236), (180, 196, 214))
        d = ImageDraw.Draw(bg)
        d.rectangle((620, 480, 1000, 900), fill=(230, 240, 250))
        for k in range(480, 900, 28):
            d.line((620, k, 1000, k), fill=(180, 190, 205), width=10)
        d.rectangle((80, 560, 300, 820), fill=(250, 250, 250), outline=(140, 150, 170), width=8)
        d.text((190, 690), "KPI", font=_f("ArchivoBlack-Regular.ttf", 60), fill=(200, 60, 60), anchor="mm")
        fd.rectangle((0, 1460, W, H), fill=(120, 84, 56))
        fd.rectangle((0, 1460, W, 1490), fill=(140, 100, 70))
        fd.rounded_rectangle((720, 1280, 1000, 1470), radius=14, fill=(30, 30, 36))
        fd.rectangle((740, 1300, 980, 1440), fill=(80, 170, 255))
    elif setting == "street":
        bg = _grad((255, 150, 90), (120, 70, 140))
        d = ImageDraw.Draw(bg)
        x = 0
        while x < W:
            w, h = rnd.randint(120, 220), rnd.randint(300, 700)
            d.rectangle((x, 1300 - h, x + w, 1300), fill=(60, 40, 80))
            for wx in range(x + 20, x + w - 30, 50):
                for wy in range(1300 - h + 30, 1280, 70):
                    if rnd.random() < 0.6:
                        d.rectangle((wx, wy, wx + 24, wy + 34), fill=(255, 220, 120))
            x += w + 10
        d.rectangle((0, 1300, W, H), fill=(70, 70, 80))
        fd.rectangle((0, 1470, W, H), fill=(150, 120, 90))
        fd.rectangle((40, 1380, 420, 1480), fill=(240, 200, 60))
        fd.text((230, 1430), "CHAI ₹10", font=_f("Anton-Regular.ttf", 64), fill=(140, 30, 20), anchor="mm")
    elif setting == "rally_stage":
        bg = _grad((120, 180, 240), (240, 220, 190))
        d = ImageDraw.Draw(bg)
        cols = [(255, 153, 51), (255, 255, 255), (19, 136, 8)]
        for k in range(14):
            x = k * 80
            d.line((x, 420 + (k % 2) * 10, x + 80, 420 + ((k + 1) % 2) * 10), fill=(90, 90, 90), width=3)
            d.polygon([(x + 10, 425), (x + 70, 425), (x + 40, 490)], fill=cols[k % 3])
        for k in range(300):
            x, y = rnd.randint(0, W), rnd.randint(1100, 1300)
            d.ellipse((x - 16, y - 16, x + 16, y + 16), fill=(60, 50, 60))
        fd.polygon([(260, 1400), (820, 1400), (860, H), (220, H)], fill=(140, 90, 50))
        fd.rectangle((240, 1390, 840, 1420), fill=(190, 140, 80))
        fd.rectangle((0, 1700, W, H), fill=(100, 60, 30))
    elif setting == "wedding":
        bg = _grad((110, 10, 40), (60, 6, 30))
        d = ImageDraw.Draw(bg)
        for row in range(4):
            y0 = 300 + row * 40
            for k in range(0, W, 26):
                y = y0 + 40 * math.sin(k / W * math.pi)
                d.ellipse((k - 12, y - 12, k + 12, y + 12), fill=(255, 150, 20) if (k // 26) % 2 else (255, 200, 40))
        for k in range(70):
            x, y = rnd.randint(0, W), rnd.randint(500, 1300)
            d.ellipse((x - 6, y - 6, x + 6, y + 6), fill=(255, 230, 150))
        fd.rectangle((0, 1470, W, H), fill=(90, 10, 30))
        fd.rectangle((0, 1470, W, 1500), fill=(240, 180, 40))
    elif setting == "social_feed":
        bg = _grad((40, 20, 90), (210, 40, 120))
        d = ImageDraw.Draw(bg)
        d.rounded_rectangle((150, 470, 930, 1160), radius=50, fill=(20, 20, 26))
        d.rounded_rectangle((170, 490, 910, 1140), radius=36, fill=(250, 250, 252))
        d.rectangle((170, 490, 910, 580), fill=(255, 255, 255))
        d.text((200, 535), "Comments", font=_f("Mukta-Bold.ttf", 46), fill=(20, 20, 20), anchor="lm")
        d.ellipse((840, 515, 880, 555), fill=(230, 40, 80))
        fd.rectangle((0, 1560, W, H), fill=(30, 14, 60))
    else:
        return background("home")
    return bg, fg


def animate(frame: Image.Image, setting: str, t: float, ticker: str = ""):
    """Small moving details drawn on top of the background."""
    d = ImageDraw.Draw(frame)
    if setting == "news_studio":
        d.rounded_rectangle((40, 470, 210, 520), radius=8, fill=(220, 30, 40))
        if int(t * 2) % 2 == 0:
            d.ellipse((58, 484, 80, 506), fill=(255, 255, 255))
        d.text((92, 495), "LIVE", font=_f("Anton-Regular.ttf", 40), fill=(255, 255, 255), anchor="lm")
    elif setting == "film_set":
        for i, base in enumerate((-0.4, 0.5)):
            ang = base + 0.25 * math.sin(t * 0.9 + i)
            layer = Image.new("RGBA", frame.size, (0, 0, 0, 0))
            x0 = 200 + i * 680
            pts = [(x0, 0), (x0 + 900 * math.sin(ang) - 160, 1500), (x0 + 900 * math.sin(ang) + 160, 1500)]
            ImageDraw.Draw(layer).polygon(pts, fill=(255, 240, 180, 38))
            frame.alpha_composite(layer)
    elif setting == "wedding":
        rnd = random.Random(int(t * 4))
        for _ in range(10):
            x, y = rnd.randint(0, W), rnd.randint(500, 1300)
            d.ellipse((x - 9, y - 9, x + 9, y + 9), fill=(255, 250, 200))
    elif setting == "cricket_stadium":
        rnd = random.Random(int(t * 6))
        for _ in range(40):
            x, y = rnd.randint(0, W), rnd.randint(680, 1190)
            d.ellipse((x - 4, y - 4, x + 4, y + 4), fill=(255, 255, 255))


# ---------------------------------------------------------------------------
# Emoji stickers
# ---------------------------------------------------------------------------
_EMOJI_FONTS = [
    "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf",
    "/usr/share/fonts/noto/NotoColorEmoji.ttf",
    "/System/Library/Fonts/Apple Color Emoji.ttc",
    "C:/Windows/Fonts/seguiemj.ttf",
]


@lru_cache(maxsize=64)
def emoji(char: str, size: int = 200) -> Image.Image | None:
    for p in _EMOJI_FONTS:
        if not Path(p).exists():
            continue
        try:
            native = 109 if "Noto" in p else (160 if "Apple" in p else 128)
            f = ImageFont.truetype(p, native)
            img = Image.new("RGBA", (native * 2, native * 2), (0, 0, 0, 0))
            ImageDraw.Draw(img).text((native // 2, native // 2), char, font=f, embedded_color=True)
            box = img.getbbox()
            if not box:
                continue
            img = img.crop(box)
            scale = size / max(img.size)
            return img.resize((int(img.width * scale), int(img.height * scale)), Image.LANCZOS)
        except Exception:
            continue
    return None
