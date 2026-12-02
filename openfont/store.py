"""On-disk project state under data/: uploads, extracted glyph previews, settings, built font."""
import json
import os
import threading
from pathlib import Path

import cv2

from .charset import CHARS, VARIANTS, file_stem

_LOCK = threading.Lock()  # Flask's dev server is threaded; serialize project.json read-modify-write
DEFAULTS = {
    "family": "My Handwriting",
    "designer": "",
    "version": "1.0",
    "license": "You own this font. Created with OpenFont.",
    "threshold": {str(p): 0 for p in range(VARIANTS)},
    "disabled": [],
}


class Store:
    def __init__(self, root):
        self.root = Path(root)
        for sub in ("uploads", "glyphs", "build"):
            (self.root / sub).mkdir(parents=True, exist_ok=True)
        self.font_path = self.root / "build" / "font.ttf"
        self.woff2_path = self.root / "build" / "font.woff2"

    @property
    def settings(self):
        p = self.root / "project.json"
        with _LOCK:
            saved = json.loads(p.read_text("utf-8")) if p.exists() else {}
        return {**DEFAULTS, **saved}

    def save_settings(self, d):
        p = self.root / "project.json"
        with _LOCK:
            saved = json.loads(p.read_text("utf-8")) if p.exists() else {}
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps({**DEFAULTS, **saved, **d}, indent=2), "utf-8")
            os.replace(tmp, p)  # atomic: readers never see a half-written file

    def save_upload(self, page, data):
        (self.root / "uploads" / f"page{page}.img").write_bytes(data)

    def upload(self, page):
        p = self.root / "uploads" / f"page{page}.img"
        return p.read_bytes() if p.exists() else None

    def save_glyphs(self, page, glyphs):
        for ch, (mask, flags) in glyphs.items():
            stem = self.root / "glyphs" / file_stem(ch, page)
            cv2.imwrite(str(stem.with_suffix(".png")), 255 - mask)  # stored black-on-white: directly viewable
            stem.with_suffix(".json").write_text(json.dumps(flags))

    def _entries(self):
        for ch in CHARS:
            for v in range(VARIANTS):
                stem = file_stem(ch, v)
                png = self.root / "glyphs" / f"{stem}.png"
                if png.exists():
                    yield ch, v, stem, png

    def listing(self):
        disabled = set(self.settings["disabled"])
        return [{"char": ch, "variant": v, "stem": stem, "enabled": stem not in disabled,
                 "flags": json.loads(png.with_suffix(".json").read_text())}
                for ch, v, stem, png in self._entries()]

    def glyphs(self):
        """(char, variant) -> ink mask (255 = ink); enabled and non-empty only."""
        disabled = set(self.settings["disabled"])
        out = {}
        for ch, v, stem, png in self._entries():
            if stem in disabled or "empty" in json.loads(png.with_suffix(".json").read_text()):
                continue
            out[(ch, v)] = 255 - cv2.imread(str(png), cv2.IMREAD_GRAYSCALE)
        return out

    def glyph_png(self, stem):
        return self.root / "glyphs" / f"{stem}.png"
