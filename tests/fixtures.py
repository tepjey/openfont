"""Synthetic test inputs: a template filled in with a script-like system font, then made to look like a phone photo."""
from pathlib import Path

import cv2
import numpy as np
from PIL import ImageDraw, ImageFont

from openfont.template import BASELINE, box_rects, render_page

_BUNDLED_FONT = Path(__file__).resolve().parents[1] / "openfont" / "assets" / "PlusJakartaSans-Regular.ttf"
FONTS = ["C:/Windows/Fonts/Inkfree.ttf", "C:/Windows/Fonts/segoepr.ttf", "C:/Windows/Fonts/segoesc.ttf"]


def filled_page(page: int, font_path: str | None = None, size: int = 95) -> np.ndarray:
    """BGR page with every character written on its baseline. Each page varies so versions differ."""
    img = render_page(page)
    d = ImageDraw.Draw(img)
    candidate = font_path or FONTS[page % len(FONTS)]
    if Path(candidate).exists():
        font = ImageFont.truetype(candidate, size)
    else:
        font = ImageFont.truetype(str(_BUNDLED_FONT), size + (page % 3) * 8)
    for ch, (x, y, w, h) in box_rects():
        d.text((x + w // 2, y + round(BASELINE * h)), ch, fill=(20, 20, 30), font=font, anchor="ms")
    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)


def phone_photo(page_bgr: np.ndarray, rotate: int = 0) -> np.ndarray:
    """Perspective skew, smaller resolution, shadow gradient, blur, optional 90-degree rotations."""
    h, w = page_bgr.shape[:2]
    out_w, out_h = 2000, 2700
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = np.float32([[90, 60], [out_w - 40, 140], [out_w - 120, out_h - 50], [30, out_h - 130]])
    warped = cv2.warpPerspective(page_bgr, cv2.getPerspectiveTransform(src, dst), (out_w, out_h),
                                 borderValue=(90, 100, 110))
    shade = np.linspace(1.0, 0.55, out_w, dtype=np.float32)[None, :, None]
    warped = np.clip(warped.astype(np.float32) * shade, 0, 255).astype(np.uint8)
    warped = cv2.GaussianBlur(warped, (5, 5), 1.2)
    return np.ascontiguousarray(np.rot90(warped, rotate))
