"""Frame renderer. Distances and particle marks are schematic, not atomic trajectories."""

import math
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .topics import TOPICS

W, H = 1280, 720
WHITE = "#f0f6ff"
DIM = "#abc1d6"
TEAL = "#57ead5"
GOLD = "#ffcc70"
RED = "#ff8176"
BLUE = "#80afff"
INK = "#0a1529"
LINE = "#294158"
PALETTE = [
    "#ff6b75",
    "#ff8064",
    "#ff9654",
    "#ffb04a",
    "#ffd464",
    "#e1de68",
    "#b7e276",
    "#69df92",
    "#50dfba",
    "#48dcdf",
    "#56c7fd",
    "#6fa5ff",
    "#8f8afe",
    "#b287ff",
    "#cc82fe",
]


def ease(t):
    t = max(0, min(t, 1))
    return t * t * (3 - 2 * t)


@lru_cache
def font(size, bold):
    for path in (
        (
            "DejaVuSans-Bold.ttf",
            "arialbd.ttf",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        )
        if bold
        else (
            "DejaVuSans.ttf",
            "arial.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
        )
    ):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            pass
    raise OSError("Install DejaVu Sans or Arial")


@lru_cache
def background():
    y, x = np.ogrid[:H, :W]
    glow = np.exp(-((x - 630) ** 2 / 410000 + (y - 360) ** 2 / 100000))
    im = Image.fromarray(np.uint8([8, 16, 33] + glow[:, :, None] * [9, 23, 31]))
    d = ImageDraw.Draw(im)
    for x in range(40, 1260, 32):
        for y in range(195, 570, 32):
            d.point((x, y), fill="#36546a")
    return im


def ratio(a, b):
    return 10 ** (b - a)


