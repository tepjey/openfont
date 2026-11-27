"""Ink mask -> closed polygon contours in font units (y-up, baseline at 0, UPM 1000)."""
import cv2
import numpy as np

from .template import BASELINE, XHEIGHT

UPM = 1000
XHEIGHT_UNITS = 500  # the template's x-height guide lands here, like a typical text font
K = XHEIGHT_UNITS / (BASELINE - XHEIGHT)  # font units per box height
MIN_AREA = 20  # px^2


def _area(pts):
    x, y = pts[:, 0], pts[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y))


def trace(mask: np.ndarray) -> list[list[tuple[float, float]]]:
    """Box height maps to K units, x-height guide to 500, baseline to 0. Outer contours clockwise, holes counter-clockwise (TrueType)."""
    h = mask.shape[0]
    smooth = cv2.GaussianBlur(mask, (0, 0), 1.5)
    _, smooth = cv2.threshold(smooth, 127, 255, cv2.THRESH_BINARY)
    contours, hier = cv2.findContours(smooth, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    out = []
    for i, c in enumerate(contours):
        if cv2.contourArea(c) < MIN_AREA:
            continue
        c = cv2.approxPolyDP(c, 1.0, True).reshape(-1, 2).astype(float)
        if len(c) < 3:
            continue
        pts = np.column_stack([c[:, 0] * K / h, (BASELINE - c[:, 1] / h) * K])
        is_hole = hier[0][i][3] != -1
        if (_area(pts) > 0) != is_hole:  # outer must be clockwise (negative area), hole the opposite
            pts = pts[::-1]
        out.append([(round(x, 1), round(y, 1)) for x, y in pts])
    return out
