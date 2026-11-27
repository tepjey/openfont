"""Render handwritten-looking note pages from a built font, with per-letter versions and jitter."""
import math
import random
from functools import lru_cache

from fontTools.ttLib import TTFont
from PIL import Image, ImageColor, ImageDraw, ImageFont

from .charset import CHARS, VARIANTS
from .fontbuild import PUA_BASE

PAPER = {"A4": (1654, 2339), "Letter": (1700, 2200)}  # 200 dpi
MARGIN = 120
RULE = (200, 215, 240)


@lru_cache(maxsize=8)
def _versions(font_path):
    """char -> list of codepoints (default + PUA alternates) present in the font."""
    cmap = TTFont(font_path)["cmap"].getBestCmap()
    out = {}
    for i, ch in enumerate(CHARS):
        cps = [cp for cp in [ord(ch)] + [PUA_BASE + i * 2 + k - 1 for k in range(1, VARIANTS)] if cp in cmap]
        if ord(ch) in cmap:
            out[ch] = cps
    return out


def _pick(versions, ch, last, rng):
    cps = versions[ch]
    pool = [c for c in cps if c != last.get(ch)] or cps  # never the same version twice in a row
    last[ch] = rng.choice(pool)
    return last[ch]


def _layout_choices(font_path, text, seed=None):
    rng, last, versions = random.Random(seed), {}, _versions(font_path)
    return [_pick(versions, ch, last, rng) for ch in text if ch in versions]


def _paragraphs(text, versions):
    text = text.replace("\r\n", "\n").replace("\t", "    ")
    for para in text.split("\n"):
        yield [[ch for ch in word if ch in versions] for word in para.split(" ")]


def render_notes(font_path, text, *, size=48, color="#1a2a6c", paper="A4", lined=True, seed=None):
    W, H = PAPER.get(paper, PAPER["A4"])
    rng, last, versions = random.Random(seed), {}, _versions(font_path)
    ink = ImageColor.getrgb(color)
    fonts = {}

    def font(px):
        if px not in fonts:
            fonts[px] = ImageFont.truetype(font_path, px)
        return fonts[px]

    line_h = round(size * 1.6)
    space = font(size).getlength(" ")
    pages = []

    def new_page():
        img = Image.new("RGB", (W, H), "white")
        if lined:
            d = ImageDraw.Draw(img)
            y = MARGIN + size
            while y <= H - MARGIN:
                d.line([(MARGIN // 2, y + 4), (W - MARGIN // 2, y + 4)], fill=RULE, width=2)
                y += line_h
        pages.append(img)
        return MARGIN + size

    baseline = new_page()
    slope = math.tan(math.radians(rng.uniform(-0.3, 0.3)))
    x = MARGIN

    def newline():
        nonlocal x, baseline, slope
        x, baseline = MARGIN, baseline + line_h
        slope = math.tan(math.radians(rng.uniform(-0.3, 0.3)))
        if baseline > H - MARGIN:
            baseline = new_page()

    def draw(cp):
        nonlocal x
        px = max(6, round(size * rng.uniform(0.97, 1.03)))
        f = font(px)
        ch = chr(cp)
        tile = Image.new("L", (px * 3, px * 3), 0)
        ImageDraw.Draw(tile).text((px, px * 2), ch, font=f, fill=255, anchor="ls")
        tile = tile.rotate(rng.uniform(-2, 2), resample=Image.BICUBIC, center=(px, px * 2))
        dy = (x - MARGIN) * slope + rng.uniform(-0.02, 0.02) * size
        pages[-1].paste(Image.new("RGB", tile.size, ink), (round(x - px), round(baseline - px * 2 + dy)), tile)
        x += f.getlength(ch) + rng.uniform(-0.03, 0.03) * size

    right = W - MARGIN
    for words in _paragraphs(text, versions):
        for wi, word in enumerate(words):
            cps = [_pick(versions, ch, last, rng) for ch in word]
            width = sum(font(size).getlength(chr(c)) for c in cps)
            if x > MARGIN and x + width > right:
                newline()
            for cp in cps:
                if x + font(size).getlength(chr(cp)) > right:  # word longer than a line: hard break
                    newline()
                draw(cp)
            if wi < len(words) - 1:
                x += space
        newline()
    return pages


def save_pdf(pages, path_or_buf):
    pages[0].save(path_or_buf, "PDF", resolution=200, save_all=True, append_images=pages[1:])
