"""
Original cartoon characters, drawn from scratch with Pillow.

Characters are archetypes (Mummy, Neta ji, the Cricketer, the Filmi Star...),
never likenesses of real people. Each can show an expression, a gesture,
blink, and open its mouth in 4 steps for lip-sync.

Sprites are drawn at 2x and downsampled for smooth edges, then cached.
"""
from __future__ import annotations

import math
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from .settings import FONTS_DIR

CW, CH = 520, 880          # sprite size at 1x (upper body, cut at the waist)
S = 2                      # supersampling factor

SKIN = {
    "light": (236, 188, 150), "wheat": (222, 166, 120), "medium": (198, 138, 94),
    "tan": (176, 116, 76), "deep": (140, 88, 58),
}
BLACK = (28, 24, 24)
HAIR_BLACK = (34, 28, 30)
HAIR_GREY = (150, 150, 155)
WHITE = (255, 255, 255)

# archetype -> look. outfit colours are (main, secondary)
ARCHETYPES = {
    "aam_aadmi":  dict(gender="male", skin="medium", hair="short", hair_color=HAIR_BLACK, outfit="tshirt", colors=((20, 150, 140), (240, 240, 240))),
    "dost":       dict(gender="male", skin="wheat", hair="curly", hair_color=HAIR_BLACK, outfit="tshirt", colors=((250, 196, 40), (40, 40, 40))),
    "behen":      dict(gender="female", skin="wheat", hair="ponytail", hair_color=(60, 36, 30), outfit="tshirt", colors=((236, 92, 150), (255, 255, 255)), extras=["earrings"]),
    "mummy":      dict(gender="female", skin="medium", hair="bun", hair_color=HAIR_BLACK, outfit="saree", colors=((150, 20, 60), (235, 180, 40)), extras=["bindi", "earrings"]),
    "aunty":      dict(gender="female", skin="wheat", hair="bun", hair_color=(70, 50, 50), outfit="saree", colors=((110, 50, 160), (250, 200, 60)), extras=["bindi", "glasses", "earrings"]),
    "papa":       dict(gender="male", skin="tan", hair="side_part", hair_color=(70, 66, 66), outfit="shirt", colors=((150, 190, 230), (255, 255, 255)), extras=["mustache", "glasses"]),
    "neta":       dict(gender="male", skin="tan", hair="bald_sides", hair_color=HAIR_GREY, outfit="neta", colors=((248, 246, 238), (190, 160, 110)), extras=["glasses", "mustache"]),
    "cricketer":  dict(gender="male", skin="medium", hair="short", hair_color=HAIR_BLACK, outfit="jersey", colors=((24, 82, 196), (255, 140, 30)), extras=["stubble"]),
    "star":       dict(gender="male", skin="light", hair="swoop", hair_color=HAIR_BLACK, outfit="leather", colors=((30, 30, 34), (245, 245, 245)), extras=["sunglasses", "stubble"]),
    "heroine":    dict(gender="female", skin="light", hair="long", hair_color=(70, 40, 30), outfit="dress", colors=((214, 30, 70), (255, 210, 80)), extras=["earrings"]),
    "influencer": dict(gender="male", skin="wheat", hair="short", hair_color=(90, 60, 40), outfit="hoodie", colors=((255, 120, 180), (255, 255, 255)), extras=["cap_back"], prop="phone"),
    "anchor":     dict(gender="male", skin="wheat", hair="side_part", hair_color=HAIR_BLACK, outfit="suit", colors=((30, 50, 110), (200, 30, 40)), prop="mic"),
    "troll":      dict(gender="male", skin="medium", hair="short", hair_color=HAIR_BLACK, outfit="hoodie", colors=((50, 52, 64), (120, 255, 160)), extras=["hood"], prop="laptop"),
    "boss":       dict(gender="male", skin="tan", hair="bald_sides", hair_color=(50, 46, 46), outfit="suit", colors=((90, 94, 104), (40, 90, 170)), extras=["glasses"]),
}
EXPRESSIONS = ["neutral", "happy", "laugh", "shocked", "angry", "smug", "sad", "confused", "cool", "crying_laugh"]

