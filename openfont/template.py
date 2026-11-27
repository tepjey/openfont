"""Printable 3-page template: one box per character, ArUco markers in the corners.

All geometry is in canonical page pixels (A4 at 300 dpi). Extraction warps photos
back onto this same coordinate system, so these numbers are the single source of truth.
"""
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .charset import CHARS, VARIANTS

DPI = 300
PAGE_PX = (2480, 3508)
MM = DPI / 25.4
MARKER_MM = 12
MARGIN_MM = 10
GRID_COLS = 8

MARKER = round(MARKER_MM * MM)  # 142
MARGIN = round(MARGIN_MM * MM)  # 118
CELL_W, BOX_W, BOX_H, LABEL_H, ROW_H = 280, 240, 200, 40, 252
GRID_X, GRID_Y = MARGIN + 2, 420
BASELINE, XHEIGHT = 0.70, 0.42  # fractions of box height from the top
ARUCO_DICT = cv2.aruco.DICT_4X4_50

_FONT = "C:/Windows/Fonts/arial.ttf"


def _font(size):
    try:
        return ImageFont.truetype(_FONT, size)
    except OSError:
        return ImageFont.load_default(size)


def box_rects():
    out = []
    for i, ch in enumerate(CHARS):
        r, c = divmod(i, GRID_COLS)
        out.append((ch, (GRID_X + c * CELL_W + 20, GRID_Y + r * ROW_H + LABEL_H, BOX_W, BOX_H)))
    return out


def _marker_origins():
    w, h = PAGE_PX
    far_x, far_y = w - MARGIN - MARKER, h - MARGIN - MARKER
    return [(MARGIN, MARGIN), (far_x, MARGIN), (far_x, far_y), (MARGIN, far_y)]  # TL TR BR BL


def marker_centers(page):
    return {page * 4 + k: (x + MARKER / 2, y + MARKER / 2) for k, (x, y) in enumerate(_marker_origins())}


def render_page(page):
    img = Image.new("RGB", PAGE_PX, "white")
    d = ImageDraw.Draw(img)
    aruco = cv2.aruco.getPredefinedDictionary(ARUCO_DICT)
    for k, (x, y) in enumerate(_marker_origins()):
        img.paste(Image.fromarray(cv2.aruco.generateImageMarker(aruco, page * 4 + k, MARKER)), (x, y))

    tx = MARGIN + MARKER + 40
    d.text((tx, MARGIN), f"Handwriting template  -  page {page + 1} of {VARIANTS} (version {page + 1})",
           fill="black", font=_font(48))
    d.text((tx, MARGIN + 70),
           "Dark pen. One character per box, inside the box. Sit letters on the baseline tick;\n"
           "descenders (g j p q y) go below it. Write naturally. Keep all 4 corner squares in the photo.",
           fill=(90, 90, 90), font=_font(30), spacing=10)

    label = _font(30)
    for ch, (x, y, w, h) in box_rects():
        d.text((x + 4, y - LABEL_H + 2), ch, fill=(150, 150, 150), font=label)
        d.rectangle([x, y, x + w, y + h], outline=(195, 195, 195), width=2)
        for frac in (BASELINE, XHEIGHT):  # guide ticks sit outside the box so they never get cropped in
            gy = y + round(frac * h)
            d.line([x - 16, gy, x - 3, gy], fill=(120, 160, 220), width=3)
            d.line([x + w + 3, gy, x + w + 16, gy], fill=(120, 160, 220), width=3)
    return img


def make_template_pdf(path):
    pages = [render_page(p) for p in range(VARIANTS)]
    pages[0].save(path, "PDF", resolution=DPI, save_all=True, append_images=pages[1:])
