"""Starter font catalog and on-demand font builder for Explore."""
import threading
from pathlib import Path

from .aifont import PRESETS, generate_glyph_batch
from .fontbuild import build_font

_PRESET_BY_ID = {p["id"]: p for p in PRESETS}
_CATALOG_LOCK = threading.Lock()

EXPLORE_FONTS = [
    {
        "id": "plus-jakarta-sans",
        "name": "Plus Jakarta Sans",
        "category": "Sans",
        "license": "SIL OFL 1.1",
        "description": "Modern geometric sans-serif bundled with OpenFont. Crisp for UI, headings, and editorial layouts.",
        "bundled": True,
        "preset_id": None,
    },
    {
        "id": "fountain-journal",
        "name": "Fountain Pen Journal",
        "category": "Handwriting",
        "license": "CC0 · OpenFont",
        "description": "Cozy fountain pen handwriting with a calligraphic nib, gentle rightward slant, and organic flow.",
        "bundled": False,
        "preset_id": "fountain",
    },
    {
        "id": "architect-sketch",
        "name": "Architect Sketch",
        "category": "Handwriting",
        "license": "CC0 · OpenFont",
        "description": "Clean architectural drafting pen with slightly condensed proportions and crisp hand-drawn lines.",
        "bundled": False,
        "preset_id": "architect",
    },
    {
        "id": "bold-street-marker",
        "name": "Bold Street Marker",
        "category": "Display",
        "license": "CC0 · OpenFont",
        "description": "Thick felt-tip marker lettering with expressive slanted strokes and energetic baseline bounce.",
        "bundled": False,
        "preset_id": "marker",
    },
    {
        "id": "minimalist-tech-mono",
        "name": "Minimalist Tech Mono",
        "category": "Mono",
        "license": "CC0 · OpenFont",
        "description": "Neat geometric monoline technical pen with upright forms and uniform stroke weight.",
        "bundled": False,
        "preset_id": "mono",
    },
    {
        "id": "playful-comic-ink",
        "name": "Playful Comic Ink",
        "category": "Display",
        "license": "CC0 · OpenFont",
        "description": "Bouncy comic book lettering with medium-bold ink, playful slight tilt, and lively curves.",
        "bundled": False,
        "preset_id": "comic",
    },
]

EXPLORE_BY_ID = {f["id"]: f for f in EXPLORE_FONTS}


def list_catalog(pkg_dir: Path, data_dir: Path) -> list[dict]:
    """Return catalog entries annotated with local build/woff2 availability."""
    fonts = []
    for item in EXPLORE_FONTS:
        if item["bundled"]:
            built = True
            has_woff2 = (pkg_dir / "static" / "fonts" / "PlusJakartaSans-Regular.woff2").exists()
        else:
            cat_dir = data_dir / "_catalog" / item["id"]
            built = (cat_dir / "font.ttf").exists()
            has_woff2 = (cat_dir / "font.woff2").exists()
        fonts.append({**item, "built": built, "has_woff2": has_woff2})
    return fonts


def ensure_catalog_font(font_id: str, pkg_dir: Path, data_dir: Path) -> tuple[Path, Path]:
    """Return (ttf_path, woff2_path) for a catalog font, building starter fonts on first request."""
    item = EXPLORE_BY_ID[font_id]
    if item["bundled"]:
        return (
            pkg_dir / "openfont" / "assets" / "PlusJakartaSans-Regular.ttf",
            pkg_dir / "static" / "fonts" / "PlusJakartaSans-Regular.woff2",
        )
    cat_dir = data_dir / "_catalog" / font_id
    ttf_path = cat_dir / "font.ttf"
    woff2_path = cat_dir / "font.woff2"
    if ttf_path.exists():
        return ttf_path, woff2_path
    with _CATALOG_LOCK:
        if ttf_path.exists():
            return ttf_path, woff2_path
        cat_dir.mkdir(parents=True, exist_ok=True)
        preset = _PRESET_BY_ID[item["preset_id"]]
        res = generate_glyph_batch(prompt=preset["prompt"], provider="procedural")
        glyph_map = {
            (ch, page): mask
            for page, gs in res["pages"].items()
            for ch, (mask, _) in gs.items()
        }
        build_font(
            glyph_map,
            item["name"],
            str(ttf_path),
            woff2_path=str(woff2_path),
            designer="OpenFont",
            version="1.0",
            license_text="CC0 1.0 Public Domain Starter Font — Created with OpenFont.",
        )
    return ttf_path, woff2_path


def get_preset(preset_id: str) -> dict:
    """Return a preset definition by id."""
    return _PRESET_BY_ID[preset_id]
