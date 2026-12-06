"""Explore routes: starter font catalog, downloads, cloning, and Font Finder."""
import json
from pathlib import Path

from flask import Blueprint, jsonify, request, send_file

from ...aifont import generate_glyph_batch
from ...catalog import EXPLORE_BY_ID, ensure_catalog_font, get_preset, list_catalog
from ...fontfinder import find_similar_fonts
from ..helpers import err


def create_explore_bp(pm, pkg_dir: Path, data_dir: Path) -> Blueprint:
    bp = Blueprint("explore", __name__)

    @bp.get("/api/explore")
    def explore_catalog():
        return jsonify(fonts=list_catalog(pkg_dir, data_dir))

    @bp.post("/api/explore/find")
    def explore_find():
        f = request.files.get("file")
        if not f:
            return err("Upload an image containing text first.")
        provider = str(request.form.get("provider", "procedural")).strip().lower()
        cfg = {}
        raw_cfg = request.form.get("config")
        if raw_cfg:
            try:
                parsed = json.loads(raw_cfg)
                if isinstance(parsed, dict):
                    cfg = parsed
            except json.JSONDecodeError:
                pass
        try:
            return jsonify(find_similar_fonts(f.read(), provider=provider, config=cfg))
        except ValueError as e:
            return err(str(e), 400)

    @bp.get("/api/explore/<font_id>/download.<ext>")
    def explore_download(font_id, ext):
        if font_id not in EXPLORE_BY_ID or ext not in ("ttf", "woff2"):
            return err("Font not found.", 404)
        item = EXPLORE_BY_ID[font_id]
        ttf_path, woff2_path = ensure_catalog_font(font_id, pkg_dir, data_dir)
        path = ttf_path if ext == "ttf" else woff2_path
        if not path.exists():
            return err(f"{ext.upper()} format not available for this font.", 404)
        inline = request.args.get("inline") == "1"
        mime = "font/ttf" if ext == "ttf" else "font/woff2"
        return send_file(path, mimetype=mime, as_attachment=not inline,
                         download_name=f"{item['name']}.{ext}", max_age=3600)

    @bp.post("/api/explore/<font_id>/clone")
    def explore_clone(font_id):
        if font_id not in EXPLORE_BY_ID:
            return err("Font not found.", 404)
        item = EXPLORE_BY_ID[font_id]
        if not item["preset_id"]:
            return err("Bundled static font cannot be cloned into Lab. Download the font file directly.")
        preset = get_preset(item["preset_id"])
        created = pm.create(item["name"])
        st = pm.store(created["slug"])
        res = generate_glyph_batch(prompt=preset["prompt"], provider="procedural")
        for page, glyphs in res["pages"].items():
            st.save_glyphs(page, glyphs)
        st.save_settings({"family": item["name"]})
        return jsonify({**created, "chars": res["total_chars"]}), 201

    return bp