# expression -> default gesture
GESTURE_FOR = {"shocked": "hands_up", "angry": "hips", "confused": "shrug", "laugh": "idle",
               "sad": "idle", "smug": "idle", "cool": "idle", "crying_laugh": "facepalm"}


def gender_of(archetype: str) -> str:
    return ARCHETYPES.get(archetype, ARCHETYPES["aam_aadmi"])["gender"]


# ---------------------------------------------------------------------------
def _k(*v):
    return tuple(int(x * S) for x in v)


def _darker(c, f=0.75):
    return tuple(int(x * f) for x in c[:3])


def _ell(d, cx, cy, rx, ry, **kw):
    d.ellipse(_k(cx - rx, cy - ry, cx + rx, cy + ry), **kw)


def _arm(d, pts, sleeve, skin, w=56):
    p = [_k(*q) for q in pts]
    d.line(p[:2], fill=sleeve, width=w * S)
    d.line(p[1:], fill=sleeve, width=int(w * 0.9) * S)
    for q in p[:2]:
        r = w * S // 2
        d.ellipse((q[0] - r, q[1] - r, q[0] + r, q[1] + r), fill=sleeve)
    hx, hy = pts[-1]
    _ell(d, hx, hy, 34, 34, fill=skin, outline=_darker(skin, .8), width=2 * S)


ARM_POSES = {
    # (left shoulder, elbow, hand), (right shoulder, elbow, hand)  - "left" = viewer's left
    "idle": (((112, 480), (80, 660), (96, 840)), ((408, 480), (440, 660), (424, 840))),
    "hands_up": (((112, 480), (40, 430), (92, 285)), ((408, 480), (480, 430), (428, 285))),
    "shrug": (((112, 480), (52, 610), (18, 470)), ((408, 480), (468, 610), (502, 470))),
    "hips": (((112, 480), (22, 640), (96, 810)), ((408, 480), (498, 640), (424, 810))),
    "facepalm": (((112, 480), (80, 660), (96, 840)), ((408, 480), (440, 560), (300, 270))),
    "point": (((112, 480), (80, 660), (96, 840)), ((408, 480), (486, 400), (492, 250))),
    "mic": (((112, 480), (80, 660), (96, 840)), ((408, 480), (440, 600), (330, 470))),
    "phone": (((112, 480), (80, 660), (96, 840)), ((408, 480), (500, 470), (470, 300))),
    "laptop": (((112, 480), (120, 700), (190, 790)), ((408, 480), (400, 700), (330, 790))),
}


