import cv2
import numpy as np

from openfont.notes import render_notes, save_pdf


def ink(img):
    return np.array(img.convert("L")) < 128


def test_renders_ink_and_is_deterministic(built_font):
    a = render_notes(built_font, "Hello world", seed=1)
    b = render_notes(built_font, "Hello world", seed=1)
    assert len(a) == 1 and a[0].size == (1654, 2339)
    assert np.array_equal(np.array(a[0]), np.array(b[0]))
    assert (np.array(a[0].convert("L")) < 100).sum() > 200


def test_letter_paper_size(built_font):
    assert render_notes(built_font, "hi", paper="Letter", seed=0)[0].size == (1700, 2200)


def test_repeated_letters_differ(built_font):
    m = ink(render_notes(built_font, "eeeeee", size=80, seed=3, lined=False)[0]).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(m)
    blobs = [m[y:y + h, x:x + w] for x, y, w, h, area in stats[1:] if area > 50]
    assert len(blobs) >= 6
    assert len({(b.shape, b.tobytes()) for b in blobs}) > 1


def test_versions_cycle_through_alternates(built_font):
    from openfont.notes import _layout_choices
    cps = _layout_choices(built_font, "eeeeeeeeeeee", seed=5)
    assert len(set(cps)) == 3  # default + 2 PUA alternates all get used


def test_awkward_text(built_font):
    pages = render_notes(built_font, "café 😀\ttab\n\n" + "x" * 400, seed=0)
    assert len(pages) >= 1


def test_newlines_move_down(built_font):
    one = ink(render_notes(built_font, "hello", seed=0, lined=False)[0])
    two = ink(render_notes(built_font, "hello\n\n\nhello", seed=0, lined=False)[0])
    assert np.nonzero(two.any(axis=1))[0].max() > np.nonzero(one.any(axis=1))[0].max() + 100


def test_long_word_stays_inside_margins(built_font):
    m = ink(render_notes(built_font, "x" * 400, seed=0, lined=False)[0])
    cols = np.nonzero(m.any(axis=0))[0]
    assert cols.min() >= 100 and cols.max() <= 1654 - 100


def test_overflow_makes_more_pages_and_pdf(built_font, tmp_path):
    pages = render_notes(built_font, "word " * 2000, seed=0)
    assert len(pages) > 1
    save_pdf(pages, tmp_path / "n.pdf")
    assert (tmp_path / "n.pdf").read_bytes()[:4] == b"%PDF"


def test_notes_see_rebuilt_font(sample_glyphs, tmp_path):
    from openfont.fontbuild import build_font
    from openfont.notes import _versions
    path = str(tmp_path / "f.ttf")
    build_font({k: v for k, v in sample_glyphs.items() if k[0] != "Q"}, "F", path)
    assert "Q" not in _versions(path)
    build_font(sample_glyphs, "F", path)
    assert "Q" in _versions(path)
