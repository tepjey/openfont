"""AI & procedural prompt-to-font generator producing OpenFont glyph masks."""
import json
import math
import os
import re
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass

import cv2
import numpy as np

from .charset import CHARS, VARIANTS
from .template import BASELINE, BOX_H, BOX_W, XHEIGHT

SAMPLE_CHARS = list("Handwri7!&?")

PRESETS = [
    {
        "id": "architect",
        "name": "Architect Sketch",
        "prompt": "Clean architectural drafting pen, slightly condensed uppercase, crisp lines, subtle hand jitter",
    },
    {
        "id": "marker",
        "name": "Bold Street Marker",
        "prompt": "Thick bold felt-tip marker, expressive slanted strokes, energetic bounce",
    },
    {
        "id": "fountain",
        "name": "Fountain Pen Journal",
        "prompt": "Cozy fountain pen handwriting, calligraphic angled nib, gentle rightward slant, warm organic flow",
    },
    {
        "id": "mono",
        "name": "Minimalist Tech Mono",
        "prompt": "Neat geometric monoline technical pen, upright, uniform stroke weight, ultra clean",
    },
    {
        "id": "comic",
        "name": "Playful Comic Ink",
        "prompt": "Bouncy comic book lettering, medium-bold ink, playful slight tilt and lively curves",
    },
]


@dataclass
class StyleParams:
    thickness: float = 7.0
    slant: float = 0.0        # horizontal shear factor (-0.35 to 0.35, positive = italic lean right)
    jitter: float = 1.6       # organic hand wobble in px
    bounce: float = 1.5       # vertical baseline bounce per variant in px
    nib_angle: float = 0.0    # degrees; >0 creates calligraphic thick/thin strokes
    width_scale: float = 1.0  # horizontal scale
    taper: float = 0.35       # 0..1: stroke-end pen pressure taper
    texture: str = "smooth"   # smooth | pencil | ink_bleed


def parse_style_from_prompt(prompt: str) -> StyleParams:
    """Derive deterministic stroke parameters from natural-language style keywords."""
    p = (prompt or "").lower()
    s = StyleParams()

    if any(w in p for w in ("bold", "thick", "heavy", "marker", "chunky", "fat")):
        s.thickness = 12.5
    elif any(w in p for w in ("thin", "fine", "delicate", "light", "hairline", "needle")):
        s.thickness = 4.2
    elif any(w in p for w in ("medium", "regular")):
        s.thickness = 7.5

    if any(w in p for w in ("italic", "slant", "slanted", "cursive", "script", "leaning")):
        s.slant = 0.22
    elif any(w in p for w in ("upright", "vertical", "straight")):
        s.slant = 0.0

    if any(w in p for w in ("messy", "rough", "sketch", "sketchy", "scratchy", "chaotic", "wild")):
        s.jitter = 3.4
        s.bounce = 3.2
        s.taper = 0.55
    elif any(w in p for w in ("neat", "clean", "geometric", "minimal", "mono", "technical", "precise")):
        s.jitter = 0.45
        s.bounce = 0.4
        s.taper = 0.1

    if any(w in p for w in ("calligraph", "fountain", "quill", "nib", "brush", "chisel")):
        s.nib_angle = 38.0
        s.taper = 0.6
        if s.thickness < 9.0:
            s.thickness = 9.0

    if any(w in p for w in ("bouncy", "playful", "comic", "bubbly", "fun", "quirky")):
        s.bounce = max(s.bounce, 3.0)
        s.jitter = max(s.jitter, 1.8)

    if any(w in p for w in ("condensed", "narrow", "tall", "architect")):
        s.width_scale = 0.84
    elif any(w in p for w in ("wide", "extended", "bubbly", "broad")):
        s.width_scale = 1.16

    if any(w in p for w in ("pencil", "graphite", "charcoal", "chalk", "crayon")):
        s.texture = "pencil"
    elif any(w in p for w in ("bleed", "fountain", "ink", "wet", "watercolor")):
        s.texture = "ink_bleed"

    return s


