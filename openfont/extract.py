"""Photo/scan -> per-character ink masks, using the template's corner markers to undo skew and rotation."""
import io

import cv2
import numpy as np
from PIL import Image, ImageOps

from .template import ARUCO_DICT, MARKER, PAGE_PX, box_rects, marker_origins, page_of

INSET = 14  # px (~1.2 mm): keeps the printed box border out of the crop
MIN_SPECK, MIN_INK = 12, 12  # small enough to keep the dot of a fine-tip '.' or 'i'
MIN_C = 8  # adaptive-threshold constant floor: below this, paper grain becomes 'ink'
MAX_SIDE = 5000  # canonical page is 2480x3508; bigger photos only cost memory


class ExtractError(Exception):
    pass


def load_image(data: bytes) -> np.ndarray:
    try:
        img = Image.open(io.BytesIO(data))
        img.draft("RGB", (MAX_SIDE, MAX_SIDE))  # JPEG: decode at reduced size directly
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.thumbnail((MAX_SIDE, MAX_SIDE))
    except Image.DecompressionBombError as e:
        raise ExtractError("That photo is too large. Resize it below 170 megapixels and try again.") from e
    except Exception as e:  # undecodable formats (HEIC) and malformed EXIF alike
        raise ExtractError("Couldn't read that image. Save it as JPG or PNG and try again.") from e
    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)


def _canonical_corners(marker_id):
    x, y = marker_origins(page_of(marker_id))[marker_id]
    return [(x, y), (x + MARKER, y), (x + MARKER, y + MARKER), (x, y + MARKER)]  # ArUco corner order


def warp_page(img_bgr: np.ndarray) -> tuple[int, np.ndarray]:
    gray = img_bgr if img_bgr.ndim == 2 else cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    det = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(ARUCO_DICT))
    corners, ids, _ = det.detectMarkers(gray)
    found = {} if ids is None else {int(i): c.reshape(4, 2) for i, c in zip(ids.flatten(), corners) if i < 18}
    if not found:
        raise ExtractError("Couldn't find any corner markers. Photograph the whole page "
                           "with all 4 black squares visible.")
    by_page = {}
    for mid in found:
        by_page.setdefault(page_of(mid), []).append(mid)
    page, ids_on_page = max(by_page.items(), key=lambda kv: len(kv[1]))
    if len(ids_on_page) < 2:
        raise ExtractError("Couldn't find enough corner markers: at least 2 of the black squares must be "
                           "in the photo, flat and in focus.")
    src = np.concatenate([found[m] for m in ids_on_page]).astype(np.float32)
    dst = np.float32([p for m in ids_on_page for p in _canonical_corners(m)])
    if len(ids_on_page) >= 3:
        H, _ = cv2.findHomography(src, dst, cv2.RANSAC, 5.0)
    else:
        # 2 markers can't pin down perspective: shift/rotate/scale only. Exact for flat scans.
        A, _ = cv2.estimateAffinePartial2D(src, dst)
        H = None if A is None else np.vstack([A, [0, 0, 1]])
    if H is None:
        raise ExtractError("Couldn't line up the page. Try a flatter, sharper photo.")
    return page, cv2.warpPerspective(gray, H, PAGE_PX, flags=cv2.INTER_LINEAR, borderValue=255)


def _clean(mask):
    """Drop specks, and printed box-border lines that leak in when the page is curled or misregistered."""
    H, W = mask.shape
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    keep = np.zeros(n, bool)
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        near_edge = min(x, y, W - x - w, H - y - h) <= 10
        line_like = (w >= 0.6 * W and h <= 8) or (h >= 0.6 * H and w <= 8)
        keep[i] = area >= MIN_SPECK and not (near_edge and line_like)
    return np.where(keep[labels], 255, 0).astype(np.uint8)


def extract_glyphs(page_gray: np.ndarray, threshold_offset: int = 0) -> dict[str, tuple[np.ndarray, list[str]]]:
    """Masks are full box size (BOX_H x BOX_W), ink=255; flags from {'empty', 'edge'}."""
    ink = cv2.adaptiveThreshold(page_gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV,
                                51, max(MIN_C, 15 + threshold_offset))
    out = {}
    for ch, (x, y, w, h) in box_rects():
        m = _clean(ink[y + INSET:y + h - INSET, x + INSET:x + w - INSET])
        flags = []
        if cv2.countNonZero(m) < MIN_INK:
            flags.append("empty")
        elif m[0].any() or m[-1].any() or m[:, 0].any() or m[:, -1].any():
            flags.append("edge")
        # pad back to full box size so row position maps 1:1 to the template's baseline/x-height
        out[ch] = (np.pad(m, INSET), flags)
    return out
