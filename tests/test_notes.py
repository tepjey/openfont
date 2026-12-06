import cv2
import numpy as np
import pytest

from openfont.notes import HAS_NOTEBOOK, render_notes, save_pdf

_need_notebook = pytest.mark.skipif(not HAS_NOTEBOOK, reason="local notebook scans not present")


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
    _n, _labels, stats, _ = cv2.connectedComponentsWithStats(m)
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


@_need_notebook
def test_detect_rules_on_both_notebook_sheets():
    from PIL import Image

    from openfont.notes import NOTEBOOK, detect_rules
    for path, margin in zip(NOTEBOOK, (263, 185)):
        ys, (left, right), slope = detect_rules(np.array(Image.open(path).convert("L")))
        gaps = np.diff(ys[2:])
        assert len(ys) >= 30 and abs(np.median(gaps) - 59) < 5 and gaps.min() > 40  # tilt duplicates merged
        assert abs(left - (margin + 20)) < 12 and abs(right - 1595) < 15
        assert abs(slope) < 0.01


@_need_notebook
def test_notebook_notes_sit_on_rules_inside_margins(built_font):
    from PIL import Image

    from openfont.notes import NOTEBOOK, detect_rules
    paper = np.array(Image.open(NOTEBOOK[0]).convert("L")).astype(int)
    ys, (left, right), _ = detect_rules(paper.astype(np.uint8))
    page = render_notes(built_font, "xxxx xxxx " * 30, size=40, paper="Notebook", color="#000000", seed=1)[0]
    assert page.size == (paper.shape[1], paper.shape[0])
    ink = (paper - np.array(page.convert("L")).astype(int)) > 80
    rows = np.nonzero(ink.any(axis=1))[0]
    first_bottom = rows[rows < rows.min() + 40].max()
    assert min(abs(first_bottom - y) for y in ys[2:]) < 10  # on a ruled row, not in the header band
    assert first_bottom > ys[1]
    cols = np.nonzero(ink.any(axis=0))[0]
    assert cols.min() >= left - 5 and cols.max() <= right


@_need_notebook
def test_notebook_pages_alternate_sheets(built_font):
    from PIL import Image

    from openfont.notes import NOTEBOOK
    pages = render_notes(built_font, "word " * 1500, size=40, paper="Notebook", seed=0)
    assert len(pages) >= 3
    sheets = [np.array(Image.open(p).convert("L")).astype(int) for p in NOTEBOOK]
    for i, page in enumerate(pages[:3]):
        g = np.array(page.convert("L")).astype(int)
        # each page's paper (pixels the text didn't touch) matches the expected sheet
        diffs = [np.mean(np.abs(g - s)) for s in sheets]
        assert int(np.argmin(diffs)) == i % 2


@_need_notebook
def test_second_sheet_lines_start_at_its_own_margin(built_font):
    from PIL import Image

    from openfont.notes import NOTEBOOK, detect_rules
    paper = np.array(Image.open(NOTEBOOK[1]).convert("L")).astype(int)
    _, (left, _), _ = detect_rules(paper.astype(np.uint8))
    pages = render_notes(built_font, "xxxx " * 1200, size=40, paper="Notebook", color="#000000", seed=0)
    ink = (paper - np.array(pages[1].convert("L")).astype(int)) > 80
    rows = np.nonzero(ink.any(axis=1))[0]
    first_line = ink[rows.min():rows.min() + 40]
    assert abs(np.nonzero(first_line.any(axis=0))[0].min() - left) < 25


@_need_notebook
def test_notebook_uses_every_rule_even_at_large_size(built_font):
    from PIL import Image

    from openfont.notes import NOTEBOOK, _layout, detect_rules
    ys, _, _ = detect_rules(np.array(Image.open(NOTEBOOK[0]).convert("L")))
    baselines = _layout("Notebook", True, 72)[0][1]
    assert baselines == [y - 3 for y in ys[2:]]


def _sheet_of(page):
    from PIL import Image

    from openfont.notes import NOTEBOOK
    g = np.array(page.convert("L")).astype(int)
    return int(np.argmin([np.mean(np.abs(g - np.array(Image.open(p).convert("L")).astype(int))) for p in NOTEBOOK]))


@_need_notebook
def test_start_on_right_sheet_then_alternate(built_font):
    pages = render_notes(built_font, "word " * 1500, size=40, paper="Notebook", seed=0, start_sheet=1)
    assert [_sheet_of(p) for p in pages[:3]] == [1, 0, 1]


def test_lift_raises_text_off_the_line(built_font):
    def bottom(lift):
        img = render_notes(built_font, "xxxx", size=40, paper="Notebook", color="#000000", seed=1, lift=lift)[0]
        base = render_notes(built_font, "", size=40, paper="Notebook", seed=1)[0]
        ink = (np.array(base.convert("L")).astype(int) - np.array(img.convert("L")).astype(int)) > 80
        return np.nonzero(ink.any(axis=1))[0].max()
    assert bottom(0) - bottom(12) == pytest.approx(12, abs=2)


def test_misspell_changes_word_plausibly():
    import random

    from openfont.notes import _misspell
    rng = random.Random(0)
    for word in ["hello", "notebook", "cat", "apple"]:
        for _ in range(20):
            w = _misspell(list(word), rng)
            assert w != list(word) and abs(len(w) - len(word)) <= 1 and set(w) <= set(word)


def test_mistakes_off_by_default(built_font):
    a = render_notes(built_font, "hello there world", seed=4)[0]
    b = render_notes(built_font, "hello there world", seed=4, mistakes=0)[0]
    assert np.array_equal(np.array(a), np.array(b))


def test_mistakes_add_crossed_out_words(built_font):
    def ink(m):
        img = render_notes(built_font, "hello there lovely world", size=60, seed=4, lined=False, mistakes=m)[0]
        return np.array(img.convert("L")) < 128
    clean, messy = ink(0), ink(1.0)
    assert messy.sum() > clean.sum() * 1.5  # extra words plus strike marks
    # a strike-through: some row has a long unbroken ink run
    runs = [max((len(s) for s in "".join("1" if v else "0" for v in row).split("0")), default=0) for row in messy]
    assert max(runs) > 60


def test_cross_out_is_always_a_single_line(built_font):
    for seed in range(12):
        img = render_notes(built_font, "hello", size=60, seed=seed, lined=False, mistakes=1.0)[0]
        m = np.array(img.convert("L")) < 128
        runs = [max((len(s) for s in "".join("1" if v else "0" for v in row).split("0")), default=0) for row in m]
        assert max(runs) > 60, f"seed {seed}: no strike line"


def test_pen_width_matches_typical_stroke(built_font):
    from PIL import Image, ImageDraw, ImageFont

    from openfont.notes import _pen_width
    size = 80
    img = Image.new("L", (size * 14, size * 2), 0)
    ImageDraw.Draw(img).text((10, size * 3 // 2), "nmhouetaslwv", font=ImageFont.truetype(built_font, size), fill=255, anchor="ls")
    m = np.array(img) > 127
    h = [len(r) for row in m for r in "".join("1" if v else "0" for v in row).split("0") if r]
    v = [len(r) for row in m.T for r in "".join("1" if v else "0" for v in row).split("0") if r]
    # between the thin (side-to-side) and thick (top-to-bottom) stroke widths, like the pen looks overall
    assert np.median(h) - 0.5 <= _pen_width(built_font, size) <= np.median(v) + 0.5
    assert abs(_pen_width(built_font, size) - (np.median(h) + np.median(v)) / 2) <= 0.5
