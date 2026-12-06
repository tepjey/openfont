from openfont.charset import CHARS, VARIANTS, file_stem, glyph_name


def test_charset_contents():
    assert CHARS[:3] == ["A", "B", "C"] and "z" in CHARS and "9" in CHARS
    assert {".", ",", "!", "?", "'", '"', "-", "(", ")", ":", ";", "&", "@", "/", "#", "$", "%", "*", "+", "=", "_"} <= set(CHARS)
    assert len(CHARS) == len(set(CHARS))
    assert VARIANTS == 3


def test_names():
    assert glyph_name("a", 0) == "a" and glyph_name("a", 2) == "a.alt2"
    assert glyph_name(".", 1) == "period.alt1"
    assert file_stem("A", 0).lower() != file_stem("a", 0).lower()  # never case-collide
    assert file_stem("A", 1) == "0041_v1"
