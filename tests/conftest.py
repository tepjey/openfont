import pytest

from openfont.extract import extract_glyphs, warp_page
from tests.fixtures import filled_page, phone_photo


@pytest.fixture(scope="session")
def sample_glyphs():
    out = {}
    for p in range(3):
        _, gray = warp_page(phone_photo(filled_page(p)))
        for ch, (mask, flags) in extract_glyphs(gray).items():
            out[(ch, p)] = mask
    return out


@pytest.fixture(scope="session")
def built_font(sample_glyphs, tmp_path_factory):
    from openfont.fontbuild import build_font
    path = tmp_path_factory.mktemp("font") / "Test Hand.ttf"
    build_font(sample_glyphs, "Test Hand", str(path))
    return str(path)