# ---------------------------------------------------------------------------
def _torso(d, outfit, c1, c2, skin):
    body = [_k(95, 440), _k(425, 440), _k(462, 880), _k(58, 880)]
    d.polygon(body, fill=c1)
    d.rounded_rectangle(_k(95, 430, 425, 520), radius=40 * S, fill=c1)
    if outfit == "tshirt":
        _ell(d, 260, 438, 62, 34, fill=skin)
        d.arc(_k(196, 404, 324, 474), 0, 180, fill=_darker(c1), width=8 * S)
    elif outfit == "shirt":
        d.polygon([_k(260, 470), _k(200, 428), _k(236, 500)], fill=c2)
        d.polygon([_k(260, 470), _k(320, 428), _k(284, 500)], fill=c2)
        d.line([_k(260, 480), _k(260, 880)], fill=_darker(c1), width=4 * S)
        for y in (560, 650, 740, 830):
            _ell(d, 260, y, 7, 7, fill=c2)
    elif outfit == "neta":  # white kurta + sleeveless jacket
        d.polygon([_k(95, 440), _k(222, 440), _k(222, 880), _k(58, 880)], fill=c2)
        d.polygon([_k(298, 440), _k(425, 440), _k(462, 880), _k(298, 880)], fill=c2)
        d.rectangle(_k(222, 420, 298, 452), fill=c1)
        for y in (520, 600, 680, 760):
            _ell(d, 260, y, 6, 6, fill=(200, 180, 120))
        d.rectangle(_k(332, 560, 392, 572), fill=_darker(c2, .8))
    elif outfit == "saree":
        d.polygon([_k(95, 440), _k(190, 430), _k(462, 760), _k(462, 880), _k(380, 880), _k(95, 560)], fill=c1)
        d.line([_k(190, 430), _k(462, 760)], fill=c2, width=16 * S)
        d.line([_k(95, 560), _k(380, 880)], fill=c2, width=10 * S)
        _ell(d, 260, 438, 56, 26, fill=skin)
    elif outfit == "jersey":
        d.polygon([_k(220, 432), _k(300, 432), _k(260, 500)], fill=skin)
        d.line([_k(220, 432), _k(260, 500), _k(300, 432)], fill=c2, width=10 * S)
        d.line([_k(110, 470), _k(70, 880)], fill=c2, width=14 * S)
        d.line([_k(410, 470), _k(450, 880)], fill=c2, width=14 * S)
        f = ImageFont.truetype(str(FONTS_DIR / "ArchivoBlack-Regular.ttf"), 110 * S)
        d.text(_k(260, 680), "99", font=f, fill=WHITE, anchor="mm")
    elif outfit == "suit":
        d.polygon([_k(220, 432), _k(300, 432), _k(290, 880), _k(230, 880)], fill=WHITE)
        d.polygon([_k(248, 470), _k(272, 470), _k(282, 700), _k(260, 730), _k(238, 700)], fill=c2)
        d.polygon([_k(222, 432), _k(180, 560), _k(250, 640)], fill=_darker(c1, .7))
        d.polygon([_k(298, 432), _k(340, 560), _k(270, 640)], fill=_darker(c1, .7))
    elif outfit == "leather":
        d.polygon([_k(215, 432), _k(305, 432), _k(300, 880), _k(220, 880)], fill=c2)
        d.polygon([_k(215, 432), _k(160, 560), _k(232, 600)], fill=(60, 60, 66))
        d.polygon([_k(305, 432), _k(360, 560), _k(288, 600)], fill=(60, 60, 66))
        d.line([_k(300, 600), _k(300, 880)], fill=(170, 170, 170), width=4 * S)
    elif outfit == "hoodie":
        d.arc(_k(180, 395, 340, 500), 10, 170, fill=_darker(c1), width=14 * S)
        d.line([_k(228, 470), _k(222, 580)], fill=c2, width=6 * S)
        d.line([_k(292, 470), _k(298, 580)], fill=c2, width=6 * S)
        d.rounded_rectangle(_k(170, 720, 350, 840), radius=30 * S, fill=_darker(c1, .85))
    elif outfit == "dress":
        d.polygon([_k(95, 440), _k(425, 440), _k(462, 880), _k(58, 880)], fill=c1)
        _ell(d, 260, 436, 90, 44, fill=skin)
        d.line([_k(120, 440), _k(170, 500)], fill=c2, width=6 * S)


def _hair_back(d, style, hc, cx=260, cy=250):
    if style == "long":
        d.rounded_rectangle(_k(96, 170, 424, 620), radius=120 * S, fill=hc)
    elif style == "ponytail":
        _ell(d, 410, 300, 50, 120, fill=hc)
    elif style == "bun":
        _ell(d, cx, 78, 62, 52, fill=hc)


def _hair_front(d, style, hc, cx=260):
    if style in ("short", "side_part", "swoop", "long", "ponytail", "bun", "curly"):
        d.chord(_k(104, 78, 416, 330), 180, 360, fill=hc)
    if style == "short":
        d.polygon([_k(110, 210), _k(140, 140), _k(200, 150), _k(150, 200)], fill=hc)
    elif style == "side_part":
        d.polygon([_k(106, 220), _k(120, 120), _k(330, 100), _k(410, 200), _k(300, 165), _k(190, 175)], fill=hc)
        d.line([_k(185, 110), _k(205, 175)], fill=_darker(hc, 1.6) if hc != HAIR_BLACK else (70, 64, 64), width=4 * S)
    elif style == "swoop":
        d.polygon([_k(104, 230), _k(110, 120), _k(260, 50), _k(420, 110), _k(416, 220), _k(330, 150), _k(220, 190)], fill=hc)
        d.chord(_k(170, 30, 400, 190), 180, 360, fill=hc)
    elif style == "curly":
        for x, y in [(130, 170), (170, 120), (220, 95), (275, 90), (330, 105), (375, 140), (400, 190), (115, 220)]:
            _ell(d, x, y, 48, 44, fill=hc)
    elif style in ("long", "ponytail", "bun"):
        d.polygon([_k(106, 240), _k(140, 120), _k(260, 92), _k(380, 120), _k(414, 240), _k(330, 160), _k(260, 150), _k(190, 160)], fill=hc)
        d.line([_k(260, 92), _k(260, 150)], fill=_darker(hc, .6), width=4 * S)
    elif style == "bald_sides":
        _ell(d, 116, 255, 22, 60, fill=hc)
        _ell(d, 404, 255, 22, 60, fill=hc)


