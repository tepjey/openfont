import cv2
import numpy as np
import pytest

from openfont.charset import CHARS
from openfont.extract import ExtractError, extract_glyphs, load_image, warp_page
from openfont.template import render_page
from tests.fixtures import filled_page, phone_photo


def test_extract_from_skewed_photo():
    page, gray = warp_page(phone_photo(filled_page(2)))
    assert page == 2
    glyphs = extract_glyphs(gray)
    assert set(glyphs) == set(CHARS)
    assert [c for c, (_, flags) in glyphs.items() if "empty" in flags] == []


def test_rotated_photo_still_works():
    page, gray = warp_page(phone_photo(filled_page(0), rotate=1))
    assert page == 0 and "empty" not in extract_glyphs(gray)["g"][1]


def test_descender_sits_lower_than_x():
    g = extract_glyphs(warp_page(phone_photo(filled_page(0)))[1])
    bottom = lambda m: np.nonzero(m.any(axis=1))[0].max()
    assert bottom(g["g"][0]) > bottom(g["x"][0]) + 10


def test_missing_marker_message():
    photo = filled_page(0)
    photo[:500, -500:] = 255     # top-right
    photo[2900:3300, :] = 255   # both bottom markers (and the last row)
    with pytest.raises(ExtractError, match="corner marker"):
        warp_page(photo)


def test_no_markers_at_all():
    with pytest.raises(ExtractError, match="corner marker"):
        warp_page(np.full((800, 600, 3), 255, np.uint8))


def test_empty_box_flagged():
    gray = cv2.cvtColor(np.array(render_page(0)), cv2.COLOR_RGB2GRAY)
    assert "empty" in extract_glyphs(gray)["A"][1]


def test_undecodable_upload():
    with pytest.raises(ExtractError, match="JPG"):
        load_image(b"not an image")


def test_load_image_roundtrip():
    _ok, buf = cv2.imencode(".png", filled_page(1))
    assert load_image(buf.tobytes()).shape == (3508, 2480, 3)


def test_mask_is_full_box_size():
    from openfont.template import BOX_H, BOX_W
    m, _ = extract_glyphs(warp_page(phone_photo(filled_page(0)))[1])["A"]
    assert m.shape == (BOX_H, BOX_W)


def test_extreme_threshold_keeps_empty_boxes_empty():
    gray = cv2.cvtColor(np.array(render_page(0)), cv2.COLOR_RGB2GRAY)
    noisy = np.clip(gray.astype(int) + np.random.default_rng(0).integers(-6, 7, gray.shape), 0, 255).astype(np.uint8)
    assert "empty" in extract_glyphs(noisy, threshold_offset=-30)["A"][1]


def test_border_line_leaking_into_crop_is_ignored():
    from openfont.template import box_rects
    gray = cv2.cvtColor(np.array(render_page(0)), cv2.COLOR_RGB2GRAY)
    _, (x, y, w, _h) = box_rects()[0]
    cv2.line(gray, (x + 10, y + 16), (x + w - 10, y + 17), 150, 2)  # misregistered top border
    assert "empty" in extract_glyphs(gray)["A"][1]


def test_small_dot_kept():
    from openfont.template import box_rects
    gray = cv2.cvtColor(np.array(render_page(0)), cv2.COLOR_RGB2GRAY)
    x, y, w, _h = dict(box_rects())["."]
    cv2.circle(gray, (x + w // 2, y + 140), 2, 20, -1)
    assert "empty" not in extract_glyphs(gray)["."][1]


def test_decompression_bomb_is_clean_error(monkeypatch):
    from PIL import Image
    _ok, buf = cv2.imencode(".png", np.zeros((300, 300, 3), np.uint8))
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 1000)
    with pytest.raises(ExtractError):
        load_image(buf.tobytes())


def test_huge_photo_is_downscaled():
    _ok, buf = cv2.imencode(".jpg", np.full((7000, 5000, 3), 255, np.uint8))
    assert max(load_image(buf.tobytes()).shape[:2]) <= 5000


def test_bottom_cut_off_by_printer_still_extracts():
    page = filled_page(1)
    page[3200:, :] = 255  # printer dropped the bottom of the sheet (below the last row)
    page[2950:3200, 980:] = 255  # and the moved-up bottom markers: only the top pair is left
    p, gray = warp_page(page)
    g = extract_glyphs(gray)
    assert p == 1 and [c for c, (_, f) in g.items() if f] == []


def test_legacy_print_with_old_bottom_marker_ids():
    import cv2 as _cv2

    from openfont.template import ARUCO_DICT, MARGIN, MARKER, PAGE_PX
    page = filled_page(2)
    page[2900:3300, 900:] = 255  # remove new bottom markers
    aruco = _cv2.aruco.getPredefinedDictionary(ARUCO_DICT)
    far_x, far_y = PAGE_PX[0] - MARGIN - MARKER, PAGE_PX[1] - MARGIN - MARKER
    for mid, (x, y) in ((2 * 4 + 2, (far_x, far_y)), (2 * 4 + 3, (MARGIN, far_y))):  # old BR, BL positions
        page[y:y + MARKER, x:x + MARKER] = _cv2.cvtColor(_cv2.aruco.generateImageMarker(aruco, mid, MARKER), _cv2.COLOR_GRAY2BGR)
    p, gray = warp_page(phone_photo(page))
    assert p == 2 and "empty" not in extract_glyphs(gray)["Q"][1]
