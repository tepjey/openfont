from fontTools.ttLib import TTFont
from PIL import ImageFont

from openfont.charset import CHARS
from openfont.fontbuild import PUA_BASE, build_font


def test_font_has_all_glyphs_and_loads(tmp_path, sample_glyphs):
    out = tmp_path / "Me.ttf"
    build_font(sample_glyphs, "Me Hand", str(out))
    f = TTFont(out)
    order = set(f.getGlyphOrder())
    assert {"a", "a.alt1", "a.alt2", "period.alt2", "space", ".notdef"} <= order
    assert f["cmap"].getBestCmap()[ord("a")] == "a"
    assert f["name"].getDebugName(1) == "Me Hand"
    assert "calt" in [fr.FeatureTag for fr in f["GSUB"].table.FeatureList.FeatureRecord]
    ImageFont.truetype(str(out), 40)


def test_glyph_metrics_sane(built_font):
    f = TTFont(built_font)
    adv, lsb = f["hmtx"]["a"]
    assert lsb == 40 and 150 < adv < 1000
    assert f["hmtx"]["space"][0] == 350
    g = f["glyf"]["g"]
    g.recalcBounds(f["glyf"])
    assert g.yMin < -50  # descender below baseline
    x = f["glyf"]["x"]
    x.recalcBounds(f["glyf"])
    assert abs(x.yMin) < 40  # sits on baseline


def test_alternates_differ(built_font):
    f = TTFont(built_font)
    assert f["glyf"]["a"].coordinates != f["glyf"]["a.alt1"].coordinates


def test_missing_variant_copies_and_missing_char_omitted(tmp_path, sample_glyphs):
    partial = {k: v for k, v in sample_glyphs.items() if k[1] == 0 and k[0] != "Q"}
    build_font(partial, "P", str(tmp_path / "p.ttf"))
    f = TTFont(tmp_path / "p.ttf")
    assert "a.alt2" in f.getGlyphOrder() and ord("Q") not in f["cmap"].getBestCmap()
    assert "Q" not in f.getGlyphOrder()


def test_pua_maps_alternates(built_font):
    cmap = TTFont(built_font)["cmap"].getBestCmap()
    i = CHARS.index("a")
    assert cmap[PUA_BASE + i * 2] == "a.alt1" and cmap[PUA_BASE + i * 2 + 1] == "a.alt2"


def test_calt_cycles_three_versions(built_font):
    """Simulate the single chaining lookup left to right: e e e e -> V0 V1 V2 V0."""
    gsub = TTFont(built_font)["GSUB"].table
    rules = _chain_rules(gsub)
    run = ["e"] * 4
    for i in range(len(run)):
        if i == 0:
            continue
        for back, inp, sub in rules:
            if run[i - 1] in back and run[i] in inp:
                run[i] = sub[run[i]]
                break
    assert run == ["e", "e.alt1", "e.alt2", "e"]


def _chain_rules(gsub):
    """Extract (backtrack set, input set, substitution map) from the calt chaining lookup (format 3 or 2)."""
    feature = next(fr.Feature for fr in gsub.FeatureList.FeatureRecord if fr.FeatureTag == "calt")
    rules = []
    for li in feature.LookupListIndex:
        for st in gsub.LookupList.Lookup[li].SubTable:
            st = getattr(st, "ExtSubTable", st)
            assert st.Format == 3
            back = set(st.BacktrackCoverage[0].glyphs)
            inp = set(st.InputCoverage[0].glyphs)
            single = gsub.LookupList.Lookup[st.SubstLookupRecord[0].LookupListIndex].SubTable[0].mapping
            rules.append((back, inp, single))
    return rules


def test_calt_registered_for_latin(built_font):
    scripts = [s.ScriptTag for s in TTFont(built_font)["GSUB"].table.ScriptList.ScriptRecord]
    assert "latn" in scripts


def test_vertical_metrics_cover_glyphs(built_font):
    f = TTFont(built_font)
    ymax = max(getattr(f["glyf"][n], "yMax", 0) for n in f.getGlyphOrder())
    ymin = min(getattr(f["glyf"][n], "yMin", 0) for n in f.getGlyphOrder())
    assert f["hhea"].ascent >= ymax and f["hhea"].descent <= ymin
    assert f["OS/2"].usWinAscent >= ymax and -f["OS/2"].usWinDescent <= ymin


def test_small_high_writing_is_normalized(tmp_path):
    import cv2
    import numpy as np

    from openfont.fontbuild import build_font
    # every letter written small (x-height 30 px) and floating 15 px above the baseline tick (row 140)
    glyphs = {}
    for ch in "acemnorsuvwxz":
        m = np.zeros((200, 240), np.uint8)
        cv2.rectangle(m, (100, 95), (130, 125), 255, 4)
        glyphs[(ch, 0)] = m
    build_font(glyphs, "N", str(tmp_path / "n.ttf"))
    g = TTFont(tmp_path / "n.ttf")["glyf"]
    g["x"].recalcBounds(g)
    assert abs(g["x"].yMin) < 40 and abs(g["x"].yMax - 500) < 40