def frame(topic, scene, index, t):
    im = background().copy()
    d = ImageDraw.Draw(im)

    def text(x, y, s, size=26, color=WHITE, bold=True, anchor="mm", limit=1140):
        while size > 17 and font(size, bold).getlength(s) > limit:
            size -= 1
        f = font(size, bold)
        l, u, r, b = d.textbbox((x, y), s, font=f, anchor=anchor)
        if l < 0 or r >= W or u < 0 or b >= H or r - l > limit + 4:
            raise ValueError("Text overflow: " + s)
        d.text((x, y), s, font=f, fill=color, anchor=anchor)

    def line(x, y, a, b, col=LINE, w=3):
        d.line((x, y, a, b), fill=col, width=w)

    def dot(x, y, r, c, edge=None, w=2):
        d.ellipse((x - r, y - r, x + r, y + r), fill=c, outline=edge, width=w)

    def atom(x, y, s, c, r=59):
        dot(x, y, r + 8, "#182d43", c)
        dot(x, y, r, c)
        text(x, y, s, round(r * 0.76), INK)

    def electron(x, y):
        dot(x, y, 17, INK, GOLD)
        text(x, y - 1, "−", 22, GOLD)

    def arrow(a, b, y, c=TEAL):
        line(a, y, b - 10, y, c, 4)
        d.polygon([(b, y), (b - 16, y - 10), (b - 16, y + 10)], fill=c)

    k = scene.kind
    p = ease((t - 0.10) / 0.68)
    pulse = math.sin(2 * math.pi * t)
    n = len(TOPICS[topic].scenes)
    for i in range(3):
        dot(76 + i * 15, 57 - 7 * (i % 2), 6, [TEAL, BLUE, GOLD][i])
    text(126, 54, "ChemMotion", 23, WHITE, True, "lm")
    text(640, 54, TOPICS[topic].label, 19, TEAL)
    text(1206, 54, f"0{index + 1}   /   0{n}", 19, DIM, True, "rm")
    line(72, 92, 1208, 92)
    text(640, 145 + 12 * (1 - ease(t * 6)), scene.title, 48)
    if k in ("scale", "neutral"):
        v = (
            7 - 5 * p
            if k == "scale"
            else 7 - 4 * math.sin(2 * math.pi * ease((t - 0.36) / 0.63))
        )
        x = 115 + 75 * v
        text(
            x,
            267,
            ("Lemon juice  ≈ 2" if k == "scale" and p == 1 else f"pH {v:.1f}"),
            29,
            WHITE,
        )
        d.polygon([(x - 11, 303), (x + 11, 303), (x, 316)], fill=WHITE)
        for j, c in enumerate(PALETTE):
            x = 115 + j * 75
            d.rounded_rectangle((x - 34, 331, x + 34, 421), 11, c)
            text(x, 376, str(j), 29, INK)
        for x, s, c in [
            (314, "ACIDIC", RED),
            (640, "NEUTRAL", TEAL),
            (964, "BASIC", BLUE),
        ]:
            text(x, 468, s, 23, c)
        text(640, 533, "Common range for aqueous solutions at 25 °C", 22, DIM, False)
    elif k in ("compare", "ratio"):
        for x, ph, c in [(355, 4, GOLD), (925, 3, RED)]:
            text(x, 243, f"pH {ph}", 32, c)
            d.rounded_rectangle((x - 190, 289, x + 190, 490), 28, "#132c43", c, 3)
            count = ratio(ph, 4)
            for j in range(count):
                q = ease((t - (0.03 if k == "ratio" else 0.05 + 0.042 * j)) / 0.27)
                cx = x if count == 1 else x + (j % 5 - 2) * 65
                cy = 390 if count == 1 else 350 + 80 * (j // 5)
                cy += 4 * math.sin(6 * t + j)
                if q:
                    dot(cx, cy, 24 * q, c)
                    if q > 0.85:
                        text(cx, cy, "H⁺", 19, INK)
            text(x, 530, f"{count} unit" + ("s" if count > 1 else ""), 24, DIM)
        if t > 0.6 or k == "ratio":
            text(640, 388, "10×", 43 + round(3 * pulse), WHITE)
    elif k == "quiz":
        for i in range(3):
            x = 280 + 360 * i
            if i and t > (i - 1) * 0.25 + 0.15:
                arrow(x - 258, x - 102, 366)
                text(x - 180, 325, "×10", 27, TEAL)
            if t >= i * 0.25:
                atom(x, 366, str(5 - i), PALETTE[5 - i], 76)
                text(x, 243, "pH", 23, DIM)
                text(x, 503, f"{ratio(5 - i, 5)}×", 35)
    elif k in ("apart", "approach", "share", "molecule"):
        gap = {
            "apart": 275 - 28 * p,
            "approach": 250 - 157 * p,
            "share": 105 - 21 * p,
            "molecule": 84 + 3 * pulse,
        }[k]
        shared = k in ("share", "molecule")
        if shared:
            d.ellipse((388, 247, 892, 497), fill="#164555", outline=TEAL, width=3)
            d.ellipse((420, 267, 860, 477), outline="#287080", width=2)
        for sign in (-1, 1):
            x = 640 + sign * gap
            if not shared:
                dot(x, 372, 127, None, BLUE, 3)
            atom(x, 372, "+", BLUE, 39)
            if not shared:
                electron(x - sign * 79, 372 + sign * 35)
        if shared:
            for sign in (-1, 1):
                electron(640, 372 + sign * (29 + 4 * pulse))
        text(
            640,
            217,
            "Shared electron density" if shared else "Two hydrogen nuclei",
            23,
            TEAL,
        )
        text(
            640,
            544,
            "H — H     •     Hydrogen molecule"
            if shared
            else "Blue  +  nucleus      /      Gold  −  electron",
            23,
            DIM,
        )
    elif k == "energy":

        def point(z):
            return (287 + z * 231, 322 + 164 * (1 - (1 - math.exp(-2 * (z - 1))) ** 2))

        line(252, 220, 252, 525, DIM)
        line(252, 525, 1060, 525, DIM)
        for x in range(257, 1060, 19):
            line(x, 322, x + 9, 322, LINE, 2)
        text(174, 233, "Energy", 22, DIM)
        text(848, 290, "Separated atoms", 21, DIM)
        text(719, 554, "Distance between nuclei", 21, DIM)
        d.line([point(z) for z in np.linspace(0.599, 3.32, 220)], fill=TEAL, width=5)
        z = 0.60 + 0.40 * ease((t - 0.25) / 0.42)
        x, y = point(z)
        dot(x, y, 11, GOLD)
        if t > 0.48:
            line(534, 477, 666, 478, GOLD)
            text(680, 478, "Lowest energy", 25, GOLD, True, "lm")
        else:
            text(600, 244, "Too close", 25, GOLD)
    elif k == "transfer":
        q = ease((t - 0.25) / 0.4)
        for x, s, c in [(330, "Na", BLUE), (950, "Cl", TEAL)]:
            suffix = ("⁺" if s == "Na" else "⁻") if q == 1 else ""
            atom(x, 380, s + suffix, c, 80)
            text(x, 511, "Sodium" if x < 600 else "Chlorine", 25, DIM)
        arrow(470, 790, 395, DIM)
        electron(435 + 423 * q, 350 - 66 * math.sin(math.pi * q))
        text(640, 239, "One electron", 25, GOLD)
    elif k == "lattice":
        for i in range(4):
            for j in range(6):
                x = 640 + (j - 2.5) * (98 + 14 * (1 - p))
                y = 376 + (i - 1.5) * (83 + 6 * (1 - p))
                pos = (i + j) % 2 == 0
                dot(x, y, 34, BLUE if pos else TEAL)
                text(x, y, "Na⁺" if pos else "Cl⁻", 23, INK)
    elif k in ("intro", "summary"):
        line(640, 220, 640, 535)
        for x, label, c in [(346, "IONIC", BLUE), (934, "COVALENT", TEAL)]:
            text(x, 253, label, 26, c)
            for sign in (-1, 1):
                a = x + sign * (93 + 39 * (1 - p))
                atom(
                    a, 381, ("Na⁺" if sign == -1 else "Cl⁻") if x < 640 else "H", c, 55
                )
            if x < 640:
                text(x, 381, "↔", 39, WHITE)
                text(x, 514, "Opposite charges", 24, DIM)
            else:
                electron(x, 359)
                electron(x, 403)
                text(x, 514, "Shared pair", 24, DIM)
    else:
        raise ValueError("Unknown scene")
    d.rounded_rectangle((72, 586, 1208, 660), 18, "#172d45")
    text(640, 622, scene.takeaway, 26, WHITE, False, limit=1080)
    for i in range(n):
        x = 72 + i * 229
        line(x, 690, x + 219, 690, LINE, 5)
        if i <= index:
            line(x, 690, x + 219 * (1 if i < index else t), 690, TEAL, 5)
    return im
