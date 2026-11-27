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
    photo[-500:, :500] = 255
    photo[:500, -500:] = 255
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
    ok, buf = cv2.imencode(".png", filled_page(1))
    assert load_image(buf.tobytes()).shape == (3508, 2480, 3)


def test_mask_is_full_box_size():
    from openfont.template import BOX_H, BOX_W
    m, _ = extract_glyphs(warp_page(phone_photo(filled_page(0)))[1])["A"]
    assert m.shape == (BOX_H, BOX_W)
