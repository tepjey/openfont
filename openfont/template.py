"""Printable 3-page template: one box per character, ArUco markers in the corners.

All geometry is in canonical page pixels (A4 at 300 dpi). Extraction warps photos
back onto this same coordinate system, so these numbers are the single source of truth.
"""
from pathlib import Path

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

_FONT = Path(__file__).parent / "assets" / "PlusJakartaSans-Regular.ttf"  # bundled (SIL OFL): same labels on every OS


def _font(size):
    return ImageFont.truetype(str(_FONT), size)


def box_rects():
    out = []
    for i, ch in enumerate(CHARS):
        r, c = divmod(i, GRID_COLS)
        out.append((ch, (GRID_X + c * CELL_W + 20, GRID_Y + r * ROW_H + LABEL_H, BOX_W, BOX_H)))
    return out


def marker_origins(page):
    """Marker id -> top-left corner, for every marker a print of this page may carry.

    Ids page*4+0/1 are the top pair. The bottom pair sits in the empty half of the last row
    (ids 12+page*2, 13+page*2) because many printers drop the bottom ~18 mm of the sheet.
    Ids page*4+2/3 are the bottom corners of the first template version, kept so old prints still work.
    """
    w, h = PAGE_PX
    far_x, far_y = w - MARGIN - MARKER, h - MARGIN - MARKER
    row_y = GRID_Y + 10 * ROW_H + LABEL_H + (BOX_H - MARKER) // 2
    return {page * 4: (MARGIN, MARGIN), page * 4 + 1: (far_x, MARGIN),
            12 + page * 2: (GRID_X + 3 * CELL_W + 70, row_y), 13 + page * 2: (far_x, row_y),
            page * 4 + 2: (far_x, far_y), page * 4 + 3: (MARGIN, far_y)}


def page_of(marker_id):
    return marker_id // 4 if marker_id < 12 else (marker_id - 12) // 2


def _drawn(page):
    return list(marker_origins(page).items())[:4]


def marker_centers(page):
    return {mid: (x + MARKER / 2, y + MARKER / 2) for mid, (x, y) in _drawn(page)}


def render_page(page):
    img = Image.new("RGB", PAGE_PX, "white")
    d = ImageDraw.Draw(img)
    aruco = cv2.aruco.getPredefinedDictionary(ARUCO_DICT)
    for mid, (x, y) in _drawn(page):
        img.paste(Image.fromarray(cv2.aruco.generateImageMarker(aruco, mid, MARKER)), (x, y))

    tx = MARGIN + MARKER + 40
    d.text((tx, MARGIN), f"Handwriting template  -  page {page + 1} of {VARIANTS} (version {page + 1})",
           fill="black", font=_font(48))
    d.text((tx, MARGIN + 70),
           "Dark pen. One character per box, inside the box. Sit letters on the baseline tick;\n"
           "descenders (g j p q y) go below it. Write naturally. Keep all 4 black squares in the photo.",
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