def style_from_dict(d: dict | None, base: StyleParams) -> StyleParams:
    """Overlay a validated style_lock dict onto base StyleParams."""
    if not isinstance(d, dict):
        return base
    out = StyleParams(**asdict(base))
    bounds = {
        "thickness": (2.5, 18.0),
        "slant": (-0.35, 0.35),
        "jitter": (0.0, 5.0),
        "bounce": (0.0, 6.0),
        "nib_angle": (0.0, 75.0),
        "width_scale": (0.65, 1.45),
        "taper": (0.0, 0.9),
    }
    for k, (lo, hi) in bounds.items():
        if k in d:
            try:
                setattr(out, k, float(np.clip(float(d[k]), lo, hi)))
            except (TypeError, ValueError):
                pass
    if d.get("texture") in ("smooth", "pencil", "ink_bleed"):
        out.texture = d["texture"]
    return out


# Base single-stroke glyphs in normalized 0..100 x-space, 0..100 y-space:
# cap top = 10, x-height = 40, baseline = 80, descender = 98.
_BASE_STROKES: dict[str, list[list[tuple[float, float]]]] = {
    "A": [[(20, 80), (50, 10), (80, 80)], [(31, 55), (69, 55)]],
    "B": [[(24, 80), (24, 10), (62, 10), (74, 18), (74, 34), (62, 43), (24, 43)],
          [(62, 43), (78, 52), (78, 70), (64, 80), (24, 80)]],
    "C": [[(78, 22), (64, 10), (38, 10), (22, 24), (22, 66), (38, 80), (64, 80), (78, 68)]],
    "D": [[(24, 10), (24, 80), (56, 80), (76, 66), (76, 24), (56, 10), (24, 10)]],
    "E": [[(74, 10), (26, 10), (26, 80), (76, 80)], [(26, 44), (64, 44)]],
    "F": [[(74, 10), (26, 10), (26, 80)], [(26, 44), (64, 44)]],
    "G": [[(76, 22), (62, 10), (36, 10), (22, 26), (22, 66), (36, 80), (66, 80), (78, 66), (78, 48), (54, 48)]],
    "H": [[(24, 10), (24, 80)], [(76, 10), (76, 80)], [(24, 44), (76, 44)]],
    "I": [[(36, 10), (64, 10)], [(50, 10), (50, 80)], [(36, 80), (64, 80)]],
    "J": [[(68, 10), (68, 64), (56, 80), (36, 80), (24, 68)]],
    "K": [[(24, 10), (24, 80)], [(76, 10), (26, 48), (78, 80)]],
    "L": [[(26, 10), (26, 80), (76, 80)]],
    "M": [[(20, 80), (20, 10), (50, 52), (80, 10), (80, 80)]],
    "N": [[(22, 80), (22, 10), (78, 80), (78, 10)]],
    "O": [[(50, 10), (26, 22), (22, 45), (26, 68), (50, 80), (74, 68), (78, 45), (74, 22), (50, 10)]],
    "P": [[(24, 80), (24, 10), (62, 10), (76, 20), (76, 36), (62, 46), (24, 46)]],
    "Q": [[(50, 10), (26, 22), (22, 45), (26, 68), (50, 80), (74, 68), (78, 45), (74, 22), (50, 10)],
          [(58, 62), (82, 84)]],
    "R": [[(24, 80), (24, 10), (62, 10), (76, 20), (76, 36), (62, 46), (24, 46)], [(52, 46), (78, 80)]],
    "S": [[(74, 20), (60, 10), (36, 10), (24, 22), (28, 36), (68, 48), (76, 64), (64, 80), (36, 80), (22, 68)]],
    "T": [[(18, 10), (82, 10)], [(50, 10), (50, 80)]],
    "U": [[(24, 10), (24, 64), (38, 80), (62, 80), (76, 64), (76, 10)]],
    "V": [[(20, 10), (50, 80), (80, 10)]],
    "W": [[(14, 10), (32, 80), (50, 34), (68, 80), (86, 10)]],
    "X": [[(22, 10), (78, 80)], [(78, 10), (22, 80)]],
    "Y": [[(20, 10), (50, 46), (80, 10)], [(50, 46), (50, 80)]],
    "Z": [[(22, 10), (78, 10), (22, 80), (78, 80)]],

    "a": [[(28, 46), (44, 38), (64, 40), (72, 52), (72, 80)],
          [(72, 58), (44, 56), (26, 66), (30, 78), (54, 80), (72, 72)]],
    "b": [[(26, 10), (26, 80)], [(26, 48), (46, 38), (68, 42), (76, 58), (68, 76), (46, 80), (26, 72)]],
    "c": [[(72, 46), (58, 38), (36, 40), (24, 56), (26, 72), (40, 80), (62, 80), (74, 70)]],
    "d": [[(74, 10), (74, 80)], [(74, 48), (54, 38), (32, 42), (24, 58), (32, 76), (54, 80), (74, 72)]],
    "e": [[(26, 58), (74, 58), (72, 44), (54, 38), (34, 42), (24, 58), (28, 74), (46, 80), (68, 78)]],
    "f": [[(68, 14), (54, 10), (42, 18), (42, 80)], [(26, 42), (62, 42)]],
    "g": [[(72, 42), (50, 38), (30, 44), (26, 62), (34, 76), (54, 78), (72, 68)],
          [(72, 40), (72, 86), (58, 98), (36, 98), (24, 90)]],
    "h": [[(26, 10), (26, 80)], [(26, 52), (44, 38), (64, 40), (72, 54), (72, 80)]],
    "i": [[(50, 40), (50, 80)], [(50, 22), (50, 25)]],
    "j": [[(58, 40), (58, 86), (46, 98), (30, 96)], [(58, 22), (58, 25)]],
    "k": [[(28, 10), (28, 80)], [(70, 40), (30, 62), (72, 80)]],
    "l": [[(48, 10), (48, 74), (58, 80)]],
    "m": [[(16, 40), (16, 80)], [(16, 52), (30, 38), (46, 44), (50, 80)],
          [(48, 52), (62, 38), (78, 44), (82, 80)]],
    "n": [[(26, 40), (26, 80)], [(26, 52), (44, 38), (66, 42), (72, 56), (72, 80)]],
    "o": [[(50, 38), (30, 44), (24, 60), (32, 76), (50, 80), (70, 74), (76, 58), (68, 42), (50, 38)]],
    "p": [[(26, 40), (26, 98)], [(26, 48), (46, 38), (68, 42), (74, 58), (66, 76), (44, 80), (26, 72)]],
    "q": [[(72, 40), (72, 98)], [(72, 48), (52, 38), (30, 42), (24, 58), (32, 76), (54, 80), (72, 72)]],
    "r": [[(30, 40), (30, 80)], [(30, 54), (44, 40), (64, 38), (72, 44)]],
    "s": [[(68, 44), (52, 38), (32, 42), (28, 54), (66, 62), (70, 74), (54, 80), (32, 78), (24, 70)]],
    "t": [[(46, 16), (46, 72), (56, 80), (68, 78)], [(28, 40), (66, 40)]],
    "u": [[(26, 40), (26, 68), (38, 80), (58, 78), (72, 64)], [(72, 40), (72, 80)]],
    "v": [[(24, 40), (50, 80), (76, 40)]],
    "w": [[(16, 40), (34, 80), (50, 50), (66, 80), (84, 40)]],
    "x": [[(26, 40), (74, 80)], [(74, 40), (26, 80)]],
    "y": [[(26, 40), (50, 78)], [(74, 40), (46, 92), (34, 98), (24, 96)]],
    "z": [[(26, 40), (74, 40), (26, 80), (74, 80)]],

    "0": [[(50, 10), (28, 22), (24, 46), (28, 68), (50, 80), (72, 68), (76, 46), (72, 22), (50, 10)], [(34, 64), (66, 26)]],
    "1": [[(34, 24), (52, 10), (52, 80)], [(34, 80), (70, 80)]],
    "2": [[(24, 26), (38, 12), (62, 12), (74, 24), (70, 42), (24, 80), (76, 80)]],
    "3": [[(26, 20), (42, 10), (64, 12), (72, 26), (62, 42), (44, 44)],
          [(62, 42), (76, 54), (74, 70), (58, 80), (36, 80), (24, 70)]],
    "4": [[(64, 80), (64, 10), (22, 56), (78, 56)]],
    "5": [[(72, 10), (30, 10), (28, 42), (56, 38), (74, 48), (74, 68), (58, 80), (34, 80), (24, 70)]],
    "6": [[(68, 16), (50, 10), (30, 22), (24, 50), (28, 72), (48, 80), (68, 74), (74, 58), (64, 44), (42, 42), (26, 52)]],
    "7": [[(22, 12), (76, 12), (40, 80)]],
    "8": [[(50, 42), (30, 34), (28, 18), (50, 10), (72, 18), (70, 34), (50, 42), (26, 54), (24, 70), (50, 80), (76, 70), (74, 54), (50, 42)]],
    "9": [[(72, 36), (56, 46), (34, 44), (24, 30), (32, 14), (52, 10), (70, 18), (74, 44), (66, 70), (46, 80), (30, 76)]],

    ".": [[(50, 75), (50, 79)]],
    ",": [[(52, 74), (46, 88)]],
    "!": [[(50, 12), (50, 58)], [(50, 75), (50, 79)]],
    "?": [[(28, 24), (40, 12), (60, 12), (72, 22), (68, 38), (50, 48), (50, 60)], [(50, 75), (50, 79)]],
    "'": [[(50, 12), (46, 30)]],
    '"': [[(38, 12), (34, 30)], [(62, 12), (58, 30)]],
    "-": [[(30, 52), (70, 52)]],
    "(": [[(62, 10), (42, 28), (38, 50), (42, 72), (62, 88)]],
    ")": [[(38, 10), (58, 28), (62, 50), (58, 72), (38, 88)]],
    ":": [[(50, 42), (50, 46)], [(50, 74), (50, 78)]],
    ";": [[(50, 42), (50, 46)], [(52, 74), (46, 88)]],
    "&": [[(72, 78), (32, 34), (32, 18), (48, 10), (62, 18), (58, 34), (24, 60), (28, 76), (48, 80), (76, 56)]],
    "@": [[(64, 56), (50, 64), (38, 58), (40, 42), (54, 38), (66, 46), (62, 64), (74, 64), (80, 46), (72, 24), (48, 16), (24, 28), (18, 56), (30, 78), (60, 82), (76, 76)]],
    "/": [[(70, 10), (30, 84)]],
    "#": [[(40, 14), (32, 76)], [(66, 14), (58, 76)], [(22, 36), (78, 36)], [(18, 58), (74, 58)]],
    "$": [[(68, 22), (52, 14), (34, 18), (30, 32), (68, 46), (72, 62), (54, 74), (32, 70)], [(50, 8), (50, 82)]],
    "%": [[(72, 14), (28, 78)], [(32, 22), (24, 28), (32, 34), (40, 28), (32, 22)], [(68, 60), (60, 66), (68, 72), (76, 66), (68, 60)]],
    "*": [[(50, 20), (50, 56)], [(34, 30), (66, 46)], [(66, 30), (34, 46)]],
    "+": [[(50, 28), (50, 68)], [(30, 48), (70, 48)]],
    "=": [[(26, 40), (74, 40)], [(26, 58), (74, 58)]],
    "_": [[(18, 84), (82, 84)]],
}


