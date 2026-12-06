"""Lab routes: template PDF, handwriting upload, glyph review, AI generation, font build."""
import io
import os
import shutil

from flask import Blueprint, Response, jsonify, request, send_file

from ...aifont import PRESETS, SAMPLE_CHARS, generate_glyph_batch
from ...charset import CHARS
from ...extract import ExtractError, extract_glyphs, load_image, warp_page
from ...fontbuild import build_font, font_css_snippet
from ...template import make_template_pdf
from ..helpers import STEM, cur_store, err


def create_lab_bp(pm) -> Blueprint:
    bp = Blueprint("lab", __name__)

    def extract_into_store(st, page, gray):
        glyphs = extract_glyphs(gray, int(st.settings["threshold"].get(str(page), 0)))
        st.save_glyphs(page, glyphs)
        return {"page": page, "flagged": [ch for ch, (_, f) in glyphs.items() if f]}

    @bp.get("/template.pdf")
    def template():
        buf = io.BytesIO()
        make_template_pdf(buf)
        buf.seek(0)
        return send_file(buf, mimetype="application/pdf", download_name="handwriting-template.pdf")

    @bp.post("/upload")
    def upload():
        f = request.files.get("file")
        if not f:
            return err("No file uploaded.")
        data = f.read()
        try:
            page, gray = warp_page(load_image(data))
        except ExtractError as e:
            return err(str(e))
        st = cur_store(pm)
        st.save_upload(page, data)
        return jsonify(extract_into_store(st, page, gray))

    @bp.post("/page/<int:n>/threshold")
    def threshold(n):
        st = cur_store(pm)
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

    @bp.get("/glyphs")
    def glyphs():
        return jsonify(cur_store(pm).listing())

    @bp.get("/glyph/<stem>.png")
    def glyph(stem):
        st = cur_store(pm)
        if not STEM.match(stem) or not st.glyph_png(stem).exists():
            return err("Not found", 404)
        return send_file(st.glyph_png(stem), mimetype="image/png", max_age=0)

    @bp.get("/settings")
    def get_settings():
        return jsonify(cur_store(pm).settings)

    @bp.post("/settings")
    def settings():
        st = cur_store(pm)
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

    @bp.post("/build")
    def build():
        st = cur_store(pm)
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

    @bp.get("/font.ttf")
    def font():
        st = cur_store(pm)
        if not st.font_path.exists():
            return err("Build the font first.", 404)
        inline = request.args.get("inline") == "1"
        return send_file(st.font_path, mimetype="font/ttf", as_attachment=not inline,
                         download_name=f"{st.settings['family']}.ttf", max_age=0)

    @bp.get("/font.woff2")
    def font_woff2():
        st = cur_store(pm)
        if not st.woff2_path.exists():
            return err("Build the font first.", 404)
        inline = request.args.get("inline") == "1"
        return send_file(st.woff2_path, mimetype="font/woff2", as_attachment=not inline,
                         download_name=f"{st.settings['family']}.woff2", max_age=0)

    @bp.get("/font.css")
    def font_css():
        st = cur_store(pm)
        if not st.font_path.exists():
            return err("Build the font first.", 404)
        return Response(font_css_snippet(st.settings["family"]), mimetype="text/css")

    @bp.get("/ai/presets")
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

    @bp.post("/ai/generate")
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

        st = cur_store(pm)
        for page, glyphs_map in result["pages"].items():
            st.save_glyphs(page, glyphs_map)

        return jsonify({
            "ok": True,
            "provider": result["provider"],
            "chars_generated": result["total_chars"],
            "ai_glyphs": result["ai_glyphs"],
            "flagged": result["flagged"],
            "style": result["style"],
        })

    @bp.post("/reset")
    def reset_project():
        st = cur_store(pm)
        for sub in ("uploads", "glyphs", "build"):
            p = st.root / sub
            if p.exists():
                shutil.rmtree(p)
            p.mkdir(parents=True, exist_ok=True)
        proj = st.root / "project.json"
        if proj.exists():
            proj.unlink()
        return jsonify(ok=True)

    return bp
