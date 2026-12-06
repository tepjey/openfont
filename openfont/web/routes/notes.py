"""Notes Studio routes: paper listing, custom paper upload, and note rendering."""
import io
import zipfile

import numpy as np
from flask import Blueprint, jsonify, request, send_file
from PIL import Image, ImageColor

from ...notes import PAPER_CHOICES, detect_rules, render_notes, save_pdf
from ..helpers import cur_store, err


def create_notes_bp(pm) -> Blueprint:
    bp = Blueprint("notes", __name__)

    @bp.get("/api/notes/papers")
    def notes_papers():
        st = cur_store(pm)
        return jsonify(papers=PAPER_CHOICES, has_custom=(st.root / "paper.png").exists())

    @bp.post("/notes/paper")
    def upload_custom_paper():
        f = request.files.get("file")
        if not f:
            return err("No paper image uploaded.")
        try:
            img = Image.open(io.BytesIO(f.read())).convert("RGB")
        except (OSError, ValueError):
            return err("Unsupported image file. Upload a PNG, JPG, or WEBP.")
        max_side = max(img.width, img.height)
        if max_side > 2400:
            scale = 2400.0 / max_side
            img = img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))), Image.LANCZOS)
        st = cur_store(pm)
        out_path = st.root / "paper.png"
        img.save(out_path, "PNG")
        ys, _, _ = detect_rules(np.array(img.convert("L")))
        return jsonify(ok=True, width=img.width, height=img.height, rules_detected=len(ys))

    @bp.post("/notes")
    def notes():
        st = cur_store(pm)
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
        custom_path = st.root / "paper.png"
        req_paper = b.get("paper")
        if req_paper == "Custom" and custom_path.exists():
            paper = "Custom"
        elif req_paper in PAPER_CHOICES:
            paper = req_paper
        else:
            paper = "A4"
        pages = render_notes(
            str(st.font_path),
            str(b.get("text", ""))[:20000],
            size=size,
            color=color,
            paper=paper,
            lined=bool(b.get("lined", True)),
            seed=b.get("seed"),
            start_sheet=1 if b.get("sheet") == "right" else 0,
            lift=lift,
            mistakes=mistakes,
            custom_paper_path=custom_path if paper == "Custom" else None,
        )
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

    return bp