def _norm_to_box(pt: tuple[float, float]) -> tuple[float, float]:
    """Map normalized (0..100, 0..100) stroke coordinates to canonical 240x200 box pixels."""
    nx, ny = pt
    base_px = BASELINE * BOX_H    # 140
    xh_px = XHEIGHT * BOX_H       # 84
    # In normalized space: baseline=80, xheight=40 -> 40 units = (base_px - xh_px) = 56 px
    scale_y = (base_px - xh_px) / 40.0  # 1.4
    x = 120.0 + (nx - 50.0) * 1.45
    y = base_px + (ny - 80.0) * scale_y
    return x, y


def _subdivide(pts: list[tuple[float, float]], step: float = 10.0) -> list[tuple[float, float]]:
    if len(pts) < 2:
        return pts
    out = [pts[0]]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        dist = math.hypot(x1 - x0, y1 - y0)
        n = max(1, int(dist // step))
        for k in range(1, n + 1):
            t = k / n
            out.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t))
    return out


def _catmull_rom(pts: list[tuple[float, float]], samples_per_seg: int = 5) -> list[tuple[float, float]]:
    """Smooth a polyline with centripetal Catmull-Rom interpolation for organic curves."""
    if len(pts) < 3:
        return pts
    ext = [pts[0]] + list(pts) + [pts[-1]]
    out = [pts[0]]
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for k in range(1, samples_per_seg + 1):
            t = k / samples_per_seg
            t2, t3 = t * t, t * t * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t
                       + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2
                       + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t
                       + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2
                       + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append((x, y))
    return out


