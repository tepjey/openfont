import io

import cv2
import pytest

from app import create_app
from openfont.charset import CHARS
from openfont.notes import HAS_NOTEBOOK
from tests.fixtures import filled_page, phone_photo


@pytest.fixture
def client(tmp_path):
    return create_app(tmp_path).test_client()


def upload(client, page, **kw):
    _ok, buf = cv2.imencode(".jpg", phone_photo(filled_page(page), **kw))
    return client.post("/upload", data={"file": (io.BytesIO(buf.tobytes()), f"p{page}.jpg")})


def test_full_flow(client):
    for p in range(3):
        r = upload(client, p)
        assert r.status_code == 200 and r.json["page"] == p
    assert len(client.get("/glyphs").json) == len(CHARS) * 3
    client.post("/settings", json={"family": "Flow Hand"})
    assert client.post("/build").status_code == 200
    r = client.get("/font.ttf")
    assert r.data[:4] == b"\x00\x01\x00\x00" and "Flow Hand.ttf" in r.headers["Content-Disposition"]
    r = client.post("/notes", json={"text": "hi", "format": "pdf"})
    assert r.mimetype == "application/pdf"
    r = client.post("/notes", json={"text": "hi", "format": "png"})
    assert r.mimetype == "image/png"


def test_template_download(client):
    assert client.get("/template.pdf").data[:4] == b"%PDF"


def test_upper_and_lower_stored_separately(client):
    upload(client, 0)
    stems = {g["stem"] for g in client.get("/glyphs").json if g["char"] in "Aa"}
    assert len(stems) == 2
    assert client.get(f"/glyph/{min(stems)}.png").mimetype == "image/png"


def test_bad_upload_is_400_with_message(client):
    r = client.post("/upload", data={"file": (io.BytesIO(b"junk"), "x.heic")})
    assert r.status_code == 400 and "JPG" in r.json["error"]


def test_photo_without_markers_is_400(client):
    _ok, buf = cv2.imencode(".png", 255 * (filled_page(0)[:400, 1000:1400] > 0))
    r = client.post("/upload", data={"file": (io.BytesIO(buf.tobytes()), "x.png")})
    assert r.status_code == 400 and "marker" in r.json["error"]


def test_disable_variant_respected(client):
    upload(client, 0)
    client.post("/settings", json={"disabled": ["0061_v0"]})
    assert [g["enabled"] for g in client.get("/glyphs").json if g["stem"] == "0061_v0"] == [False]


def test_threshold_reextracts(client):
    upload(client, 0)
    r = client.post("/page/0/threshold", json={"offset": 40})
    assert r.status_code == 200
    assert client.post("/page/2/threshold", json={"offset": 0}).status_code == 404


def test_glyph_path_is_validated(client):
    assert client.get("/glyph/..%2Fproject.png").status_code == 404


def test_build_before_upload_is_400(client):
    assert client.post("/build").status_code == 400


def test_notes_before_build_is_400(client):
    assert client.post("/notes", json={"text": "hi"}).status_code == 400


def test_notes_bad_color_is_400(client):
    upload(client, 0)
    client.post("/build")
    assert client.post("/notes", json={"text": "hi", "color": "nope"}).status_code == 400


def test_foreign_host_rejected(client):
    # DNS rebinding: attacker domain resolving to 127.0.0.1 still sends its own Host header
    assert client.get("/glyphs", headers={"Host": "evil.example:5000"}).status_code == 403


