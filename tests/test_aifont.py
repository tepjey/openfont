import pytest

from app import create_app
from openfont.aifont import SAMPLE_CHARS, generate_glyph_batch, parse_style_from_prompt
from openfont.charset import CHARS, VARIANTS
from openfont.template import BOX_H, BOX_W


@pytest.fixture
def client(tmp_path):
    return create_app(tmp_path).test_client()


def test_parse_style_keywords():
    bold_italic = parse_style_from_prompt("Bold slanted calligraphy brush")
    assert bold_italic.thickness >= 12.0
    assert bold_italic.slant > 0.15
    assert bold_italic.nib_angle > 0

    neat = parse_style_from_prompt("Neat geometric monoline thin")
    assert neat.thickness < 5.0
    assert neat.jitter < 1.0


def test_generate_all_chars_procedural():
    res = generate_glyph_batch("Clean architectural pen", provider="procedural")
    assert res["total_chars"] == len(CHARS)
    assert set(res["pages"].keys()) == {0, 1, 2}
    for v in range(VARIANTS):
        assert len(res["pages"][v]) == len(CHARS)
        for ch in CHARS:
            mask, flags = res["pages"][v][ch]
            assert mask.shape == (BOX_H, BOX_W)
            assert int(mask.sum()) > 0
            assert flags == []


def test_ai_presets_endpoint(client):
    r = client.get("/ai/presets")
    assert r.status_code == 200
    assert len(r.json["presets"]) >= 4
    assert r.json["total_chars"] == len(CHARS)


def test_ai_generate_sample_and_full_build_flow(client):
    r = client.post("/ai/generate", json={"prompt": "Bold marker", "mode": "sample", "provider": "procedural"})
    assert r.status_code == 200
    assert r.json["chars_generated"] == len(SAMPLE_CHARS)
    assert len(client.get("/glyphs").json) == len(SAMPLE_CHARS) * VARIANTS

    r = client.post("/ai/generate", json={"prompt": "Bold marker", "mode": "full", "provider": "procedural"})
    assert r.status_code == 200
    assert r.json["chars_generated"] == len(CHARS)
    assert len(client.get("/glyphs").json) == len(CHARS) * VARIANTS

    client.post("/settings", json={"family": "AI Marker"})
    assert client.post("/build").status_code == 200

    inline_ttf = client.get("/font.ttf?inline=1")
    assert inline_ttf.status_code == 200
    assert inline_ttf.data[:4] == b"\x00\x01\x00\x00"
    assert "attachment" not in inline_ttf.headers.get("Content-Disposition", "")

    note_png = client.post("/notes", json={"text": "Hello AI Font!", "format": "png"})
    assert note_png.status_code == 200 and note_png.mimetype == "image/png"


def test_ai_generate_single_char_tweak_and_reset(client):
    client.post("/ai/generate", json={"prompt": "Neat mono", "mode": "sample", "provider": "procedural"})
    r = client.post("/ai/generate", json={
        "prompt": "Neat mono",
        "mode": "chars",
        "chars": ["A"],
        "tweak": "bold",
        "provider": "procedural",
    })
    assert r.status_code == 200 and r.json["chars_generated"] == 1

    assert client.post("/reset").status_code == 200
    assert client.get("/glyphs").json == []


def test_ai_generate_validation(client):
    assert client.post("/ai/generate", json={"prompt": "   "}).status_code == 400
    assert client.post("/ai/generate", json={"prompt": "test", "provider": "unknown"}).status_code == 400


def test_svg_path_parser_and_quality_flags():
    import numpy as np

    from openfont.aifont import _parse_svg_path, _quality_flags

    strokes = _parse_svg_path("M 80 140 Q 100 90 120 44 C 135 80 145 110 160 140 M 96 104 L 144 104")
    assert len(strokes) == 2
    assert len(strokes[0]) > 10 and len(strokes[1]) == 2

    empty = np.zeros((BOX_H, BOX_W), np.uint8)
    assert _quality_flags("A", empty) == ["empty"]

    high = np.zeros((BOX_H, BOX_W), np.uint8)
    high[20:50, 90:150] = 255
    assert "off-baseline" in _quality_flags("A", high)


def test_style_lock_and_textures(client):
    r1 = client.post("/ai/generate", json={"prompt": "Pencil sketch bold", "mode": "sample", "provider": "procedural"})
    assert r1.status_code == 200
    assert r1.json["style"]["texture"] == "pencil"

    locked = {**r1.json["style"], "thickness": 14.0, "slant": 0.25}
    r2 = client.post("/ai/generate", json={
        "prompt": "Thin upright",
        "mode": "chars",
        "chars": ["A"],
        "provider": "procedural",
        "style_lock": locked,
    })
    assert r2.status_code == 200
    assert r2.json["style"]["thickness"] == 14.0
    assert r2.json["style"]["slant"] == 0.25