def _draw_strokes(strokes: list[list[tuple[float, float]]], style: StyleParams, seed: int) -> np.ndarray:
    """Render polylines into a 240x200 ink mask (255 = ink, 0 = background)."""
    rng = np.random.default_rng(seed)
    mask = np.zeros((BOX_H, BOX_W), dtype=np.uint8)
    base_px = BASELINE * BOX_H
    bounce_dy = float(rng.uniform(-style.bounce, style.bounce))
    var_scale = float(rng.uniform(0.96, 1.04))
    r = max(1.5, style.thickness / 2.0)

    nib_rad = math.radians(style.nib_angle)
    nib_cos, nib_sin = math.cos(nib_rad), math.sin(nib_rad)

    for poly in strokes:
        if not poly:
            continue
        pts = _catmull_rom(poly, samples_per_seg=4) if len(poly) >= 3 else _subdivide(poly, step=8.0)
        transformed = []
        for x, y in pts:
            sx = 120.0 + (x - 120.0) * style.width_scale * var_scale
            sy = base_px + (y - base_px) * var_scale + bounce_dy
            sx += (base_px - sy) * style.slant
            if style.jitter > 0:
                sx += float(rng.normal(0.0, style.jitter * 0.35))
                sy += float(rng.normal(0.0, style.jitter * 0.35))
            sx = float(np.clip(sx, 6.0, BOX_W - 6.0))
            sy = float(np.clip(sy, 6.0, BOX_H - 6.0))
            transformed.append((sx, sy))

        if len(transformed) == 1:
            cx, cy = int(round(transformed[0][0])), int(round(transformed[0][1]))
            cv2.circle(mask, (cx, cy), max(2, int(round(r * 1.1))), 255, -1, lineType=cv2.LINE_AA)
            continue

        n_segs = len(transformed) - 1
        for idx_seg, ((x0, y0), (x1, y1)) in enumerate(zip(transformed, transformed[1:])):
            # Pen-pressure taper at the start and end of each stroke
            u = (idx_seg + 0.5) / max(1, n_segs)
            end_factor = min(1.0, min(u, 1.0 - u) * 5.0)
            pressure = 1.0 - style.taper * (1.0 - end_factor)

            if style.nib_angle > 1.0:
                dx, dy = x1 - x0, y1 - y0
                seg_len = math.hypot(dx, dy) + 1e-6
                cross = abs((dx * nib_sin - dy * nib_cos) / seg_len)
                seg_w = max(2, int(round(style.thickness * pressure * (0.45 + 0.75 * cross))))
            else:
                seg_w = max(2, int(round(style.thickness * pressure)))
            cv2.line(
                mask,
                (int(round(x0)), int(round(y0))),
                (int(round(x1)), int(round(y1))),
                255,
                thickness=seg_w,
                lineType=cv2.LINE_AA,
            )

    if style.texture == "pencil":
        grain = rng.integers(0, 255, size=mask.shape, dtype=np.uint8)
        edge = cv2.Canny(mask, 60, 160)
        mask = np.where((edge > 0) & (grain < 95), 0, mask).astype(np.uint8)
    elif style.texture == "ink_bleed":
        mask = cv2.GaussianBlur(mask, (0, 0), 1.1)

    _, bin_mask = cv2.threshold(mask, 96, 255, cv2.THRESH_BINARY)
    return bin_mask


