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
NOTEBOOK = [Path(__file__).parent / "papers" / f"notebook-{i}.jpg" for i in (1, 2)]  # scanned spread, 200 dpi
HAS_NOTEBOOK = all(p.exists() for p in NOTEBOOK)
PAPER_CHOICES = [*PAPER, "Notebook"] if HAS_NOTEBOOK else list(PAPER)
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
    """Ruled-paper scan -> (rule ys, (left x, right x) of the writing area, slope dy/dx).

    Rules are faint, so they are found as dips below the local background brightness rather than with a
    fixed threshold. Vertical lines in the outer thirds (margin rules, the binding) bound the writing area."""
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
    verticals = [x for x in peaks(cols, 20) if cols[x] > 6]
    left_x = max([x + 20 for x in verticals if x < W / 3], default=round(W * .06))
    right_x = min([x - 40 for x in verticals if x > W * 2 / 3], default=round(W * .94))
    left = dark[:, xl:int(W * .2)].mean(axis=1)
    right = dark[:, int(W * .6):xr].mean(axis=1)
    shifts = [int(np.argmax(right[y - 12:y + 13])) - int(np.argmax(left[y - 12:y + 13])) for y in ys if 12 <= y < H - 13]
    slope = float(np.median(shifts)) / ((W * .6 + xr) / 2 - (xl + W * .2) / 2) if shifts else 0.0
    return ys, (left_x, right_x), slope


@lru_cache(maxsize=2)
def _scan(path):
    img = Image.open(path).convert("RGB")
    return (img, *detect_rules(np.array(img.convert("L"))))