def test_cross_origin_post_rejected(client):
    r = client.post("/settings", json={"family": "x"}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


def test_same_origin_post_allowed(client):
    r = client.post("/settings", json={"family": "x"}, headers={"Origin": "http://127.0.0.1:5000"})
    assert r.status_code == 200


def test_long_note_png_returns_zip_of_pages(client):
    import zipfile
    upload(client, 0)
    client.post("/build")
    r = client.post("/notes", json={"text": "word " * 3000, "format": "png"})
    assert r.mimetype == "application/zip"
    names = zipfile.ZipFile(io.BytesIO(r.data)).namelist()
    assert len(names) > 1 and names[0] == "notes-1.png"


def test_build_with_untraceable_glyphs_is_400(tmp_path):
    import numpy as np

    from openfont.store import Store
    app = create_app(tmp_path)
    m = np.zeros((200, 240), np.uint8)
    m[100, 40:200] = 255  # 1px hairline: passes ink count, vanishes when traced
    Store(tmp_path).save_glyphs(0, {"A": (m, [])})
    r = app.test_client().post("/build")
    assert r.status_code == 400 and "error" in r.json


def test_threshold_offset_is_clamped(client):
    upload(client, 0)
    client.post("/page/0/threshold", json={"offset": -60})
    assert client.get("/settings").json["threshold"]["0"] >= -12


def test_concurrent_settings_writes_never_corrupt(tmp_path):
    import threading

    from openfont.store import Store
    s, errors = Store(tmp_path), []

    def hammer(i):
        try:
            for _ in range(40):
                s.save_settings({"family": "x" * (i % 7 + 1)})
                _ = s.settings
        except (OSError, ValueError) as e:
            errors.append(e)

    ts = [threading.Thread(target=hammer, args=(i,)) for i in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert errors == []


@pytest.mark.skipif(not HAS_NOTEBOOK, reason="local notebook scans not present")
def test_notes_on_notebook_paper(client):
    upload(client, 0)
    client.post("/build")
    r = client.post("/notes", json={"text": "hi", "paper": "Notebook", "format": "png"})
    assert r.mimetype == "image/png"
    from PIL import Image
    assert Image.open(io.BytesIO(r.data)).size == (1702, 2336)


@pytest.mark.skipif(not HAS_NOTEBOOK, reason="local notebook scans not present")
def test_notes_sheet_and_lift_params(client):
    upload(client, 0)
    client.post("/build")
    r = client.post("/notes", json={"text": "hi", "paper": "Notebook", "sheet": "right", "lift": 10, "format": "png"})
    assert r.status_code == 200
    assert client.post("/notes", json={"text": "hi", "lift": "high"}).status_code == 400


def test_notes_mistakes_param(client):
    upload(client, 0)
    client.post("/build")
    assert client.post("/notes", json={"text": "hello world", "mistakes": 0.2}).status_code == 200
    assert client.post("/notes", json={"text": "hi", "mistakes": "lots"}).status_code == 400


def test_explore_catalog_and_downloads(client):
    r = client.get("/api/explore")
    assert r.status_code == 200
    data = r.json
    assert len(data["fonts"]) >= 5
    # Bundled font download
    ttf = client.get("/api/explore/plus-jakarta-sans/download.ttf")
    assert ttf.status_code == 200 and ttf.data[:4] == b"\x00\x01\x00\x00"
    woff2 = client.get("/api/explore/plus-jakarta-sans/download.woff2")
    assert woff2.status_code == 200 and woff2.data[:4] == b"wOF2"
    # On-demand starter font build & download
    starter = client.get("/api/explore/architect-sketch/download.ttf")
    assert starter.status_code == 200 and starter.data[:4] == b"\x00\x01\x00\x00"
    # Clone starter font into a Lab project
    cloned = client.post("/api/explore/architect-sketch/clone")
    assert cloned.status_code == 201 and cloned.json["chars"] == len(CHARS)
    # Unknown font returns 404
    assert client.get("/api/explore/does-not-exist/download.ttf").status_code == 404
    assert client.post("/api/explore/plus-jakarta-sans/clone").status_code == 400


def test_font_finder_returns_top_3_google_fonts(client):
    import numpy as np
    img = np.full((120, 420), 255, dtype=np.uint8)
    cv2.putText(img, "Hello OpenFont", (20, 82), cv2.FONT_HERSHEY_SIMPLEX, 1.6, 0, 4, cv2.LINE_AA)
    _ok, buf = cv2.imencode(".png", img)
    r = client.post("/api/explore/find", data={"file": (io.BytesIO(buf.tobytes()), "sample.png"), "provider": "procedural"})
    assert r.status_code == 200
    assert r.json["method"] == "opencv"
    matches = r.json["matches"]
    assert len(matches) == 3
    assert all(50 <= m["accuracy"] <= 99 and "fonts.google.com" in m["url"] for m in matches)


def test_custom_paper_upload_and_render(client):
    import numpy as np
    upload(client, 0)
    client.post("/build")
    paper = np.full((1200, 900, 3), 245, dtype=np.uint8)
    _ok, buf = cv2.imencode(".png", paper)
    up = client.post("/notes/paper", data={"file": (io.BytesIO(buf.tobytes()), "paper.png")})
    assert up.status_code == 200 and up.json["ok"] is True
    assert client.get("/api/notes/papers").json["has_custom"] is True
    rendered = client.post("/notes", json={"text": "Custom paper test", "paper": "Custom", "format": "png"})
    assert rendered.status_code == 200 and rendered.mimetype == "image/png"
