"""Local web app: template -> upload -> review -> build font -> write notes. Run: python app.py [--help]"""
import argparse
import io
import os
import re
import shutil
import threading
import webbrowser
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, jsonify, request, send_file
from PIL import ImageColor

from openfont.aifont import PRESETS, SAMPLE_CHARS, generate_glyph_batch
from openfont.charset import CHARS
from openfont.config import LOCAL_HOSTS, Settings, load_dotenv
from openfont.extract import ExtractError, extract_glyphs, load_image, warp_page
from openfont.fontbuild import build_font, font_css_snippet
from openfont.notes import PAPER_CHOICES, render_notes, save_pdf
from openfont.projects import ProjectManager
from openfont.template import make_template_pdf

HERE = Path(__file__).parent
STEM = re.compile(r"^[0-9A-F]{4}_v[0-2]$")
CSP = ("default-src 'self'; img-src 'self' blob: data:; font-src 'self' blob: data:; "
       "style-src 'self' 'unsafe-inline'; script-src 'self'; object-src 'none'; "
       "base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


def create_app(data_dir: Path, allowed_hosts: frozenset[str] = LOCAL_HOSTS, max_upload_mb: int = 40) -> Flask:
    app = Flask(__name__, static_folder=str(HERE / "static"), static_url_path="/static")
    app.config["MAX_CONTENT_LENGTH"] = max_upload_mb * 1024 * 1024
    pm = ProjectManager(data_dir)
    any_host = "*" in allowed_hosts

    def err(msg, code=400):
        return jsonify(error=msg), code

    def cur():
        return pm.store(request.args.get("project") or None)

    @app.errorhandler(KeyError)
    def missing_project(e):
        return err(str(e).strip("'"), 404)

    @app.before_request
    def local_only():
        # blocks DNS rebinding (foreign Host) and cross-site requests from pages in the user's browser
        if any_host:
            return None
        if urlsplit(f"//{request.host}").hostname not in allowed_hosts:
            return err("Forbidden", 403)
        origin = request.headers.get("Origin")
        if origin and urlsplit(origin).hostname not in allowed_hosts:
            return err("Forbidden", 403)

    @app.after_request
    def security_headers(resp):
        resp.headers.setdefault("Content-Security-Policy", CSP)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        return resp

    @app.errorhandler(413)
    def too_large(_e):
        return err(f"That file is over {max_upload_mb} MB. Resize it and try again.", 413)

    def extract_into_store(st, page, gray):
        glyphs = extract_glyphs(gray, int(st.settings["threshold"].get(str(page), 0)))
        st.save_glyphs(page, glyphs)
        return {"page": page, "flagged": [ch for ch, (_, f) in glyphs.items() if f]}

    @app.get("/")
    def index():
        return send_file(HERE / "static" / "index.html")

    @app.get("/api/projects")
    def list_projects():
        return jsonify(projects=pm.list_projects(), active=pm.active_slug)

    @app.post("/api/projects")
    def create_project():
        body = request.get_json(silent=True) or {}
        return jsonify(pm.create(str(body.get("name", "")))), 201

    @app.patch("/api/projects/<slug>")
    def rename_project(slug):
        body = request.get_json(silent=True) or {}
        try:
            return jsonify(pm.rename(slug, str(body.get("name", ""))))
        except ValueError as e:
            return err(str(e))

    @app.post("/api/projects/<slug>/duplicate")
    def duplicate_project(slug):
        body = request.get_json(silent=True) or {}
        return jsonify(pm.duplicate(slug, body.get("name"))), 201

    @app.delete("/api/projects/<slug>")
    def delete_project(slug):
        pm.delete(slug)
        return jsonify(ok=True, active=pm.active_slug)

    @app.post("/api/projects/<slug>/select")
    def select_project(slug):
        return jsonify(pm.select(slug))

    @app.get("/api/projects/<slug>/export")
    def export_project(slug):
        filename, payload = pm.export_zip(slug)
        return send_file(io.BytesIO(payload), mimetype="application/zip",
                         as_attachment=True, download_name=filename)

    @app.post("/api/projects/import")
    def import_project():
        f = request.files.get("file")
        if not f:
            return err("No archive uploaded.")
        try:
            return jsonify(pm.import_zip(f.read(), request.form.get("name"))), 201
        except ValueError as e:
            return err(str(e))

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
        st = cur()
        st.save_upload(page, data)
        return jsonify(extract_into_store(st, page, gray))

    @app.post("/page/<int:n>/threshold")
    def threshold(n):
        st = cur()
        data = st.upload(n)
        if data is None:
            return err(f"Page {n + 1} hasn't been uploaded yet.", 404)
        try:
            offset = max(-7, min(45, int((request.get_json(silent=True) or {}).get("offset", 0))))
        except (TypeError, ValueError):
            return err("offset must be a number.")
        th = st.settings["threshold"]
        th[str(n)] = offset
        st.save_settings({"threshold": th})
        _, gray = warp_page(load_image(data))
        return jsonify(extract_into_store(st, n, gray))

    @app.get("/glyphs")
    def glyphs():
        return jsonify(cur().listing())

    @app.get("/glyph/<stem>.png")
    def glyph(stem):
        st = cur()
        if not STEM.match(stem) or not st.glyph_png(stem).exists():
            return err("Not found", 404)
        return send_file(st.glyph_png(stem), mimetype="image/png", max_age=0)

    @app.get("/settings")
    def get_settings():
        return jsonify(cur().settings)

    @app.post("/settings")
    def settings():
        st = cur()
        body = request.get_json(silent=True) or {}
        upd = {}
        if "family" in body:
            upd["family"] = str(body["family"]).strip()[:60] or "My Handwriting"
        if "designer" in body:
            upd["designer"] = str(body["designer"]).strip()[:120]
        if "version" in body:
            upd["version"] = str(body["version"]).strip()[:20] or "1.0"
        if "license" in body:
            upd["license"] = str(body["license"]).strip()[:300] or "You own this font. Created with OpenFont."
        if "disabled" in body:
            upd["disabled"] = [s for s in body["disabled"] if isinstance(s, str) and STEM.match(s)]
        st.save_settings(upd)
        return jsonify(st.settings)

    @app.post("/build")
    def build():
        st = cur()
        g = st.glyphs()
        if not g:
            return err("Upload at least one filled template page first.")
        cfg = st.settings
        try:
            build_font(
                g,
                cfg["family"],
                str(st.font_path),
                woff2_path=str(st.woff2_path),
                designer=cfg.get("designer", ""),
                version=cfg.get("version", "1.0"),
                license_text=cfg.get("license", "You own this font. Created with OpenFont."),
            )
        except ValueError:
            return err("No usable letters found: strokes may be too faint. Try a darker pen or the ink slider.")
        return jsonify(
            ok=True,
            family=cfg["family"],
            characters=len({c for c, _ in g}),
            has_woff2=st.woff2_path.exists(),
            css=font_css_snippet(cfg["family"]),
        )

    @app.get("/font.ttf")
    def font():
        st = cur()
        if not st.font_path.exists():
            return err("Build the font first.", 404)
        inline = request.args.get("inline") == "1"
        return send_file(st.font_path, mimetype="font/ttf", as_attachment=not inline,
                         download_name=f"{st.settings['family']}.ttf", max_age=0)

    @app.get("/font.woff2")
    def font_woff2():
        st = cur()
        if not st.woff2_path.exists():
            return err("Build the font first.", 404)
        inline = request.args.get("inline") == "1"
        return send_file(st.woff2_path, mimetype="font/woff2", as_attachment=not inline,
                         download_name=f"{st.settings['family']}.woff2", max_age=0)

    @app.get("/font.css")
    def font_css():
        st = cur()
        if not st.font_path.exists():
            return err("Build the font first.", 404)
        return app.response_class(font_css_snippet(st.settings["family"]), mimetype="text/css")

    @app.get("/ai/presets")
    def ai_presets():
        return jsonify({
            "presets": PRESETS,
            "sample_chars": SAMPLE_CHARS,
            "all_chars": CHARS,
            "total_chars": len(CHARS),
            "env": {
                "gemini": bool(os.environ.get("GEMINI_API_KEY")),
                "openai": bool(os.environ.get("OPENAI_API_KEY")),
                "ollama": bool(os.environ.get("OLLAMA_HOST")),
            },
        })

    @app.post("/ai/generate")
    def ai_generate():
        b = request.get_json(silent=True) or {}
        prompt = str(b.get("prompt", "")).strip()
        if not prompt:
            return err("Describe the font style in the prompt first.")
        mode = b.get("mode", "full")
        provider = str(b.get("provider", "procedural")).strip().lower()
        if provider not in {"procedural", "gemini", "openai", "ollama"}:
            return err("Unsupported AI provider.")
        chars = None
        if mode == "sample":
            chars = SAMPLE_CHARS
        elif mode == "chars" and isinstance(b.get("chars"), list):
            chars = [str(c) for c in b["chars"] if isinstance(c, str) and c in CHARS]
            if not chars:
                return err("No valid characters specified.")

        config = b.get("config") if isinstance(b.get("config"), dict) else {}
        style_lock = b.get("style_lock") if isinstance(b.get("style_lock"), dict) else None
        tweak = str(b.get("tweak", "")).strip()
        try:
            seed_offset = int(b.get("seed_offset", 0))
        except (TypeError, ValueError):
            seed_offset = 0

        try:
            result = generate_glyph_batch(
                prompt=prompt,
                chars=chars,
                provider=provider,
                config=config,
                tweak=tweak,
                seed_offset=seed_offset,
                style_lock=style_lock,
            )
        except (ValueError, RuntimeError) as e:
            return err(str(e), 400)

        st = cur()
        for page, glyphs in result["pages"].items():
            st.save_glyphs(page, glyphs)

        return jsonify({
            "ok": True,
            "provider": result["provider"],
            "chars_generated": result["total_chars"],
            "ai_glyphs": result["ai_glyphs"],
            "flagged": result["flagged"],
            "style": result["style"],
        })

    @app.post("/reset")
    def reset_project():
        st = cur()
        for sub in ("uploads", "glyphs", "build"):
            p = st.root / sub
            if p.exists():
                shutil.rmtree(p)
            p.mkdir(parents=True, exist_ok=True)
        proj = st.root / "project.json"
        if proj.exists():
            proj.unlink()
        return jsonify(ok=True)

    @app.post("/notes")
    def notes():
        st = cur()
        if not st.font_path.exists():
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
        pages = render_notes(str(st.font_path), str(b.get("text", ""))[:20000], size=size, color=color,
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


def main(argv=None):
    load_dotenv(HERE / ".env")
    s = Settings.from_env(HERE)
    p = argparse.ArgumentParser(prog="openfont", description="OpenFont: handwriting & AI font studio.")
    p.add_argument("--host", default=s.host, help=f"interface to listen on (default {s.host})")
    p.add_argument("--port", type=int, default=s.port, help=f"port (default {s.port})")
    p.add_argument("--data-dir", type=Path, default=s.data_dir, help="where projects are stored")
    p.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    p.add_argument("--dev", action="store_true", help="Flask debug server with auto-reload")
    a = p.parse_args(argv)

    app = create_app(a.data_dir, s.allowed_hosts, s.max_upload_mb)
    shown = "127.0.0.1" if a.host in ("0.0.0.0", "::") else a.host
    url = f"http://{shown}:{a.port}"
    reloader_child = os.environ.get("WERKZEUG_RUN_MAIN") == "true"
    if not reloader_child:
        print(f"OpenFont is running at {url}  (press Ctrl+C to stop)")
        if a.host not in LOCAL_HOSTS:
            print(f"Note: listening on {a.host}, so other devices on your network can reach it "
                  f"if ALLOWED_HOSTS permits. Only do this on networks you trust.")
        if s.open_browser and not a.no_browser:
            threading.Timer(1.0, webbrowser.open, [url]).start()
    if a.dev:
        app.run(host=a.host, port=a.port, debug=True)
    else:
        from waitress import serve
        serve(app, host=a.host, port=a.port, threads=8, _quiet=True)


if __name__ == "__main__":
    main()