def _eyes(d, expr, blink, look=(0, 0)):
    lx, rx, ey = 205, 315, 258
    big = 1.22 if expr == "shocked" else 1.0
    if blink or expr in ("laugh", "crying_laugh"):
        for x in (lx, rx):
            if expr in ("laugh", "crying_laugh"):
                d.arc(_k(x - 30, ey - 20, x + 30, ey + 30), 200, 340, fill=BLACK, width=8 * S)
            else:
                d.line([_k(x - 28, ey + 4), _k(x + 28, ey + 4)], fill=BLACK, width=7 * S)
        if expr == "crying_laugh":
            for x in (lx - 34, rx + 34):
                d.polygon([_k(x, ey + 14), _k(x - 14, ey + 50), _k(x + 14, ey + 50)], fill=(90, 180, 255))
                _ell(d, x, ey + 54, 14, 14, fill=(90, 180, 255))
        return
    pr = 11 if expr == "shocked" else 15
    for x in (lx, rx):
        _ell(d, x, ey, 33 * big, 38 * big, fill=WHITE, outline=BLACK, width=4 * S)
        _ell(d, x + look[0], ey + 4 + look[1], pr, pr, fill=BLACK)
        _ell(d, x + look[0] + 5, ey - 2 + look[1], 4, 4, fill=WHITE)
    lid = {"smug": 0.5, "angry": 0.35, "cool": 0.45, "sad": 0.2}.get(expr, 0)
    if lid:
        for x in (lx, rx):
            top = ey - 40
            d.chord(_k(x - 36, top - 2, x + 36, top + 76 * lid * 2), 180, 360, fill=SKIN_FILL[0])
            d.line([_k(x - 34, top + 76 * lid), _k(x + 34, top + 76 * lid)], fill=BLACK, width=5 * S)


SKIN_FILL = [(0, 0, 0)]  # set per draw (used to paint eyelids)


def _brows(d, expr, hc):
    lx, rx, y = 205, 315, 205
    ang = {"angry": 18, "sad": -16, "shocked": 0, "happy": -4, "laugh": -6, "smug": 0, "confused": 0,
           "cool": 6, "crying_laugh": -10}.get(expr, 0)
    lift = {"shocked": -24, "happy": -6, "laugh": -10, "sad": -4}.get(expr, 0)
    col = hc if hc != HAIR_GREY else (110, 110, 115)
    for side, x in ((-1, lx), (1, rx)):
        a = math.radians(ang) * -side
        dy = 0
        if expr == "smug" and side == 1:
            dy = -18
        if expr == "confused":
            dy = -20 if side == -1 else 6
        x0, x1 = x - 30, x + 30
        y0 = y + lift + dy + math.sin(a) * 30
        y1 = y + lift + dy - math.sin(a) * 30
        d.line([_k(x0, y0), _k(x1, y1)], fill=col, width=11 * S)