def _base_box_strokes(ch: str) -> list[list[tuple[float, float]]]:
    raw = _BASE_STROKES.get(ch)
    if not raw:
        return []
    return [[_norm_to_box(pt) for pt in poly] for poly in raw]


def _extract_json(text: str) -> dict:
    """Parse JSON object from LLM text, tolerating markdown code fences."""
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, re.DOTALL)
    if fence:
        cleaned = fence.group(1)
    else:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start != -1 and end > start:
            cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


def _http_post_json(url: str, payload: dict, headers: dict, timeout: int = 45) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"AI provider HTTP {e.code}: {body[:260]}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"Could not reach AI provider: {e.reason}") from e


_SVG_TOKEN = re.compile(r"[MLHVQCZmlhvqcz]|[-+]?(?:\d+\.?\d*|\.\d+)")
_DESCENDERS = frozenset("gjpqy,;()")
_BASELINE_CHECKED = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefhiklmnorstuvwxz0123456789")


def _parse_svg_path(d: str) -> list[list[tuple[float, float]]]:
    """Parse an SVG path string (M/L/H/V/Q/C/Z) into a list of polylines."""
    tokens = _SVG_TOKEN.findall(d or "")
    strokes: list[list[tuple[float, float]]] = []
    cur: list[tuple[float, float]] = []
    x = y = start_x = start_y = 0.0
    cmd = ""
    i = 0

    def take(n: int) -> list[float] | None:
        nonlocal i
        if i + n > len(tokens):
            return None
        try:
            vals = [float(tokens[i + k]) for k in range(n)]
            i += n
            return vals
        except ValueError:
            return None

    while i < len(tokens):
        t = tokens[i]
        if t.isalpha():
            cmd = t
            i += 1
            if cmd in ("Z", "z"):
                if cur:
                    cur.append((start_x, start_y))
                    strokes.append(cur)
                    cur = []
                x, y = start_x, start_y
            continue
        if not cmd:
            i += 1
            continue
        rel = cmd.islower()
        up = cmd.upper()
        if up == "M":
            vals = take(2)
            if not vals:
                break
            if cur:
                strokes.append(cur)
            x = (x + vals[0]) if rel else vals[0]
            y = (y + vals[1]) if rel else vals[1]
            start_x, start_y = x, y
            cur = [(x, y)]
            cmd = "l" if rel else "L"
        elif up == "L":
            vals = take(2)
            if not vals:
                break
            x = (x + vals[0]) if rel else vals[0]
            y = (y + vals[1]) if rel else vals[1]
            cur.append((x, y))
        elif up == "H":
            vals = take(1)
            if not vals:
                break
            x = (x + vals[0]) if rel else vals[0]
            cur.append((x, y))
        elif up == "V":
            vals = take(1)
            if not vals:
                break
            y = (y + vals[0]) if rel else vals[0]
            cur.append((x, y))
        elif up == "Q":
            vals = take(4)
            if not vals:
                break
            cx, cy, ex, ey = vals
            if rel:
                cx, cy, ex, ey = x + cx, y + cy, x + ex, y + ey
            for k in range(1, 9):
                u = k / 8.0
                mu = 1.0 - u
                px = mu * mu * x + 2 * mu * u * cx + u * u * ex
                py = mu * mu * y + 2 * mu * u * cy + u * u * ey
                cur.append((px, py))
            x, y = ex, ey
        elif up == "C":
            vals = take(6)
            if not vals:
                break
            c1x, c1y, c2x, c2y, ex, ey = vals
            if rel:
                c1x, c1y, c2x, c2y, ex, ey = x + c1x, y + c1y, x + c2x, y + c2y, x + ex, y + ey
            for k in range(1, 11):
                u = k / 10.0
                mu = 1.0 - u
                px = mu**3 * x + 3 * mu**2 * u * c1x + 3 * mu * u**2 * c2x + u**3 * ex
                py = mu**3 * y + 3 * mu**2 * u * c1y + 3 * mu * u**2 * c2y + u**3 * ey
                cur.append((px, py))
            x, y = ex, ey
        else:
            i += 1
    if cur:
        strokes.append(cur)
    return strokes