def _layout(paper, lined, size, custom_paper_path=None):
    """-> list of sheets, used in turn: (background, baselines, left x, right x, paper slope, x where ys were measured)"""
    if paper == "Notebook" and HAS_NOTEBOOK:
        sheets = []
        for path in NOTEBOOK:
            img, ys, (left, right), slope = _scan(str(path))
            # ys[0], ys[1] bound the header band; writing starts on the first ruled row
            sheets.append((img, [y - 3 for y in ys[2:]], left, right, slope, img.width * .425))  # every rule, whatever the size
        return sheets
    if paper == "Custom" and custom_paper_path and Path(custom_paper_path).exists():
        img = Image.open(custom_paper_path).convert("RGB")
        ys, (left, right), slope = detect_rules(np.array(img.convert("L")))
        if len(ys) >= 4:
            return [(img, [y - 3 for y in ys], left, right, slope, img.width * .425)]
        margin = max(60, round(img.width * 0.07))
        line_h = round(size * 1.6)
        baselines = list(range(margin + size, max(margin + size + 1, img.height - margin + 1), line_h))
        return [(img, baselines, margin, max(margin + 100, img.width - margin), 0.0, 0)]
    W, H = PAPER.get(paper, PAPER["A4"])
    line_h = round(size * 1.6)
    baselines = list(range(MARGIN + size, H - MARGIN + 1, line_h))
    img = Image.new("RGB", (W, H), "white")
    if lined:
        d = ImageDraw.Draw(img)
        for y in baselines:
            d.line([(MARGIN // 2, y + 4), (W - MARGIN // 2, y + 4)], fill=RULE, width=2)
    return [(img, baselines, MARGIN, W - MARGIN, 0.0, 0)]


def _pick(versions, ch, last, rng):
    cps = versions[ch]
    pool = [c for c in cps if c != last.get(ch)] or cps  # never the same version twice in a row
    last[ch] = rng.choice(pool)
    return last[ch]


def _layout_choices(font_path, text, seed=None):
    rng, last, versions = random.Random(seed), {}, _versions(font_path)
    return [_pick(versions, ch, last, rng) for ch in text if ch in versions]


def _pen_width(font_path, size):
    """The writer's pen width at this size: average of the typical side-to-side and top-to-bottom ink runs
    across ordinary letters (one letter alone can be thinner than the pen looks)."""
    img = Image.new("L", (size * 14, size * 2), 0)
    try:
        ImageDraw.Draw(img).text((10, size * 3 // 2), "nmhouetaslwv", font=ImageFont.truetype(font_path, size),
                                 fill=255, anchor="ls")
    except OSError:
        return max(2, round(size * 0.07))
    m = np.array(img) > 127

    def median_run(a):
        d = np.diff(np.pad(a, ((0, 0), (1, 1))).astype(np.int8), axis=1)
        lengths = np.nonzero(d == -1)[1] - np.nonzero(d == 1)[1]  # run ends minus run starts, row by row
        return float(np.median(lengths)) if len(lengths) else None

    h, v = median_run(m), median_run(m.T)
    if h is None:
        return max(2, round(size * 0.07))
    return max(2, int(round((h + v) / 2)))


def _misspell(word, rng):
    """A slip a hand writer makes: swap two neighbours, drop a letter, or double one."""
    for _ in range(10):
        w, i = list(word), rng.randrange(len(word))
        op = rng.choice(("swap", "drop", "double"))
        if op == "swap" and i < len(w) - 1:
            w[i], w[i + 1] = w[i + 1], w[i]
        elif op == "drop":
            del w[i]
        else:
            w.insert(i, w[i])
        if w != list(word):
            return w
    return list(word) + [word[-1]]


def _paragraphs(text, versions):
    text = text.replace("\r\n", "\n").replace("\t", "    ")
    for para in text.split("\n"):
        yield [[ch for ch in word if ch in versions] for word in para.split(" ")]


def render_notes(font_path, text, *, size=48, color="#1a2a6c", paper="A4", lined=True, seed=None,
                 start_sheet=0, lift=0, mistakes=0.0, custom_paper_path=None):
    """start_sheet: which Notebook sheet page 1 uses (0 left, 1 right); later pages alternate.
    lift: pixels the text sits above the line (negative lowers it).
    mistakes: chance per word (3+ letters) of first writing it misspelled and crossing it out."""
    rng, last, versions = random.Random(seed), {}, _versions(font_path)
    mrng = random.Random(None if seed is None else f"mistakes-{seed}")  # own stream: mistakes=0 leaves output unchanged
    ink = ImageColor.getrgb(color)
    fonts = {}

    def font(px):
        if px not in fonts:
            fonts[px] = ImageFont.truetype(font_path, px)
        return fonts[px]

    space = font(size).getlength(" ")
    pen_px = _pen_width(font_path, size)  # cross-outs drawn with the same pen as the letters
    sheets = _layout(paper, lined, size, custom_paper_path=custom_paper_path)
    pages = []
    bg = baselines = left = right = paper_slope = slope_x0 = None

    def new_page():
        nonlocal bg, baselines, left, right, paper_slope, slope_x0
        bg, baselines, left, right, paper_slope, slope_x0 = sheets[(start_sheet + len(pages)) % len(sheets)]
        pages.append(bg.copy())
        return 0

    line = new_page()
    slope = math.tan(math.radians(rng.uniform(-0.3, 0.3)))
    x = left

    def newline():
        nonlocal x, line, slope
        line += 1
        slope = math.tan(math.radians(rng.uniform(-0.3, 0.3)))
        if line >= len(baselines):
            line = new_page()
        x = left  # after a possible sheet change: each sheet has its own margin

    def baseline_at(px_x):
        # follow a tilted scan's rules, plus this line's own drift
        return baselines[line] - lift + (px_x - slope_x0) * paper_slope + (px_x - left) * slope

    def draw(cp):
        nonlocal x
        px = max(6, round(size * rng.uniform(0.97, 1.03)))
        f = font(px)
        ch = chr(cp)
        tile = Image.new("L", (px * 3, px * 3), 0)
        ImageDraw.Draw(tile).text((px, px * 2), ch, font=f, fill=255, anchor="ls")
        tile = tile.rotate(rng.uniform(-2, 2), resample=Image.BICUBIC, center=(px, px * 2))
        y = baseline_at(x) + rng.uniform(-0.02, 0.02) * size
        pages[-1].paste(Image.new("RGB", tile.size, ink), (round(x - px), round(y - px * 2)), tile)
        x += f.getlength(ch) + rng.uniform(-0.03, 0.03) * size

    def write(word):
        cps = [_pick(versions, ch, last, rng) for ch in word]
        width = sum(font(size).getlength(chr(c)) for c in cps)
        if x > left and x + width > right:
            newline()
        for cp in cps:
            if x + font(size).getlength(chr(cp)) > right:  # word longer than a line: hard break
                newline()
            draw(cp)
        return width

    def cross_out(x0, x1):
        d = ImageDraw.Draw(pages[-1])
        pen = pen_px
        x0, x1 = x0 - size * 0.06, x1 + size * 0.06
        # single wobbly strike through the middle of the x-height
        pts = [(xx, baseline_at(xx) - 0.25 * size + mrng.uniform(-.04, .04) * size)
               for xx in np.linspace(x0, x1, 5)]
        d.line(pts, fill=ink, width=pen, joint="curve")

    for words in _paragraphs(text, versions):
        for wi, word in enumerate(words):
            if mistakes and len(word) >= 3 and mrng.random() < mistakes:
                wrong = _misspell(word, mrng)
                width = sum(font(size).getlength(ch) for ch in wrong)
                if width < right - left:  # only cross out a word that stays on one line
                    if x > left and x + width > right:
                        newline()
                    line0, start = line, x
                    write(wrong)
                    if line == line0:
                        cross_out(start, x)
                    x += space
            write(word)
            if wi < len(words) - 1:
                x += space
        newline()
    return pages


def save_pdf(pages, path_or_buf):
    pages[0].save(path_or_buf, "PDF", resolution=200, save_all=True, append_images=pages[1:])
