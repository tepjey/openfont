"""Render handwritten-looking note pages from a built font, with per-letter versions and jitter."""
import math
import random
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from fontTools.ttLib import TTFont
from PIL import Image, ImageColor, ImageDraw, ImageFont

from .charset import CHARS, VARIANTS
from .fontbuild import PUA_BASE

PAPER = {"A4": (1654, 2339), "Letter": (1700, 2200)}  # 200 dpi
NOTEBOOK = Path(__file__).parent / "papers" / "notebook.jpg"  # scanned ruled sheet, 200 dpi
PAPER_CHOICES = [*PAPER, "Notebook"]
MARGIN = 120
RULE = (200, 215, 240)


def _versions(font_path):
    """char -> list of codepoints (default + PUA alternates) present in the font."""
    cmap = TTFont(font_path)["cmap"].getBestCmap()
    out = {}
    for i, ch in enumerate(CHARS):
        cps = [cp for cp in [ord(ch)] + [PUA_BASE + i * 2 + k - 1 for k in range(1, VARIANTS)] if cp in cmap]
        if ord(ch) in cmap:
            out[ch] = cps
    return out


def detect_rules(gray):
    """Ruled-paper scan -> (rule ys, margin line x or None, slope dy/dx). Rules are faint, so find them
    as dips below the local background brightness rather than with a fixed threshold."""
    g = gray.astype(np.float32)
    H, W = g.shape
    dark = np.clip(cv2.blur(g, (41, 41)) - g, 0, None)

    def peaks(profile, min_gap):
        cand = [i for i in range(2, len(profile) - 2) if profile[i] == profile[i - 2:i + 3].max() and profile[i] > 4]
        out = []
        for i in sorted(cand, key=lambda i: -profile[i]):  # strongest first; drop near-duplicates from tilt
            if all(abs(i - j) >= min_gap for j in out):
                out.append(i)
        return sorted(out)

    xl, xr = int(W * .05), int(W * .8)
    ys = peaks(dark[:, xl:xr].mean(axis=1), 20)
    cols = dark[int(H * .1):int(H * .85)].mean(axis=0)
    cands = [x for x in peaks(cols, 20) if W * .5 < x < W * .92 and cols[x] > 6]
    margin_x = max(cands, key=lambda x: cols[x]) if cands else None
    left = dark[:, xl:int(W * .2)].mean(axis=1)
    right = dark[:, int(W * .6):xr].mean(axis=1)
    shifts = [int(np.argmax(right[y - 12:y + 13])) - int(np.argmax(left[y - 12:y + 13])) for y in ys if 12 <= y < H - 13]
    slope = float(np.median(shifts)) / ((W * .6 + xr) / 2 - (xl + W * .2) / 2) if shifts else 0.0
    return ys, margin_x, slope


@lru_cache(maxsize=2)
def _scan(path):
    img = Image.open(path).convert("RGB")
    return (img, *detect_rules(np.array(img.convert("L"))))


def _layout(paper, lined, size):
    """-> (background, baselines, left x, right x, paper slope, x where rule ys were measured)"""
    if paper == "Notebook":
        img, ys, margin_x, slope = _scan(str(NOTEBOOK))
        W = img.width
        k = max(1, round(1.6 * size / float(np.median(np.diff(ys)))))  # big text skips rules
        right = (margin_x - 20) if margin_x else W - MARGIN
        return img, [y - 3 for y in ys[1::k]], round(W * .06), right, slope, W * .425
    W, H = PAPER.get(paper, PAPER["A4"])
    line_h = round(size * 1.6)
    baselines = list(range(MARGIN + size, H - MARGIN + 1, line_h))
    img = Image.new("RGB", (W, H), "white")
    if lined:
        d = ImageDraw.Draw(img)
        for y in baselines:
            d.line([(MARGIN // 2, y + 4), (W - MARGIN // 2, y + 4)], fill=RULE, width=2)
    return img, baselines, MARGIN, W - MARGIN, 0.0, 0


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
    rng, last, versions = random.Random(seed), {}, _versions(font_path)
    ink = ImageColor.getrgb(color)
    fonts = {}

    def font(px):
        if px not in fonts:
            fonts[px] = ImageFont.truetype(font_path, px)
        return fonts[px]

    space = font(size).getlength(" ")
    bg, baselines, left, right, paper_slope, slope_x0 = _layout(paper, lined, size)
    pages = []

    def new_page():
        pages.append(bg.copy())
        return 0

    line = new_page()
    slope = math.tan(math.radians(rng.uniform(-0.3, 0.3)))
    x = left

    def newline():
        nonlocal x, line, slope
        x, line = left, line + 1
        slope = math.tan(math.radians(rng.uniform(-0.3, 0.3)))
        if line >= len(baselines):
            line = new_page()

    def draw(cp):
        nonlocal x
        px = max(6, round(size * rng.uniform(0.97, 1.03)))
        f = font(px)
        ch = chr(cp)
        tile = Image.new("L", (px * 3, px * 3), 0)
        ImageDraw.Draw(tile).text((px, px * 2), ch, font=f, fill=255, anchor="ls")
        tile = tile.rotate(rng.uniform(-2, 2), resample=Image.BICUBIC, center=(px, px * 2))
        baseline = baselines[line] + (x - slope_x0) * paper_slope  # follow a tilted scan's rules
        dy = (x - left) * slope + rng.uniform(-0.02, 0.02) * size
        pages[-1].paste(Image.new("RGB", tile.size, ink), (round(x - px), round(baseline - px * 2 + dy)), tile)
        x += f.getlength(ch) + rng.uniform(-0.03, 0.03) * size

    for words in _paragraphs(text, versions):
        for wi, word in enumerate(words):
            cps = [_pick(versions, ch, last, rng) for ch in word]
            width = sum(font(size).getlength(chr(c)) for c in cps)
            if x > left and x + width > right:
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