def _quality_flags(ch: str, mask: np.ndarray) -> list[str]:
    """Flag empty, clipped-at-edge, or off-baseline generated glyphs for review."""
    flags: list[str] = []
    if int(cv2.countNonZero(mask)) < 12:
        return ["empty"]
    if mask[:2, :].any() or mask[-2:, :].any() or mask[:, :2].any() or mask[:, -2:].any():
        flags.append("edge")
    if ch in _BASELINE_CHECKED:
        rows = np.nonzero(mask.any(axis=1))[0]
        if len(rows):
            bottom = float(rows.max())
            if abs(bottom - BASELINE * BOX_H) > 24.0:
                flags.append("off-baseline")
    return flags


def _build_llm_prompt(prompt: str, chars: list[str], tweak: str = "") -> str:
    skeletons = {
        ch: [[[round(x), round(y)] for x, y in poly] for poly in _base_box_strokes(ch)]
        for ch in chars
    }
    extra = f"\nExtra adjustment for this batch: {tweak}" if tweak else ""
    return (
        f"Restyle these character skeletons to match the requested handwriting style.\n"
        f"Style description: {prompt}{extra}\n\n"
        "Coordinate system (240 wide x 200 tall):\n"
        "- Center X=120 (keep glyphs within x=50..190), cap top y=44, x-height y=84, baseline y=140, descender y=176\n"
        "- Preserve legibility and baseline alignment while creatively reshaping curves, proportions, terminals, and slant.\n\n"
        f"Reference skeletons (JSON): {json.dumps(skeletons, separators=(',', ':'))}\n\n"
        "Return ONLY valid JSON with this exact shape:\n"
        '{"style": {"thickness": 7.5, "slant": 0.1, "jitter": 1.4, "nib_angle": 0, "taper": 0.4}, '
        '"glyphs": {"A": "M 85 140 Q 102 90 120 44 L 155 140 M 98 106 L 142 106"}}\n'
        "Each glyph value may be an SVG path string (using M, L, Q, C) OR a list of stroke polylines [[[x,y],...]]."
    )