def _mouth(d, expr, level):
    cx, cy = 260, 338
    open_h = [0, 16, 30, 46][level]
    if expr == "shocked":
        open_h = max(open_h, 34)
    if expr in ("laugh", "crying_laugh"):
        open_h = max(open_h, 40)
    smiley = expr in ("happy", "laugh", "crying_laugh", "smug", "cool")
    if open_h == 0:
        if smiley:
            if expr in ("smug", "cool"):
                d.arc(_k(cx - 40, cy - 30, cx + 50, cy + 14), 20, 150, fill=BLACK, width=7 * S)
            else:
                d.arc(_k(cx - 46, cy - 36, cx + 46, cy + 18), 20, 160, fill=BLACK, width=7 * S)
        elif expr in ("sad", "angry"):
            d.arc(_k(cx - 40, cy + 2, cx + 40, cy + 50), 200, 340, fill=BLACK, width=7 * S)
        elif expr == "confused":
            pts = [_k(cx - 34 + i * 17, cy + (6 if i % 2 else -4)) for i in range(5)]
            d.line(pts, fill=BLACK, width=6 * S, joint="curve")
        else:
            d.arc(_k(cx - 36, cy - 20, cx + 36, cy + 10), 30, 150, fill=BLACK, width=7 * S)
        return
    w = 44 if expr != "shocked" else 32
    mouth_col, tongue = (90, 20, 30), (230, 100, 110)
    if smiley:
        d.chord(_k(cx - w - 6, cy - open_h * 0.6 - 10, cx + w + 6, cy + open_h + 8), 0, 180, fill=mouth_col)
        d.chord(_k(cx - w + 4, cy - 6, cx + w - 4, cy + 14), 180, 360, fill=WHITE)
        _ell(d, cx, cy + open_h * 0.55, w * 0.5, open_h * 0.3 + 2, fill=tongue)
    elif expr == "angry":
        d.rounded_rectangle(_k(cx - w, cy - open_h / 2, cx + w, cy + open_h / 2 + 6), radius=10 * S, fill=mouth_col)
        d.rectangle(_k(cx - w + 6, cy - open_h / 2 + 2, cx + w - 6, cy - open_h / 2 + 12), fill=WHITE)
    else:
        _ell(d, cx, cy + 4, w * (0.7 if expr == "shocked" else 0.85), open_h / 2 + 6, fill=mouth_col)
        _ell(d, cx, cy + 4 + open_h * 0.25, w * 0.4, open_h * 0.18 + 2, fill=tongue)


def _face_extras(d, extras, expr, hc, skin):
    if "stubble" in extras:
        d.chord(_k(150, 250, 370, 425), 20, 160, fill=_darker(skin, .82))
    if "mustache" in extras:
        col = hc if hc != HAIR_GREY else (120, 120, 125)
        _ell(d, 232, 312, 30, 12, fill=col)
        _ell(d, 288, 312, 30, 12, fill=col)
    if "bindi" in extras:
        _ell(d, 260, 214, 8, 8, fill=(200, 20, 40))
    if "glasses" in extras and expr != "cool":
        for x in (205, 315):
            _ell(d, x, 258, 44, 42, outline=BLACK, width=6 * S)
        d.line([_k(249, 252), _k(271, 252)], fill=BLACK, width=6 * S)
    if "sunglasses" in extras or expr == "cool":
        d.rounded_rectangle(_k(150, 225, 252, 292), radius=24 * S, fill=(15, 15, 20))
        d.rounded_rectangle(_k(268, 225, 370, 292), radius=24 * S, fill=(15, 15, 20))
        d.line([_k(250, 245), _k(270, 245)], fill=(15, 15, 20), width=8 * S)
        d.line([_k(170, 240), _k(200, 236)], fill=(120, 120, 140), width=5 * S)
        d.line([_k(288, 240), _k(318, 236)], fill=(120, 120, 140), width=5 * S)


def _props_front(d, prop, c1, c2):
    if prop == "mic":
        d.rounded_rectangle(_k(318, 440, 342, 560), radius=8 * S, fill=(40, 40, 46))
        _ell(d, 330, 420, 30, 30, fill=(80, 80, 90))
        d.rectangle(_k(312, 470, 348, 500), fill=c2)
    elif prop == "phone":
        d.rounded_rectangle(_k(440, 180, 510, 310), radius=12 * S, fill=(20, 20, 24))
        d.rounded_rectangle(_k(446, 188, 504, 302), radius=8 * S, fill=(120, 200, 255))
    elif prop == "laptop":
        d.polygon([_k(120, 700), _k(400, 700), _k(430, 880), _k(90, 880)], fill=(70, 72, 80))
        d.polygon([_k(140, 712), _k(380, 712), _k(404, 868), _k(116, 868)], fill=c2)


