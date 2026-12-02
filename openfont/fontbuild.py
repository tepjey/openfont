"""Ink masks -> installable TTF with 3 versions per character that cycle via OpenType `calt`."""
import re

import numpy as np

from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

from .charset import CHARS, VARIANTS, glyph_name
from .trace import UPM, trace

PUA_BASE = 0xE000  # alternate k of CHARS[i] -> PUA_BASE + i*2 + (k-1); lets Pillow address alternates
LSB, RSB, SPACE_ADV = 40, 40, 350
MIN_ASCENT, MIN_DESCENT = 900, -300  # floors; real values come from the glyph bounds so nothing clips


def _draw(contours):
    pen = TTGlyphPen(None)
    for pts in contours:
        # all off-curve points + None = smooth closed quadratic B-spline through the polygon's midpoints
        pen.qCurveTo(*pts, None)
        pen.closePath()
    return pen.glyph()


def _shift(contours):
    xmin = min(x for c in contours for x, _ in c)
    xmax = max(x for c in contours for x, _ in c)
    dx = LSB - xmin
    return [[(round(x + dx), round(y)) for x, y in c] for c in contours], round(xmax - xmin) + LSB + RSB


XREF = "acemnorsuvwxz"  # flat-topped, no ascender/descender: their ink spans baseline to x-height


def _writer_metrics(glyphs, v):
    """(baseline row, x-height px) of how this page was actually written, or (None, None) to use the guides."""
    bottoms, heights = [], []
    for ch in XREF:
        m = glyphs.get((ch, v))
        rows = np.nonzero(m.any(axis=1))[0] if m is not None else []
        if len(rows):
            bottoms.append(rows.max())
            heights.append(rows.max() - rows.min())
    if len(bottoms) < 4 or np.median(heights) < 8:
        return None, None
    return float(np.median(bottoms)), float(np.median(heights))


def font_css_snippet(family: str) -> str:
    clean = (family or "").strip() or "My Handwriting"
    slug = re.sub(r"[^a-z0-9]+", "-", clean.lower()).strip("-") or "my-handwriting"
    return (
        "@font-face {\n"
        f'  font-family: "{clean}";\n'
        f'  src: url("{slug}.woff2") format("woff2"),\n'
        f'       url("{slug}.ttf") format("truetype");\n'
        "  font-weight: 400;\n"
        "  font-style: normal;\n"
        "  font-display: swap;\n"
        "}\n\n"
        ".handwritten {\n"
        f'  font-family: "{clean}", cursive;\n'
        '  font-feature-settings: "calt" 1;\n'
        "}\n"
    )


def build_font(
    glyphs: dict,
    family: str,
    out_path: str,
    *,
    woff2_path: str | None = None,
    designer: str = "",
    version: str = "1.0",
    license_text: str = "You own this font. Created with OpenFont.",
) -> None:
    """glyphs maps (char, variant) -> ink mask; missing keys allowed.

    Each page is scaled so the writer's own x-height is 500 units and their own baseline is 0,
    so small or high writing still gives a normal-size font that sits on the line."""
    family = (family or "").strip() or "My Handwriting"
    ver_num = re.sub(r"[^0-9.]", "", str(version or "1.0")) or "1.0"
    designer = (designer or "").strip()[:120]
    license_text = (license_text or "").strip()[:300] or "You own this font. Created with OpenFont."
    metrics = [_writer_metrics(glyphs, v) for v in range(VARIANTS)]
    traced = {}
    for ch in CHARS:
        versions = [trace(glyphs[(ch, v)], *metrics[v]) if (ch, v) in glyphs else [] for v in range(VARIANTS)]
        available = [c for c in versions if c]
        if available:  # missing versions copy the first available one
            traced[ch] = [c or available[0] for c in versions]
    if not traced:
        raise ValueError("No characters to build. Upload at least one filled page.")

    order, cmap, glyf, hmtx = [".notdef", "space"], {32: "space"}, {}, {}
    nd = TTGlyphPen(None)
    for rect in ([(50, 0), (50, 700), (450, 700), (450, 0)], [(100, 50), (400, 50), (400, 650), (100, 650)]):
        nd.moveTo(rect[0]); [nd.lineTo(p) for p in rect[1:]]; nd.closePath()  # outer box CW, inner CCW
    glyf[".notdef"], hmtx[".notdef"] = nd.glyph(), (500, 50)
    glyf["space"], hmtx["space"] = TTGlyphPen(None).glyph(), (SPACE_ADV, 0)

    classes = [[] for _ in range(VARIANTS)]
    for ch, versions in traced.items():
        i = CHARS.index(ch)
        for v, contours in enumerate(versions):
            name = glyph_name(ch, v)
            pts, adv = _shift(contours)
            order.append(name)
            glyf[name], hmtx[name] = _draw(pts), (adv, LSB)
            classes[v].append(name)
            cmap[ord(ch) if v == 0 else PUA_BASE + i * 2 + v - 1] = name

    ys = [y for c in traced.values() for contours in c for pts in contours for _, y in pts]
    ascent, descent = max(MIN_ASCENT, round(max(ys))), min(MIN_DESCENT, round(min(ys)))

    fb = FontBuilder(UPM, isTTF=True)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap(cmap)
    fb.setupGlyf(glyf)
    fb.setupHorizontalMetrics(hmtx)
    fb.setupHorizontalHeader(ascent=ascent, descent=descent, lineGap=0)
    ps = re.sub(r"[^A-Za-z0-9]", "", family) or "MyHandwriting"
    name_strings = {
        "familyName": family,
        "styleName": "Regular",
        "fullName": f"{family} Regular",
        "psName": f"{ps}-Regular",
        "uniqueFontIdentifier": f"OpenFont:{ps}-Regular",
        "version": f"Version {ver_num}",
        "licenseDescription": license_text,
    }
    if designer:
        name_strings["designer"] = designer
        name_strings["copyright"] = f"Copyright (c) {designer}"
    fb.setupNameTable(name_strings)
    fb.setupOS2(sTypoAscender=ascent, sTypoDescender=descent, sTypoLineGap=0,
                usWinAscent=ascent, usWinDescent=-descent, sxHeight=500, sCapHeight=750, fsType=0)
    fb.setupPost()

    fea = "languagesystem DFLT dflt;\nlanguagesystem latn dflt;\n"
    fea += "".join(f"@V{v} = [{' '.join(names)}];\n" for v, names in enumerate(classes))
    # one chaining lookup applied left to right; its backtrack sees already-substituted glyphs,
    # so a run cycles V0 -> V1 -> V2 -> V0 ...; anything outside the classes (space) resets it
    fea += "feature calt {\n  sub @V0 @V0' by @V1;\n  sub @V1 @V0' by @V2;\n} calt;\n"
    addOpenTypeFeaturesFromString(fb.font, fea)
    fb.save(out_path)
    if woff2_path:
        fb.font.flavor = "woff2"
        fb.save(woff2_path)
        fb.font.flavor = None