def _call_llm(provider: str, prompt: str, chars: list[str], config: dict, tweak: str = "") -> dict:
    user_msg = _build_llm_prompt(prompt, chars, tweak)
    system_msg = "You are a type designer. Output only valid JSON matching the requested schema."

    if provider == "gemini":
        key = (config.get("api_key") or os.environ.get("GEMINI_API_KEY", "")).strip()
        if not key:
            raise ValueError("Gemini API key is required (enter it in AI Settings or GEMINI_API_KEY).")
        model = (config.get("model") or "gemini-2.5-flash").strip()
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        data = _http_post_json(
            url,
            {
                "systemInstruction": {"parts": [{"text": system_msg}]},
                "contents": [{"parts": [{"text": user_msg}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.65},
            },
            headers={"x-goog-api-key": key},
        )
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        return _extract_json(text)

    if provider == "openai":
        key = (config.get("api_key") or os.environ.get("OPENAI_API_KEY", "")).strip()
        base_url = (config.get("base_url") or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        model = (config.get("model") or "gpt-4o-mini").strip()
        if not key and "localhost" not in base_url and "127.0.0.1" not in base_url:
            raise ValueError("API key is required for OpenAI-compatible provider.")
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        data = _http_post_json(
            f"{base_url}/chat/completions",
            {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_msg},
                    {"role": "user", "content": user_msg},
                ],
                "temperature": 0.65,
                "response_format": {"type": "json_object"},
            },
            headers=headers,
        )
        text = data["choices"][0]["message"]["content"]
        return _extract_json(text)

    if provider == "ollama":
        host = (config.get("base_url") or os.environ.get("OLLAMA_HOST") or "http://localhost:11434").rstrip("/")
        model = (config.get("model") or "llama3.2").strip()
        data = _http_post_json(
            f"{host}/api/chat",
            {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_msg},
                    {"role": "user", "content": user_msg},
                ],
                "stream": False,
                "format": "json",
            },
            headers={},
            timeout=90,
        )
        text = data["message"]["content"]
        return _extract_json(text)

    raise ValueError(f"Unknown AI provider: {provider}")