@lru_cache(maxsize=512)
def sprite(archetype: str, expr: str = "neutral", mouth: int = 0, blink: bool = False,
           gesture: str | None = None) -> Image.Image:
    a = ARCHETYPES.get(archetype, ARCHETYPES["aam_aadmi"])
    expr = expr if expr in EXPRESSIONS else "neutral"
    skin = SKIN[a["skin"]]
    SKIN_FILL[0] = skin
    hc = a["hair_color"]
    c1, c2 = a["colors"]
    extras = a.get("extras", [])
    prop = a.get("prop")
    gesture = gesture or (prop if prop in ("mic", "phone", "laptop") else GESTURE_FOR.get(expr, "idle"))
    if gesture not in ARM_POSES:
        gesture = "idle"

    img = Image.new("RGBA", (CW * S, CH * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    if "hood" in extras:
        _ell(d, 260, 250, 190, 205, fill=_darker(c1, .9))
    _hair_back(d, a["hair"], hc)
    _torso(d, a["outfit"], c1, c2, skin)
    d.rectangle(_k(228, 380, 292, 450), fill=_darker(skin, .92))  # neck

    (l_sh, l_el, l_ha), (r_sh, r_el, r_ha) = ARM_POSES[gesture]
    hands_front = gesture in ("hands_up", "facepalm", "point", "mic", "phone")
    if not hands_front:
        _arm(d, [l_sh, l_el, l_ha], c1 if a["outfit"] != "neta" else c2, skin)
        _arm(d, [r_sh, r_el, r_ha], c1 if a["outfit"] != "neta" else c2, skin)

    # head
    _ell(d, 108, 268, 22, 34, fill=skin)   # ears
    _ell(d, 412, 268, 22, 34, fill=skin)
    if "earrings" in extras:
        _ell(d, 106, 316, 10, 10, fill=(240, 190, 40))
        _ell(d, 414, 316, 10, 10, fill=(240, 190, 40))
    _ell(d, 260, 250, 152, 168, fill=skin)
    if expr == "angry":
        overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(overlay).ellipse(_k(108, 82, 412, 418), fill=(230, 40, 40, 55))
        img.alpha_composite(overlay)
        d = ImageDraw.Draw(img)
    if expr not in ("angry", "sad"):  # blush (alpha-blended)
        overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        _ell(od, 175, 322, 26, 15, fill=(240, 110, 110, 80))
        _ell(od, 345, 322, 26, 15, fill=(240, 110, 110, 80))
        img.alpha_composite(overlay)
        d = ImageDraw.Draw(img)
    _hair_front(d, a["hair"], hc)
    if "cap_back" in extras:
        d.chord(_k(108, 70, 412, 300), 180, 360, fill=c1)
        d.rounded_rectangle(_k(330, 140, 450, 170), radius=12 * S, fill=_darker(c1, .8))
    if "hood" in extras:
        d.arc(_k(96, 60, 424, 450), 200, 340, fill=_darker(c1, .7), width=26 * S)

    _face_extras(d, ["stubble"] if "stubble" in extras else [], expr, hc, skin)
    look = {"confused": (8, -8), "smug": (8, 0), "sad": (0, 6)}.get(expr, (0, 0))
    _eyes(d, expr, blink, look)
    _brows(d, expr, hc)
    d.arc(_k(244, 270, 276, 306), 300, 60, fill=_darker(skin, .7), width=5 * S)   # nose
    _face_extras(d, [e for e in extras if e != "stubble"], expr, hc, skin)
    _mouth(d, expr, mouth)

    if hands_front:
        _arm(d, [l_sh, l_el, l_ha], c1 if a["outfit"] != "neta" else c2, skin)
        _arm(d, [r_sh, r_el, r_ha], c1 if a["outfit"] != "neta" else c2, skin)
    if gesture == "point":
        d.rounded_rectangle(_k(482, 180, 500, 250), radius=8 * S, fill=skin)
    _props_front(d, prop, c1, c2)

    return img.resize((CW, CH), Image.LANCZOS)
