"""Ink mask -> closed polygon contours in font units (y-up, baseline at 0, UPM 1000)."""
import cv2
import numpy as np

from .template import BASELINE, XHEIGHT

UPM = 1000
XHEIGHT_UNITS = 500  # the template's x-height guide lands here, like a typical text font
MIN_AREA = 8  # px^2: small enough to keep a ballpoint i-dot


def _area(pts):
    x, y = pts[:, 0], pts[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y))


def trace(mask: np.ndarray, baseline: float | None = None, xheight: float | None = None) -> list[list[tuple[float, float]]]:
    """Pixel row `baseline` maps to y=0 and `xheight` pixels to 500 units (defaults: the template's guides).
    Outer contours clockwise, holes counter-clockwise (TrueType)."""
    h = mask.shape[0]
    baseline = BASELINE * h if baseline is None else baseline
    s = XHEIGHT_UNITS / ((BASELINE - XHEIGHT) * h if xheight is None else xheight)
    # light smoothing; threshold below 50% so thin strokes and small dots aren't eroded away
    smooth = cv2.GaussianBlur(mask, (0, 0), 1.0)
    _, smooth = cv2.threshold(smooth, 96, 255, cv2.THRESH_BINARY)
    contours, hier = cv2.findContours(smooth, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    out = []
    for i, c in enumerate(contours):
        if cv2.contourArea(c) < MIN_AREA:
            continue
        c = cv2.approxPolyDP(c, 1.0, True).reshape(-1, 2).astype(float)
        if len(c) < 3:
            continue
        pts = np.column_stack([c[:, 0] * s, (baseline - c[:, 1]) * s])
        is_hole = hier[0][i][3] != -1
        if (_area(pts) > 0) != is_hole:  # outer must be clockwise (negative area), hole the opposite
            pts = pts[::-1]
        out.append([(round(x, 1), round(y, 1)) for x, y in pts])
    return out
