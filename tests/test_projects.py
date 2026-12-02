import io
import zipfile

import pytest
from fontTools.ttLib import TTFont

from app import create_app
from openfont.projects import ProjectManager
from openfont.store import Store


@pytest.fixture
def client(tmp_path):
    return create_app(tmp_path).test_client()


def test_project_crud_lifecycle(client):
    r = client.get("/api/projects")
    assert r.status_code == 200 and r.json["active"] == "default"

    c1 = client.post("/api/projects", json={"name": "Journal Script"})
    assert c1.status_code == 201 and c1.json["slug"] == "journal-script"
    assert client.get("/api/projects").json["active"] == "journal-script"

    rn = client.patch("/api/projects/journal-script", json={"name": "Daily Notes"})
    assert rn.status_code == 200 and rn.json["name"] == "Daily Notes"

    dup = client.post("/api/projects/journal-script/duplicate", json={})
    assert dup.status_code == 201 and dup.json["slug"] != "journal-script"

    assert client.post("/api/projects/default/select").status_code == 200
    assert client.get("/api/projects").json["active"] == "default"

    assert client.delete(f"/api/projects/{dup.json['slug']}").status_code == 200
    slugs = [p["slug"] for p in client.get("/api/projects").json["projects"]]
    assert dup.json["slug"] not in slugs


def test_legacy_data_auto_migrated(tmp_path):
    legacy = Store(tmp_path)
    legacy.save_settings({"family": "Old Hand"})
    pm = ProjectManager(tmp_path)
    assert pm.store().settings["family"] == "Old Hand"
    assert (tmp_path / "projects" / "default" / "project.json").exists()


def test_zip_export_import_and_safety(client):
    client.post("/api/projects", json={"name": "Export Me"})
    client.post("/ai/generate", json={"prompt": "Neat mono", "mode": "sample", "provider": "procedural"})

    exp = client.get("/api/projects/export-me/export")
    assert exp.status_code == 200 and exp.mimetype == "application/zip"

    imp = client.post("/api/projects/import", data={"file": (io.BytesIO(exp.data), "backup.zip")})
    assert imp.status_code == 201 and imp.json["chars"] > 0

    # Reject zip-slip path traversal
    bad = io.BytesIO()
    with zipfile.ZipFile(bad, "w") as zf:
        zf.writestr("../evil.txt", "nope")
    r_bad = client.post("/api/projects/import", data={"file": (io.BytesIO(bad.getvalue()), "bad.zip")})
    assert r_bad.status_code == 400 and "unsafe" in r_bad.json["error"].lower()


def test_metadata_woff2_and_css(client):
    client.post("/ai/generate", json={"prompt": "Architect sketch", "mode": "sample", "provider": "procedural"})
    client.post("/settings", json={
        "family": "Studio Hand",
        "designer": "Alex Rivera",
        "version": "2.1",
        "license": "CC0 Public Domain",
    })
    b = client.post("/build")
    assert b.status_code == 200 and b.json["has_woff2"] is True
    assert '@font-face' in b.json["css"] and "Studio Hand" in b.json["css"]

    ttf_resp = client.get("/font.ttf")
    tt = TTFont(io.BytesIO(ttf_resp.data))
    names = {rec.nameID: rec.toUnicode() for rec in tt["name"].names}
    assert "Alex Rivera" in names.get(9, "")
    assert "2.1" in names.get(5, "")
    assert "CC0 Public Domain" in names.get(13, "")

    w2 = client.get("/font.woff2")
    assert w2.status_code == 200 and w2.data[:4] == b"wOF2"

    css = client.get("/font.css")
    assert css.status_code == 200 and 'font-feature-settings: "calt" 1;' in css.text
