"""Local web app: template -> upload -> review -> build font -> write notes. Run: python app.py"""
import io
import re
import threading
import webbrowser
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, jsonify, request, send_file
from PIL import ImageColor

from openfont.extract import ExtractError, extract_glyphs, load_image, warp_page
from openfont.fontbuild import build_font
from openfont.notes import PAPER_CHOICES, render_notes, save_pdf
from openfont.store import Store
from openfont.template import make_template_pdf

HERE = Path(__file__).parent
STEM = re.compile(r"^[0-9A-F]{4}_v[0-2]$")
LOCAL_HOSTS = {"127.0.0.1", "localhost"}


def create_app(data_dir: Path) -> Flask:
    app = Flask(__name__, static_folder=str(HERE / "static"), static_url_path="/static")
    app.config["MAX_CONTENT_LENGTH"] = 40 * 1024 * 1024
    store = Store(data_dir)

    def err(msg, code=400):
        return jsonify(error=msg), code

    @app.before_request
    def local_only():
        # blocks DNS rebinding (foreign Host) and cross-site requests from pages in the user's browser
        if urlsplit(f"//{request.host}").hostname not in LOCAL_HOSTS:
            return err("Forbidden", 403)
        origin = request.headers.get("Origin")
        if origin and urlsplit(origin).hostname not in LOCAL_HOSTS:
            return err("Forbidden", 403)

    def extract_into_store(page, gray):
        glyphs = extract_glyphs(gray, int(store.settings["threshold"].get(str(page), 0)))
        store.save_glyphs(page, glyphs)
        return {"page": page, "flagged": [ch for ch, (_, f) in glyphs.items() if f]}

    @app.get("/")
    def index():
        return send_file(HERE / "static" / "index.html")

    @app.get("/template.pdf")
    def template():
        buf = io.BytesIO()
        make_template_pdf(buf)
        buf.seek(0)
        return send_file(buf, mimetype="application/pdf", download_name="handwriting-template.pdf")

    @app.post("/upload")
    def upload():
        f = request.files.get("file")
        if not f:
            return err("No file uploaded.")
        data = f.read()
        try:
            page, gray = warp_page(load_image(data))
        except ExtractError as e:
            return err(str(e))
        store.save_upload(page, data)
        return jsonify(extract_into_store(page, gray))

    @app.post("/page/<int:n>/threshold")
    def threshold(n):
        data = store.upload(n)
        if data is None:
            return err(f"Page {n + 1} hasn't been uploaded yet.", 404)
        try:
            offset = max(-7, min(45, int((request.get_json(silent=True) or {}).get("offset", 0))))
        except (TypeError, ValueError):
            return err("offset must be a number.")
        th = store.settings["threshold"]
        th[str(n)] = offset
        store.save_settings({"threshold": th})
        _, gray = warp_page(load_image(data))
        return jsonify(extract_into_store(n, gray))

    @app.get("/glyphs")
    def glyphs():
        return jsonify(store.listing())

    @app.get("/glyph/<stem>.png")
    def glyph(stem):
        if not STEM.match(stem) or not store.glyph_png(stem).exists():
            return err("Not found", 404)
        return send_file(store.glyph_png(stem), mimetype="image/png", max_age=0)

    @app.get("/settings")
    def get_settings():
        return jsonify(store.settings)

    @app.post("/settings")
    def settings():
        body = request.get_json(silent=True) or {}
        upd = {}
        if "family" in body:
            upd["family"] = str(body["family"]).strip()[:60] or "My Handwriting"
        if "disabled" in body:
            upd["disabled"] = [s for s in body["disabled"] if isinstance(s, str) and STEM.match(s)]
        store.save_settings(upd)
        return jsonify(store.settings)

    @app.post("/build")
    def build():
        g = store.glyphs()
        if not g:
            return err("Upload at least one filled template page first.")
        try:
            build_font(g, store.settings["family"], str(store.font_path))
        except ValueError:
            return err("No usable letters found: strokes may be too faint. Try a darker pen or the ink slider.")
        return jsonify(ok=True, family=store.settings["family"], characters=len({c for c, _ in g}))

    @app.get("/font.ttf")
    def font():
        if not store.font_path.exists():
            return err("Build the font first.", 404)
        return send_file(store.font_path, mimetype="font/ttf", as_attachment=True,
                         download_name=f"{store.settings['family']}.ttf", max_age=0)

    @app.post("/notes")
    def notes():
        if not store.font_path.exists():
            return err("Build the font first.")
        b = request.get_json(silent=True) or {}
        color = str(b.get("color", "#1a2a6c"))
        try:
            ImageColor.getrgb(color)
            size = max(16, min(160, int(b.get("size", 48))))
            lift = max(-20, min(40, int(b.get("lift", 0))))
            mistakes = max(0.0, min(0.3, float(b.get("mistakes", 0))))
        except (TypeError, ValueError):
            return err("Invalid ink colour, size, lift or mistakes value.")
        pages = render_notes(str(store.font_path), str(b.get("text", ""))[:20000], size=size, color=color,
                             paper=b.get("paper") if b.get("paper") in PAPER_CHOICES else "A4",
                             lined=bool(b.get("lined", True)), seed=b.get("seed"),
                             start_sheet=1 if b.get("sheet") == "right" else 0, lift=lift,
                             mistakes=mistakes)
        buf = io.BytesIO()
        if b.get("format") == "pdf":
            save_pdf(pages, buf)
            buf.seek(0)
            return send_file(buf, mimetype="application/pdf", download_name="notes.pdf")
        if len(pages) == 1 or b.get("first_page"):
            pages[0].save(buf, "PNG")
            buf.seek(0)
            return send_file(buf, mimetype="image/png", download_name="notes.png")
        with zipfile.ZipFile(buf, "w") as z:  # one PNG per page
            for i, page in enumerate(pages, 1):
                png = io.BytesIO()
                page.save(png, "PNG")
                z.writestr(f"notes-{i}.png", png.getvalue())
        buf.seek(0)
        return send_file(buf, mimetype="application/zip", download_name="notes.zip")

    return app


if __name__ == "__main__":
    threading.Timer(1.0, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    create_app(HERE / "data").run(host="127.0.0.1", port=5000)