def _sanitize_strokes(raw_strokes) -> list[list[tuple[float, float]]]:
    if isinstance(raw_strokes, str):
        parsed = _parse_svg_path(raw_strokes)
        raw_strokes = parsed
    if not isinstance(raw_strokes, list):
        return []
    out = []
    for poly in raw_strokes:
        if not isinstance(poly, list) or not poly:
            continue
        pts = []
        for pt in poly:
            if isinstance(pt, (list, tuple)) and len(pt) >= 2:
                try:
                    x = float(np.clip(float(pt[0]), 8.0, BOX_W - 8.0))
                    y = float(np.clip(float(pt[1]), 8.0, BOX_H - 8.0))
                    pts.append((x, y))
                except (TypeError, ValueError):
                    continue
        if pts:
            out.append(pts)
    return out


def generate_glyph_batch(
    prompt: str,
    chars: list[str] | None = None,
    provider: str = "procedural",
    config: dict | None = None,
    tweak: str = "",
    seed_offset: int = 0,
    style_lock: dict | None = None,
) -> dict:
    """Generate 3 variant masks per character and return {page_idx: {ch: (mask, flags)}} + metadata."""
    target_chars = [c for c in (chars or CHARS) if c in CHARS]
    config = config or {}
    base_style = parse_style_from_prompt(f"{prompt} {tweak}".strip())
    style = style_from_dict(style_lock, base_style) if style_lock else base_style
    llm_glyphs: dict[str, list[list[tuple[float, float]]]] = {}

    if provider != "procedural":
        chunk_size = 18
        for i in range(0, len(target_chars), chunk_size):
            chunk = target_chars[i : i + chunk_size]
            res = _call_llm(provider, prompt, chunk, config, tweak=tweak)
            if not style_lock and isinstance(res.get("style"), dict):
                style = style_from_dict(res["style"], style)
            g_map = res.get("glyphs") or {}
            if isinstance(g_map, dict):
                for ch in chunk:
                    sanitized = _sanitize_strokes(g_map.get(ch))
                    if sanitized:
                        llm_glyphs[ch] = sanitized

    pages: dict[int, dict[str, tuple[np.ndarray, list[str]]]] = {v: {} for v in range(VARIANTS)}
    ai_count = 0
    flagged_chars: set[str] = set()
    for idx, ch in enumerate(target_chars):
        strokes = llm_glyphs.get(ch)
        if strokes:
            ai_count += 1
        else:
            strokes = _base_box_strokes(ch)
        for v in range(VARIANTS):
            seed = (ord(ch) * 97 + v * 31 + idx * 7 + seed_offset) & 0x7FFFFFFF
            mask = _draw_strokes(strokes, style, seed=seed)
            flags = _quality_flags(ch, mask)
            if flags:
                flagged_chars.add(ch)
            pages[v][ch] = (mask, flags)

    return {
        "pages": pages,
        "provider": provider,
        "ai_glyphs": ai_count,
        "total_chars": len(target_chars),
        "flagged": sorted(flagged_chars),
        "style": asdict(style),
    }
